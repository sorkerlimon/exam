"use client";

import { useEffect, useState } from "react";

const STEPS = [
  { en: "Opening chapter pages", bn: "অধ্যায়ের পৃষ্ঠা খোলা হচ্ছে" },
  { en: "Checking question cache", bn: "ক্যাশ করা প্রশ্ন খোঁজা হচ্ছে" },
  { en: "Preparing MCQ & সৃজনশীল", bn: "MCQ ও সৃজনশীল সাজানো হচ্ছে" },
  { en: "Almost ready", bn: "প্রায় তৈরি…" },
];

export default function GeneratingWait() {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const id = window.setInterval(() => {
      setStep((s) => (s + 1) % STEPS.length);
    }, 2200);
    return () => window.clearInterval(id);
  }, []);

  const current = STEPS[step];

  return (
    <div className="flex min-h-72 flex-col items-center justify-center px-4 py-10 text-center">
      <div className="gen-orbit" aria-hidden>
        <span className="gen-orbit-dot" />
        <span className="gen-orbit-dot" />
        <span className="gen-orbit-dot" />
      </div>

      <p
        className="mt-8 text-2xl font-semibold text-ink"
        style={{ fontFamily: "var(--font-display), serif" }}
      >
        Please wait
      </p>
      <p className="mt-2 font-[family-name:var(--font-bengali)] text-base text-ink-soft">
        প্রশ্ন তৈরি হচ্ছে — একটু সময় লাগতে পারে
      </p>

      <div className="mt-6 w-full max-w-sm">
        <div className="gen-progress">
          <span className="gen-progress-bar" />
        </div>
        <p
          key={step}
          className="animate-question-in mt-4 text-sm font-medium text-ink"
        >
          {current.en}
        </p>
        <p className="mt-1 font-[family-name:var(--font-bengali)] text-xs text-ink-soft">
          {current.bn}
        </p>
      </div>

      <ul className="mt-8 flex gap-2" aria-hidden>
        {STEPS.map((_, i) => (
          <li
            key={i}
            className={`h-1.5 w-6 rounded-sm transition ${
              i === step ? "bg-accent" : "bg-line"
            }`}
          />
        ))}
      </ul>
    </div>
  );
}
