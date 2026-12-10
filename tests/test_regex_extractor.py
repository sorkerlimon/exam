"""Unit tests for the regex extractor (no OCR/LLM needed)."""

from app.extraction.regex_extractor import extract_mcq_answers, extract_with_regex


def test_extract_roll_and_marks():
    text = "Roll No: 2024001234\nName: John Doe\nMarks Obtained: 42 / 50\nDate: 10-12-2026"
    result = extract_with_regex(text)
    f = result.fields
    assert f.roll_number == "2024001234"
    assert f.student_name == "John Doe"
    assert f.marks_obtained == 42.0
    assert f.total_marks == 50.0
    assert f.date == "10-12-2026"


def test_mcq_answers():
    text = "1. A\n2) C\nQ3. b\n4. D"
    answers = extract_mcq_answers(text)
    assert answers == {"1": "A", "2": "C", "3": "B", "4": "D"}


def test_empty_text():
    result = extract_with_regex("   \n  ")
    assert result.fields.is_empty()
