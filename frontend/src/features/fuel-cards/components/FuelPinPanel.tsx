import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../../../shared/api/client";
import type {
  FuelCard,
  FuelCardMutation,
  FuelPinReveal,
} from "../../../shared/api/generated/contracts";
import { ErrorText } from "../../../shared/components/ErrorText";
import { fuelError } from "../model/messages";

export function FuelPinPanel({
  card,
  enabled,
  onChanged,
}: {
  card: FuelCard;
  enabled: boolean;
  onChanged: () => void;
}) {
  const [revealed, setRevealed] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    const hide = () => {
      setRevealed(null);
      setInput("");
      request.current?.abort();
      setBusy(false);
    };
    const visibility = () => {
      if (document.visibilityState === "hidden") hide();
    };
    window.addEventListener("blur", hide);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("blur", hide);
      document.removeEventListener("visibilitychange", visibility);
      request.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (revealed === null) return;
    const timer = setTimeout(() => setRevealed(null), 20_000);
    return () => clearTimeout(timer);
  }, [revealed]);
  const reveal = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    setRevealed(null);
    const controller = new AbortController();
    request.current = controller;
    try {
      const result = await api<FuelPinReveal>(
        `/fuel-cards/${card.id}/pin/reveal`,
        { method: "POST", signal: controller.signal },
      );
      if (!controller.signal.aborted) setRevealed(result.pin);
    } catch (err) {
      if (!controller.signal.aborted)
        setError(fuelError(err, "Nie udało się ujawnić PIN-u."));
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  };
  const mutate = async (action: "set" | "clear", event?: FormEvent) => {
    event?.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setRevealed(null);
    const controller = new AbortController();
    request.current = controller;
    try {
      await api<FuelCardMutation>(`/fuel-cards/${card.id}/pin`, {
        method: action === "set" ? "PUT" : "DELETE",
        signal: controller.signal,
        body: JSON.stringify({
          version: card.version,
          request_id: crypto.randomUUID(),
          ...(action === "set" ? { pin: input } : {}),
        }),
      });
      if (!controller.signal.aborted) {
        setNotice(
          action === "set"
            ? "Zapisano PIN w bezpiecznym magazynie."
            : "Usunięto PIN.",
        );
        onChanged();
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(
          fuelError(
            err,
            "Nie potwierdzono operacji PIN. Pole wyczyszczono; odczytaj aktualny stan przed ponowieniem.",
          ),
        );
        onChanged();
      }
    } finally {
      setInput("");
      request.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  };
  return (
    <section className="fuel-pin" aria-label="Chroniony PIN">
      <h3>Chroniony PIN</h3>
      <p>
        {card.has_pin
          ? "PIN zapisany — domyślnie ukryty."
          : "Brak zapisanego PIN-u."}
      </p>
      {!enabled && (
        <p>
          Magazyn PIN wymaga konfiguracji przez operatora aplikacji. Rejestr
          kart pozostaje dostępny.
        </p>
      )}
      {error && (
        <p role="alert">
          <ErrorText message={error} />
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {revealed !== null ? (
        <div className="fuel-pin-revealed">
          <output aria-label="Ujawniony PIN">{revealed}</output>
          <button
            type="button"
            className="button button-secondary"
            onClick={() => setRevealed(null)}
          >
            Ukryj PIN
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="button button-secondary"
          disabled={busy || !card.has_pin || !enabled}
          onClick={() => void reveal()}
        >
          Pokaż PIN
        </button>
      )}
      <p>
        Ujawnienie jest zapisywane w audycie. Kod znika po 20 sekundach, ukryciu
        karty przeglądarki lub zamknięciu szczegółów. Nie jest automatycznie
        kopiowany.
      </p>
      <form
        onSubmit={(event) => void mutate("set", event)}
        aria-label="Ustaw PIN"
        autoComplete="off"
      >
        <label>
          Nowy PIN
          <input
            type="password"
            autoComplete="new-password"
            inputMode="numeric"
            minLength={
              card.operator.toUpperCase() === "MOL" ||
              card.operator.toUpperCase() === "ORLEN"
                ? 4
                : 1
            }
            maxLength={
              card.operator.toUpperCase() === "MOL" ||
              card.operator.toUpperCase() === "ORLEN"
                ? 4
                : 16
            }
            pattern="[0-9]+"
            required
            disabled={busy || !enabled}
            value={input}
            onChange={(event) => setInput(event.target.value)}
          />
        </label>
        <div className="fuel-actions">
          <button
            className="button button-secondary"
            disabled={busy || !enabled}
            type="submit"
          >
            Zapisz PIN
          </button>
          <button
            className="button button-secondary"
            disabled={busy || !card.has_pin}
            type="button"
            onClick={() => void mutate("clear")}
          >
            Usuń PIN
          </button>
        </div>
      </form>
    </section>
  );
}
