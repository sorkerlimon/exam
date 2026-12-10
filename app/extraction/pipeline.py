"""Extraction pipeline orchestrator.

Flow: image -> preprocess -> Indra OCR -> regex -> (vision LLM fallback)
-> merged ExtractionResult.
"""

from __future__ import annotations

import logging
from pathlib import Path

from langsmith import traceable

from app.core.config import Settings, get_settings
from app.core.tracing import setup_tracing
from app.extraction import ocr_engine, regex_extractor, vision_llm
from app.extraction.page_classifier import classify_page
from app.extraction.schemas import ExtractionResult, ExtractedFields, OcrResult

logger = logging.getLogger(__name__)

setup_tracing()


def _needs_fallback(ocr: OcrResult, regex_result, settings: Settings) -> bool:
    """Decide whether OCR/regex needs a text or image fallback."""
    if ocr.page_source == "error" or not ocr.text.strip():
        return True
    if ocr.mean_confidence < settings.ocr_min_confidence:
        return True
    if regex_result.fields.is_empty():
        return True
    return False


def _merge_fields(ocr_fields: ExtractedFields, vision_fields: ExtractedFields) -> ExtractedFields:
    """Fill missing OCR/regex fields from vision output; vision wins on conflicts
    only for fields OCR left empty."""
    merged = ocr_fields.model_copy(deep=True)
    for field_name in ExtractedFields.model_fields:
        ocr_val = getattr(merged, field_name)
        vision_val = getattr(vision_fields, field_name)
        is_empty = ocr_val in (None, "", {}, [])
        if is_empty and vision_val not in (None, "", {}, []):
            setattr(merged, field_name, vision_val)
    return merged


@traceable(name="extract_fields", run_type="chain")
def _extract_with_vision_traced(image_data_url: str, settings: Settings):
    try:
        fields, model = vision_llm.extract_with_vision(image_data_url, settings=settings)
        return fields, model, None
    except Exception as exc:  # noqa: BLE001
        return None, None, str(exc)


@traceable(name="correct_ocr_text", run_type="chain")
def _correct_ocr_text_traced(ocr_text: str, settings: Settings):
    try:
        text, model = vision_llm.correct_ocr_text(ocr_text, settings=settings)
        return text, model, None
    except Exception as exc:  # noqa: BLE001
        return None, None, str(exc)


@traceable(name="extract_question_page", run_type="chain")
def _extract_question_page_traced(image_data_url: str, settings: Settings):
    try:
        text, model = vision_llm.extract_question_page(image_data_url, settings=settings)
        return text, model, None
    except Exception as exc:  # noqa: BLE001
        return None, None, str(exc)


