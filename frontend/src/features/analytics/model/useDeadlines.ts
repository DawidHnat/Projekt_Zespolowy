import { useEffect, useState } from "react";
import { api, ApiError } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import {
  readAccountPreference,
  writeAccountPreference,
} from "../../../shared/api/account-preferences";
import type { DeadlineCase, DeadlineCaseList } from "../../../shared/api/generated/contracts";
import {
  DEFAULT_ALERT_PREFERENCES,
  deadlineErrorMessage,
  normalizeAlertPreferences,
  type AlertPreferences,
  type DeadlineState,
} from "./deadlines";

export type DeadlineFilters = {
  q: string;
  state: "active" | DeadlineState | "all";
  kind: "" | "inspection" | "insurance";
  urgency: "" | "overdue" | "today" | "urgent" | "soon" | "later";
  vehicleId: string;
  sort: "due_asc" | "due_desc" | "vehicle";
  page: number;
  pageSize: number;
};

export const DEFAULT_FILTERS: DeadlineFilters = {
  q: "", state: "active", kind: "", urgency: "", vehicleId: "", sort: "due_asc", page: 1, pageSize: 25,
};

export function deadlineQuery(filters: DeadlineFilters): string {
  const params = new URLSearchParams({
    state: filters.state, sort: filters.sort, page: String(filters.page), page_size: String(filters.pageSize),
  });
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.urgency) params.set("urgency", filters.urgency);
  if (filters.vehicleId) params.set("vehicle_id", filters.vehicleId);
  return params.toString();
}

/** Deadline cases for the current filters; a result is shown only for the query that produced it. */
export function useDeadlines(filters: DeadlineFilters) {
  const query = deadlineQuery(filters);
  const [result, setResult] = useState<{ query: string; data: DeadlineCaseList } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<DeadlineCaseList>(`/analytics/deadlines?${query}`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ query, data }); })
      .catch(failure => {
        if (!controller.signal.aborted)
          setError(withErrorReference("Nie można pobrać alertów terminów.", failure));
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [query, revision]);

  const run = async (key: string, action: () => Promise<unknown>, done: string, fallback: string) => {
    if (busy) return false;
    setBusy(key);
    setNotice(null);
    try {
      await action();
      setNotice({ tone: "success", text: done });
      return true;
    } catch (failure) {
      const code = failure instanceof ApiError ? failure.code : undefined;
      setNotice({ tone: "error", text: withErrorReference(deadlineErrorMessage(code, fallback), failure) });
      return false;
    } finally {
      setBusy("");
      // Every outcome is re-read: a refused change must not leave a guessed state on screen.
      setRevision(value => value + 1);
    }
  };

  const changeState = (item: DeadlineCase, state: DeadlineState, reason?: string) =>
    run(`state-${item.id}`, () => api(`/analytics/deadlines/${item.id}`, {
      method: "PATCH", body: JSON.stringify({ state, version: item.version, ...(reason ? { reason } : {}) }),
    }), {
      open: "Przywrócono alert do aktywnych.",
      todo: "Przeniesiono do „Do zrobienia”.",
      done: "Oznaczono jako wykonany. Informacja o terminie została zachowana.",
      closed: "Zamknięto alert z podanym powodem.",
    }[state], "Nie udało się zmienić stanu alertu. Alert pozostał bez zmian.");

  const toggleRead = (item: DeadlineCase) =>
    run(`read-${item.id}`, () => api(`/analytics/deadlines/${item.id}/receipt`, {
      method: "PATCH", body: JSON.stringify({ read: !item.read_at }),
    }), item.read_at ? "Oznaczono jako nieprzeczytany." : "Oznaczono jako przeczytany.",
    "Nie udało się zapisać odczytu.");

  /** Writes the same card field as the vehicle documents (SCRUM-57/58). */
  const changeDate = (item: DeadlineCase, value: string) => {
    const field = item.kind === "inspection" ? "inspection_due_on" : "insurance_due_on";
    return run(`date-${item.id}`, () => api(`/fleet/vehicles/${item.vehicle.id}/documents/dates`, {
      method: "PATCH", body: JSON.stringify({ [field]: value, card_version: item.vehicle.card_version }),
    }), "Zapisano nowy termin w kartotece pojazdu.",
    "Nie udało się zapisać terminu. Alert i poprzedni termin pozostały bez zmian.");
  };

  return {
    data: result?.query === query ? result.data : null,
    loading, error, busy, notice,
    refresh: () => setRevision(value => value + 1),
    changeState, toggleRead, changeDate,
  };
}

/** Personal tile settings of the alert centre, saved on the account. */
export function useAlertPreferences() {
  const [value, setValue] = useState<AlertPreferences>(DEFAULT_ALERT_PREFERENCES);
  const [version, setVersion] = useState<number | null>(null);
  const [error, setError] = useState("");
  // One save at a time: a second click with the same version would end in 409.
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    readAccountPreference<AlertPreferences>("alerts", controller.signal)
      .then(stored => {
        if (controller.signal.aborted) return;
        setVersion(stored.version);
        setValue(normalizeAlertPreferences(stored.value));
      })
      .catch(() => { if (!controller.signal.aborted) setVersion(null); });
    return () => controller.abort();
  }, []);
  const save = async (next: AlertPreferences) => {
    if (version === null || saving) return;
    const previous = value;
    setValue(next);
    setError("");
    setSaving(true);
    try {
      const saved = await writeAccountPreference("alerts", version, next);
      setVersion(saved.version);
    } catch (failure) {
      setValue(previous);
      setError(withErrorReference("Nie udało się zapisać ustawień kafelków. Spróbuj ponownie.", failure));
    } finally { setSaving(false); }
  };
  return { value, error, ready: version !== null, saving, save };
}
