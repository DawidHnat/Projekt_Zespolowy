import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, UserRound } from "lucide-react";
import { api } from "../../../shared/api/client";
import type { DriverList } from "../../../shared/api/generated/contracts";
import { ListPagination } from "../../../shared/components/ListPagination";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

export type DriverSelection = { id: string; name: string; inactive?: boolean };

/**
 * Searchable, paged choice of an active driver. The current selection stays visible even
 * when the person is inactive or on another page; it changes only on an explicit choice.
 */
export function DriverPicker({ label, selected, onSelect, disabled, emptyLabel = "Brak kierowcy", initiallyOpen = false }: {
  initiallyOpen?: boolean;
  label: string;
  selected: DriverSelection | null;
  onSelect: (value: DriverSelection | null) => void;
  disabled: boolean;
  emptyLabel?: string;
}) {
  const group = useId();
  const disclosure = useRef<HTMLDetailsElement>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setSize] = useState(10);
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<DriverList | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const timer = setTimeout(() => {
      api<DriverList>("/drivers/search", {
        method: "POST", signal: controller.signal,
        body: JSON.stringify({ q, active: true, page, page_size: pageSize }),
      })
        .then(result => { if (!controller.signal.aborted) setData(result); })
        .catch(err => {
          if (!controller.signal.aborted) {
            setData(null);
            setError(withErrorReference("Nie można pobrać kierowców.", err));
          }
        })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [open, q, page, pageSize, revision]);

  useEffect(() => {
    if (!initiallyOpen || !disclosure.current) return;
    disclosure.current.open = true;
    disclosure.current.querySelector<HTMLInputElement>("input[type=search]")?.focus();
  }, [initiallyOpen]);

  const close = () => {
    if (!disclosure.current) return;
    disclosure.current.open = false;
    disclosure.current.querySelector("summary")?.focus();
  };
  const choose = (value: DriverSelection | null) => { onSelect(value); close(); };
  const current = selected ? `${selected.name}${selected.inactive ? " (nieaktywny)" : ""}` : emptyLabel;

  return <fieldset className="rule-vehicle-picker vehicle-picker-compact driver-picker" disabled={disabled}>
    <legend>{label}</legend>
    <details ref={disclosure} onToggle={event => setOpen(event.currentTarget.open)} onKeyDown={event => {
      if (event.key === "Escape" && disclosure.current?.open) { event.stopPropagation(); close(); }
    }}>
      <summary role="button" aria-label={`${label}: ${current}`} aria-disabled={disabled}
        onClick={event => { if (disabled) event.preventDefault(); }}>
        <UserRound size={18} aria-hidden="true" /><span>{current}</span><ChevronDown size={16} aria-hidden="true" />
      </summary>
      <div className="vehicle-picker-options">
        <label>
          Szukaj kierowcy
          <input type="search" value={q} onChange={event => { setQ(event.target.value); setPage(1); }} />
        </label>
        <ul>
          <li><label>
            <input type="radio" name={group} checked={!selected} onChange={() => choose(null)} />
            <span>{emptyLabel}</span>
          </label></li>
          {selected && !data?.items.some(person => person.id === selected.id) && <li><label>
            <input type="radio" name={group} checked onChange={() => close()} />
            <span>{current} · obecny wybór</span>
          </label></li>}
          {!loading && !error && data?.items.map(person => <li key={person.id}><label>
            <input type="radio" name={group} checked={selected?.id === person.id}
              onChange={() => choose({ id: person.id, name: person.display_name })} />
            <span>{person.display_name}{person.identifier ? ` · ${person.identifier}` : ""}</span>
          </label></li>)}
        </ul>
        {loading ? <p role="status">Pobieranie kierowców…</p> : error ? <div role="alert">
          <p><ErrorText message={error} /></p>
          <button type="button" className="button button-secondary" onClick={() => setRevision(value => value + 1)}>
            Ponów listę kierowców
          </button>
        </div> : data && !data.items.length && <p>Brak pasujących aktywnych kierowców.</p>}
        {data && <ListPagination page={page} pageSize={pageSize} total={data.total} label={`${label} — strony`}
          loading={loading || disabled} onPage={setPage}
          onPageSize={size => { setSize(size); setPage(1); }} />}
      </div>
    </details>
  </fieldset>;
}
