"""Guarded chat wrapper around NeMo Guardrails.

Pipeline per message:
  input rails (self check input)
    -> passthrough_fn -> our RAG QA (retrieve + cited answer)
  output rails (self check output)
    -> reply to user
"""

from __future__ import annotations

import asyncio
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from nemoguardrails import LLMRails, RailsConfig
from langsmith import traceable

from app.rag.qa import answer_question

logger = logging.getLogger(__name__)

RAILS_DIR = Path(__file__).parent / "nemo"


def _extract_user_message(context: Any, events: list[dict] | None) -> str:
    """Pull the latest user message from NeMo context/events."""
    if isinstance(context, dict):
        msg = context.get("user_message")
        if msg:
            return str(msg)
    else:
        msg = getattr(context, "user_message", None)
        if msg:
            return str(msg)
    for event in reversed(events or []):
        if event.get("type") == "UserMessage" and event.get("text"):
            return str(event["text"])
    return ""


async def _passthrough_generate(context: Any = None, events: list[dict] | None = None, **kwargs):
    """NeMo passthrough hook: generate the reply with our RAG pipeline."""
    user_message = _extract_user_message(context, events)
    if not user_message:
        return "I didn't catch that. Could you please rephrase your question?"

    try:
        result = await asyncio.to_thread(answer_question, user_message)
        return result.answer
    except Exception as exc:  # noqa: BLE001
        logger.exception("RAG QA failed inside passthrough_fn")
        return "Sorry, I couldn't answer that right now. Please try again."


@lru_cache(maxsize=1)
def get_rails() -> LLMRails:
    """Build the LLMRails singleton (loads config once per process)."""
    # quiet NeMo's per-event INFO logging
    logging.getLogger("nemoguardrails").setLevel(logging.WARNING)

    config = RailsConfig.from_path(str(RAILS_DIR))
    rails = LLMRails(config)
    rails.passthrough_fn = _passthrough_generate
    logger.info("NeMo Guardrails initialized (passthrough -> RAG QA)")
    return rails


@traceable(name="guarded_chat", run_type="chain")
async def chat_async(message: str) -> dict:
    """Send one user message through the guarded pipeline.

    Traced at the boundary so blocked/refused inputs are still visible
    in LangSmith (they never reach the inner RAG trace).
    """
    rails = get_rails()
    result = await rails.generate_async(
        messages=[{"role": "user", "content": message}]
    )

    # surface rail outcome in run metadata for analysis
    try:
        from langsmith.run_helpers import get_current_run_tree

        run_tree = get_current_run_tree()
        if run_tree is not None:
            content = result.get("content") if isinstance(result, dict) else ""
            run_tree.add_metadata(
                {
                    "guardrails_engine": "nemoguardrails",
                    "content_length": len(str(content)),
                    "response_preview": str(content)[:200],
                }
            )
    except Exception:  # noqa: BLE001
        pass
    return result


def chat(message: str) -> dict:
    """Sync wrapper for CLI use."""
    return asyncio.run(chat_async(message))
