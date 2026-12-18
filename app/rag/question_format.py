"""Detect requested exam question format from user text.

Examples:
  "chapter 1 theke ekta srijonsil question dew" -> srijonshil, count=1
  "mcq dew" -> mcq
  "question dew" -> default (6-type literature skill)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FORMAT_DEFAULT = "default"
FORMAT_SRIJONSHIL = "srijonshil"
FORMAT_MCQ = "mcq"

FORMAT_SKILL_IDS = {
    FORMAT_SRIJONSHIL: "ssc_bangla_srijonshil_v1",
    FORMAT_MCQ: "ssc_bangla_mcq_v1",
}

_SRIJON_RE = re.compile(
    r"(srijonsil|srijonshil|srijanshil|সৃজনশীল|সৃজনশিল|creative)",
    re.IGNORECASE,
)
_MCQ_RE = re.compile(
    r"(\bmcq\b|multiple\s*choice|বহুনির্বাচনী|বহু\s*নির্বাচনী)",
    re.IGNORECASE,
)
# Require explicit count markers (avoid matching "chapter 1")
_COUNT_RE = re.compile(
    r"(?P<en>\b\d+)\s*(?:ta|টি|টির)\b|"
    r"(?P<bn>একটা|একটি|দুইটা|দুটো|দুটি|তিনটা|তিনটি|চারটা|চারটি|"
    r"পাঁচটা|পাঁচটি|ছয়টা|ছয়টা|৬টা|৬টি)",
    re.IGNORECASE,
)

_BN_COUNT = {
    "একটা": 1,
    "একটি": 1,
    "দুইটা": 2,
    "দুটো": 2,
    "দুটি": 2,
    "তিনটা": 3,
    "তিনটি": 3,
    "চারটা": 4,
    "চারটি": 4,
    "পাঁচটা": 5,
    "পাঁচটি": 5,
    "ছয়টা": 6,
    "ছয়টা": 6,
    "৬টা": 6,
    "৬টি": 6,
}


@dataclass(frozen=True)
class QuestionFormat:
    format_id: str  # default | srijonshil | mcq
    count: int | None = None  # None = skill default count

    @property
    def skill_id_override(self) -> str | None:
        return FORMAT_SKILL_IDS.get(self.format_id)


def detect_question_format(text: str) -> QuestionFormat:
    """Parse format + optional count from Bangla/Banglish request."""
    if _SRIJON_RE.search(text):
        fmt = FORMAT_SRIJONSHIL
    elif _MCQ_RE.search(text):
        fmt = FORMAT_MCQ
    else:
        fmt = FORMAT_DEFAULT

    count: int | None = None
    m = _COUNT_RE.search(text)
    if m:
        if m.group("en"):
            count = max(1, min(int(m.group("en")), 10))
        elif m.group("bn"):
            count = _BN_COUNT.get(m.group("bn"))

    # "ekta" in Latin Banglish
    if count is None and re.search(r"\bekta\b|\bekti\b", text, re.IGNORECASE):
        count = 1
    if count is None and re.search(r"\bduit[ao]?\b", text, re.IGNORECASE):
        count = 2

    if fmt == FORMAT_SRIJONSHIL and count is None:
        count = 1
    if fmt == FORMAT_MCQ and count is None:
        count = 4

    return QuestionFormat(format_id=fmt, count=count)
