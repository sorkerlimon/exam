"""FastAPI app for Exam frontend.

Run:
  uv run uvicorn app.api.main:app --reload --port 8000
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.schemas import (
    CreateSessionRequest,
    CreateSessionResponse,
    ExamSetOut,
    GenerateExamRequest,
    GenerateExamResponse,
    GradeCreativeRequest,
    GradeCreativeResponse,
    GradeMcqRequest,
    GradeMcqResponse,
    MarkDoneRequest,
    PoolStats,
)
from app.core.exceptions import VisionLLMError
from app.core.logging import setup_logging
from app.core.tracing import setup_tracing
from app.rag.exam_generate import generate_exam_set
from app.rag.exam_grade import grade_creative_answers, grade_mcq_answers
from app.rag import session_pool


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()
    setup_tracing()
    yield


app = FastAPI(
    title="Exam API",
    version="0.1.0",
    lifespan=lifespan,
)

_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://192.168.50.48:3000",
    ).split(",")
    if o.strip()
]

# LAN/dev browsers often open via http://192.168.x.x:3000 → API on :8000 (cross-origin).
# Regex covers private LAN so OPTIONS preflight does not fail with CORS/400.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins or ["*"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    # Chrome Private Network Access: page on 192.168.x.x calling 127.0.0.1:8000
    # sends Access-Control-Request-Private-Network → without this, OPTIONS = 400.
    allow_private_network=True,
)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/api/session", response_model=CreateSessionResponse)
def api_create_session(body: CreateSessionRequest) -> CreateSessionResponse:
    sess = session_pool.create_session(
        board=body.board,
        subject=body.subject,
        chapter=body.chapter,
    )
    return CreateSessionResponse(
        session_id=sess["id"],
        board=sess["board"],
        subject=sess["subject"],
        chapter=sess["chapter"],
    )


@app.get("/api/session/{session_id}")
def api_get_session(session_id: str) -> dict:
    sess = session_pool.get_session(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Unknown session")
    return sess


@app.post("/api/exam/generate", response_model=GenerateExamResponse)
def api_generate_exam(body: GenerateExamRequest) -> GenerateExamResponse:
    try:
        session_id = body.session_id
        if not session_id or not session_pool.get_session(session_id):
            sess = session_pool.create_session(
                board=body.board,
                subject=body.subject,
                chapter=body.chapter,
            )
            session_id = sess["id"]

        result = session_pool.acquire_exam_set(
            session_id=session_id,
            board=body.board,
            subject=body.subject,
            chapter=body.chapter,
            mcq_count=body.mcq_count,
            creative_count=body.creative_count,
            force_new=body.force_new,
        )
        raw_exam = dict(result["exam"])
        raw_exam.pop("model", None)  # never expose LLM model id to clients
        from app.rag.exam_generate import _clean_stimulus

        raw_exam["stimulus"] = _clean_stimulus(raw_exam.get("stimulus"))
        exam = ExamSetOut.model_validate(raw_exam)
        # Ensure সৃজনশীল part marks (1/2/3/4) even for older cached sets
        from app.rag.exam_grade import creative_max_marks

        for cq in exam.creative:
            if cq.maxMarks is None:
                cq.maxMarks = creative_max_marks(cq.number)
        return GenerateExamResponse(
            source=result["source"],
            session_id=result["session_id"],
            pool=PoolStats.model_validate(result["pool"]),
            exam=exam,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VisionLLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/exam/done")
def api_mark_done(body: MarkDoneRequest) -> dict:
    try:
        return session_pool.mark_set_done(body.session_id, body.set_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/exam/pool")
def api_pool_stats(board: str, subject: str, chapter: str) -> PoolStats:
    return PoolStats.model_validate(
        session_pool.pool_stats(board, subject, chapter)
    )


@app.post("/api/exam/grade/mcq", response_model=GradeMcqResponse)
def api_grade_mcq(body: GradeMcqRequest) -> GradeMcqResponse:
    results, total, max_marks = grade_mcq_answers(body.questions, body.answers)
    return GradeMcqResponse(
        results=results,
        totalMarks=total,
        maxMarks=max_marks,
    )


@app.post("/api/exam/grade/creative", response_model=GradeCreativeResponse)
def api_grade_creative(body: GradeCreativeRequest) -> GradeCreativeResponse:
    results, total, max_marks = grade_creative_answers(
        body.questions, body.answers
    )
    return GradeCreativeResponse(
        results=results,
        totalMarks=total,
        maxMarks=max_marks,
    )
