import { FeedbackMessage } from "../../shared/components/FeedbackMessage";
import { useState, type FormEvent } from "react";
import { LockKeyhole } from "lucide-react";
import { api } from "../../shared/api/client";
import { authErrorMessage } from "./auth-error";
import { newPasswordValidation } from "./profile-model";
import { Brand } from "../../shared/components/Brand";
import { validResetToken } from "./reset-model";
import { useAuth } from "./AuthProvider";
import { ErrorText } from "../../shared/components/ErrorText";

export function PasswordResetForm({
  token,
  onDone,
  onCancel,
  activation = false,
}: {
  token: string;
  onDone: () => void;
  onCancel: () => void;
  activation?: boolean;
}) {
  const auth = useAuth();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valid = validResetToken(token);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const validation = newPasswordValidation(password, confirm);
    if (validation) {
      setError(validation);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api(
        activation ? "/auth/activation/confirm" : "/auth/password/confirm",
        { method: "POST", body: JSON.stringify({ token, password }) },
        false,
      );
      if (!activation) auth.clearSession();
      onDone();
    } catch (e) {
      setError(authErrorMessage(e, { VALIDATION_ERROR: "Sprawdź hasło i spróbuj ponownie." }));
    } finally {
      setPassword("");
      setConfirm("");
      setBusy(false);
    }
  };
  return (
    <main className="login-page">
      <section className="login-card">
        <Brand />
        <span className="login-symbol">
          <LockKeyhole size={28} />
        </span>
        <h1>{activation ? "Aktywuj konto" : "Ustaw nowe hasło."}</h1>
        <p>Link działa jeden raz i jest ważny przez {activation ? "24 godziny" : "20 minut"}.</p>
        {valid ? (
          <form onSubmit={submit}>
            <label>
              Nowe hasło
              <input
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                maxLength={1024}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <label>
              Powtórz hasło
              <input
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                maxLength={1024}
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
              />
            </label>
            <small>
              {activation
                ? "Ustaw hasło składające się z co najmniej 12 znaków."
                : "Co najmniej 12 znaków. Po zmianie wszystkie wcześniejsze sesje wygasną."}
            </small>
            {error && (
              <FeedbackMessage tone="error" className="form-error">
                <ErrorText message={error} />
              </FeedbackMessage>
            )}
            <button className="button button-primary" disabled={busy}>
              {busy ? "Zapisywanie…" : activation ? "Aktywuj konto" : "Zapisz nowe hasło"}
            </button>
          </form>
        ) : (
          <FeedbackMessage tone="error">
            {activation
              ? "Ten link jest niepoprawny. Poproś administratora o nowe zaproszenie."
              : "Ten link jest niepoprawny. Poproś o nowy na ekranie logowania."}
          </FeedbackMessage>
        )}
        <button className="button button-secondary" onClick={onCancel}>
          Wróć
        </button>
      </section>
    </main>
  );
}
