"""HTTP API request/response models (aligned with Fronted exam board)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    board: str = "ssc"
    subject: str = "bangla1st"
    chapter: str = "ch1"


class CreateSessionResponse(BaseModel):
    session_id: str
    board: str
    subject: str
    chapter: str


class GenerateExamRequest(BaseModel):
    board: str = "ssc"
    subject: str = "bangla1st"
    chapter: str = "ch1"
    session_id: str | None = None
    force_new: bool = False
    mcq_count: int = Field(default=4, ge=2, le=8)
    creative_count: int = Field(default=4, ge=4, le=4)


class PoolStats(BaseModel):
    total: int = 0
    available: int = 0
    in_use: int = 0
    done: int = 0


class GenerateExamResponse(BaseModel):
    source: Literal["cache", "llm"]
    session_id: str
    pool: PoolStats
    exam: "ExamSetOut"


class MarkDoneRequest(BaseModel):
    session_id: str
    set_id: str


class McqOptionOut(BaseModel):
    id: str
    label: str
    text: str


class McqQuestionOut(BaseModel):
    id: str
    kind: Literal["single", "multiple"]
    prompt: str
    options: list[McqOptionOut]
    correctIds: list[str]


class CreativeQuestionOut(BaseModel):
    id: str
    number: int
    prompt: str
    sampleAnswer: str
    keywords: list[str] = Field(default_factory=list)
    maxMarks: float | None = None


class ExamSetOut(BaseModel):
    id: str
    title: str
    stimulus: str | None = None
    mcq: list[McqQuestionOut]
    creative: list[CreativeQuestionOut]
    scope: dict[str, str | None] = Field(default_factory=dict)


# Resolve forward ref for GenerateExamResponse
GenerateExamResponse.model_rebuild()


class McqAnswerIn(BaseModel):
    questionId: str
    selectedIds: list[str] = Field(default_factory=list)


class CreativeAnswerIn(BaseModel):
    questionId: str
    userAnswer: str = ""


class GradeMcqRequest(BaseModel):
    questions: list[McqQuestionOut]
    answers: list[McqAnswerIn]


class GradeCreativeRequest(BaseModel):
    questions: list[CreativeQuestionOut]
    answers: list[CreativeAnswerIn]


class McqResultOut(BaseModel):
    questionId: str
    kind: Literal["single", "multiple"]
    selectedIds: list[str]
    correctIds: list[str]
    verdict: Literal["correct", "partial", "wrong", "empty"]
    maxMarks: float = 1.0
    marksAwarded: float = 0.0


class CreativeResultOut(BaseModel):
    questionId: str
    number: int
    userAnswer: str
    sampleAnswer: str
    verdict: Literal["correct", "partial", "wrong", "empty"]
    maxMarks: float = 0.0
    similarity: float = 0.0
    marksAwarded: float = 0.0


class GradeMcqResponse(BaseModel):
    results: list[McqResultOut]
    totalMarks: float = 0.0
    maxMarks: float = 0.0


class GradeCreativeResponse(BaseModel):
    results: list[CreativeResultOut]
    totalMarks: float = 0.0
    maxMarks: float = 0.0
