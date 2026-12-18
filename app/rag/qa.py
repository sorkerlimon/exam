"""QA: scoped retrieve + optional semantic cache + LLM answer."""

from __future__ import annotations

import logging

from langsmith import traceable

from app.core.config import get_settings
from app.core.exceptions import ProviderNotConfiguredError, VisionLLMError
from app.core.llm_cost import record_llm_usage
from app.extraction.vision_llm import _get_client
from app.rag import cache as query_cache
from app.rag.intents import (
    CANNED_RESPONSES,
    NO_LLM_INTENTS,
    cache_intent_for,
    classify_intent,
)
from app.rag.question_format import detect_question_format
from app.rag.retriever import format_context, retrieve
from app.rag.schemas import QAResult
from app.rag.scope import resolve_scope
from app.rag.skills import resolve_skill

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a document question-answering assistant.

Rules:
- Answer ONLY using the provided context passages.
- Answer in the SAME LANGUAGE as the question (Bengali or English).
- Cite the source page for every claim using [page_XXXX.png] format.
- If the context does not contain the answer, say so clearly — do not guess.
- Be concise and accurate.
- Stay inside the given curriculum scope; do not use outside knowledge.
"""


def _call_llm(
    *,
    system: str,
    user: str,
    settings,
) -> tuple[str, str]:
    provider = settings.vision_provider
    client, model = _get_client(provider, settings)
    max_tokens = min(settings.rag_max_tokens, 1000)
    try:
        response = client.chat.completions.create(
            model=model,
            temperature=0.0,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"QA LLM call failed ({provider}/{model}): {exc}") from exc

    answer = response.choices[0].message.content or ""
    record_llm_usage(model, getattr(response, "usage", None))
    return answer, model


@traceable(name="answer_question", run_type="chain")
def answer_question(
    question: str,
    top_k: int | None = None,
    *,
    board: str | None = None,
    subject: str | None = None,
    chapter: str | None = None,
    bypass_cache: bool = False,
) -> QAResult:
    """Scoped RAG QA with semantic cache.

    Flow: intent -> scope -> format/skill -> cache lookup
       -> retrieve(filter) -> LLM -> cache store
    """
    settings = get_settings()
    intent, intent_confidence = classify_intent(question)
    scope = resolve_scope(
        question, board=board, subject=subject, chapter=chapter
    )
    store_intent = cache_intent_for(intent)
    q_format = detect_question_format(question)

    skill = None
    skill_id = None
    if intent in {"generate_questions", "rephrase_or_more"}:
        skill = resolve_skill(scope, skill_id=q_format.skill_id_override)
        skill_id = skill.id

    logger.info(
        "qa: intent=%s(%.2f) scope=%s format=%s count=%s skill=%s bypass=%s q=%r",
        intent,
        intent_confidence,
        scope.cache_key_parts(),
        q_format.format_id,
        q_format.count,
        skill_id,
        bypass_cache,
        question[:80],
    )

    if intent in NO_LLM_INTENTS:
        return QAResult(
            question=question,
            answer=CANNED_RESPONSES[intent],
            intent=intent,
            intent_confidence=intent_confidence,
            scope=scope,
            cache_hit=False,
            skill_id=skill_id,
        )

    skip_cache = bypass_cache or intent == "rephrase_or_more"
    if not skip_cache:
        hit = query_cache.lookup(
            question,
            intent=store_intent,
            scope=scope,
            skill_id=skill_id,
        )
        if hit is not None:
            return QAResult(
                question=question,
                answer=hit.answer,
                citations=hit.citations,
                model=hit.model,
                intent=intent,
                intent_confidence=intent_confidence,
                cache_hit=True,
                scope=scope,
                skill_id=skill_id,
            )

    retrieve_k = top_k
    if retrieve_k is None and intent in {"generate_questions", "rephrase_or_more"}:
        retrieve_k = max(settings.rag_top_k, 12)

    chunks = retrieve(question, top_k=retrieve_k, scope=scope)
    if not chunks and not scope.is_empty():
        return QAResult(
            question=question,
            answer=(
                "এই scope-এর জন্য vector DB-তে কোনো page পাওয়া যায়নি। "
                f"scope={scope.cache_key_parts()}. "
                "আগে `exam ingest images\\ssc\\bangla1st\\ch1` চালান।"
            ),
            intent=intent,
            intent_confidence=intent_confidence,
            scope=scope,
            cache_hit=False,
            skill_id=skill_id,
        )

    context = format_context(chunks)
    if skill is not None:
        system = skill.build_system_prompt(count=q_format.count)
        count_note = (
            f"Requested count: {q_format.count}\n"
            if q_format.count is not None
            else ""
        )
        user_prompt = (
            f"Curriculum scope: {scope.cache_key_parts() or 'unspecified'}\n"
            f"Skill: {skill.id} ({skill.name})\n"
            f"Format: {q_format.format_id}\n"
            f"{count_note}\n"
            f"Context passages:\n\n{context}\n\n"
            f"User request: {question}\n\n"
            "Create the questions now following the skill pattern exactly."
        )
    else:
        system = SYSTEM_PROMPT
        user_prompt = (
            f"Curriculum scope: {scope.cache_key_parts() or 'unspecified'}\n\n"
            f"Context passages:\n\n{context}\n\n"
            f"Question: {question}\n\n"
            "Answer concisely with citations."
        )

    try:
        answer, model = _call_llm(system=system, user=user_prompt, settings=settings)
    except ProviderNotConfiguredError:
        raise

    citations = sorted({c.chunk.page_id for c in chunks})
    citation_labels = [f"{p}.png" for p in citations]

    query_cache.store(
        question,
        answer,
        intent=store_intent,
        scope=scope,
        citations=citation_labels,
        model=model,
        skill_id=skill_id,
    )

    return QAResult(
        question=question,
        answer=answer,
        citations=citation_labels,
        retrieved_chunks=chunks,
        model=model,
        intent=intent,
        intent_confidence=intent_confidence,
        cache_hit=False,
        scope=scope,
        skill_id=skill_id,
    )
