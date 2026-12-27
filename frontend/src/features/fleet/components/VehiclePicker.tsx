import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useId, useRef, useState } from "react";
import { Car, ChevronDown, ChevronLeft, ChevronRight, Check } from "lucide-react";
import { vehicleLabel } from "../model/vehicle-label";
import { api } from "../../../shared/api/client";
import type { VehicleList } from "../../../shared/api/generated/contracts";
import { ListPagination } from "../../../shared/components/ListPagination";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

type Selection = { id: string; name: string };
export function VehiclePicker({
  selected,
  onSelect,
  disabled,
  legend = "Pojazd",
  searchLabel = "Szukaj pojazdu",
  paginationLabel = "Wybór pojazdu",
  compact = false,
  showPlate = false,
}: {
  selected: Selection | null;
  onSelect: (value: Selection) => void;
  disabled: boolean;
  legend?: string;
  searchLabel?: string;
  paginationLabel?: string;
  compact?: boolean;
  showPlate?: boolean;
}) {
  const group = useId();
  const disclosure = useRef<HTMLDetailsElement>(null);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setSize] = useState(10);
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<VehicleList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const timer = setTimeout(() => {
      const query = new URLSearchParams({
        q,
        page: String(page),
        page_size: String(pageSize),
      });
      api<VehicleList>(`/fleet/vehicles?${query}`, {
        signal: controller.signal,
      })
        .then((result) => {
          if (!controller.signal.aborted) setData(result);
        })
        .catch((err) => {
          if (!controller.signal.aborted) {
            setData(null);
            setError(withErrorReference("Nie można pobrać pojazdów.", err));
          }
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, page, pageSize, revision]);
  useEffect(() => {
    if (!compact) return;
    const close = (event: PointerEvent) => {
      if (disclosure.current && !disclosure.current.contains(event.target as Node))
        disclosure.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [compact]);
  const options = <>
      {!compact && <p>Wybrany: {selected?.name || "Wybierz pojazd z listy"}</p>}
      <label>
        {searchLabel}
        <input
          placeholder="Nazwa lub rejestracja…"
          autoComplete="off"
          type="search"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
      </label>
      {loading ? (
        <FeedbackMessage tone="info">Pobieranie pojazdów…</FeedbackMessage>
      ) : error ? (
        <FeedbackMessage tone="error">
          <p><ErrorText message={error} /></p>
          <button
            type="button"
            className="button button-secondary"
            onClick={() => setRevision((v) => v + 1)}
          >
            Ponów listę pojazdów
          </button>
        </FeedbackMessage>
      ) : (
        <>
          {!data?.items.length && <p>Brak pasujących pojazdów.</p>}
          <ul>
            {data?.items.map((vehicle) => (
              <li key={vehicle.id}>
                <label>
                  <input
                    type="radio"
                    name={group}
                    checked={selected?.id === vehicle.id}
                    onChange={() => {
                      const { primary, secondary } = vehicleLabel(vehicle);
                      onSelect({ id: vehicle.id, name: showPlate && secondary ? `${primary} · ${secondary}` : primary });
                      if (disclosure.current) {
                        disclosure.current.open = false;
                        disclosure.current.querySelector("summary")?.focus();
                      }
                    }}
                  />
                  {compact && <Car size={18} aria-hidden="true" />}
                  <span className="vehicle-option-identity">
                    <strong>{vehicleLabel(vehicle).primary}</strong>
                    {vehicleLabel(vehicle).secondary && <small>{compact ? "" : " · "}{vehicleLabel(vehicle).secondary}</small>}
                  </span>
                  {compact && selected?.id === vehicle.id && <Check size={17} aria-hidden="true" />}
                </label>
              </li>
            ))}
          </ul>
        </>
      )}
      {data && compact ? <nav className="vehicle-picker-pagination" aria-label={`Strony: ${paginationLabel}`}>
        <span aria-live="polite">{data.total ? (page - 1) * pageSize + 1 : 0}–{Math.min(page * pageSize, data.total)} z {data.total}</span>
        <button type="button" className="icon-button" aria-label={`Poprzednia strona: ${paginationLabel}`} disabled={loading || page <= 1} onClick={() => setPage(value => value - 1)}><ChevronLeft size={17} /></button>
        <button type="button" className="icon-button" aria-label={`Następna strona: ${paginationLabel}`} disabled={loading || page * pageSize >= data.total} onClick={() => setPage(value => value + 1)}><ChevronRight size={17} /></button>
      </nav> : data && (
        <ListPagination
          page={page}
          pageSize={pageSize}
          total={data.total}
          label={paginationLabel}
          loading={loading || disabled}
          onPage={setPage}
          onPageSize={(size) => {
            setSize(size);
            setPage(1);
          }}
        />
      )}
  </>;
  return <fieldset className={`rule-vehicle-picker${compact ? " vehicle-picker-compact" : ""}`} disabled={disabled}>
    <legend>{legend}</legend>
    {compact ? <details ref={disclosure} onKeyDown={event => {
      if (event.key === "Escape" && disclosure.current?.open) {
        event.preventDefault();
        event.stopPropagation();
        disclosure.current.open = false;
        disclosure.current.querySelector("summary")?.focus();
      }
    }}>
      <summary role="button" aria-label={`${legend}: ${selected?.name || "Wybierz pojazd"}`}
        aria-disabled={disabled} onClick={event => { if (disabled) event.preventDefault(); }}>
        <Car size={18} aria-hidden="true" /><span>{selected?.name || "Wybierz pojazd"}</span><ChevronDown size={16} aria-hidden="true" />
      </summary>
      <div className="vehicle-picker-options">{options}</div>
    </details> : options}
  </fieldset>;
}
