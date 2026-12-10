"""Custom exceptions for the extraction pipeline."""


class ExtractionError(Exception):
    """Base error for the extraction pipeline."""


class OCRError(ExtractionError):
    """Indra OCR failed to process the input."""


class ImageLoadError(ExtractionError):
    """Input image could not be loaded."""


class VisionLLMError(ExtractionError):
    """Vision LLM call failed."""


class ProviderNotConfiguredError(VisionLLMError):
    """Requested provider has no API key configured."""
