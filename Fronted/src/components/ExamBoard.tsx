"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import GeneratingWait from "@/components/GeneratingWait";
import VoiceAnswerInput from "@/components/VoiceAnswerInput";
import type {
  CreativeQuestion,
  CreativeResult,
  ExamSet,
  McqQuestion,
  McqResult,
  Verdict,
} from "@/data/demo-questions";
import {
  apiBaseUrl,
  createSession,
  generateExam,
  gradeCreative as gradeCreativeApi,
  gradeMcq as gradeMcqApi,
  markExamDone,
  type PoolStats,
} from "@/lib/api";
import { getStoredSessionId, storeSessionId } from "@/lib/session";

type Step = "idle" | "mcq" | "creative" | "done";

const PART_MARKS: Record<number, number> = { 1: 1, 2: 2, 3: 3, 4: 4 };
const PART_LABELS: Record<number, string> = {
  1: "ক",
  2: "খ",
  3: "গ",
  4: "ঘ",
};

function partLabel(n: number): string {
  return PART_LABELS[n] ?? String(n);
}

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

function creativePartMarks(q: CreativeQuestion): number {
  return q.maxMarks ?? PART_MARKS[q.number] ?? 1;
}

type ExamBoardProps = {
  classId: string;
  subjectId: string;
  chapterId: string;
  classLabel: string;
  subjectLabel: string;
  chapterLabel: string;
  chapterTitleBn: string;
};

