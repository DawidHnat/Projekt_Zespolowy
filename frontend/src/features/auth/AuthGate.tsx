import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { LockKeyhole, ArrowRight } from "lucide-react";
import { Brand } from "../../shared/components/Brand";
import { useDashboardPreferences } from "../../app/preferences";
import { useAuth } from "./AuthProvider";
import { PasswordResetForm } from "./PasswordResetForm";
import { EmailChangeConfirmation } from "./EmailChangeConfirmation";
import { activationTokenFromHash, emailTokenFromHash, resetTokenFromHash } from "./reset-model";
import { api } from "../../shared/api/client";
import { authErrorMessage } from "./auth-error";
import { ErrorText } from "../../shared/components/ErrorText";
import { FeedbackMessage } from "../../shared/components/FeedbackMessage";

export function AuthGate({ children }: { children: ReactNode }) {
  const auth = useAuth();
  useDashboardPreferences();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [forgot, setForgot] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const failure = useRef<HTMLDivElement>(null);
  const recoveryRequest = useRef<AbortController | null>(null);
  const [activated, setActivated] = useState(false);
  const [emailConfirmed, setEmailConfirmed] = useState(false);
  const [emailToken, setEmailToken] = useState(() => emailTokenFromHash(window.location.hash));
  const [activationToken, setActivationToken] = useState(() =>
    activationTokenFromHash(window.location.hash),
  );
  const [resetToken, setResetToken] = useState(() =>
    resetTokenFromHash(window.location.hash),
  );
  const currentError = error || (!forgot && !notice ? auth.error : null);
  useEffect(() => {
    if (notice) feedback.current?.scrollIntoView({ block: "nearest" });
    else if (currentError) failure.current?.scrollIntoView({ block: "nearest" });
  }, [notice, currentError]);
  useEffect(() => {
    const read = () => {
      recoveryRequest.current?.abort();
      setBusy(false);
      setNotice(null);
      setError(null);
      const nextEmailToken = emailTokenFromHash(window.location.hash);
      setResetToken(resetTokenFromHash(window.location.hash));
      setActivationToken(activationTokenFromHash(window.location.hash));
      setEmailToken(nextEmailToken);
      setActivated(false);
      setEmailConfirmed(false);
      if (nextEmailToken !== null) {
        setForgot(false);
        setNotice(null);
        setError(null);
      }
    };
    window.addEventListener("hashchange", read);
    return () => {
      recoveryRequest.current?.abort();
      window.removeEventListener("hashchange", read);
    };
  }, []);
  const leaveReset = () => {
    history.replaceState(
      null,
      "",
      window.location.pathname + window.location.search + "#dashboard",
    );
    setResetToken(null);
    setActivationToken(null);
  };
  if (activationToken !== null)
    return (
      <PasswordResetForm
        key={activationToken}
        activation
        token={activationToken}
        onCancel={leaveReset}
        onDone={() => {
          leaveReset();
          setForgot(false);
          setError(null);
          setNotice("Konto zostało aktywowane. Zaloguj się ustawionym hasłem.");
          setActivated(Boolean(auth.user));
        }}
      />
    );
  if (activated)
    return (
      <main className="login-page">
        <section className="login-card">
          <Brand />
          <h1>Konto zostało aktywowane</h1>
          <FeedbackMessage tone="success">Nowe konto ma już własne hasło.</FeedbackMessage>
          <button className="button button-primary" onClick={() => setActivated(false)}>
            Wróć do aplikacji
          </button>
        </section>
      </main>
    );
  if (resetToken !== null)
    return (
      <PasswordResetForm
        token={resetToken}
        onCancel={leaveReset}
        onDone={() => {
          leaveReset();
          setForgot(false);
          setError(null);
          setNotice("Hasło zostało zmienione. Zaloguj się nowym hasłem.");
        }}
      />
    );
  if (auth.user && (emailToken !== null || emailConfirmed)) {
    const clearEmailLink = () => {
      history.replaceState(
        history.state,
        "",
        window.location.pathname + window.location.search + "#profile",
      );
      setEmailToken(null);
    };
    return (
      <EmailChangeConfirmation
        key={emailToken ?? "confirmed"}
        token={emailToken}
        onConfirmed={() => {
          auth.credentialsChanged();
          clearEmailLink();
          setEmailConfirmed(true);
        }}
        onBack={() => {
          clearEmailLink();
          setEmailConfirmed(false);
        }}
      />
    );
  }
  if (auth.user) return children;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const controller = new AbortController();
    recoveryRequest.current = controller;
    try {
      if (forgot) {
        await api(
          "/auth/password/request",
          { method: "POST", body: JSON.stringify({ username }), signal: controller.signal },
          false,
        );
        if (controller.signal.aborted) return;
        setNotice(
          "Przyjęliśmy prośbę o zmianę hasła. Jeśli konto ma przypisany adres e-mail, sprawdź skrzynkę i folder spam.",
        );
      } else await auth.login(username, password);
    } catch (err) {
      if (controller.signal.aborted) return;
      setError(authErrorMessage(err, {
        VALIDATION_ERROR: forgot ? "Sprawdź wpisany login." : "Sprawdź login i hasło.",
      }));
    } finally {
      if (!controller.signal.aborted) {
        setPassword("");
        setBusy(false);
      }
    }
  };
  return (
    <main className="login-page login-page-composed">
      <div className="login-layout">
        <div className="login-intro">
          <Brand />
          <div className="login-intro-copy">
            <p className="login-eyebrow">Zarządzanie flotą, prościej</p>
            <h1>Twoja flota, pod kontrolą.</h1>
            <p>
              Ważne informacje o pojazdach i ich użytkowaniu — w jednym
              przejrzystym miejscu.
            </p>
          </div>
        </div>
        <section className="login-card">
          <span className="login-symbol">
            <LockKeyhole size={24} />
          </span>
          <p className="login-form-eyebrow">
            {forgot ? "Odzyskiwanie dostępu" : "Witamy z powrotem"}
          </p>
          <h2>
            {forgot
              ? "Nie pamiętasz hasła?"
              : emailToken !== null
                ? "Zaloguj się, aby potwierdzić e-mail"
                : "Zaloguj się"}
          </h2>
          <p className="login-form-description">
            {forgot
              ? "Podaj login swojego konta."
              : emailToken !== null
                ? "Użyj dotychczasowego loginu lub adresu e-mail."
                : "Zaloguj się za pomocą loginu lub adresu e-mail."}
          </p>
          {auth.loading ? (
            <p className="login-loading" role="status">Sprawdzanie sesji…</p>
          ) : (
            <form onSubmit={submit} aria-busy={busy}>
              <label>
                Login
                <input
                  autoComplete="username"
                  required
                  disabled={busy}
                  maxLength={forgot ? 100 : 254}
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    setNotice(null);
                    setError(null);
                  }}
                />
              </label>
              {!forgot && (
                <label>
                  Hasło
                  <input
                    type="password"
                    autoComplete="current-password"
                    required
                    disabled={busy}
                    maxLength={1024}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </label>
              )}
              {currentError && (
                <div ref={failure}>
                  <FeedbackMessage tone="error"><ErrorText message={currentError} /></FeedbackMessage>
                </div>
              )}
              <button className="button login-submit" disabled={busy} aria-describedby={notice ? "auth-feedback" : undefined}>
                {busy ? "Proszę czekać…" : forgot ? "Wyślij link" : "Zaloguj się"}
                <ArrowRight size={18} aria-hidden="true" />
              </button>
              <div id="auth-feedback" className="auth-feedback" ref={feedback} role="status" aria-live="polite" aria-atomic="true">
                {notice && <FeedbackMessage tone="success" announce={false}>{notice}</FeedbackMessage>}
              </div>
              <button
                type="button"
                className="logout-button"
                disabled={busy}
                onClick={() => {
                  setForgot(!forgot);
                  setError(null);
                  setNotice(null);
                  setPassword("");
                }}
              >
                {forgot ? "Wróć do logowania" : "Nie pamiętam hasła"}
              </button>
              {auth.error && !forgot && (
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={auth.retry}
                >
                  Sprawdź połączenie
                </button>
              )}
            </form>
          )}
          <small>Dostęp nadaje administrator zespołu.</small>
        </section>
      </div>
    </main>
  );
}
