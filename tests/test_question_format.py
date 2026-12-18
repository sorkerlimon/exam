from app.rag.question_format import (
    FORMAT_DEFAULT,
    FORMAT_MCQ,
    FORMAT_SRIJONSHIL,
    detect_question_format,
)


def test_detect_srijonshil_ekta():
    fmt = detect_question_format(
        "ssc chapter 1 theke ekta srijonsil question dew"
    )
    assert fmt.format_id == FORMAT_SRIJONSHIL
    assert fmt.count == 1
    assert fmt.skill_id_override == "ssc_bangla_srijonshil_v1"


def test_detect_srijonshil_bangla():
    fmt = detect_question_format("অধ্যায় ১ থেকে একটা সৃজনশীল প্রশ্ন দাও")
    assert fmt.format_id == FORMAT_SRIJONSHIL
    assert fmt.count == 1


def test_detect_mcq():
    fmt = detect_question_format("chapter 1 theke 4 ta mcq dew")
    assert fmt.format_id == FORMAT_MCQ
    assert fmt.count == 4


def test_detect_default_question_dew():
    fmt = detect_question_format("ssc first chapter theke question dew")
    assert fmt.format_id == FORMAT_DEFAULT
    assert fmt.skill_id_override is None
