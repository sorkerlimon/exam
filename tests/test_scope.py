"""Tests for curriculum scope parsing."""

from pathlib import Path

from app.rag.scope import (
    normalize_chapter,
    parse_scope_from_text,
    resolve_scope,
    scope_from_path,
)


def test_scope_from_path_ssc_bangla_ch1():
    path = Path("images/ssc/bangla1st/ch1/page-006.jpg")
    scope = scope_from_path(path)
    assert scope.board == "ssc"
    assert scope.subject == "bangla1st"
    assert scope.chapter == "ch1"


def test_normalize_chapter_variants():
    assert normalize_chapter("1") == "ch1"
    assert normalize_chapter("chapter-01") == "ch1"
    assert normalize_chapter("ch2") == "ch2"
    assert normalize_chapter("first") == "ch1"


def test_parse_scope_banglish_ssc_first_chapter():
    scope = parse_scope_from_text("ssc first chapter theke amake question dew")
    assert scope.board == "ssc"
    assert scope.chapter == "ch1"
    assert scope.subject == "bangla1st"


def test_resolve_scope_cli_overrides_win():
    scope = resolve_scope(
        "give me questions",
        board="ssc",
        subject="bangla1st",
        chapter="1",
    )
    assert scope.board == "ssc"
    assert scope.subject == "bangla1st"
    assert scope.chapter == "ch1"
