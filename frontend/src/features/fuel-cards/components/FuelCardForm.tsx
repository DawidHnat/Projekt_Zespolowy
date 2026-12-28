import { useEffect, useRef, useState, type FormEvent } from "react";
import type {
  FuelCard,
  FuelCardMutation,
} from "../../../shared/api/generated/contracts";
import { api, ApiError } from "../../../shared/api/client";
import { DatePicker } from "../../../shared/components/DatePicker";
import { ErrorText } from "../../../shared/components/ErrorText";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { fuelDay, fuelError } from "../model/messages";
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
          name: [
            initial.vehicle_name || "Przypisany pojazd",
            initial.license_plate,
          ]
            .filter(Boolean)
            .join(" · "),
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
  useEffect(() => {
    if (error || notice)
      formRef.current?.querySelector(".fuel-fields")?.scrollTo(0, 0);
  }, [error, notice]);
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
      <div className="fuel-fields">
        {notice && base && (
          <div className="fuel-current">
            <p role="status">
              Aktualna wersja karty. Sprawdź różnice przed zapisaniem szkicu.
            </p>
            <strong>
              {base.name} · {base.identifier}
            </strong>
            <p>
              {base.operator} · {base.last_four ?? "Brak końcówki"} ·{" "}
              {statusLabels[base.status as keyof typeof statusLabels]}
              {" · "}
              {kindLabels[base.kind as keyof typeof kindLabels]} ·{" "}
              {fuelDay(base.expires_on)}
            </p>
            <p>
              {base.vehicle_name ?? "Brak przypisania"} ·{" "}
              {base.archived ? "Archiwum" : "Bieżąca"}
            </p>
          </div>
        )}
        {error && (
          <p role="alert">
            <ErrorText message={error} />
          </p>
        )}
        <h3>Dane karty</h3>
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
        <h3>Status i przypisanie</h3>
        <div className="fuel-attributes">
          <label>
            Status karty
            <select
              aria-label="Status karty"
              value={fields.status}
              disabled={busy}
              onChange={(e) =>
                set("status", e.target.value as Fields["status"])
              }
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
        </div>
        {fields.kind === "vehicle" && !fields.archived && (
          <div
            className="fuel-assignment"
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                event.target instanceof HTMLInputElement
              )
                event.preventDefault();
            }}
          >
            <VehiclePicker
              compact
              showPlate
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
          </div>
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
            <span>
              Archiwum <small>Zakończy przypisanie i zachowa historię.</small>
            </span>
          </label>
        )}
        <p className="fuel-help">
          Podaj tylko ostatnie cztery cyfry. PIN ustawia administrator w
          szczegółach karty.
        </p>
      </div>
      <div className="fuel-actions fuel-form-footer">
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