@traceable(name="extract_from_image", run_type="chain")
def extract_from_image(image_path: str | Path, settings: Settings | None = None) -> ExtractionResult:
    """Run the full extraction pipeline on an image file."""
    settings = settings or get_settings()
    warnings: list[str] = []

    print(f"[1/4] Running Indra OCR on {image_path} ...")
    ocr_result, image_data_url = ocr_engine.ocr_file(image_path)
    print(
        f"      Indra OCR done | source={ocr_result.page_source} "
        f"| lines={len(ocr_result.lines)} "
        f"| confidence={ocr_result.mean_confidence:.2f} "
        f"| time={ocr_result.timings_ms.get('total_ms', 0):.0f}ms"
    )

    print("[2/4] Running regex extraction ...")
    regex_result = regex_extractor.extract_with_regex(ocr_result.text)
    print(
        f"      Regex done | matched={regex_result.matched_fields or 'NONE'}"
    )

    page_classification = classify_page(ocr_result.text)
    print(
        f"      Page type | {page_classification.page_type} "
        f"(confidence={page_classification.confidence:.2f})"
    )

    vision_used = False
    vision_model_name: str | None = None
    text_llm_used = False
    text_llm_model_name: str | None = None
    fields = regex_result.fields
    source: str = "ocr"

    if _needs_fallback(ocr_result, regex_result, settings):
        reason = []
        if ocr_result.page_source == "error" or not ocr_result.text.strip():
            reason.append("empty/error OCR")
        if ocr_result.mean_confidence < settings.ocr_min_confidence:
            reason.append(f"low confidence {ocr_result.mean_confidence:.2f}")
        if regex_result.fields.is_empty():
            reason.append("no fields matched")
        logger.info(
            "Escalating to fallback extraction (confidence=%.2f, matched=%s)",
            ocr_result.mean_confidence,
            regex_result.matched_fields,
        )
        if page_classification.page_type == "question_page":
            print(
                "      Question page detected -> reading original image with "
                f"Vision LLM ({settings.vision_provider}) ..."
            )
            question_text, question_model, question_error = _extract_question_page_traced(
                image_data_url, settings
            )
            if question_error:
                print(f"      Question-page Vision LLM failed: {question_error}")
                warnings.append(f"question_page_vision_failed: {question_error}")
                source = "failed"
            else:
                vision_used = True
                vision_model_name = question_model
                fields = ExtractedFields(raw_text=question_text)
                source = "vision"
                print(
                    f"      Question-page Vision LLM done | model={question_model} "
                    f"| source={source}"
                )
        elif ocr_result.text.strip():
            print(
                f"[3/4] OCR result weak ({', '.join(reason)}) "
                f"-> correcting OCR text with text LLM ({settings.vision_provider}) ..."
            )
            corrected_text, text_model, text_error = _correct_ocr_text_traced(
                ocr_result.text, settings
            )
            if text_error:
                print(f"      Text LLM failed: {text_error}")
                warnings.append(f"text_llm_failed: {text_error}")
                source = "failed"
            else:
                text_llm_used = True
                text_llm_model_name = text_model
                fields = ExtractedFields(raw_text=corrected_text)
                source = "text_llm"
                print(f"      Text LLM done | model={text_model} | source={source}")
        else:
            print(
                f"[3/4] OCR result weak ({', '.join(reason)}) "
                f"-> trying vision LLM ({settings.vision_provider}) ..."
            )
            v_fields, v_model, v_error = _extract_with_vision_traced(image_data_url, settings)
            if v_error:
                print(f"      Vision LLM failed: {v_error}")
                warnings.append(f"vision_llm_failed: {v_error}")
                source = "failed" if regex_result.fields.is_empty() else "ocr"
            else:
                vision_used = True
                vision_model_name = v_model
                fields = _merge_fields(regex_result.fields, v_fields)
                source = "hybrid" if not regex_result.fields.is_empty() else "vision"
                print(f"      Vision LLM done | model={v_model} | source={source}")
    elif not regex_result.fields.is_empty():
        source = "ocr"
        print("[3/4] OCR confident + fields matched -> skipping vision LLM")

    if fields.is_empty() and source != "failed":
        source = "failed"
        warnings.append("no_fields_extracted")

    print(
        f"[4/4] Done | source={source} | vision_used={vision_used} "
        f"| fields={[k for k, v in fields.model_dump().items() if v not in (None, '', {}, [])]}"
    )

    return ExtractionResult(
        source=source,  # type: ignore[arg-type]
        page_type=page_classification.page_type,
        page_type_confidence=page_classification.confidence,
        page_type_reasons=page_classification.reasons,
        fields=fields,
        ocr_text=ocr_result.text,
        ocr_confidence=round(ocr_result.mean_confidence, 4),
        vision_used=vision_used,
        vision_model=vision_model_name,
        text_llm_used=text_llm_used,
        text_llm_model=text_llm_model_name,
        warnings=warnings,
    )


@traceable(name="extract_from_text", run_type="chain")
def extract_from_text(ocr_text: str) -> ExtractionResult:
    """Run regex extraction on already-OCR'd text (no image needed)."""
    regex_result = regex_extractor.extract_with_regex(ocr_text)
    return ExtractionResult(
        source="ocr" if not regex_result.fields.is_empty() else "failed",
        fields=regex_result.fields,
        ocr_text=ocr_text,
        ocr_confidence=0.0,
        warnings=[] if not regex_result.fields.is_empty() else ["no_fields_extracted"],
    )
