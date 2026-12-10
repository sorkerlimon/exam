# exam-extract

Exam answer-sheet extraction pipeline: **Indra OCR → regex → vision LLM fallback**, with LangSmith tracing.

## Pipeline

```
image → preprocess → Indra OCR (CPU/ONNX) → regex extract
                          │
              confidence < 0.60 or no fields?
                          │ yes
                          ▼
              Vision LLM (Groq qwen3.8 / NIM / Mistral)
                          │
                          ▼
              ExtractionResult {source, fields, confidence, ...}
```

## Setup

```powershell
uv sync
copy .env.example .env   # fill in API keys
```

## Usage

```powershell
uv run extract path\to\image.png --pretty
uv run pytest tests/ -q
```

## Structure

- `app/core/` — config, logging, exceptions, LangSmith tracing
- `app/extraction/` — preprocess, Indra OCR engine, regex extractor, vision LLM clients, pipeline
- `tests/` — unit tests
