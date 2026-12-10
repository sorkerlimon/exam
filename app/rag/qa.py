"""QA: retrieved context + question -> LLM answer with citations."""

from __future__ import annotations

import logging

from langsmith import traceable

from app.core.config import get_settings
from app.core.exceptions import ProviderNotConfiguredError, VisionLLMError
from app.core.llm_cost import record_llm_usage
from app.extraction.vision_llm import PROVIDERS, _get_client
from app.rag.retriever import format_context, retrieve
from app.rag.schemas import QAResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a document question-answering assistant.

Rules:
- Answer ONLY using the provided context passages.
- Answer in the SAME LANGUAGE as the question (Bengali or English).
- Cite the source page for every claim using [page_XXXX.png] format.
- If the context does not contain the answer, say so clearly — do not guess.
- Be concise and accurate.
"""


@traceable(name="answer_question", run_type="chain")
def answer_question(question: str, top_k: int | None = None) -> QAResult:
    """Full RAG QA: retrieve -> build context -> LLM -> cited answer."""
    settings = get_settings()
    chunks = retrieve(question, top_k=top_k)
    context = format_context(chunks)

    provider = settings.vision_provider
    try:
        client, model = _get_client(provider, settings)
    except ProviderNotConfiguredError:
        raise

    user_prompt = (
        f"Context passages:\n\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer concisely with citations."
    )

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=0.0,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"QA LLM call failed ({provider}/{model}): {exc}") from exc

    answer = response.choices[0].message.content or ""
    record_llm_usage(model, getattr(response, "usage", None))
    citations = sorted({c.chunk.page_id for c in chunks})

    return QAResult(
        question=question,
        answer=answer,
        citations=[f"{p}.png" for p in citations],
        retrieved_chunks=chunks,
        model=model,
    )
