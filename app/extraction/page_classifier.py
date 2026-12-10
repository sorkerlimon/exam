"""Cheap page-type detection from OCR text.

This intentionally runs before any LLM call. It is a routing hint, not a
replacement for OCR or visual understanding.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

PageType = Literal["answer_sheet", "question_page", "text_page", "unknown"]

QUESTION_KEYWORDS = (
    "অনুশীলনী",
    "প্রশ্নের উত্তর",
    "শূন্যস্থানে",
    "বিপরীত শব্দ",
    "সঠিক উত্তর",
    "বাক্য লিখি",
    "শব্দ দিয়ে",
    "শিক্ষকের সহায়তায়",
    "বলি ও লিখি",
)

ANSWER_SHEET_KEYWORDS = (
    "roll",
    "roll no",
    "student name",
    "marks obtained",
    "signature",
    "রোল",
    "নাম:",
    "স্বাক্ষর",
)

QUESTION_NUMBER_PATTERN = re.compile(
    r"(?:^|\n)\s*(?:[০-৯]+|[কখগঘঙচছজঝঞ])[।.)]",
    re.MULTILINE,
)
BLANK_PATTERN = re.compile(r"\.{3,}|…{2,}|_{3,}|-{3,}")


@dataclass(frozen=True)
class PageClassification:
    page_type: PageType
    confidence: float
    reasons: list[str]


def classify_page(text: str) -> PageClassification:
    """Classify a page using explainable OCR-text signals."""
    normalized = unicodedata.normalize("NFC", text or "")
    folded = " ".join(normalized.lower().split())
    reasons: list[str] = []

    question_hits = [keyword for keyword in QUESTION_KEYWORDS if keyword in normalized]
    answer_hits = [keyword for keyword in ANSWER_SHEET_KEYWORDS if keyword in folded]
    numbered_items = len(QUESTION_NUMBER_PATTERN.findall(normalized))
    blank_count = len(BLANK_PATTERN.findall(normalized))

    question_score = 0
    if question_hits:
        question_score += min(4, len(question_hits) * 2)
        reasons.append(f"question keywords={','.join(question_hits[:3])}")
    if numbered_items >= 2:
        question_score += 2
        reasons.append(f"numbered items={numbered_items}")
    if blank_count >= 2:
        question_score += 1
        reasons.append(f"answer blanks={blank_count}")

    answer_score = 0
    if answer_hits:
        answer_score += min(6, len(answer_hits) * 2)
        reasons.append(f"answer-sheet keywords={','.join(answer_hits[:3])}")

    if question_score >= 4 and question_score > answer_score:
        return PageClassification("question_page", min(question_score / 7, 1.0), reasons)
    if answer_score >= 4 and answer_score > question_score:
        return PageClassification("answer_sheet", min(answer_score / 6, 1.0), reasons)
    if normalized.strip():
        return PageClassification("text_page", 0.5, reasons or ["no strong page markers"])
    return PageClassification("unknown", 0.0, ["empty OCR text"])
