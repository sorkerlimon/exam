"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import {
  CURRICULUM,
  findChapter,
  findClass,
  findSubject,
  type Chapter,
  type SchoolClass,
  type Subject,
} from "@/data/curriculum";

type Step = "class" | "subject" | "chapter";

const STEPS: Step[] = ["class", "subject", "chapter"];

const STEP_META: Record<Step, { en: string; bn: string }> = {
  class: { en: "Class", bn: "ক্লাস বেছে নাও" },
  subject: { en: "Subject", bn: "বিষয় বেছে নাও" },
  chapter: { en: "Chapter", bn: "অধ্যায় বেছে নাও" },
};

export default function HomeSelector() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("class");
  const [classId, setClassId] = useState<string | null>(null);
  const [subjectId, setSubjectId] = useState<string | null>(null);

  const selectedClass = classId ? findClass(classId) : null;
  const selectedSubject =
    classId && subjectId ? findSubject(classId, subjectId) : null;

  const stepIndex = STEPS.indexOf(step);

  const subjects: Subject[] = selectedClass?.subjects ?? [];
  const chapters: Chapter[] = selectedSubject?.chapters ?? [];

  const crumb = useMemo(() => {
    const parts: string[] = [];
    if (selectedClass) parts.push(selectedClass.label);
    if (selectedSubject) parts.push(selectedSubject.label);
    return parts;
  }, [selectedClass, selectedSubject]);

  function pickClass(item: SchoolClass) {
    if (!item.available) return;
    setClassId(item.id);
    setSubjectId(null);
    setStep("subject");
  }

  function pickSubject(item: Subject) {
    if (!item.available) return;
    setSubjectId(item.id);
    setStep("chapter");
  }

  function pickChapter(item: Chapter) {
    if (!item.available || !classId || !subjectId) return;
    const chapter = findChapter(classId, subjectId, item.id);
    if (!chapter?.available) return;
    router.push(
      `/exam?class=${classId}&subject=${subjectId}&chapter=${item.id}`,
    );
  }

  function goBack() {
    if (step === "chapter") {
      setStep("subject");
      return;
    }
    if (step === "subject") {
      setSubjectId(null);
      setStep("class");
    }
  }

  return (
    <div className="app-shell flex flex-1 flex-col">
      <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col px-4 py-10 sm:px-6 sm:py-14">
        {/* Brand / hero — one composition */}
        <header className="animate-board-in max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-ink-soft">
            Practice desk
          </p>
          <h1
            className="mt-3 text-5xl font-semibold tracking-tight text-ink sm:text-6xl"
            style={{ fontFamily: "var(--font-display), serif" }}
          >
            Exam
          </h1>
          <p className="mt-4 max-w-md font-[family-name:var(--font-bengali)] text-base leading-relaxed text-ink-soft sm:text-lg">
            ক্লাস, বিষয় ও অধ্যায় বেছে নিয়ে অনুশীলন শুরু করো।
          </p>
        </header>

        {/* Progress */}
        <nav
          className="animate-board-in mt-10 flex flex-wrap items-center gap-2"
          style={{ animationDelay: "70ms" }}
          aria-label="Selection steps"
        >
          {STEPS.map((s, i) => {
            const active = i === stepIndex;
            const done = i < stepIndex;
            return (
              <div key={s} className="flex items-center gap-2">
                {i > 0 ? (
                  <span className="h-px w-6 bg-line sm:w-10" aria-hidden />
                ) : null}
                <div
                  className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition ${
                    active
                      ? "bg-ink text-white"
                      : done
                        ? "bg-mint text-success"
                        : "border border-line bg-board/80 text-ink-soft"
                  }`}
                >
                  <span className="tabular-nums opacity-80">{i + 1}</span>
                  <span className="font-semibold">{STEP_META[s].en}</span>
                </div>
              </div>
            );
          })}
        </nav>

        {crumb.length > 0 ? (
          <p
            className="animate-question-in mt-4 text-sm text-ink-soft"
            style={{ animationDelay: "40ms" }}
          >
            {crumb.join(" / ")}
          </p>
        ) : null}

        {/* Selection panel */}
        <section
          className="animate-board-in paper-grid mt-6 flex-1 rounded-2xl border border-line bg-board p-5 sm:p-8"
          style={{ boxShadow: "var(--shadow)", animationDelay: "120ms" }}
          aria-live="polite"
        >
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2
                className="text-2xl font-semibold text-ink sm:text-3xl"
                style={{ fontFamily: "var(--font-display), serif" }}
              >
                {STEP_META[step].en}
              </h2>
              <p className="mt-1 font-[family-name:var(--font-bengali)] text-sm text-ink-soft">
                {STEP_META[step].bn}
              </p>
            </div>
            {step !== "class" ? (
              <button
                type="button"
                onClick={goBack}
                className="rounded-lg border border-line bg-white px-3 py-2 text-sm font-semibold text-ink transition hover:border-ink/40"
              >
                Back
              </button>
            ) : null}
          </div>

          {step === "class" ? (
            <div className="mt-8 grid gap-3 sm:grid-cols-3">
              {CURRICULUM.map((item, i) => (
                <ChoiceTile
                  key={item.id}
                  title={item.label}
                  subtitle={item.labelBn}
                  available={item.available}
                  delay={i * 60}
                  onClick={() => pickClass(item)}
                />
              ))}
            </div>
          ) : null}

          {step === "subject" ? (
            <div className="mt-8 grid gap-3 sm:grid-cols-2">
              {subjects.map((item, i) => (
                <ChoiceTile
                  key={item.id}
                  title={item.label}
                  subtitle={item.labelBn}
                  available={item.available}
                  delay={i * 60}
                  onClick={() => pickSubject(item)}
                />
              ))}
            </div>
          ) : null}

          {step === "chapter" ? (
            <div className="mt-8 grid gap-3">
              {chapters.map((item, i) => (
                <ChoiceTile
                  key={item.id}
                  title={`${item.label}`}
                  subtitle={item.titleBn}
                  available={item.available}
                  delay={i * 60}
                  wide
                  onClick={() => pickChapter(item)}
                />
              ))}
            </div>
          ) : null}
        </section>

        <p className="mt-6 text-center text-xs text-ink-soft">
          Available now: SSC · Bangla 1st Paper · Chapter 1
        </p>
      </div>
    </div>
  );
}

function ChoiceTile({
  title,
  subtitle,
  available,
  onClick,
  delay = 0,
  wide = false,
}: {
  title: string;
  subtitle: string;
  available: boolean;
  onClick: () => void;
  delay?: number;
  wide?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!available}
      className={`animate-question-in group relative overflow-hidden rounded-xl border text-left transition ${
        wide ? "px-5 py-5 sm:px-6" : "px-4 py-5"
      } ${
        available
          ? "border-line bg-white/85 hover:-translate-y-0.5 hover:border-ink/35 hover:bg-white"
          : "cursor-not-allowed border-line/70 bg-paper-deep/60 opacity-60"
      }`}
      style={{ animationDelay: `${delay}ms`, boxShadow: "var(--shadow)" }}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p
            className="text-xl font-semibold text-ink"
            style={{ fontFamily: "var(--font-display), serif" }}
          >
            {title}
          </p>
          <p className="mt-1 font-[family-name:var(--font-bengali)] text-sm text-ink-soft">
            {subtitle}
          </p>
        </div>
        {available ? (
          <span className="mt-1 text-sm font-semibold text-accent transition group-hover:translate-x-0.5">
            →
          </span>
        ) : (
          <span className="rounded-md bg-white/70 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-ink-soft">
            Soon
          </span>
        )}
      </div>
      {available ? (
        <span
          className="pointer-events-none absolute inset-x-0 bottom-0 h-0.5 origin-left scale-x-0 bg-accent transition group-hover:scale-x-100"
          aria-hidden
        />
      ) : null}
    </button>
  );
}
