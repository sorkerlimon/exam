from app.extraction.page_classifier import classify_page


def test_bengali_exercise_page_is_question_page():
    text = """আমার বাংলা বই
অনুশীলনী
১. শব্দ দিয়ে বাক্য লিখি।
ক. বাংলা ছাড়াও বাংলাদেশে কোন কোন ভাষায় মানুষ কথা বলে?
"""
    result = classify_page(text)
    assert result.page_type == "question_page"


def test_answer_sheet_markers_are_answer_sheet():
    text = "Roll No: 12345\nStudent Name: Karim\nMarks Obtained: 40\nSignature:"
    result = classify_page(text)
    assert result.page_type == "answer_sheet"
