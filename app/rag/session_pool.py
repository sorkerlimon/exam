"""Session memory + per-chapter exam-set pool.

Flow:
  new/existing session → claim an *available* cached set for the scope
  if all sets are done (or none exist) → LLM generate → store → claim
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.rag.exam_generate import generate_exam_set

logger = logging.getLogger(__name__)
_lock = threading.Lock()


def _store_path() -> Path:
    settings = get_settings()
    path = Path(settings.session_store_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path


def _empty_store() -> dict[str, Any]:
    return {"version": 1, "sessions": {}, "sets": {}}


def _load() -> dict[str, Any]:
    path = _store_path()
    if not path.exists():
        return _empty_store()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Corrupt session store %s: %s", path, exc)
        return _empty_store()
    data.setdefault("sessions", {})
    data.setdefault("sets", {})
    return data


def _save(data: dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(path)


def scope_key(board: str, subject: str, chapter: str) -> str:
    return f"{board}|{subject}|{chapter}"


def _stats(data: dict[str, Any], key: str) -> dict[str, int]:
    scoped = [s for s in data["sets"].values() if s.get("scope_key") == key]
    return {
        "total": len(scoped),
        "available": sum(1 for s in scoped if s.get("status") == "available"),
        "in_use": sum(1 for s in scoped if s.get("status") == "in_use"),
        "done": sum(1 for s in scoped if s.get("status") == "done"),
    }


def _trim_done(data: dict[str, Any], key: str, max_pool: int) -> None:
    scoped = [s for s in data["sets"].values() if s.get("scope_key") == key]
    if len(scoped) <= max_pool * 2:
        return
    done = [s for s in scoped if s.get("status") == "done"]
    done.sort(key=lambda s: s.get("done_at") or s.get("created_at") or 0)
    overflow = len(scoped) - max_pool * 2
    for rec in done[: max(0, overflow)]:
        data["sets"].pop(rec["id"], None)


def _release_current(data: dict[str, Any], session: dict[str, Any]) -> None:
    cur = session.get("current_set_id")
    if not cur:
        return
    rec = data["sets"].get(cur)
    if rec and rec.get("status") == "in_use":
        rec["status"] = "available"
        rec["session_id"] = None
    session["current_set_id"] = None


def create_session(*, board: str, subject: str, chapter: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        sid = f"sess-{uuid.uuid4().hex[:12]}"
        data["sessions"][sid] = {
            "id": sid,
            "board": board,
            "subject": subject,
            "chapter": chapter,
            "created_at": time.time(),
            "current_set_id": None,
            "completed_set_ids": [],
        }
        _save(data)
        logger.info("Created session %s for %s", sid, scope_key(board, subject, chapter))
        return dict(data["sessions"][sid])


def get_session(session_id: str) -> dict[str, Any] | None:
    with _lock:
        sess = _load()["sessions"].get(session_id)
        return dict(sess) if sess else None


def pool_stats(board: str, subject: str, chapter: str) -> dict[str, int]:
    key = scope_key(board, subject, chapter)
    with _lock:
        return _stats(_load(), key)


def mark_set_done(session_id: str, set_id: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        session = data["sessions"].get(session_id)
        if not session:
            raise KeyError(f"Unknown session: {session_id}")
        rec = data["sets"].get(set_id)
        if not rec:
            raise KeyError(f"Unknown set: {set_id}")
        rec["status"] = "done"
        rec["session_id"] = session_id
        rec["done_at"] = time.time()
        completed = list(session.get("completed_set_ids") or [])
        if set_id not in completed:
            completed.append(set_id)
        session["completed_set_ids"] = completed
        if session.get("current_set_id") == set_id:
            session["current_set_id"] = None
        _save(data)
        return {"ok": True, "set_id": set_id, "status": "done"}


def acquire_exam_set(
    *,
    session_id: str,
    board: str,
    subject: str,
    chapter: str,
    mcq_count: int = 4,
    creative_count: int = 4,
    force_new: bool = False,
) -> dict[str, Any]:
    """Cache-first acquire; generate when no available sets remain."""
    key = scope_key(board, subject, chapter)
    max_pool = get_settings().exam_pool_max_per_scope

    need_generate = False
    with _lock:
        data = _load()
        session = data["sessions"].get(session_id)
        if not session:
            raise KeyError(f"Unknown session: {session_id}")

        _release_current(data, session)

        chosen_id: str | None = None
        if not force_new:
            available = [
                s
                for s in data["sets"].values()
                if s.get("scope_key") == key and s.get("status") == "available"
            ]
            available.sort(key=lambda s: s.get("created_at") or 0)
            if available:
                chosen_id = available[0]["id"]

        if chosen_id:
            rec = data["sets"][chosen_id]
            rec["status"] = "in_use"
            rec["session_id"] = session_id
            session["current_set_id"] = chosen_id
            _save(data)
            return {
                "source": "cache",
                "session_id": session_id,
                "pool": _stats(data, key),
                "exam": rec["exam"],
            }

        need_generate = True
        _save(data)

    if need_generate:
        logger.info("Generating new exam set for %s (force=%s)", key, force_new)
        exam = generate_exam_set(
            board=board,
            subject=subject,
            chapter=chapter,
            mcq_count=mcq_count,
            creative_count=creative_count,
        )
        with _lock:
            data = _load()
            session = data["sessions"].get(session_id)
            if not session:
                raise KeyError(f"Unknown session: {session_id}")
            _release_current(data, session)
            set_id = exam.id
            data["sets"][set_id] = {
                "id": set_id,
                "scope_key": key,
                "status": "in_use",
                "session_id": session_id,
                "created_at": time.time(),
                "exam": exam.model_dump(mode="json"),
            }
            session["current_set_id"] = set_id
            _trim_done(data, key, max_pool)
            _save(data)
            return {
                "source": "llm",
                "session_id": session_id,
                "pool": _stats(data, key),
                "exam": exam.model_dump(mode="json"),
            }

    raise RuntimeError("acquire_exam_set: unreachable")
