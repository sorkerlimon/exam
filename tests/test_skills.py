"""Tests for question-generation skill resolution."""

from app.rag.scope import Scope
from app.rag.skills import reload_skills, resolve_skill


def setup_function() -> None:
    reload_skills()


def test_resolve_ssc_bangla1st_skill():
    skill = resolve_skill(Scope(board="ssc", subject="bangla1st", chapter="ch1"))
    assert skill.id == "ssc_bangla_literature_v1"
    labels = [qt.label for qt in skill.question_types]
    assert labels == [
        "মূলভাব",
        "চরিত্র বিশ্লেষণ",
        "অনুধাবন",
        "প্রয়োগ",
        "উচ্চতর দক্ষতা",
        "সাহিত্যিক জ্ঞান",
    ]


def test_skill_prompt_includes_six_types():
    skill = resolve_skill(Scope(board="ssc", subject="bangla1st"))
    prompt = skill.build_system_prompt()
    assert "মূলভাব" in prompt
    assert "সাহিত্যিক জ্ঞান" in prompt
    assert "উদ্দীপক" in prompt
    assert "6 types" in prompt or "exactly these 6" in prompt


def test_default_skill_when_scope_empty():
    skill = resolve_skill(Scope())
    assert skill.id == "ssc_bangla_literature_v1"


def test_explicit_srijonshil_skill():
    skill = resolve_skill(
        Scope(board="ssc", chapter="ch1"),
        skill_id="ssc_bangla_srijonshil_v1",
    )
    assert skill.id == "ssc_bangla_srijonshil_v1"
    prompt = skill.build_system_prompt(count=1)
    assert "সৃজনশীল" in prompt
    assert "ক" in prompt and "ঘ" in prompt
