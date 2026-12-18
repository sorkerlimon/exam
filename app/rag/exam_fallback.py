"""Deterministic fallback exam set when LLM JSON generation fails."""

from __future__ import annotations

import uuid

from app.api.schemas import (
    CreativeQuestionOut,
    ExamSetOut,
    McqOptionOut,
    McqQuestionOut,
)
from app.rag.scope import Scope


def fallback_exam_set(
    *,
    board: str,
    subject: str,
    chapter: str,
) -> ExamSetOut:
    scope = Scope(board=board, subject=subject, chapter=chapter)
    return ExamSetOut(
        id=f"fallback-{uuid.uuid4().hex[:8]}",
        title="প্রত্যুপকার · অনুশীলন (fallback)",
        stimulus=(
            "রহিম সাহেব একদিন রাস্তায় এক অসুস্থ বৃদ্ধকে সাহায্য করেন। "
            "কয়েক বছর পর রহিম সাহেব নিজে বিপদে পড়লে সেই বৃদ্ধের ছেলে "
            "তাঁকে উদ্ধার করে। উপকার কখনো বৃথা যায় না—এ কথাই প্রমাণিত হয়।"
        ),
        mcq=[
            McqQuestionOut(
                id="mcq-1",
                kind="single",
                prompt="'প্রত্যুপকার' গল্পের লেখক কে?",
                options=[
                    McqOptionOut(id="a", label="ক", text="বঙ্কিমচন্দ্র চট্টোপাধ্যায়"),
                    McqOptionOut(id="b", label="খ", text="ঈশ্বরচন্দ্র বিদ্যাসাগর"),
                    McqOptionOut(id="c", label="গ", text="রবীন্দ্রনাথ ঠাকুর"),
                    McqOptionOut(id="d", label="ঘ", text="শরৎচন্দ্র চট্টোপাধ্যায়"),
                ],
                correctIds=["b"],
            ),
            McqQuestionOut(
                id="mcq-2",
                kind="single",
                prompt="খলিফা মামুন কোন শহরের শাসনকর্তা ছিলেন?",
                options=[
                    McqOptionOut(id="a", label="ক", text="ডেমাস্কাস"),
                    McqOptionOut(id="b", label="খ", text="বাগদাদ"),
                    McqOptionOut(id="c", label="গ", text="মক্কা"),
                    McqOptionOut(id="d", label="ঘ", text="দিল্লি"),
                ],
                correctIds=["b"],
            ),
            McqQuestionOut(
                id="mcq-3",
                kind="multiple",
                prompt="আলী ইবনে আব্বাসের বৈশিষ্ট্য কোনগুলো? (একাধিক সঠিক)",
                options=[
                    McqOptionOut(id="a", label="ক", text="কৃতজ্ঞতা"),
                    McqOptionOut(id="b", label="খ", text="সাহসিকতা"),
                    McqOptionOut(id="c", label="গ", text="কৃতঘ্নতা"),
                    McqOptionOut(id="d", label="ঘ", text="ন্যায়পরায়ণতা"),
                ],
                correctIds=["a", "b", "d"],
            ),
            McqQuestionOut(
                id="mcq-4",
                kind="multiple",
                prompt="গল্পের মূল বিষয়ের সঙ্গে জড়িত কোনগুলো? (একাধিক সঠিক)",
                options=[
                    McqOptionOut(id="a", label="ক", text="উপকার"),
                    McqOptionOut(id="b", label="খ", text="প্রত্যুপকার"),
                    McqOptionOut(id="c", label="গ", text="ক্রীড়া"),
                    McqOptionOut(id="d", label="ঘ", text="কৃতজ্ঞতা"),
                ],
                correctIds=["a", "b", "d"],
            ),
        ],
        creative=[
            CreativeQuestionOut(
                id="cr-1",
                number=1,
                prompt="'প্রত্যুপকার' শব্দের অর্থ কী?",
                sampleAnswer="উপকারের পরিবর্তে উপকার করা; উপকারীর প্রতি কৃতজ্ঞতা প্রকাশ।",
                keywords=["উপকার", "কৃতজ্ঞতা", "প্রত্যুপকার"],
                maxMarks=1,
            ),
            CreativeQuestionOut(
                id="cr-2",
                number=2,
                prompt="'প্রত্যুপকার' গল্পে আলী ইবনে আব্বাস কেন খলিফার কাছে নিজ পরিচয় গোপন করেছিলেন?",
                sampleAnswer="তিনি ভয় পেয়েছিলেন খলিফা তাঁকে শত্রু ভেবে শাস্তি দেবেন; তাই পরিচয় গোপন রাখেন।",
                keywords=["পরিচয়", "ভয়", "খলিফা", "আলী"],
                maxMarks=2,
            ),
            CreativeQuestionOut(
                id="cr-3",
                number=3,
                prompt="উদ্দীপকের রহিম সাহেবের ঘটনার সাথে 'প্রত্যুপকার' গল্পের কোন সাদৃশ্য খুঁজে পাও?",
                sampleAnswer="উভয় ক্ষেত্রেই একজন উপকার করে; পরে বিপদে পড়লে উপকৃত ব্যক্তি বা তার ঘনিষ্ঠজন প্রত্যুপকার করে। উপকার বৃথা যায় না—এই মিল।",
                keywords=["সাদৃশ্য", "উপকার", "প্রত্যুপকার", "রহিম"],
                maxMarks=3,
            ),
            CreativeQuestionOut(
                id="cr-4",
                number=4,
                prompt="“পরোপকার কখনো বৃথা যায় না”—উদ্দীপক ও 'প্রত্যুপকার' গল্পের আলোকে মন্তব্য করো।",
                sampleAnswer="উদ্দীপকে রহিমের উপকার পরে ফিরে আসে; মূল গল্পেও আলীর উপকার খলিফার দয়ায় ফল দেয়। তাই বক্তব্যটি সমর্থনযোগ্য।",
                keywords=["পরোপকার", "মূলভাব", "উদ্দীপক", "প্রত্যুপকার"],
                maxMarks=4,
            ),
        ],
        scope=scope.cache_key_parts(),
    )
