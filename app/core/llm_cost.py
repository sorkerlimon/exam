"""Attach LLM token usage + computed cost to the current LangSmith run.

LangSmith's built-in cost column only knows its own price table; this
writes `cost_usd`/`llm_*` fields into run metadata so every traced call
carries its own cost — visible in the run's metadata panel.
Prices come from Settings (LLM_INPUT_PRICE_PER_MTOK /
LLM_OUTPUT_PRICE_PER_MTOK), defaulting to 0 for free tiers.
"""

from __future__ import annotations

import logging
from typing import Any

from langsmith.run_helpers import get_current_run_tree

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def record_llm_usage(model: str, usage: Any) -> float | None:
    """Compute cost from token usage and attach metadata to current run.

    Returns the computed cost in USD (or None if no usage data).
    Safe to call outside a trace — silently no-ops.
    """
    if usage is None:
        return None

    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    if not (prompt_tokens or completion_tokens):
        return None

    settings = get_settings()
    cost = (
        prompt_tokens * settings.llm_input_price_per_mtok
        + completion_tokens * settings.llm_output_price_per_mtok
    ) / 1_000_000

    run_tree = get_current_run_tree()
    if run_tree is not None:
        run_tree.add_metadata(
            {
                "llm_model": model,
                "llm_prompt_tokens": prompt_tokens,
                "llm_completion_tokens": completion_tokens,
                "llm_total_tokens": prompt_tokens + completion_tokens,
                "cost_usd": round(cost, 6),
            }
        )
    else:
        logger.debug("record_llm_usage: no active run tree, skipping metadata")

    return cost
