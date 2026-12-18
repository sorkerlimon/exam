import { Suspense } from "react";
import ExamPageClient from "@/components/ExamPageClient";

export default function ExamPage() {
  return (
    <Suspense
      fallback={
        <div className="app-shell flex flex-1 items-center justify-center text-ink-soft">
          Loading board…
        </div>
      }
    >
      <ExamPageClient />
    </Suspense>
  );
}
