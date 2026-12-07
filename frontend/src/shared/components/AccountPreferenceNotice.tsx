import { FeedbackMessage } from "./FeedbackMessage";
import type { AccountPreference } from "../api/account-preferences";
import { ErrorText } from "./ErrorText";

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
  return (
    <div className="account-preference-notice">
      {loading && <p role="status">Pobieranie zapisanych ustawień: {title}…</p>}
      {saving && <p role="status">Zapisywanie ustawień {title} na koncie…</p>}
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
