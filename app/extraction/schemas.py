"""Data models shared across the extraction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

ExtractionSource = Literal["ocr", "text_llm", "vision", "hybrid", "failed"]
PageType = Literal["answer_sheet", "question_page", "text_page", "unknown"]


@dataclass
class OcrLine:
    text: str
    confidence: float
    box: tuple[int, int, int, int] | None = None


@dataclass
class OcrResult:
    """Normalized output of the OCR stage."""

    text: str
    markdown: str
    lines: list[OcrLine] = field(default_factory=list)
    blocks: list[dict[str, Any]] = field(default_factory=list)
    page_source: str = "unknown"  # text | ocr | hybrid | error (Indra)
    timings_ms: dict[str, float] = field(default_factory=dict)

    @property
    def mean_confidence(self) -> float:
        if not self.lines:
            return 0.0
        return sum(line.confidence for line in self.lines) / len(self.lines)

    @property
    def min_confidence(self) -> float:
        if not self.lines:
            return 0.0
        return min(line.confidence for line in self.lines)


class ExtractedFields(BaseModel):
    """Structured fields extracted from the answer sheet.

    Extend `model_fields` per exam type; regex and vision LLM both
    target this schema.
    """

    # Full transcription is especially useful for Bengali/multilingual pages
    # where structured field patterns may not match yet.
    raw_text: str | None = None
    roll_number: str | None = None
    student_name: str | None = None
    marks_obtained: float | None = None
    total_marks: float | None = None
    mcq_answers: dict[str, str] = Field(default_factory=dict)
    short_answers: dict[str, str] = Field(default_factory=dict)
    date: str | None = None
    signature_present: bool | None = None

    def is_empty(self) -> bool:
        return not any(
            [
                self.raw_text,
                self.roll_number,
                self.student_name,
                self.marks_obtained is not None,
                self.total_marks is not None,
                self.date,
                self.signature_present is not None,
                self.mcq_answers,
                self.short_answers,
            ]
        )


class ExtractionResult(BaseModel):
    """Final pipeline output."""

    source: ExtractionSource
    page_type: PageType = "unknown"
    page_type_confidence: float = 0.0
    page_type_reasons: list[str] = Field(default_factory=list)
    fields: ExtractedFields
    ocr_text: str
    ocr_confidence: float
    vision_used: bool = False
    vision_model: str | None = None
    text_llm_used: bool = False
    text_llm_model: str | None = None
    warnings: list[str] = Field(default_factory=list)
