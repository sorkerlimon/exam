"""Semantic query cache backed by a dedicated Qdrant collection.

Same-scope + same-intent queries above CACHE_THRESHOLD reuse the stored
answer (no LLM). ``rephrase_or_more`` bypasses lookup but still writes a
new entry so later identical asks can hit.
"""

from __future__ import annotations

import logging
import time
import uuid

from langsmith import traceable
from qdrant_client.http import models as qm

from app.core.config import get_settings
from app.rag import embedder, vectorstore
from app.rag.schemas import CacheEntry
from app.rag.scope import Scope

logger = logging.getLogger(__name__)

CACHE_NS = uuid.UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")


def _cache_point_id(
    question: str,
    intent: str,
    scope: Scope,
    skill_id: str | None = None,
) -> str:
    parts = scope.cache_key_parts()
    key = (
        f"{intent}|{skill_id or ''}|"
        f"{parts.get('board','')}|{parts.get('subject','')}|{parts.get('chapter','')}|"
        f"{question.strip().lower()}"
    )
    return str(uuid.uuid5(CACHE_NS, key))


def _scope_filter(
    scope: Scope,
    intent: str,
    skill_id: str | None = None,
) -> qm.Filter:
    must: list[qm.Condition] = [
        qm.FieldCondition(key="intent", match=qm.MatchValue(value=intent)),
    ]
    if skill_id:
        must.append(
            qm.FieldCondition(key="skill_id", match=qm.MatchValue(value=skill_id))
        )
    for key, value in scope.cache_key_parts().items():
        must.append(qm.FieldCondition(key=key, match=qm.MatchValue(value=value)))
    return qm.Filter(must=must)


@traceable(name="cache_lookup", run_type="retriever")
def lookup(
    question: str,
    *,
    intent: str,
    scope: Scope | None = None,
    skill_id: str | None = None,
) -> CacheEntry | None:
    """Return a cache hit when similarity >= threshold within scope+intent+skill."""
    settings = get_settings()
    if not settings.cache_enabled:
        return None

    scope = scope or Scope()
    vectorstore.ensure_cache_collection(embedder.embedding_dim())
    client = vectorstore.get_client()
    vector = embedder.embed_query(question)

    response = client.query_points(
        collection_name=settings.cache_collection,
        query=vector,
        query_filter=_scope_filter(scope, intent, skill_id=skill_id),
        limit=1,
        with_payload=True,
    )
    if not response.points:
        return None

    point = response.points[0]
    score = float(point.score or 0.0)
    if score < settings.cache_threshold:
        logger.info(
            "cache miss (low score=%.3f < %.2f) intent=%s scope=%s",
            score,
            settings.cache_threshold,
            intent,
            scope.cache_key_parts(),
        )
        return None

    payload = point.payload or {}
    logger.info(
        "cache hit score=%.3f intent=%s scope=%s",
        score,
        intent,
        scope.cache_key_parts(),
    )
    return CacheEntry(
        question=str(payload.get("question", question)),
        answer=str(payload.get("answer", "")),
        intent=str(payload.get("intent", intent)),
        scope=Scope(
            board=payload.get("board"),
            subject=payload.get("subject"),
            chapter=payload.get("chapter"),
        ),
        citations=list(payload.get("citations") or []),
        model=payload.get("model"),
        score=score,
    )


def invalidate_scope(scope: Scope | None = None) -> int:
    """Drop cached answers for a curriculum scope (or all if empty)."""
    settings = get_settings()
    if not settings.cache_enabled:
        return 0

    ensure = vectorstore.ensure_cache_collection
    ensure(embedder.embedding_dim())
    client = vectorstore.get_client()
    existing = {c.name for c in client.get_collections().collections}
    if settings.cache_collection not in existing:
        return 0

    scope = scope or Scope()
    if scope.is_empty():
        info = client.get_collection(settings.cache_collection)
        count = int(getattr(info, "points_count", 0) or 0)
        dim = info.config.params.vectors.size
        client.delete_collection(settings.cache_collection)
        client.create_collection(
            collection_name=settings.cache_collection,
            vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
        )
        logger.info("Invalidated entire query cache (%d points)", count)
        return count

    must = [
        qm.FieldCondition(key=key, match=qm.MatchValue(value=value))
        for key, value in scope.cache_key_parts().items()
    ]
    prior = client.count(
        collection_name=settings.cache_collection,
        count_filter=qm.Filter(must=must),
        exact=True,
    )
    client.delete(
        collection_name=settings.cache_collection,
        points_selector=qm.FilterSelector(filter=qm.Filter(must=must)),
    )
    deleted = int(getattr(prior, "count", 0) or 0)
    logger.info(
        "Invalidated %d cache entries for scope=%s",
        deleted,
        scope.cache_key_parts(),
    )
    return deleted


@traceable(name="cache_store", run_type="tool")
def store(
    question: str,
    answer: str,
    *,
    intent: str,
    scope: Scope | None = None,
    citations: list[str] | None = None,
    model: str | None = None,
    skill_id: str | None = None,
) -> None:
    """Upsert an answer into the semantic cache."""
    settings = get_settings()
    if not settings.cache_enabled or not answer.strip():
        return

    scope = scope or Scope()
    vectorstore.ensure_cache_collection(embedder.embedding_dim())
    client = vectorstore.get_client()
    vector = embedder.embed_query(question)
    point_id = _cache_point_id(question, intent, scope, skill_id=skill_id)
    parts = scope.cache_key_parts()

    client.upsert(
        collection_name=settings.cache_collection,
        points=[
            qm.PointStruct(
                id=point_id,
                vector=vector,
                payload={
                    "question": question,
                    "answer": answer,
                    "intent": intent,
                    "skill_id": skill_id,
                    "citations": citations or [],
                    "model": model,
                    "board": parts.get("board"),
                    "subject": parts.get("subject"),
                    "chapter": parts.get("chapter"),
                    "created_at": time.time(),
                },
            )
        ],
    )
    logger.info(
        "cache store intent=%s skill=%s scope=%s q=%r",
        intent,
        skill_id,
        parts,
        question[:80],
    )
