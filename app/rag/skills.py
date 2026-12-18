"""Question-generation skill sets (curriculum blueprints).

Skills live as YAML under ``skills/``. Scope (board/subject) selects which
blueprint to use so "question dew" always follows the right exam pattern.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from app.rag.scope import Scope

logger = logging.getLogger(__name__)


def _skills_dir() -> Path:
    # app/rag/skills.py -> repo root / skills
    return Path(__file__).resolve().parents[2] / "skills"


class QuestionType(BaseModel):
    id: str
    label: str
    description: str
    needs_stimulus: bool = False


class SkillMatch(BaseModel):
    board: str | None = None
    subject: str | None = None


class Skill(BaseModel):
    id: str
    name: str
    version: int = 1
    matches: list[SkillMatch] = Field(default_factory=list)
    role: str = "You are an exam question setter."
    rules: list[str] = Field(default_factory=list)
    question_types: list[QuestionType] = Field(default_factory=list)
    output_format: str = ""

    def build_system_prompt(self, *, count: int | None = None) -> str:
        lines = [self.role.strip(), ""]
        if self.rules:
            lines.append("Rules:")
            for rule in self.rules:
                lines.append(f"- {rule.strip()}")
            lines.append("")

        if self.id.endswith("srijonshil_v1") or "srijonshil" in self.id:
            n = count or 1
            lines.append(
                f"Produce exactly {n} complete সৃজনশীল set(s). "
                "Each set must include উদ্দীপক + ক + খ + গ + ঘ."
            )
        elif self.id.endswith("mcq_v1") or "mcq" in self.id:
            n = count or 4
            lines.append(
                f"Produce exactly {n} MCQ items. "
                "Include both single-choose and multiple-choose if suitable."
            )
        else:
            lines.append(
                f"Produce exactly these {len(self.question_types)} types "
                "(1 question each):"
            )
            for i, qt in enumerate(self.question_types, 1):
                stimulus = " (include a short উদ্দীপক)" if qt.needs_stimulus else ""
                lines.append(f"{i}. {qt.label} — {qt.description}{stimulus}")

        lines.append("")
        if self.output_format.strip():
            lines.append("Output format:")
            lines.append(self.output_format.strip())
        return "\n".join(lines).strip() + "\n"


class Registry(BaseModel):
    default_skill: str = "ssc_bangla_literature_v1"
    bindings: list[dict] = Field(default_factory=list)


def _load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Skill file must be a mapping: {path}")
    return data


@lru_cache(maxsize=1)
def load_registry() -> Registry:
    path = _skills_dir() / "registry.yaml"
    if not path.exists():
        return Registry()
    return Registry.model_validate(_load_yaml(path))


@lru_cache(maxsize=1)
def load_all_skills() -> dict[str, Skill]:
    skills: dict[str, Skill] = {}
    root = _skills_dir()
    if not root.is_dir():
        logger.warning("Skills directory missing: %s", root)
        return skills
    for path in sorted(root.glob("*.yaml")):
        if path.name == "registry.yaml":
            continue
        skill = Skill.model_validate(_load_yaml(path))
        skills[skill.id] = skill
        logger.debug("Loaded skill %s from %s", skill.id, path.name)
    return skills


def reload_skills() -> None:
    """Clear cached skills (useful in tests)."""
    load_registry.cache_clear()
    load_all_skills.cache_clear()


def _binding_score(board: str | None, subject: str | None, scope: Scope) -> int:
    """Higher score = better match. -1 = incompatible."""
    if board and scope.board and board != scope.board:
        return -1
    if subject and scope.subject and subject != scope.subject:
        return -1
    if board and scope.board is None:
        return -1
    if subject and scope.subject is None:
        # allow subject-specific skill only when scope has subject,
        # unless binding subject is intentionally null (handled by caller)
        return -1
    score = 0
    if board and scope.board == board:
        score += 2
    if subject and scope.subject == subject:
        score += 2
    if subject is None and board and scope.board == board:
        score += 1  # board-only fallback
    return score


def resolve_skill(
    scope: Scope | None = None,
    *,
    skill_id: str | None = None,
) -> Skill:
    """Pick skill by explicit id (format override) or curriculum scope."""
    scope = scope or Scope()
    skills = load_all_skills()
    registry = load_registry()

    if not skills:
        raise FileNotFoundError(
            f"No skill YAML files found under {_skills_dir()}"
        )

    if skill_id and skill_id in skills:
        skill = skills[skill_id]
        logger.info(
            "Resolved skill=%s (explicit) for scope=%s",
            skill.id,
            scope.cache_key_parts(),
        )
        return skill

    # 1) registry.bindings explicit overrides
    best_id: str | None = None
    best_score = -1
    for binding in registry.bindings:
        bid = binding.get("skill")
        score = _binding_score(
            binding.get("board"), binding.get("subject"), scope
        )
        if score > best_score and bid in skills:
            best_score = score
            best_id = bid

    # 2) skill.matches[] declared inside each skill file
    for skill in skills.values():
        for match in skill.matches:
            score = _binding_score(match.board, match.subject, scope)
            if score > best_score:
                best_score = score
                best_id = skill.id

    if best_id is None or best_score < 0:
        best_id = registry.default_skill
        if best_id not in skills:
            best_id = next(iter(skills))

    skill = skills[best_id]
    logger.info(
        "Resolved skill=%s for scope=%s",
        skill.id,
        scope.cache_key_parts(),
    )
    return skill
