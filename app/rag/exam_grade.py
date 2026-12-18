"""Grade MCQ / সৃজনশীল answers for the exam API.

MCQ: exact match → full marks (1 each).
সৃজনশীল: embedding similarity → banded % of part marks (1+2+3+4 = 10).
"""

from __future__ import annotations

import math
import re

from app.api.schemas import (
    CreativeAnswerIn,
    CreativeQuestionOut,
    CreativeResultOut,
    McqAnswerIn,
    McqQuestionOut,
    McqResultOut,
)
from app.rag import embedder

# Classic SSC সৃজনশীল part marks
CREATIVE_MARKS_BY_NUMBER: dict[int, float] = {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0}
MCQ_MARKS_EACH = 1.0


def creative_max_marks(number: int) -> float:
    if number in CREATIVE_MARKS_BY_NUMBER:
        return CREATIVE_MARKS_BY_NUMBER[number]
    # Beyond 4: leftover / equal share of remaining feel — default 1
    return 1.0


def _same_ids(a: list[str], b: list[str]) -> bool:
    return sorted(a) == sorted(b)


def _band_factor(similarity: float) -> float:
    """Map similarity (0–1) to mark multiplier."""
    pct = similarity * 100.0
    if pct < 60:
        return 0.0
    if pct < 70:
        return 0.6
    if pct < 80:
        return 0.7
    if pct < 90:
        return 0.8
    return 1.0


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[\w\u0980-\u09FF]+", text.lower()) if len(t) > 1}


def _keyword_ratio(user: str, keywords: list[str]) -> float:
    if not keywords:
        return 0.0
    lower = user.lower()
    hits = sum(1 for k in keywords if k and k.lower() in lower)
    return hits / len(keywords)


def _token_overlap(user: str, sample: str) -> float:
    a, b = _tokenize(user), _tokenize(sample)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _embedding_similarity(user: str, sample: str) -> float:
    """Document–document cosine via passage embeddings (e5)."""
    if not user.strip() or not sample.strip():
        return 0.0
    u_vec, s_vec = embedder.embed_passages([user, sample])
    # e5 cosine is often ~0.7–0.95 for related Bangla; stretch into 0–1 usable band
    raw = _cosine(u_vec, s_vec)
    # Map typical [0.55, 0.95] → [0, 1]
    stretched = (raw - 0.55) / 0.40
    return max(0.0, min(1.0, stretched))


def score_creative_similarity(
    user: str,
    sample: str,
    keywords: list[str],
) -> float:
    """Blend embedding + keywords + token overlap → 0–1."""
    if not user.strip():
        return 0.0
    emb = _embedding_similarity(user, sample)
    kw = _keyword_ratio(user, keywords)
    ov = _token_overlap(user, sample)
    # Prefer semantic match; keywords/overlap stabilize short answers
    return max(0.0, min(1.0, 0.65 * emb + 0.20 * kw + 0.15 * ov))


def grade_mcq_answers(
    questions: list[McqQuestionOut],
    answers: list[McqAnswerIn],
) -> tuple[list[McqResultOut], float, float]:
    by_id = {a.questionId: a.selectedIds for a in answers}
    results: list[McqResultOut] = []
    total = 0.0
    max_total = 0.0
    for q in questions:
        max_marks = MCQ_MARKS_EACH
        max_total += max_marks
        selected = list(by_id.get(q.id) or [])
        if not selected:
            verdict = "empty"
            awarded = 0.0
        elif _same_ids(selected, q.correctIds):
            verdict = "correct"
            awarded = max_marks
        elif q.kind == "multiple" and any(s in q.correctIds for s in selected):
            # Exact accuracy preferred: partial only if subset with no wrong picks
            wrong = [s for s in selected if s not in q.correctIds]
            if wrong:
                verdict = "wrong"
                awarded = 0.0
            else:
                verdict = "partial"
                awarded = max_marks * (len(selected) / max(len(q.correctIds), 1))
        else:
            verdict = "wrong"
            awarded = 0.0
        total += awarded
        results.append(
            McqResultOut(
                questionId=q.id,
                kind=q.kind,  # type: ignore[arg-type]
                selectedIds=selected,
                correctIds=q.correctIds,
                verdict=verdict,  # type: ignore[arg-type]
                maxMarks=max_marks,
                marksAwarded=round(awarded, 2),
            )
        )
    return results, round(total, 2), round(max_total, 2)


def grade_creative_answers(
    questions: list[CreativeQuestionOut],
    answers: list[CreativeAnswerIn],
) -> tuple[list[CreativeResultOut], float, float]:
    by_id = {a.questionId: a.userAnswer for a in answers}
    results: list[CreativeResultOut] = []
    total = 0.0
    max_total = 0.0
    for q in questions:
        max_marks = (
            q.maxMarks
            if q.maxMarks is not None
            else creative_max_marks(q.number)
        )
        max_total += max_marks
        text = (by_id.get(q.id) or "").strip()
        if not text:
            verdict = "empty"
            sim = 0.0
            awarded = 0.0
        else:
            sim = score_creative_similarity(text, q.sampleAnswer, q.keywords)
            factor = _band_factor(sim)
            awarded = round(max_marks * factor, 2)
            if factor >= 1.0:
                verdict = "correct"
            elif factor > 0:
                verdict = "partial"
            else:
                verdict = "wrong"
        total += awarded
        results.append(
            CreativeResultOut(
                questionId=q.id,
                number=q.number,
                userAnswer=text,
                sampleAnswer=q.sampleAnswer,
                verdict=verdict,  # type: ignore[arg-type]
                maxMarks=max_marks,
                similarity=round(sim * 100.0, 1),
                marksAwarded=awarded,
            )
        )
    return results, round(total, 2), round(max_total, 2)
