"""Curriculum scope: board / subject / chapter.

Used at ingest (from folder path) and at query time (from natural language
or explicit CLI flags) so retrieval and cache stay inside one chapter.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field


class Scope(BaseModel):
    """Optional curriculum filter. Missing fields mean 'any'."""

    board: str | None = None
    subject: str | None = None
    chapter: str | None = None

    def is_empty(self) -> bool:
        return not any((self.board, self.subject, self.chapter))

    def cache_key_parts(self) -> dict[str, str]:
        return {
            k: v
            for k, v in {
                "board": self.board,
                "subject": self.subject,
                "chapter": self.chapter,
            }.items()
            if v
        }

    def merge(self, other: "Scope | None") -> "Scope":
        """Prefer non-null fields from ``other`` (explicit overrides)."""
        if other is None:
            return self
        return Scope(
            board=other.board or self.board,
            subject=other.subject or self.subject,
            chapter=other.chapter or self.chapter,
        )


_BOARD_ALIASES = {
    "ssc": "ssc",
    "এসএসসি": "ssc",
    "hsc": "hsc",
    "এইচএসসি": "hsc",
    "jsc": "jsc",
}

_SUBJECT_ALIASES = {
    "bangla1st": "bangla1st",
    "bangla_1st": "bangla1st",
    "bangla-first": "bangla1st",
    "বাংলা১ম": "bangla1st",
    "বাংলাপ্রথম": "bangla1st",
    "bangla2nd": "bangla2nd",
    "বাংলা২য়": "bangla2nd",
}

_ORDINAL_CHAPTER = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "প্রথম": 1,
    "দ্বিতীয়": 2,
    "দ্বিতয়": 2,
    "তৃতীয়": 3,
    "তৃতয়": 3,
}


def normalize_chapter(raw: str | int | None) -> str | None:
    """Normalize chapter labels to ``chN`` (e.g. chapter-1, 1, ch01 -> ch1)."""
    if raw is None:
        return None
    text = str(raw).strip().lower().replace("_", "").replace("-", "")
    if not text:
        return None
    if text in _ORDINAL_CHAPTER:
        return f"ch{_ORDINAL_CHAPTER[text]}"
    m = re.search(r"(?:ch(?:apter)?)?(\d+)", text)
    if m:
        return f"ch{int(m.group(1))}"
    return None


def scope_from_path(path: str | Path) -> Scope:
    """Infer scope from paths like ``images/ssc/bangla1st/ch1/page-006.jpg``."""
    parts = [p.lower() for p in Path(path).parts]
    board = subject = chapter = None

    for part in parts:
        clean = part.strip().lower()
        if clean in _BOARD_ALIASES:
            board = _BOARD_ALIASES[clean]
        if clean in _SUBJECT_ALIASES:
            subject = _SUBJECT_ALIASES[clean]
        if re.fullmatch(r"ch\d+", clean) or clean.startswith("chapter"):
            chapter = normalize_chapter(clean) or chapter

    # Bangla subject folders sometimes appear as bangla1st without alias hit
    for part in parts:
        if re.fullmatch(r"bangla\s*1st|bangla1", part.replace("_", "").replace("-", "")):
            subject = subject or "bangla1st"

    return Scope(board=board, subject=subject, chapter=chapter)


def parse_scope_from_text(text: str) -> Scope:
    """Extract board/subject/chapter hints from a user query (Bangla/English/Banglish)."""
    q = text.strip().lower()
    q_compact = re.sub(r"\s+", "", q)

    board = None
    for alias, canon in _BOARD_ALIASES.items():
        if alias.lower() in q or alias in text:
            board = canon
            break

    subject = None
    if (
        "bangla1st" in q_compact
        or "bangla first" in q
        or "বাংলা প্রথম" in text
        or "বাংলা ১ম" in text
        or "বাংলা১ম" in text
        or ("bangla" in q and ("1st" in q or "first" in q or "প্রথম" in text))
    ):
        subject = "bangla1st"
    elif "bangla2nd" in q_compact or "বাংলা ২য়" in text or "বাংলা দ্বিতীয়" in text:
        subject = "bangla2nd"

    chapter = None
    m = re.search(
        r"(?:ch(?:apter)?|অধ্যায়|অধ্যায়)\s*[-_]?\s*(\d+)",
        text,
        flags=re.IGNORECASE,
    )
    if m:
        chapter = normalize_chapter(m.group(1))
    else:
        for word, num in _ORDINAL_CHAPTER.items():
            # "first chapter" / "প্রথম অধ্যায়" / "ssc first chapter"
            if re.search(
                rf"(?:\b{re.escape(word)}\b\s*(?:chapter|অধ্যায়|অধ্যায়)"
                rf"|(?:chapter|অধ্যায়|অধ্যায়)\s*\b{re.escape(word)}\b"
                rf"|\b{re.escape(word)}\s+ch(?:apter)?\b)",
                text,
                flags=re.IGNORECASE,
            ):
                chapter = f"ch{num}"
                break
        if chapter is None and re.search(r"\bch\s*[-_]?\s*(\d+)\b", q):
            chapter = normalize_chapter(re.search(r"\bch\s*[-_]?\s*(\d+)\b", q).group(0))

    # Default SSC Bangla 1st when user only says "ssc first chapter"
    if board == "ssc" and chapter and subject is None:
        if "bangla" in q or "বাংলা" in text or "first chapter" in q or "প্রথম অধ্যায়" in text:
            subject = "bangla1st"

    return Scope(board=board, subject=subject, chapter=chapter)


def resolve_scope(
    question: str,
    *,
    board: str | None = None,
    subject: str | None = None,
    chapter: str | None = None,
) -> Scope:
    """NL scope merged with explicit CLI overrides (overrides win)."""
    parsed = parse_scope_from_text(question)
    override = Scope(
        board=board,
        subject=subject,
        chapter=normalize_chapter(chapter) if chapter else None,
    )
    return parsed.merge(override)
