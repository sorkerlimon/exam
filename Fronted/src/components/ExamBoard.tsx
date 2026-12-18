"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  DEMO_SET_A,
  DEMO_SET_B,
  gradeCreative,
  gradeMcq,
  type CreativeResult,
  type ExamSet,
  type McqResult,
  type Verdict,
} from "@/data/demo-questions";

type Step = "idle" | "mcq" | "creative" | "done";

const VERDICT_LABEL: Record<Verdict, string> = {
  correct: "সঠিক",
  partial: "আংশিক সঠিক",
  wrong: "ভুল",
  empty: "উত্তর দেওয়া হয়নি",
};

const VERDICT_STYLE: Record<Verdict, string> = {
  correct: "bg-mint text-success border-success/30",
  partial: "bg-amber-50 text-amber-800 border-amber-200",
  wrong: "bg-red-50 text-red-800 border-red-200",
  empty: "bg-paper-deep text-ink-soft border-line",
};

type ExamBoardProps = {
  classLabel: string;
  subjectLabel: string;
  chapterLabel: string;
  chapterTitleBn: string;
};

export default function ExamBoard({
  classLabel,
  subjectLabel,
  chapterLabel,
  chapterTitleBn,
}: ExamBoardProps) {
  const [exam, setExam] = useState<ExamSet | null>(null);
  const [generating, setGenerating] = useState(false);
  const [variant, setVariant] = useState(0);
  const [step, setStep] = useState<Step>("idle");

  const [mcqAnswers, setMcqAnswers] = useState<Record<string, string[]>>({});
  const [mcqResults, setMcqResults] = useState<McqResult[] | null>(null);

  const [creativeAnswers, setCreativeAnswers] = useState<Record<string, string>>(
    {},
  );
  const [creativeResults, setCreativeResults] = useState<CreativeResult[] | null>(
    null,
  );

  const statusLabel = useMemo(() => {
    if (generating) return "প্রশ্ন তৈরি হচ্ছে…";
    if (step === "mcq") return "ধাপ ১ · MCQ উত্তর দাও";
    if (step === "creative") return "ধাপ ২ · সৃজনশীল উত্তর দাও";
    if (step === "done") return "পরীক্ষা শেষ · ফলাফল দেখো";
    return "এখনো প্রশ্ন তৈরি হয়নি";
  }, [generating, step]);

  function resetExamState(next: ExamSet) {
    setExam(next);
    setMcqAnswers({});
    setMcqResults(null);
    setCreativeAnswers({});
    setCreativeResults(null);
    setStep("mcq");
  }

  function handleGenerate() {
    if (generating) return;
    setGenerating(true);
    window.setTimeout(() => {
      const next = variant % 2 === 0 ? DEMO_SET_A : DEMO_SET_B;
      resetExamState(next);
      setVariant((v) => v + 1);
      setGenerating(false);
    }, 800);
  }

  function toggleSingle(questionId: string, optionId: string) {
    if (mcqResults) return;
    setMcqAnswers((prev) => ({ ...prev, [questionId]: [optionId] }));
  }

  function toggleMultiple(questionId: string, optionId: string) {
    if (mcqResults) return;
    setMcqAnswers((prev) => {
      const current = prev[questionId] ?? [];
      const next = current.includes(optionId)
        ? current.filter((id) => id !== optionId)
        : [...current, optionId];
      return { ...prev, [questionId]: next };
    });
  }

  function submitMcq() {
    if (!exam || mcqResults) return;
    const graded = exam.mcq.map((q) => {
      const selectedIds = mcqAnswers[q.id] ?? [];
      return {
        questionId: q.id,
        kind: q.kind,
        selectedIds,
        correctIds: q.correctIds,
        verdict: gradeMcq(q, selectedIds),
      };
    });
    setMcqResults(graded);
  }

  function goToCreative() {
    setStep("creative");
    window.requestAnimationFrame(() => {
      document
        .getElementById("creative-section")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function submitCreative() {
    if (!exam || creativeResults) return;
    const graded = exam.creative.map((q) => {
      const userAnswer = creativeAnswers[q.id] ?? "";
      return {
        questionId: q.id,
        number: q.number,
        userAnswer,
        sampleAnswer: q.sampleAnswer,
        verdict: gradeCreative(q, userAnswer),
      };
    });
    setCreativeResults(graded);
    setStep("done");
    window.requestAnimationFrame(() => {
      document
        .getElementById("final-result")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function mcqResultFor(id: string) {
    return mcqResults?.find((r) => r.questionId === id);
  }

  const mcqScore = useMemo(() => {
    if (!mcqResults) return null;
    return {
      correct: mcqResults.filter((r) => r.verdict === "correct").length,
      partial: mcqResults.filter((r) => r.verdict === "partial").length,
      total: mcqResults.length,
    };
  }, [mcqResults]);

  const creativeScore = useMemo(() => {
    if (!creativeResults) return null;
    return {
      correct: creativeResults.filter((r) => r.verdict === "correct").length,
      partial: creativeResults.filter((r) => r.verdict === "partial").length,
      total: creativeResults.length,
    };
  }, [creativeResults]);

  return (
    <div className="app-shell flex flex-1 flex-col">
      <header className="animate-board-in mx-auto flex w-full max-w-5xl items-end justify-between gap-4 px-4 pb-2 pt-8 sm:px-6">
        <div>
          <Link
            href="/"
            className="text-xs font-semibold uppercase tracking-[0.18em] text-ink-soft transition hover:text-ink"
          >
            ← Exam · Home
          </Link>
          <h1
            className="mt-2 text-3xl font-semibold tracking-tight text-ink sm:text-4xl"
            style={{ fontFamily: "var(--font-display), serif" }}
          >
            {classLabel} — {subjectLabel}
          </h1>
          <p className="mt-2 max-w-xl font-[family-name:var(--font-bengali)] text-sm text-ink-soft sm:text-base">
            {chapterLabel} · {chapterTitleBn} · MCQ → সৃজনশীল (ডেমো)
          </p>
        </div>
        <div className="hidden rounded-md border border-line bg-board/80 px-3 py-2 text-right text-xs text-ink-soft sm:block">
          <div className="font-semibold text-ink">Class practice</div>
          <div>Sample demo · no API</div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-4 px-4 pb-10 pt-4 sm:px-6">
        <section
          className="animate-board-in paper-grid relative flex min-h-[58vh] flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-board"
          style={{ boxShadow: "var(--shadow)", animationDelay: "80ms" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-white/55 px-4 py-3 backdrop-blur-sm sm:px-5">
            <div>
              <h2 className="text-sm font-semibold text-ink sm:text-base">
                Question board
              </h2>
              <p className="font-[family-name:var(--font-bengali)] text-xs text-ink-soft">
                {statusLabel}
                {exam ? ` · ${exam.title}` : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating}
              className="rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-deep disabled:cursor-wait disabled:opacity-70"
            >
              {generating
                ? "Generating…"
                : exam
                  ? "Generate again"
                  : "Generate question"}
            </button>
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-5 font-[family-name:var(--font-bengali)] sm:px-6">
            {step === "idle" && !generating ? (
              <div className="flex min-h-64 flex-col items-center justify-center text-center">
                <p
                  className="text-xl text-ink sm:text-2xl"
                  style={{ fontFamily: "var(--font-display), serif" }}
                >
                  Ready when you are
                </p>
                <p className="mt-2 max-w-lg text-sm text-ink-soft">
                  প্রথমে MCQ (single + multiple), Submit এর পর সৃজনশীল প্রশ্ন —
                  উপরে ১–৪, নিচে উত্তর ১–৪।
                </p>
              </div>
            ) : null}

            {generating ? (
              <div className="flex min-h-64 flex-col items-center justify-center gap-3 text-ink-soft">
                <span className="generating-dot inline-block h-2.5 w-2.5 rounded-sm bg-accent" />
                প্রশ্ন তৈরি হচ্ছে…
              </div>
            ) : null}

            {exam && step !== "idle" && !generating ? (
              <div className="space-y-8">
                {/* Step indicator */}
                <div className="flex flex-wrap gap-2 text-xs font-semibold">
                  <span
                    className={`rounded-md px-3 py-1.5 ${
                      step === "mcq"
                        ? "bg-ink text-white"
                        : "border border-line bg-white text-ink-soft"
                    }`}
                  >
                    ১. MCQ
                  </span>
                  <span
                    className={`rounded-md px-3 py-1.5 ${
                      step === "creative" || step === "done"
                        ? "bg-ink text-white"
                        : "border border-line bg-white text-ink-soft"
                    }`}
                  >
                    ২. সৃজনশীল
                  </span>
                </div>

                {/* ===== MCQ SECTION ===== */}
                {(step === "mcq" || mcqResults) && (
                  <section aria-labelledby="mcq-heading">
                    <h3
                      id="mcq-heading"
                      className="text-lg font-semibold text-ink"
                      style={{ fontFamily: "var(--font-display), serif" }}
                    >
                      MCQ
                    </h3>
                    <p className="mt-1 text-sm text-ink-soft">
                      Single choice ও Multiple choice — আগে এই অংশ Submit করতে
                      হবে
                    </p>

                    <div className="mt-4 space-y-6">
                      {exam.mcq.map((q, index) => {
                        const selected = mcqAnswers[q.id] ?? [];
                        const result = mcqResultFor(q.id);
                        return (
                          <div
                            key={q.id}
                            className="animate-question-in border-b border-line/80 pb-5"
                            style={{ animationDelay: `${index * 60}ms` }}
                          >
                            <div className="mb-2 flex flex-wrap items-center gap-2">
                              <span className="text-sm font-bold text-ink">
                                {index + 1}.
                              </span>
                              <span className="rounded-md bg-paper-deep px-2 py-0.5 text-xs font-semibold text-ink-soft">
                                {q.kind === "single"
                                  ? "Single choose"
                                  : "Multiple choose"}
                              </span>
                            </div>
                            <p className="text-base text-ink">{q.prompt}</p>
                            <ul className="mt-3 space-y-2">
                              {q.options.map((opt) => {
                                const checked = selected.includes(opt.id);
                                const inputType =
                                  q.kind === "single" ? "radio" : "checkbox";
                                return (
                                  <li key={opt.id}>
                                    <label
                                      className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2.5 text-sm transition ${
                                        checked
                                          ? "border-ink bg-white"
                                          : "border-line bg-white/70 hover:border-ink/40"
                                      } ${mcqResults ? "cursor-default" : ""}`}
                                    >
                                      <input
                                        type={inputType}
                                        name={q.id}
                                        className="mt-1"
                                        checked={checked}
                                        disabled={Boolean(mcqResults)}
                                        onChange={() =>
                                          q.kind === "single"
                                            ? toggleSingle(q.id, opt.id)
                                            : toggleMultiple(q.id, opt.id)
                                        }
                                      />
                                      <span>
                                        <span className="font-semibold">
                                          {opt.label}.{" "}
                                        </span>
                                        {opt.text}
                                      </span>
                                    </label>
                                  </li>
                                );
                              })}
                            </ul>
                            {result ? (
                              <div
                                className={`mt-3 rounded-lg border px-3 py-2 text-sm ${VERDICT_STYLE[result.verdict]}`}
                              >
                                {VERDICT_LABEL[result.verdict]}
                                {result.verdict !== "correct" ? (
                                  <span className="mt-1 block text-xs opacity-90">
                                    সঠিক:{" "}
                                    {q.options
                                      .filter((o) =>
                                        q.correctIds.includes(o.id),
                                      )
                                      .map((o) => o.label)
                                      .join(", ")}
                                  </span>
                                ) : null}
                              </div>
                            ) : null}
                          </div>
                        );
                      })}
                    </div>

                    {step === "mcq" && !mcqResults ? (
                      <button
                        type="button"
                        onClick={submitMcq}
                        className="mt-4 w-full rounded-xl bg-ink px-4 py-3 text-sm font-semibold text-white transition hover:bg-ink-soft sm:w-auto sm:min-w-48"
                      >
                        Submit MCQ
                      </button>
                    ) : null}

                    {mcqResults && mcqScore ? (
                      <div className="mt-4 rounded-xl border border-line bg-white/90 px-4 py-4">
                        <p className="font-semibold text-ink">MCQ Result</p>
                        <p className="mt-1 text-sm text-ink-soft">
                          সঠিক {mcqScore.correct}/{mcqScore.total}
                          {mcqScore.partial
                            ? ` · আংশিক ${mcqScore.partial}`
                            : ""}
                        </p>
                        {step === "mcq" ? (
                          <button
                            type="button"
                            onClick={goToCreative}
                            className="mt-3 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-deep"
                          >
                            Next · সৃজনশীল প্রশ্ন
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </section>
                )}

                {/* ===== CREATIVE SECTION ===== */}
                {(step === "creative" || step === "done") && (
                  <section
                    id="creative-section"
                    aria-labelledby="creative-heading"
                    className="animate-board-in"
                  >
                    <h3
                      id="creative-heading"
                      className="text-lg font-semibold text-ink"
                      style={{ fontFamily: "var(--font-display), serif" }}
                    >
                      সৃজনশীল
                    </h3>
                    <p className="mt-1 text-sm text-ink-soft">
                      উপরে প্রশ্ন ১–৪, নিচে তোমার উত্তর ১–৪
                    </p>

                    {/* Questions on top */}
                    <div className="mt-4 rounded-xl border border-line bg-white/80 px-4 py-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                        Question
                      </p>
                      <ol className="mt-3 space-y-3">
                        {exam.creative.map((q) => (
                          <li key={q.id} className="text-base text-ink">
                            <span className="font-bold">{q.number}. </span>
                            {q.prompt}
                          </li>
                        ))}
                      </ol>
                    </div>

                    {/* Answers below */}
                    <div className="mt-4 rounded-xl border border-line bg-white/80 px-4 py-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                        তোমার উত্তর
                      </p>
                      <div className="mt-3 space-y-4">
                        {exam.creative.map((q) => {
                          const result = creativeResults?.find(
                            (r) => r.questionId === q.id,
                          );
                          return (
                            <div key={q.id}>
                              <label
                                htmlFor={`cr-ans-${q.id}`}
                                className="text-sm font-bold text-ink"
                              >
                                {q.number}.
                              </label>
                              <textarea
                                id={`cr-ans-${q.id}`}
                                rows={3}
                                value={creativeAnswers[q.id] ?? ""}
                                disabled={Boolean(creativeResults)}
                                onChange={(e) =>
                                  setCreativeAnswers((prev) => ({
                                    ...prev,
                                    [q.id]: e.target.value,
                                  }))
                                }
                                placeholder={`${q.number} নম্বরের উত্তর লিখো…`}
                                className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white px-3 py-2.5 text-sm leading-relaxed text-ink outline-none ring-accent/30 placeholder:text-ink-soft/60 focus:ring-2 disabled:bg-paper-deep"
                              />
                              {result ? (
                                <div
                                  className={`mt-2 rounded-lg border px-3 py-2 text-sm ${VERDICT_STYLE[result.verdict]}`}
                                >
                                  <p className="font-semibold">
                                    {VERDICT_LABEL[result.verdict]}
                                  </p>
                                  <p className="mt-1 leading-relaxed">
                                    <span className="font-semibold">
                                      নমুনা উত্তর:{" "}
                                    </span>
                                    {result.sampleAnswer}
                                  </p>
                                </div>
                              ) : null}
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {step === "creative" && !creativeResults ? (
                      <button
                        type="button"
                        onClick={submitCreative}
                        className="mt-4 w-full rounded-xl bg-ink px-4 py-3 text-sm font-semibold text-white transition hover:bg-ink-soft sm:w-auto sm:min-w-48"
                      >
                        Submit সৃজনশীল
                      </button>
                    ) : null}
                  </section>
                )}

                {/* ===== FINAL RESULT ===== */}
                {step === "done" && mcqScore && creativeScore ? (
                  <section
                    id="final-result"
                    className="animate-question-in rounded-xl border border-line bg-white/95 px-4 py-5"
                  >
                    <h3
                      className="text-lg font-semibold text-ink"
                      style={{ fontFamily: "var(--font-display), serif" }}
                    >
                      Final result
                    </h3>
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                      <div className="rounded-lg border border-line bg-paper px-3 py-3 text-sm">
                        <p className="font-semibold text-ink">MCQ</p>
                        <p className="text-ink-soft">
                          সঠিক {mcqScore.correct}/{mcqScore.total}
                        </p>
                      </div>
                      <div className="rounded-lg border border-line bg-paper px-3 py-3 text-sm">
                        <p className="font-semibold text-ink">সৃজনশীল</p>
                        <p className="text-ink-soft">
                          সঠিক {creativeScore.correct}/{creativeScore.total}
                          {creativeScore.partial
                            ? ` · আংশিক ${creativeScore.partial}`
                            : ""}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={handleGenerate}
                      className="mt-4 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-deep"
                    >
                      Try new set
                    </button>
                  </section>
                ) : null}
              </div>
            ) : null}
          </div>
        </section>
      </main>
    </div>
  );
}
