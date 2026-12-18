"""Generate a structured exam set (MCQ + সৃজনশীল) from chapter RAG context."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from langsmith import traceable

from app.api.schemas import (
    CreativeQuestionOut,
    ExamSetOut,
    McqOptionOut,
    McqQuestionOut,
)
from app.core.config import get_settings
from app.core.exceptions import VisionLLMError
from app.core.llm_cost import record_llm_usage
from app.extraction.vision_llm import _get_client
from app.rag.exam_fallback import fallback_exam_set
from app.rag.retriever import format_context, retrieve
from app.rag.scope import Scope

logger = logging.getLogger(__name__)

MCQ_PROMPT = """You are an SSC Bangla MCQ setter. Use ONLY the context.
Return ONLY compact valid JSON (no markdown):
{{"title":"short bn title","mcq":[{{"kind":"single","prompt":"...","options":[{{"id":"a","label":"ক","text":"..."}},{{"id":"b","label":"খ","text":"..."}},{{"id":"c","label":"গ","text":"..."}},{{"id":"d","label":"ঘ","text":"..."}}],"correctIds":["b"]}}]}}
Rules: exactly {count} MCQ items; mix single+multiple; keep texts short.
"""

CREATIVE_PROMPT = """You are an SSC Bangla 1st Paper সৃজনশীল question setter. Use ONLY the chapter context.
Return ONE full board-style set as compact valid JSON (no markdown).
CRITICAL: creative array MUST contain EXACTLY {count} objects with number 1,2,3,4 — never omit ঘ.

Schema:
{{"stimulus":"সমান্তরাল সংক্ষিপ্ত কাহিনি","creative":[{{"number":1,"prompt":"…","sampleAnswer":"…","keywords":["…"],"maxMarks":1}},{{"number":2,"prompt":"…","sampleAnswer":"…","keywords":["…"],"maxMarks":2}},{{"number":3,"prompt":"…","sampleAnswer":"…","keywords":["…"],"maxMarks":3}},{{"number":4,"prompt":"…","sampleAnswer":"…","keywords":["…"],"maxMarks":4}}]}}

