/** Per-tab session memory (sessionStorage). New tab = new session. */

const keyFor = (board: string, subject: string, chapter: string) =>
  `exam_session:${board}|${subject}|${chapter}`;

export function getStoredSessionId(
  board: string,
  subject: string,
  chapter: string,
): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem(keyFor(board, subject, chapter));
}

export function storeSessionId(
  board: string,
  subject: string,
  chapter: string,
  sessionId: string,
): void {
  sessionStorage.setItem(keyFor(board, subject, chapter), sessionId);
}

export function clearStoredSessionId(
  board: string,
  subject: string,
  chapter: string,
): void {
  sessionStorage.removeItem(keyFor(board, subject, chapter));
}
