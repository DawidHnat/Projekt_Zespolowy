import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, LoaderCircle } from "lucide-react";
import type { AccountPreference } from "../api/account-preferences";
import { ErrorText } from "./ErrorText";
import { FeedbackMessage } from "./FeedbackMessage";

type Props<T> = {
  title: string;
  loading: boolean;
  error: string | null;
  saving?: boolean;
  migrationAvailable: boolean;
  conflict: AccountPreference<T> | null;
  onImport?: () => void;
  onRetry?: () => void;
  onReload: () => void;
  onOverwrite: () => void;
};

export function AccountPreferenceNotice<T>({
  title,
  loading,
  error,
  saving = false,
  migrationAvailable,
  conflict,
  onImport,
  onRetry,
  onReload,
  onOverwrite,
}: Props<T>) {
  const [saved, setSaved] = useState(false);
  const wasSaving = useRef(false);
  useEffect(() => {
    if (saving || loading || error || conflict) {
      setSaved(false);
      wasSaving.current = saving;
      return;
    }
    if (wasSaving.current) {
      wasSaving.current = false;
      setSaved(true);
      const timeout = window.setTimeout(() => setSaved(false), 2500);
      return () => window.clearTimeout(timeout);
    }
  }, [saving, loading, error, conflict]);
  const completed = saved && !saving && !loading && !error && !conflict;
  return (
    <div className="account-preference-notice">
      {(loading || saving || completed) && createPortal(
        <div className="preference-progress" data-completed={completed || undefined} role="status" aria-live="polite">
          <span className="preference-progress-icon">{completed ? <Check size={20} aria-hidden="true" /> : <LoaderCircle size={20} aria-hidden="true" />}</span>
          <span><strong>{completed ? "Ustawienia zapisane" : saving ? "Zapisywanie ustawień…" : "Wczytywanie ustawień…"}</strong>
            <span>{title} · {completed ? "Zmiany są już na Twoim koncie." : saving ? "Zachowujemy zmiany na Twoim koncie." : "Pobieramy Twój zapisany układ."}</span>
          </span>
        </div>, document.body
      )}
      {error && (
        <FeedbackMessage tone="error">
          <p><ErrorText message={error} /></p>
          {onRetry && !conflict && (
            <button className="button button-secondary" type="button" onClick={onRetry} disabled={saving}>
              Ponów zapis
            </button>
          )}
        </FeedbackMessage>
      )}
      {migrationAvailable && (
        <section aria-label={`Migracja ustawień: ${title}`}>
          <p>
            Znaleziono stare ustawienia {title} z tej przeglądarki. Możesz
            zaimportować je jednorazowo; istniejące ustawienia konta nie zostaną
            nadpisane.
          </p>
          {onImport && (
            <button type="button" onClick={onImport} disabled={saving || loading}>
              Importuj stare ustawienia
            </button>
          )}
        </section>
      )}
      {conflict && (
        <FeedbackMessage tone="error">
          <p>
            Ustawienia {title} zmieniły się na innym urządzeniu. Twoje zmiany
            są zachowane; wybierz, czy wczytać wersję {conflict.version}, czy
            zapisać swoje zmiany na jej podstawie.
          </p>
          <button className="button button-secondary" type="button" onClick={onReload} disabled={saving}>
            Wczytaj wersję z konta
          </button>
          <button className="button button-secondary" type="button" onClick={onOverwrite} disabled={saving}>
            Zapisz moje zmiany
          </button>
        </FeedbackMessage>
      )}
    </div>
  );
}
