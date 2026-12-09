import { FeedbackMessage } from "../../shared/components/FeedbackMessage";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Mail } from "lucide-react";
import { api } from "../../shared/api/client";
import { authErrorMessage } from "./auth-error";
import { ErrorText } from "../../shared/components/ErrorText";

export function ProfileEmailForm() {
  const [editing, setEditing] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (editing) input.current?.focus();
    else if (restoreFocus.current) {
      trigger.current?.focus();
      restoreFocus.current = false;
    }
  }, [editing]);

  const close = () => {
    restoreFocus.current = true;
    setEditing(false);
    setEmail("");
    setPassword("");
    setError(null);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const newEmail = email.trim();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await api("/auth/email/change/request", {
        method: "POST",
        body: JSON.stringify({ new_email: newEmail, current_password: password }),
      });
      close();
      setNotice(`Link potwierdzający został wysłany na ${newEmail}. Jest ważny przez 20 minut.`);
    } catch (err) {
      setError(authErrorMessage(err, { VALIDATION_ERROR: "Sprawdź format nowego adresu e-mail." }));
    } finally {
      setPassword("");
      setBusy(false);
    }
  };

  return (
    <div className="profile-email">
      <div className="auth-feedback" role="status" aria-live="polite" aria-atomic="true">
        {notice && <FeedbackMessage tone="success" className="profile-success" announce={false}>{notice}</FeedbackMessage>}
      </div>
      {editing ? (
        <form onSubmit={submit} aria-label="Zmiana adresu e-mail" aria-busy={busy}>
          <p>Adres zostanie zapisany po potwierdzeniu linku na nowej skrzynce.</p>
          <label>
            Nowy adres e-mail
            <input
              ref={input}
              value={email}
              inputMode="email"
              autoComplete="email"
              spellCheck={false}
              required
              maxLength={254}
              disabled={busy}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label>
            Aktualne hasło
            <input
              value={password}
              type="password"
              autoComplete="current-password"
              required
              maxLength={1024}
              disabled={busy}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error && <FeedbackMessage tone="error" className="profile-error"><ErrorText message={error} /></FeedbackMessage>}
          <div className="profile-actions">
            <button className="button button-primary" disabled={busy}>
              {busy ? "Wysyłanie…" : "Wyślij link potwierdzający"}
            </button>
            <button type="button" className="button button-secondary" onClick={close} disabled={busy}>
              Anuluj
            </button>
          </div>
        </form>
      ) : (
        <button
          ref={trigger}
          className="button button-secondary"
          onClick={() => { setNotice(null); setEditing(true); }}
        >
          <Mail size={16} aria-hidden="true" /> Zmień adres e-mail
        </button>
      )}
    </div>
  );
}
