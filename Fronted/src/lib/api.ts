import type {
  CreativeQuestion,
  CreativeResult,
  ExamSet,
  GradeTotals,
  McqQuestion,
  McqResult,
} from "@/data/demo-questions";

function resolveApiBase(): string {
  const env = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    // When opened via LAN IP, call API on the same host:8000 (not 127.0.0.1).
    if (host && host !== "localhost" && host !== "127.0.0.1") {
      return `http://${host}:8000`;
    }
  }
  return env || "http://127.0.0.1:8000";
}

export type PoolStats = {
  total: number;
  available: number;
  in_use: number;
  done: number;
};

export type GenerateExamParams = {
  board: string;
  subject: string;
  chapter: string;
  sessionId?: string | null;
  forceNew?: boolean;
  mcqCount?: number;
  creativeCount?: number;
};

export type ApiExamSet = ExamSet & {
  stimulus?: string | null;
  model?: string | null;
  scope?: Record<string, string | null>;
};

export type GenerateExamResult = {
  source: "cache" | "llm";
  session_id: string;
  pool: PoolStats;
  exam: ApiExamSet;
};

async function readError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    return JSON.stringify(data);
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

export async function createSession(params: {
  board: string;
  subject: string;
  chapter: string;
}): Promise<string> {
  const res = await fetch(`${resolveApiBase()}/api/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(await readError(res));
  const data = await res.json();
  return data.session_id as string;
}

export async function generateExam(
  params: GenerateExamParams,
): Promise<GenerateExamResult> {
  const res = await fetch(`${resolveApiBase()}/api/exam/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      board: params.board,
      subject: params.subject,
      chapter: params.chapter,
      session_id: params.sessionId || null,
      force_new: Boolean(params.forceNew),
      mcq_count: params.mcqCount ?? 4,
      creative_count: params.creativeCount ?? 4,
    }),
  });
  if (!res.ok) {
    throw new Error(await readError(res));
  }
  return res.json();
}

export async function markExamDone(params: {
  sessionId: string;
  setId: string;
}): Promise<void> {
  const res = await fetch(`${resolveApiBase()}/api/exam/done`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: params.sessionId,
      set_id: params.setId,
    }),
  });
  if (!res.ok) {
    throw new Error(await readError(res));
  }
}

export async function gradeMcq(payload: {
  questions: McqQuestion[];
  answers: { questionId: string; selectedIds: string[] }[];
}): Promise<{ results: McqResult[] } & GradeTotals> {
  const res = await fetch(`${resolveApiBase()}/api/exam/grade/mcq`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await readError(res));
  }
  const data = await res.json();
  return {
    results: data.results,
    totalMarks: data.totalMarks ?? 0,
    maxMarks: data.maxMarks ?? 0,
  };
}

export async function gradeCreative(payload: {
  questions: CreativeQuestion[];
  answers: { questionId: string; userAnswer: string }[];
}): Promise<{ results: CreativeResult[] } & GradeTotals> {
  const res = await fetch(`${resolveApiBase()}/api/exam/grade/creative`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await readError(res));
  }
  const data = await res.json();
  return {
    results: data.results,
    totalMarks: data.totalMarks ?? 0,
    maxMarks: data.maxMarks ?? 0,
  };
}

export function apiBaseUrl() {
  return resolveApiBase();
}
