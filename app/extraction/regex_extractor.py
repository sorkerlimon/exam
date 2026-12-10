"""Regex-based field extraction over OCR text.

Patterns are deliberately generic for printed answer sheets; tune
PATTERNS per exam format. Everything is a pure function for easy
testing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.extraction.schemas import ExtractedFields

# field -> list of regexes (first match wins)
FIELD_PATTERNS: dict[str, list[str]] = {
    "roll_number": [
        r"roll\s*(?:no|number|#)?[:\-.\s]*([A-Za-z0-9\-/]{4,20})",
        r"enrollment\s*(?:no|number)?[:\-.\s]*([A-Za-z0-9\-/]{4,20})",
        r"\b\d{6,12}\b",  # bare long digit run (fallback)
    ],
    "student_name": [
        r"name\s*[:\-.\s]+([A-Za-z][A-Za-z .'-]{2,60})",
        r"student\s*name\s*[:\-.\s]+([A-Za-z][A-Za-z .'-]{2,60})",
    ],
    "marks_obtained": [
        r"marks?\s*(?:obtained|scored|secured)?[:\-.\s]*(\d+(?:\.\d+)?)\s*(?:/|out of)?",
        r"obtained\s*[:\-.\s]*(\d+(?:\.\d+)?)",
    ],
    "total_marks": [
        r"total\s*marks?[:\-.\s]*(\d+(?:\.\d+)?)",
        r"full\s*marks?[:\-.\s]*(\d+(?:\.\d+)?)",
        r"out of\s*(\d+(?:\.\d+)?)",
    ],
    "date": [
        r"date\s*[:\-.\s]*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})",
        r"\b(\d{1,2}[-/]\d{1,2}[-/]\d{4})\b",
    ],
}

MCQ_PATTERN = re.compile(
    r"(?:^|\s)\s*(?:q(?:uestion)?\.?\s*)?(\d{1,3})\s*[\.\):\-]?\s*([A-Da-d])\b",
    re.IGNORECASE,
)

# "Marks Obtained: 42 / 50" or "42 out of 50" -> captures both numbers
MARKS_COMBINED = re.compile(
    r"marks?\s*(?:obtained|scored|secured)?\s*[:\-.]?\s*"
    r"(\d+(?:\.\d+)?)\s*(?:/\s*|\s+out\s+of\s+)(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)

COMPILED_FIELD_PATTERNS = {
    field: [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in patterns]
    for field, patterns in FIELD_PATTERNS.items()
}


@dataclass
class RegexExtraction:
    fields: ExtractedFields
    matched_fields: list[str]


def _first_match(text: str, patterns: list[re.Pattern[str]]) -> str | None:
    for pattern in patterns:
        m = pattern.search(text)
        if m:
            return m.group(1).strip()
    return None


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def extract_mcq_answers(text: str) -> dict[str, str]:
    """Pull `{'1': 'A', '2': 'C', ...}` style MCQ answers from OCR text."""
    answers: dict[str, str] = {}
    for m in MCQ_PATTERN.finditer(text):
        q_no, answer = m.group(1), m.group(2).upper()
        answers[q_no] = answer
    return answers


def extract_with_regex(text: str) -> RegexExtraction:
    """Run all regex extractors over OCR text. Pure function."""
    fields = ExtractedFields(mcq_answers=extract_mcq_answers(text))
    matched: list[str] = []

    roll = _first_match(text, COMPILED_FIELD_PATTERNS["roll_number"])
    if roll:
        fields.roll_number = roll
        matched.append("roll_number")

    name = _first_match(text, COMPILED_FIELD_PATTERNS["student_name"])
    if name:
        fields.student_name = name
        matched.append("student_name")

    combined = MARKS_COMBINED.search(text)
    if combined:
        fields.marks_obtained = float(combined.group(1))
        fields.total_marks = float(combined.group(2))
        matched += ["marks_obtained", "total_marks"]
    else:
        marks = _to_float(
            _first_match(text, COMPILED_FIELD_PATTERNS["marks_obtained"])
        )
        if marks is not None:
            fields.marks_obtained = marks
            matched.append("marks_obtained")

        total = _to_float(
            _first_match(text, COMPILED_FIELD_PATTERNS["total_marks"])
        )
        if total is not None:
            fields.total_marks = total
            matched.append("total_marks")

    date = _first_match(text, COMPILED_FIELD_PATTERNS["date"])
    if date:
        fields.date = date
        matched.append("date")

    if fields.mcq_answers:
        matched.append("mcq_answers")

    return RegexExtraction(fields=fields, matched_fields=matched)
