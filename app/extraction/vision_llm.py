"""Vision LLM fallback extraction.

All providers are OpenAI-chat-completions compatible:
  - groq   -> https://api.groq.com/openai/v1
  - nvidia -> https://integrate.api.nvidia.com/v1
  - mistral-> https://api.mistral.ai/v1
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from openai import OpenAI
from langsmith.wrappers import wrap_openai

from app.core.config import Settings, get_settings
from app.core.exceptions import ProviderNotConfiguredError, VisionLLMError
from app.core.llm_cost import record_llm_usage
from app.extraction.schemas import ExtractedFields

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    api_key_attr: str  # attribute name on Settings
    default_model: str


PROVIDERS: dict[str, ProviderConfig] = {
    "groq": ProviderConfig(
        base_url="https://api.groq.com/openai/v1",
        api_key_attr="groq_api_key",
        default_model="qwen/qwen3.8-27b",
    ),
    "nvidia": ProviderConfig(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key_attr="nvidia_nim_api_key",
        default_model="qwen/qwen2.5-vl-7b-instruct",
    ),
    "mistral": ProviderConfig(
        base_url="https://api.mistral.ai/v1",
        api_key_attr="mistral_api_key",
        default_model="mistral-medium-3.5",
    ),
}

EXTRACTION_PROMPT = """You are an exam answer-sheet parser. Look at this image and extract:

- raw_text: transcribe all visible text exactly as written, including Bengali/Bangla text

- roll_number: student roll/enrollment number (string or null)
- student_name: full name as written (string or null)
- marks_obtained: numeric marks obtained (number or null)
- total_marks: numeric total/full marks (number or null)
- mcq_answers: object mapping question number -> chosen option letter, e.g. {"1": "A", "2": "C"}
- short_answers: object mapping question number -> transcribed answer text
- date: date written on sheet (string or null)
- signature_present: true/false/null

Rules:
- Preserve Bengali Unicode characters exactly; do not translate Bengali text.
- Do not replace Bengali characters with similar-looking English characters.
- Transcribe handwriting exactly; if illegible use null.
- Output ONLY a JSON object with these keys. No markdown, no commentary.
"""

OCR_CORRECTION_PROMPT = """Correct this OCR text from an exam page.

Rules:
- Preserve Bengali/Bangla Unicode characters exactly where they are readable.
- Do not translate the text.
- Do not add, remove, or invent content.
- Correct obvious OCR character errors using the surrounding context.
- Preserve paragraph breaks and punctuation.
- Return only the corrected text, with no markdown or commentary.

OCR text:
"""

QUESTION_PAGE_PROMPT = """You are transcribing a Bengali textbook exercise page.
Look at the image and reconstruct the page as clean plain text.

Rules:
- This is an exact transcription task, not a correction or answer-solving task.
- Preserve every Bengali character exactly as printed; do not translate.
- Preserve section numbers, Bengali item letters, headings, and question order.
- Read words left-to-right in their visual order, including words in tables or columns.
- Represent dotted answer lines as `................................`.
- Keep word banks on one line separated by ` | `.
- Some words in exercise 1 may be deliberately scrambled/anagrammed. Copy those
  strings exactly as printed, even if they look incorrect or unfamiliar. Do not
  rearrange, solve, normalize, or replace them.
- If a character is unclear, use `□` rather than guessing a different word.
- Do not include page decorations, borders, logos, page numbers, dates, or guesses
  unless they are clearly readable printed text on the page.
- Return ONLY a JSON object with one key: raw_text.
"""


def _get_client(provider: str, settings: Settings) -> tuple[OpenAI, str]:
    """Build an OpenAI-compatible client for the provider."""
    cfg = PROVIDERS.get(provider)
    if cfg is None:
        raise ProviderNotConfiguredError(f"Unknown vision provider: {provider}")

    api_key = getattr(settings, cfg.api_key_attr, None)
    if not api_key:
        raise ProviderNotConfiguredError(
            f"No API key configured for provider '{provider}' "
            f"(set the corresponding env var)"
        )

    model = settings.vision_model or cfg.default_model
    client = wrap_openai(
        OpenAI(base_url=cfg.base_url, api_key=api_key, timeout=120.0)
    )
    return client, model


def _parse_json_response(content: str) -> dict:
    """Extract a JSON object from an LLM response, tolerating code fences."""
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        if brace:
            text = brace.group(0)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise VisionLLMError(f"Vision LLM returned non-JSON output: {content[:300]}") from exc


def extract_with_vision(
    image_data_url: str,
    provider: str | None = None,
    model: str | None = None,
    settings: Settings | None = None,
) -> tuple[ExtractedFields, str]:
    """Call the vision LLM and return (fields, model_used)."""
    settings = settings or get_settings()
    provider = provider or settings.vision_provider

    client, default_model = _get_client(provider, settings)
    model = model or default_model

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=settings.vision_temperature,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": EXTRACTION_PROMPT},
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                    ],
                }
            ],
        )
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"{provider}/{model} call failed: {exc}") from exc

    content = response.choices[0].message.content or ""
    data = _parse_json_response(content)

    try:
        fields = ExtractedFields.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"Vision output did not match schema: {data}") from exc

    usage = getattr(response, "usage", None)
    if usage:
        logger.info(
            "vision_llm usage: model=%s prompt_tokens=%s completion_tokens=%s",
            model,
            getattr(usage, "prompt_tokens", "?"),
            getattr(usage, "completion_tokens", "?"),
        )
        record_llm_usage(model, usage)
    return fields, model


def correct_ocr_text(
    ocr_text: str,
    provider: str | None = None,
    model: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, str]:
    """Correct OCR text without sending the original image to a vision model."""
    settings = settings or get_settings()
    provider = provider or settings.vision_provider
    client, default_model = _get_client(provider, settings)
    model = model or default_model

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=settings.vision_temperature,
            messages=[
                {
                    "role": "user",
                    "content": OCR_CORRECTION_PROMPT + ocr_text,
                }
            ],
        )
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"{provider}/{model} text correction failed: {exc}") from exc

    corrected = (response.choices[0].message.content or "").strip()
    if not corrected:
        raise VisionLLMError(f"{provider}/{model} returned empty corrected text")

    usage = getattr(response, "usage", None)
    if usage:
        logger.info(
            "text_llm usage: model=%s prompt_tokens=%s completion_tokens=%s",
            model,
            getattr(usage, "prompt_tokens", "?"),
            getattr(usage, "completion_tokens", "?"),
        )
        record_llm_usage(model, usage)
    return corrected, model


def extract_question_page(
    image_data_url: str,
    provider: str | None = None,
    model: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, str]:
    """Transcribe a question page from its image while preserving layout."""
    settings = settings or get_settings()
    provider = provider or settings.vision_provider
    client, default_model = _get_client(provider, settings)
    model = model or default_model

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=settings.vision_temperature,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": QUESTION_PAGE_PROMPT},
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                    ],
                }
            ],
        )
    except Exception as exc:  # noqa: BLE001
        raise VisionLLMError(f"{provider}/{model} question-page extraction failed: {exc}") from exc

    content = response.choices[0].message.content or ""
    data = _parse_json_response(content)
    raw_text = data.get("raw_text")
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise VisionLLMError(f"{provider}/{model} returned no question-page text")

    usage = getattr(response, "usage", None)
    if usage:
        logger.info(
            "question_page_vision usage: model=%s prompt_tokens=%s completion_tokens=%s",
            model,
            getattr(usage, "prompt_tokens", "?"),
            getattr(usage, "completion_tokens", "?"),
        )
        record_llm_usage(model, usage)
    return raw_text.strip(), model
