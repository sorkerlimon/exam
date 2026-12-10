"""Intent detection via embedding similarity to prototype descriptions.

Each intent has prototype phrases in Bengali + English; the user message
is embedded once and compared (cosine) against all prototypes. The best
match above INTENT_THRESHOLD wins; otherwise "unclear".

Cheap path: greetings and off-topic messages get canned responses with
zero LLM calls. Everything else routes to RAG QA.
"""

from __future__ import annotations

import logging
import math
from functools import lru_cache

from app.core.config import get_settings
from app.rag import embedder

logger = logging.getLogger(__name__)

# intent -> prototype phrases (Bengali + English mixed for e5 matching)
INTENT_PROTOTYPES: dict[str, list[str]] = {
    "greeting": [
        "hello hi hey namaste assalamu alaikum",
        "সুপ্রভাত শুভ प्रभात नमस्ते",
        "good morning good evening thanks bye",
    ],
    "off_topic": [
        "weather news cricket politics joke song movie game",
        "আবহাওয়া সংবাদ রাজনীতি গান gaya joke",
        "tell me a joke sing a song what is the weather",
    ],
    "definition": [
        "what is the meaning of define X",
        "এর অর্থ কী মানে কী হলো কী",
        "what does X mean definition of",
    ],
    "summary": [
        "summarize this page chapter give a short idea",
        "সারসংক্ষেপ মূল কথা সংক্ষেপে বলো",
        "what is this story about in short",
    ],
    "content_question": [
        "what does the story say about the tiger why did the ox",
        "বাঘ কেন ভয় পেয়েছিল মোষ কী বলেছিল",
        "according to the text which character said",
    ],
}

# Intents that bypass retrieval+LLM entirely (canned responses)
NO_LLM_INTENTS = {"greeting", "off_topic"}

CANNED_RESPONSES: dict[str, str] = {
    "greeting": (
        "Hello! I can answer questions about the document you've shared. "
        "Ask me anything about its content."
    ),
    "off_topic": (
        "I'm designed to answer questions about the provided document only. "
        "Please ask something related to its content."
    ),
}

UNCLEAR = "unclear"


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


@lru_cache(maxsize=1)
def _prototype_vectors() -> dict[str, list[list[float]]]:
    """Embed all prototype phrases once (cached for process lifetime)."""
    vectors: dict[str, list[list[float]]] = {}
    for intent, phrases in INTENT_PROTOTYPES.items():
        vectors[intent] = embedder.embed_passages(phrases)
    return vectors


def classify_intent(question: str) -> tuple[str, float]:
    """Return (intent, confidence). 'unclear' when below threshold."""
    settings = get_settings()
    if not settings.intent_enabled:
        return UNCLEAR, 0.0

    qvec = embedder.embed_query(question)
    prototypes = _prototype_vectors()

    best_intent, best_score = UNCLEAR, 0.0
    for intent, vecs in prototypes.items():
        # score = max similarity to any prototype phrase of this intent
        score = max(_cosine(qvec, pv) for pv in vecs)
        if score > best_score:
            best_intent, best_score = intent, score

    if best_score < settings.intent_threshold:
        return UNCLEAR, round(best_score, 4)
    return best_intent, round(best_score, 4)
