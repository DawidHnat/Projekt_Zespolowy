// The bounded correlation ID (SCRUM-114) is the only technical detail shown to the user.
const ID = /^[A-Za-z0-9._-]{8,64}$/;
const SUFFIX = / \(ID zgłoszenia: ([A-Za-z0-9._-]{8,64})\)$/;

export function appendReference(text: string, id: string | null): string {
  return id !== null && ID.test(id) && !SUFFIX.test(text) ? `${text} (ID zgłoszenia: ${id})` : text;
}

export function splitReference(message: string): { text: string; id: string | null } {
  const match = SUFFIX.exec(message);
  return match ? { text: message.slice(0, match.index), id: match[1] } : { text: message, id: null };
}

/** Own text of a screen plus the ID of a server failure; nothing else comes from the error. */
export function withErrorReference(text: string, error: unknown): string {
  if (!error || typeof error !== "object") return text;
  const { status, code, correlationId } = error as Record<string, unknown>;
  return typeof status === "number" && status >= 500 && code !== "SOURCE_UNAVAILABLE" && typeof correlationId === "string"
    ? appendReference(text, correlationId) : text;
}