export default function ExamBoard({
  classId,
  subjectId,
  chapterId,
  classLabel,
  subjectLabel,
  chapterLabel,
  chapterTitleBn,
}: ExamBoardProps) {
  const board = classId === "ssc" ? "ssc" : classId;

  const [exam, setExam] = useState<ExamSet | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [pool, setPool] = useState<PoolStats | null>(null);
  const [source, setSource] = useState<"cache" | "llm" | null>(null);
  const [generating, setGenerating] = useState(false);
  const [grading, setGrading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("idle");

  const [mcqAnswers, setMcqAnswers] = useState<Record<string, string[]>>({});
  const [mcqResults, setMcqResults] = useState<McqResult[] | null>(null);
  const [mcqTotals, setMcqTotals] = useState<{
    totalMarks: number;
    maxMarks: number;
  } | null>(null);

  const [creativeAnswers, setCreativeAnswers] = useState<Record<string, string>>(
    {},
  );
  const [creativeResults, setCreativeResults] = useState<CreativeResult[] | null>(
    null,
  );
  const [creativeTotals, setCreativeTotals] = useState<{
    totalMarks: number;
    maxMarks: number;
  } | null>(null);

  const statusLabel = useMemo(() => {
    if (generating) return "Please wait · প্রশ্ন তৈরি হচ্ছে…";
    if (grading) return "মূল্যায়ন হচ্ছে…";
    if (step === "mcq") return "ধাপ ১ · MCQ উত্তর দাও";
    if (step === "creative") return "ধাপ ২ · সৃজনশীল উত্তর দাও";
    if (step === "done") return "পরীক্ষা শেষ · ফলাফল দেখো";
    return "এখনো প্রশ্ন তৈরি হয়নি";
  }, [generating, grading, step]);

  function resetExamState(next: ExamSet) {
    setExam(next);
    setMcqAnswers({});
    setMcqResults(null);
    setMcqTotals(null);
    setCreativeAnswers({});
    setCreativeResults(null);
    setCreativeTotals(null);
    setError(null);
    setStep("mcq");
  }

  async function ensureSession(): Promise<string> {
    const stored = getStoredSessionId(board, subjectId, chapterId);
    if (stored) {
      setSessionId(stored);
      return stored;
    }
    const id = await createSession({
      board,
      subject: subjectId,
      chapter: chapterId,
    });
    storeSessionId(board, subjectId, chapterId, id);
    setSessionId(id);
    return id;
  }

  async function handleGenerate() {
    if (generating) return;
    setGenerating(true);
    setError(null);
    setStep("idle");
    try {
      const sid = await ensureSession();
      const result = await generateExam({
        board,
        subject: subjectId,
        chapter: chapterId,
        sessionId: sid,
      });
      if (result.session_id && result.session_id !== sid) {
        storeSessionId(board, subjectId, chapterId, result.session_id);
        setSessionId(result.session_id);
      }
      setPool(result.pool);
      setSource(result.source);
      resetExamState(result.exam);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "API থেকে প্রশ্ন আনা যায়নি। Backend চালু আছে তো?",
      );
    } finally {
      setGenerating(false);
    }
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

  async function submitMcq() {
    if (!exam || mcqResults || grading) return;
    setGrading(true);
    setError(null);
    try {
      const graded = await gradeMcqApi({
        questions: exam.mcq,
        answers: exam.mcq.map((q) => ({
          questionId: q.id,
          selectedIds: mcqAnswers[q.id] ?? [],
        })),
      });
      setMcqResults(graded.results);
      setMcqTotals({
        totalMarks: graded.totalMarks,
        maxMarks: graded.maxMarks,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "MCQ grade failed");
    } finally {
      setGrading(false);
    }
  }

  function goToCreative() {
    setStep("creative");
    window.requestAnimationFrame(() => {
      document
        .getElementById("creative-section")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  async function submitCreative() {
    if (!exam || creativeResults || grading) return;
    setGrading(true);
    setError(null);
    try {
      const graded = await gradeCreativeApi({
        questions: exam.creative,
        answers: exam.creative.map((q) => ({
          questionId: q.id,
          userAnswer: creativeAnswers[q.id] ?? "",
        })),
      });
      setCreativeResults(graded.results);
      setCreativeTotals({
        totalMarks: graded.totalMarks,
        maxMarks: graded.maxMarks,
      });
      setStep("done");
      if (sessionId && exam.id) {
        try {
          await markExamDone({ sessionId, setId: exam.id });
          setPool((prev) =>
            prev
              ? {
                  ...prev,
                  done: prev.done + 1,
                  in_use: Math.max(0, prev.in_use - 1),
                }
              : prev,
          );
        } catch {
          /* pool mark is best-effort */
        }
      }
      window.requestAnimationFrame(() => {
        document
          .getElementById("final-result")
          ?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Creative grade failed");
    } finally {
      setGrading(false);
    }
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
      marks: mcqTotals?.totalMarks ?? 0,
      maxMarks: mcqTotals?.maxMarks ?? mcqResults.length,
    };
  }, [mcqResults, mcqTotals]);

  const creativeScore = useMemo(() => {
    if (!creativeResults) return null;
    return {
      correct: creativeResults.filter((r) => r.verdict === "correct").length,
      partial: creativeResults.filter((r) => r.verdict === "partial").length,
      total: creativeResults.length,
      marks: creativeTotals?.totalMarks ?? 0,
      maxMarks: creativeTotals?.maxMarks ?? 10,
    };
  }, [creativeResults, creativeTotals]);

  const mcqColumns = useMemo(() => {
    if (!exam) return { left: [] as McqQuestion[], right: [] as McqQuestion[] };
    const mid = Math.ceil(exam.mcq.length / 2);
    return {
      left: exam.mcq.slice(0, mid),
      right: exam.mcq.slice(mid),
    };
  }, [exam]);

  function renderMcqItem(q: McqQuestion, index: number) {
    const selected = mcqAnswers[q.id] ?? [];
    const result = mcqResultFor(q.id);
    const graded = Boolean(result);
    return (
      <div
        key={q.id}
        className="animate-question-in border-b border-line/70 pb-4 last:border-b-0"
        style={{ animationDelay: `${index * 50}ms` }}
      >
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-sm font-bold text-ink">{index + 1}.</span>
          <span className="rounded-md bg-paper-deep px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-ink-soft">
            {q.kind === "single" ? "Single" : "Multiple"}
          </span>
          <span className="ml-auto text-[11px] text-ink-soft">1 নম্বর</span>
        </div>
        <p className="text-[15px] leading-relaxed text-ink">{q.prompt}</p>
        <ul className="mt-2.5 space-y-1.5">
          {q.options.map((opt) => {
            const checked = selected.includes(opt.id);
            const isCorrect = q.correctIds.includes(opt.id);
            let optionClass =
              "border-line/80 bg-white/60 hover:border-ink/35";
            if (!graded && checked) {
              optionClass = "border-ink bg-white";
            } else if (graded && isCorrect) {
              optionClass =
                "border-success/50 bg-mint text-success";
            } else if (graded && checked && !isCorrect) {
              optionClass =
                "border-red-300 bg-red-50 text-red-800";
            } else if (graded) {
              optionClass = "border-line/60 bg-white/40 opacity-70";
            }
            return (
              <li key={opt.id}>
                <label
                  className={`flex cursor-pointer items-start gap-2.5 rounded-md border px-2.5 py-2 text-sm transition ${optionClass} ${graded ? "cursor-default" : ""}`}
                >
                  <input
                    type={q.kind === "single" ? "radio" : "checkbox"}
                    name={q.id}
                    className="mt-0.5"
                    checked={checked}
                    disabled={graded}
                    onChange={() =>
                      q.kind === "single"
                        ? toggleSingle(q.id, opt.id)
                        : toggleMultiple(q.id, opt.id)
                    }
                  />
                  <span>
                    <span className="font-semibold">{opt.label}. </span>
                    {opt.text}
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  return (
    <div className="app-shell flex flex-1 flex-col">
      <header className="animate-board-in mx-auto flex w-full max-w-6xl items-end justify-between gap-4 px-4 pb-2 pt-8 sm:px-6">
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
          <div className="font-semibold text-ink">Session memory</div>
          <div className="max-w-[14rem] truncate">
            {sessionId ? sessionId.slice(0, 8) + "…" : "—"}
          </div>
          {pool ? (
            <div className="mt-1 text-[10px]">
              pool {pool.available} free · {pool.done} done
              {source ? ` · ${source}` : ""}
            </div>
          ) : (
            <div className="mt-1 max-w-[14rem] truncate text-[10px]">
              {apiBaseUrl()}
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 pb-10 pt-4 sm:px-6">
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
              onClick={() => void handleGenerate()}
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
            {error ? (
              <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                {error}
              </div>
            ) : null}

            {step === "idle" && !generating ? (
              <div className="flex min-h-64 flex-col items-center justify-center text-center">
                <p
                  className="text-xl text-ink sm:text-2xl"
                  style={{ fontFamily: "var(--font-display), serif" }}
                >
                  Ready when you are
                </p>
                <p className="mt-2 max-w-lg text-sm text-ink-soft">
                  Generate চাপলে backend API থেকে MCQ + সৃজনশীল আসবে। প্রথমে
                  MCQ Submit, তারপর সৃজনশীল।
                </p>
              </div>
            ) : null}

            {generating ? <GeneratingWait /> : null}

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

                {/* ===== MCQ SECTION (two-column sheet) ===== */}
                {(step === "mcq" || mcqResults) && (
                  <section aria-labelledby="mcq-heading">
                    <div className="flex flex-wrap items-end justify-between gap-2">
                      <div>
                        <h3
                          id="mcq-heading"
                          className="text-lg font-semibold text-ink"
                          style={{ fontFamily: "var(--font-display), serif" }}
                        >
                          MCQ
                        </h3>
                        <p className="mt-1 text-sm text-ink-soft">
                          দুই কলামের উত্তরপত্র · প্রতিটি প্রশ্ন ১ নম্বর
                        </p>
                      </div>
                      <p className="text-xs text-ink-soft">
                        মোট {exam.mcq.length} নম্বর
                      </p>
                    </div>

                    <div className="exam-sheet mt-4">
                      <div className="exam-sheet-col">
                        {mcqColumns.left.map((q, i) =>
                          renderMcqItem(q, i),
                        )}
                      </div>
                      <div className="exam-sheet-divider" aria-hidden />
                      <div className="exam-sheet-col">
                        {mcqColumns.right.map((q, i) =>
                          renderMcqItem(q, i + mcqColumns.left.length),
                        )}
                      </div>
                    </div>

                    {step === "mcq" && !mcqResults ? (
                      <button
                        type="button"
                        onClick={() => void submitMcq()}
                        disabled={grading}
                        className="mt-4 w-full rounded-xl bg-ink px-4 py-3 text-sm font-semibold text-white transition hover:bg-ink-soft disabled:opacity-70 sm:w-auto sm:min-w-48"
                      >
                        {grading ? "Grading…" : "Submit MCQ"}
                      </button>
                    ) : null}

                    {mcqResults && mcqScore ? (
                      <div className="mt-4 rounded-xl border border-line bg-white/90 px-4 py-4">
                        <p className="font-semibold text-ink">MCQ Result</p>
                        <p className="mt-1 text-sm text-ink-soft">
                          নম্বর {mcqScore.marks}/{mcqScore.maxMarks}
                          {" · "}সঠিক {mcqScore.correct}/{mcqScore.total}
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
                      মোট ১০ নম্বর · ক=১, খ=২, গ=৩, ঘ=৪ · সাদৃশ্য % দিয়ে নম্বর
                    </p>

                    <div className="mt-4 rounded-xl border border-dashed border-line bg-paper/80 px-4 py-4">
                      <p className="text-sm font-semibold text-ink">উদ্দীপক:</p>
                      <p className="mt-1 text-xs text-ink-soft">
                        উদ্দীপকটি পড়ে প্রশ্নগুলোর উত্তর দাও:
                      </p>
                      {exam.stimulus ? (
                        <p className="mt-4 text-[15px] leading-relaxed text-ink">
                          {exam.stimulus}
                        </p>
                      ) : (
                        <p className="mt-4 text-sm text-ink-soft">
                          উদ্দীপক লোড হয়নি
                        </p>
                      )}
                    </div>

                    <div className="mt-4 rounded-xl border border-line bg-white/80 px-4 py-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                        প্রশ্ন
                      </p>
                      <ol className="mt-3 space-y-3">
                        {exam.creative.map((q) => (
                          <li
                            key={q.id}
                            className="flex gap-3 text-base text-ink"
                          >
                            <span className="shrink-0 font-bold">
                              {partLabel(q.number)}.
                            </span>
                            <span className="flex-1">{q.prompt}</span>
                            <span className="shrink-0 text-xs text-ink-soft">
                              {creativePartMarks(q)} নম্বর
                            </span>
                          </li>
                        ))}
                      </ol>
                    </div>

                    <div className="mt-4 rounded-xl border border-line bg-white/80 px-4 py-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
                          তোমার উত্তর
                        </p>
                        <p className="text-[11px] text-ink-soft">
                          টাইপ বা মাইক · বাংলা ভয়েস
                        </p>
                      </div>
                      <div className="mt-3 space-y-4">
                        {exam.creative.map((q) => {
                          const result = creativeResults?.find(
                            (r) => r.questionId === q.id,
                          );
                          return (
                            <div key={q.id}>
                              <label
                                htmlFor={`cr-ans-${q.id}`}
                                className="flex items-center gap-2 text-sm font-bold text-ink"
                              >
                                <span>{partLabel(q.number)}.</span>
                                <span className="font-normal text-xs text-ink-soft">
                                  ({creativePartMarks(q)} নম্বর)
                                </span>
                              </label>
                              <VoiceAnswerInput
                                id={`cr-ans-${q.id}`}
                                rows={3}
                                value={creativeAnswers[q.id] ?? ""}
                                disabled={Boolean(creativeResults)}
                                placeholder={`${partLabel(q.number)} এর উত্তর লিখো বা মাইক চাপো…`}
                                onChange={(text) =>
                                  setCreativeAnswers((prev) => ({
                                    ...prev,
                                    [q.id]: text,
                                  }))
                                }
                              />
                              {result ? (
                                <div
                                  className={`mt-2 rounded-lg border px-3 py-2 text-sm ${VERDICT_STYLE[result.verdict]}`}
                                >
                                  <p className="font-semibold">
                                    {VERDICT_LABEL[result.verdict]}
                                    {" · "}
                                    সাদৃশ্য {result.similarity ?? 0}%
                                    {" · "}
                                    নম্বর {result.marksAwarded ?? 0}/
                                    {result.maxMarks ?? creativePartMarks(q)}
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
                        onClick={() => void submitCreative()}
                        disabled={grading}
                        className="mt-4 w-full rounded-xl bg-ink px-4 py-3 text-sm font-semibold text-white transition hover:bg-ink-soft disabled:opacity-70 sm:w-auto sm:min-w-48"
                      >
                        {grading ? "Grading…" : "Submit সৃজনশীল"}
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
                    <div className="mt-3 grid gap-3 sm:grid-cols-3">
                      <div className="rounded-lg border border-line bg-paper px-3 py-3 text-sm">
                        <p className="font-semibold text-ink">MCQ</p>
                        <p className="text-ink-soft">
                          {mcqScore.marks}/{mcqScore.maxMarks} নম্বর
                        </p>
                        <p className="mt-0.5 text-xs text-ink-soft">
                          সঠিক {mcqScore.correct}/{mcqScore.total}
                        </p>
                      </div>
                      <div className="rounded-lg border border-line bg-paper px-3 py-3 text-sm">
                        <p className="font-semibold text-ink">সৃজনশীল</p>
                        <p className="text-ink-soft">
                          {creativeScore.marks}/{creativeScore.maxMarks} নম্বর
                        </p>
                        <p className="mt-0.5 text-xs text-ink-soft">
                          {creativeScore.partial
                            ? `আংশিক ${creativeScore.partial}টি`
                            : "সাদৃশ্য ভিত্তিক নম্বর"}
                        </p>
                      </div>
                      <div className="rounded-lg border border-accent/30 bg-accent/5 px-3 py-3 text-sm">
                        <p className="font-semibold text-ink">মোট</p>
                        <p className="text-lg font-semibold text-accent">
                          {mcqScore.marks + creativeScore.marks}/
                          {mcqScore.maxMarks + creativeScore.maxMarks}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleGenerate()}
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
