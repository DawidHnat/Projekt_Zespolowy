import { useEffect, useRef, useState, type FormEvent } from "react";
import type {
  FuelCard,
  FuelCardMutation,
} from "../../../shared/api/generated/contracts";
import { api, ApiError } from "../../../shared/api/client";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ErrorText } from "../../../shared/components/ErrorText";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { fuelError } from "../model/messages";
import { kindLabels, statusLabels } from "../model/card-display";

type Fields = Pick<
  FuelCard,
  | "identifier"
  | "name"
  | "operator"
  | "last_four"
  | "status"
  | "kind"
  | "expires_on"
  | "vehicle_id"
  | "archived"
>;
export function FuelCardForm({
  initial,
  onSaved,
  onCancel,
  onBusy,
}: {
  initial: FuelCard | null;
  onSaved: () => void;
  onCancel: () => void;
  onBusy?: (busy: boolean) => void;
}) {
  const [base, setBase] = useState(initial);
  const [fields, setFields] = useState<Fields>(
    initial
      ? {
          identifier: initial.identifier,
          name: initial.name,
          operator: initial.operator,
          last_four: initial.last_four,
          status: initial.status,
          kind: initial.kind,
          expires_on: initial.expires_on,
          vehicle_id: initial.vehicle_id,
          archived: initial.archived,
        }
      : {
          identifier: "",
          name: "Karta paliwowa",
          operator: "MOL",
          last_four: null,
          status: "active",
          kind: "vehicle",
          expires_on: null,
          vehicle_id: null,
          archived: false,
        },
  );
  const [selected, setSelected] = useState(
    initial?.vehicle_id
      ? {
          id: initial.vehicle_id,
          name: initial.vehicle_name || "Przypisany pojazd",
        }
      : null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState(false);
  const pending = useRef<{ content: string; id: string } | null>(null);
  const active = useRef(true);
  const controller = useRef<AbortController | null>(null);
  // The dialog unmounts on account changes; abort both reads and writes.
  const formRef = useRef<HTMLFormElement>(null);
  useEffect(() => {
    onBusy?.(busy);
    return () => onBusy?.(false);
  }, [busy, onBusy]);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      controller.current?.abort();
    };
  }, []);
  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setFields((previous) => ({ ...previous, [key]: value }));
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || controller.current || conflict) return;
    const content = JSON.stringify({
      ...fields,
      ...(base ? { version: base.version } : {}),
    });
    if (pending.current?.content !== content)
      pending.current = { content, id: crypto.randomUUID() };
    const attempt = new AbortController();
    controller.current = attempt;
    setBusy(true);
    setError(null);
    try {
      await api<FuelCardMutation>(
        base ? `/fuel-cards/${base.id}` : "/fuel-cards",
        {
          method: base ? "PUT" : "POST",
          signal: attempt.signal,
          body: JSON.stringify({
            ...JSON.parse(content),
            request_id: pending.current.id,
          }),
        },
      );
      if (!attempt.signal.aborted) onSaved();
    } catch (err) {
      if (!attempt.signal.aborted) {
        setConflict(
          err instanceof ApiError && err.code === "CARD_VERSION_CONFLICT",
        );
        setError(
          fuelError(
            err,
            "Nie potwierdzono zapisu karty. Wprowadzone dane pozostały; ponów zapis.",
          ),
        );
      }
    } finally {
      controller.current = null;
      if (!attempt.signal.aborted && active.current) setBusy(false);
    }
  };
  const reload = async () => {
    if (!base || busy) return;
    setBusy(true);
    const attempt = new AbortController();
    controller.current = attempt;
    try {
      const item = await api<FuelCard>(`/fuel-cards/${base.id}`, {
        signal: attempt.signal,
      });
      if (!attempt.signal.aborted) {
        setBase(item);
        setConflict(false);
        setError(null);
        setNotice(true);
        pending.current = null;
      }
    } catch (err) {
      if (!attempt.signal.aborted)
        setError(fuelError(err, "Nie odczytano aktualnej karty."));
    } finally {
      controller.current = null;
      if (!attempt.signal.aborted) setBusy(false);
    }
  };
  return (
    <form
      ref={formRef}
      aria-label={initial ? "Edycja karty paliwowej" : "Nowa karta paliwowa"}
      className="fuel-form"
      onSubmit={submit}
    >
      {base && (
        <p>
          Aktualny zapis: {base.name} · {base.operator} · identyfikator{" "}
          {base.identifier} · końcówka {base.last_four ?? "brak"} ·{" "}
          {statusLabels[base.status as keyof typeof statusLabels]} ·{" "}
          {kindLabels[base.kind as keyof typeof kindLabels]} · ważność{" "}
          {base.expires_on ?? "brak"} · pojazd {base.vehicle_name ?? "brak"} ·{" "}
          {base.archived ? "archiwum" : "bieżąca"}.
        </p>
      )}
      {notice && (
        <p role="status">
          Wczytano aktualny zapis powyżej. Sprawdź różnice — pola szkicu
          pozostały.
        </p>
      )}
      {error && (
        <p role="alert">
          <ErrorText message={error} />
        </p>
      )}
      <label>
        Nazwa
        <input
          autoFocus
          required
          maxLength={200}
          value={fields.name}
          disabled={busy}
          onChange={(e) => set("name", e.target.value)}
        />
      </label>
      <label>
        Wewnętrzny identyfikator
        <input
          required
          maxLength={100}
          value={fields.identifier}
          disabled={busy}
          onChange={(e) => set("identifier", e.target.value)}
        />
      </label>
      <label>
        Operator karty
        <input
          required
          list="fuel-known-operators"
          maxLength={80}
          value={fields.operator}
          disabled={busy}
          onChange={(e) => set("operator", e.target.value)}
        />
        <datalist id="fuel-known-operators">
          <option value="MOL" />
          <option value="ORLEN" />
        </datalist>
      </label>
      <label>
        Ostatnie cztery cyfry
        <input
          inputMode="numeric"
          pattern="[0-9]{4}"
          maxLength={4}
          value={fields.last_four ?? ""}
          disabled={busy}
          onChange={(e) => set("last_four", e.target.value || null)}
        />
      </label>
      <label>
        Status karty
        <select
          aria-label="Status karty"
          value={fields.status}
          disabled={busy}
          onChange={(e) => set("status", e.target.value as Fields["status"])}
        >
          {Object.entries(statusLabels).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Rodzaj karty
        <select
          aria-label="Rodzaj karty"
          value={fields.kind}
          disabled={busy}
          onChange={(e) => {
            setFields((previous) => ({
              ...previous,
              kind: e.target.value as Fields["kind"],
              vehicle_id: null,
            }));
            setSelected(null);
          }}
        >
          {Object.entries(kindLabels).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div>
        <span>Data ważności</span>
        <DatePicker
          label="Data ważności karty"
          value={fields.expires_on ?? ""}
          onChange={(value) => set("expires_on", value || null)}
          minDate="1900-01-01"
          allowClear
          disabled={busy}
        />
      </div>
      {fields.kind === "vehicle" && !fields.archived && (
        <>
          <VehiclePicker
            selected={selected}
            onSelect={(value) => {
              setSelected(value);
              set("vehicle_id", value.id);
            }}
            disabled={busy}
            legend="Pojazd karty"
            paginationLabel="Wybór pojazdu karty"
          />
          <button
            type="button"
            className="button button-secondary"
            disabled={busy || !fields.vehicle_id}
            onClick={() => {
              setSelected(null);
              set("vehicle_id", null);
            }}
          >
            Odepnij pojazd
          </button>
        </>
      )}
      {initial && (
        <label className="fuel-check">
          <input
            type="checkbox"
            checked={fields.archived}
            disabled={busy}
            onChange={(e) => {
              setFields((previous) => ({
                ...previous,
                archived: e.target.checked,
                vehicle_id: null,
              }));
              setSelected(null);
            }}
          />
          Archiwum — kończy aktualne przypisanie, zachowuje historię
        </label>
      )}
      <p>
        Wprowadzaj tylko ostatnie cztery cyfry. PIN administrator ustawia osobno
        w szczegółach karty; pełne numery, CVV i hasła portali nie są
        zapisywane.
      </p>
      {conflict && (
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => void reload()}
        >
          Odczytaj kartę i zachowaj szkic
        </button>
      )}
      <div className="fuel-actions">
        <button
          className="button button-primary"
          disabled={busy || conflict}
          type="submit"
        >
          {busy ? "Zapisywanie…" : "Zapisz kartę"}
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={onCancel}
        >
          Anuluj
        </button>
      </div>
    </form>
  );
}
