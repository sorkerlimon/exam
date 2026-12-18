"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import ExamBoard from "@/components/ExamBoard";
import { findChapter, findClass, findSubject } from "@/data/curriculum";

export default function ExamPageClient() {
  const searchParams = useSearchParams();
  const classId = searchParams.get("class") ?? "ssc";
  const subjectId = searchParams.get("subject") ?? "bangla1st";
  const chapterId = searchParams.get("chapter") ?? "ch1";

  const klass = findClass(classId);
  const subject = findSubject(classId, subjectId);
  const chapter = findChapter(classId, subjectId, chapterId);

  const available = Boolean(
    klass?.available && subject?.available && chapter?.available,
  );

  if (!available) {
    return (
      <div className="app-shell flex flex-1 items-center justify-center px-4">
        <div className="max-w-md rounded-2xl border border-line bg-board p-8 text-center">
          <h1
            className="text-2xl font-semibold text-ink"
            style={{ fontFamily: "var(--font-display), serif" }}
          >
            Chapter not available
          </h1>
          <p className="mt-2 font-[family-name:var(--font-bengali)] text-sm text-ink-soft">
            এই অধ্যায় এখনো যুক্ত হয়নি। মূল পাতা থেকে অন্যটি বেছে নাও।
          </p>
          <Link
            href="/"
            className="mt-5 inline-block rounded-xl bg-ink px-4 py-2.5 text-sm font-semibold text-white"
          >
            Back to home
          </Link>
        </div>
      </div>
    );
  }

  return (
    <ExamBoard
      classId={classId}
      subjectId={subjectId}
      chapterId={chapterId}
      classLabel={klass!.label}
      subjectLabel={subject!.label}
      chapterLabel={chapter!.label}
      chapterTitleBn={chapter!.titleBn}
    />
  );
}
