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
import re
from functools import lru_cache

from app.core.config import get_settings
from app.rag import embedder

logger = logging.getLogger(__name__)

# intent -> prototype phrases (Bengali + English mixed for e5 matching)
INTENT_PROTOTYPES: dict[str, list[str]] = {
    "greeting": [
        "hello hi hey namaste assalamu alaikum",
        "সুপ্রভাত শুভ প্রভাত নমস্তে",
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
    "generate_questions": [
        "give me questions from this chapter make exam questions",
        "প্রশ্ন দাও প্রশ্ন তৈরি করো question dew ৬টা প্রশ্ন",
        "ssc first chapter theke amake question dew",
        "create six questions mulbhab choritro anudhabon",
    ],
    "rephrase_or_more": [
        "give differently another way other questions more questions",
        "অন্যভাবে দাও আরও প্রশ্ন অন্য কিছু প্রশ্ন",
        "onno vabe dew aro question onno kichu question dew",
        "same pattern but different questions please",
    ],
    "content_question": [
        "what does the story say about the tiger why did the ox",
        "বাঘ কেন ভয় পেয়েছিল মোষ কী বলেছিল",
        "according to the text which character said",
        "ঈশ্বরচন্দ্র বিদ্যাসাগর কোথায় জন্মগ্রহণ করেন",
    ],
}

# Intents that bypass retrieval+LLM entirely (canned responses)
NO_LLM_INTENTS = {"greeting", "off_topic"}

# Cache lookup uses these intent keys (rephrase bypasses then stores as generate)
CACHEABLE_INTENTS = {
    "content_question",
    "definition",
    "summary",
    "generate_questions",
}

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

_REPHRASE_HINT = re.compile(
    r"(onno\s*vabe|onno\s+question|onno\s+kichu|অন্যভাবে|অন্য\s*প্রশ্ন|"
    r"another\s+way|differently|other\s+questions|different\s+questions|"
    r"aro\s+question|আরও\s+প্রশ্ন|অন্য\s+কিছু\s+প্রশ্ন|more\s+questions)",
    re.IGNORECASE,
)
_GENERATE_HINT = re.compile(
    r"(question\s*dew|প্রশ্ন\s*দাও|প্রশ্ন\s*তৈরি|make\s+questions|"
    r"give\s+me\s+\d*\s*questions|৬\s*টা\s*প্রশ্ন|6\s*ta\s*question|"
    r"exam\s+questions|srijonsil|srijonshil|সৃজনশীল|\bmcq\b)",
    re.IGNORECASE,
)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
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

    # Fast lexical overrides for Banglish patterns embeddings may miss
    if _REPHRASE_HINT.search(question):
        return "rephrase_or_more", 0.99
    if _GENERATE_HINT.search(question):
        return "generate_questions", 0.95

    qvec = embedder.embed_query(question)
    prototypes = _prototype_vectors()

    best_intent, best_score = UNCLEAR, 0.0
    for intent, vecs in prototypes.items():
        score = max(_cosine(qvec, pv) for pv in vecs)
        if score > best_score:
            best_intent, best_score = intent, score

    if best_score < settings.intent_threshold:
        return UNCLEAR, round(best_score, 4)
    return best_intent, round(best_score, 4)


def cache_intent_for(intent: str) -> str:
    """Map runtime intent to the cache bucket used for store/lookup."""
    if intent in {"rephrase_or_more", "generate_questions"}:
        return "generate_questions"
    if intent in CACHEABLE_INTENTS:
        return intent
    if intent == UNCLEAR:
        return "content_question"
    return "content_question"
