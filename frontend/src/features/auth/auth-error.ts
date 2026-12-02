import { ApiError } from "../../shared/api/client.ts";

export const CONNECTION_ERROR =
  "Nie można połączyć się z serwerem Fleet-Flow. Sprawdź połączenie i spróbuj ponownie.";

/** Server messages stay; a browser network failure is never shown in its raw form. */
export function authErrorMessage(error: unknown, messages: Record<string, string> = {}): string {
  if (!(error instanceof ApiError)) return CONNECTION_ERROR;
  return Object.hasOwn(messages, error.code) ? messages[error.code] : error.message;
}