Rules:
- stimulus = short PARALLEL story only. Do NOT start with "উদ্দীপকটি পড়ে" or instructions.
- 1/ক (1): জ্ঞানমূলক — lesson fact/definition/author.
- 2/খ (2): অনুধাবন — explain event/character from ORIGINAL story (not only word meaning).
- 3/গ (3): প্রয়োগ — সাদৃশ্য between উদ্দীপক and original story (mention both).
- 4/ঘ (4): উচ্চতর দক্ষতা — evaluate a theme using BOTH উদ্দীপক + original story. REQUIRED.
Forbidden: skipping number 4; only 3 creative items; four vocabulary-only questions.
Bengali prompts. Short sampleAnswer for grading key.
"""


def _parse_json(content: str) -> dict[str, Any]:
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        if brace:
            text = brace.group(0)
    # light cleanup for trailing commas
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return json.loads(text)


def _llm_json(system: str, user: str) -> tuple[dict[str, Any], str]:
    settings = get_settings()
    client, model = _get_client(settings.vision_provider, settings)
    max_tokens = min(max(settings.rag_max_tokens, 1000), 1400)
    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    # Prefer JSON mode when the provider supports it
    try:
        response = client.chat.completions.create(
            **kwargs, response_format={"type": "json_object"}
        )
    except Exception:
        try:
            response = client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise VisionLLMError(f"Exam generate LLM failed: {exc}") from exc

    content = response.choices[0].message.content or ""
    record_llm_usage(model, getattr(response, "usage", None))
    try:
        return _parse_json(content), model
    except Exception as exc:  # noqa: BLE001
        logger.error("JSON parse failed. Raw=%r", content[:500])
        raise VisionLLMError(f"Exam JSON parse failed: {exc}") from exc


def _normalize_mcq(raw_items: list[dict], count: int) -> list[McqQuestionOut]:
    out: list[McqQuestionOut] = []
    for i, item in enumerate(raw_items[:count]):
        kind = item.get("kind") if item.get("kind") in {"single", "multiple"} else "single"
        options_raw = item.get("options") or []
        options: list[McqOptionOut] = []
        for j, opt in enumerate(options_raw[:4]):
            oid = str(opt.get("id") or chr(ord("a") + j))
            label = str(opt.get("label") or ["ক", "খ", "গ", "ঘ"][j])
            options.append(
                McqOptionOut(id=oid, label=label, text=str(opt.get("text") or ""))
            )
        if len(options) < 2:
            continue
        correct = [str(x) for x in (item.get("correctIds") or [])]
        if kind == "single" and correct:
            correct = correct[:1]
        valid_ids = {o.id for o in options}
        correct = [c for c in correct if c in valid_ids] or [options[0].id]
        out.append(
            McqQuestionOut(
                id=f"mcq-{i+1}",
                kind=kind,  # type: ignore[arg-type]
                prompt=str(item.get("prompt") or f"প্রশ্ন {i+1}"),
                options=options,
                correctIds=correct,
            )
        )
    return out


_PART_LABELS = {1: "ক", 2: "খ", 3: "গ", 4: "ঘ"}

_STIMULUS_INSTRUCTION_RE = re.compile(
    r"^\s*(উদ্দীপক\s*[:：]?\s*)?"
    r"(উদ্দীপকটি\s*পড়ে\s*প্রশ্নগুলো(?:র)?\s*উত্তর\s*দাও\s*[:：]?\s*)+",
    re.IGNORECASE,
)


def _clean_stimulus(raw: str | None) -> str | None:
    if not raw:
        return None
    text = str(raw).strip()
    text = _STIMULUS_INSTRUCTION_RE.sub("", text).strip()
    text = re.sub(r"^উদ্দীপক\s*[:：]\s*", "", text).strip()
    return text or None


def _normalize_creative_prompt(number: int, prompt: str) -> str:
    label = _PART_LABELS.get(number, str(number))
    text = prompt.strip()
    # Drop leading "ক." / "1." if present; UI shows the label
    text = re.sub(rf"^\s*{re.escape(label)}\s*[.．:：)\-–—]?\s*", "", text)
    text = re.sub(rf"^\s*{number}\s*[.．:：)\-–—]?\s*", "", text)
    return text.strip() or prompt.strip()


def _pad_creative_part(number: int) -> CreativeQuestionOut:
    """Deterministic ক/খ/গ/ঘ filler when LLM omits a part (esp. ঘ)."""
    from app.rag.exam_grade import creative_max_marks

    defaults: dict[int, tuple[str, str, list[str]]] = {
        1: (
            "'প্রত্যুপকার' শব্দের অর্থ কী?",
            "উপকারীর প্রতি উপকার বা কৃতজ্ঞতা প্রকাশ।",
            ["উপকার", "কৃতজ্ঞতা", "প্রত্যুপকার"],
        ),
        2: (
            "'প্রত্যুপকার' গল্পের কোনো একটি ঘটনা ব্যাখ্যা করো।",
            "গল্পে উপকারের পর প্রত্যুপকার ঘটে এবং কৃতজ্ঞতা প্রকাশ পায়।",
            ["ঘটনা", "প্রত্যুপকার", "কৃতজ্ঞতা"],
        ),
        3: (
            "উদ্দীপকের সাথে মূল গল্পের সাদৃশ্য আলোচনা করো।",
            "উভয় ক্ষেত্রেই উপকার পরে ফিরে আসে—প্রত্যুপকারের মিল।",
            ["সাদৃশ্য", "উদ্দীপক", "প্রত্যুপকার"],
        ),
        4: (
            "“পরোপকার কখনো বৃথা যায় না”—উদ্দীপক ও মূল গল্পের আলোকে মন্তব্য করো।",
            "উদ্দীপক ও মূল গল্প উভয়েই দেখায় উপকার পরে প্রত্যুপকার রূপে ফিরে আসে; তাই বক্তব্য সমর্থনযোগ্য।",
            ["পরোপকার", "মূলভাব", "উদ্দীপক", "প্রত্যুপকার"],
        ),
    }
    prompt, sample, keywords = defaults.get(
        number,
        (
            f"প্রশ্ন {_PART_LABELS.get(number, number)}",
            "পাঠভিত্তিক সংক্ষিপ্ত উত্তর।",
            ["প্রত্যুপকার"],
        ),
    )
    return CreativeQuestionOut(
        id=f"cr-{number}",
        number=number,
        prompt=prompt,
        sampleAnswer=sample,
        keywords=keywords,
        maxMarks=creative_max_marks(number),
    )


def _normalize_creative(
    raw_items: list[dict], count: int
) -> list[CreativeQuestionOut]:
    """Always return exactly `count` parts (default 4: ক খ গ ঘ)."""
    from app.rag.exam_grade import creative_max_marks

    by_num: dict[int, CreativeQuestionOut] = {}
    for i, item in enumerate(raw_items):
        try:
            number = int(item.get("number") or i + 1)
        except (TypeError, ValueError):
            number = i + 1
        if number < 1 or number > max(count, 4):
            continue
        if number in by_num:
            continue
        keywords = [str(k) for k in (item.get("keywords") or []) if str(k).strip()]
        raw_marks = item.get("maxMarks")
        max_marks = (
            float(raw_marks)
            if raw_marks is not None
            else creative_max_marks(number)
        )
        prompt = _normalize_creative_prompt(
            number, str(item.get("prompt") or f"প্রশ্ন {number}")
        )
        by_num[number] = CreativeQuestionOut(
            id=f"cr-{number}",
            number=number,
            prompt=prompt,
            sampleAnswer=str(item.get("sampleAnswer") or ""),
            keywords=keywords,
            maxMarks=max_marks,
        )

    target = max(count, 4) if count >= 4 else count
    # SSC সৃজনশীল board set is always ক খ গ ঘ
    if count == 4:
        target = 4

    out: list[CreativeQuestionOut] = []
    for n in range(1, target + 1):
        out.append(by_num.get(n) or _pad_creative_part(n))
    return out


@traceable(name="generate_exam_set", run_type="chain")
def generate_exam_set(
    *,
    board: str = "ssc",
    subject: str = "bangla1st",
    chapter: str = "ch1",
    mcq_count: int = 4,
    creative_count: int = 4,
) -> ExamSetOut:
    """Retrieve chapter context; generate MCQ then creative via two LLM calls."""
    settings = get_settings()
    scope = Scope(board=board, subject=subject, chapter=chapter)
    query = (
        f"{board} {subject} {chapter} প্রত্যুপকার সৃজনশীল mcq "
        "মূলভাব চরিত্র অনুধাবন"
    )
    chunks = retrieve(query, top_k=max(settings.rag_top_k, 10), scope=scope)
    if not chunks:
        raise VisionLLMError(
            f"No pages in vector DB for scope={scope.cache_key_parts()}. "
            "Run: uv run exam ingest images\\ssc\\bangla1st\\ch1"
        )

    # Keep context shorter for JSON reliability under token caps
    context = format_context(chunks[:8])
    scope_line = f"Scope: {scope.cache_key_parts()}\n\nContext:\n{context}\n"

    try:
        mcq_data, _ = _llm_json(
            MCQ_PROMPT.format(count=mcq_count),
            scope_line + "\nCreate MCQ JSON now.",
        )
        creative_data, _ = _llm_json(
            CREATIVE_PROMPT.format(count=creative_count),
            scope_line + "\nCreate creative JSON now.",
        )

        mcq = _normalize_mcq(list(mcq_data.get("mcq") or []), mcq_count)
        # Force board set size: always 4 সৃজনশীল parts (ক খ গ ঘ)
        creative_n = max(creative_count, 4)
        creative = _normalize_creative(
            list(creative_data.get("creative") or []), creative_n
        )
        if len(mcq) < 2:
            raise VisionLLMError("Exam generate returned too few MCQ")
        if len(creative) != 4:
            raise VisionLLMError("সৃজনশীল must have exactly ক খ গ ঘ (4 parts)")

        stimulus_s = _clean_stimulus(
            str(creative_data.get("stimulus") or "").strip() or None
        )
        title = str(
            mcq_data.get("title")
            or creative_data.get("title")
            or f"{chapter} অনুশীলন"
        )

        return ExamSetOut(
            id=f"exam-{uuid.uuid4().hex[:10]}",
            title=title,
            stimulus=stimulus_s,
            mcq=mcq,
            creative=creative,
            scope=scope.cache_key_parts(),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM exam generate failed (%s) — using fallback set", exc)
        return fallback_exam_set(board=board, subject=subject, chapter=chapter)
