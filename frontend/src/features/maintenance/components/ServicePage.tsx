import { useEffect, useRef, useState } from "react";
import { Check, History, RefreshCw, SlidersHorizontal, Wrench } from "lucide-react";
import { browserPollingEnvironment, startPolling } from "../../../shared/api/polling";
import { api } from "../../../shared/api/client";
import type { OilService, OilServiceList } from "../../../shared/api/generated/contracts";
import { withErrorReference } from "../../../shared/api/error-reference";
import { ErrorText } from "../../../shared/components/ErrorText";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ListPagination } from "../../../shared/components/ListPagination";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { useAuth } from "../../auth/AuthProvider";
import { vehicleLabel } from "../../fleet/model/vehicle-label";
import { ServiceDialog } from "./ServiceDialog";
import "./service.css";

import { statusLabel, number, quantity, day, timestamp, warningLabel } from "./service-format";
const actions = [
  { mode: "change", label: "Potwierdź wymianę", icon: Check },
  { mode: "interval", label: "Ustaw interwał", icon: SlidersHorizontal },
  { mode: "history", label: "Historia wymian", icon: History },
] as const;

export function ServicePage() {
  const { user } = useAuth();
  const canEdit = user?.role === "editor" || user?.role === "admin";
  const [data, setData] = useState<OilServiceList | null>(null);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [editing, setEditing] = useState<{ item: OilService; mode: "interval" | "change" | "history" } | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  useEffect(() => { const timer = setTimeout(() => { setQ(search.trim()); setPage(1); }, 250); return () => clearTimeout(timer); }, [search]);
  useEffect(() => { setData(null); }, [q, status, page, size, user?.id]);
  useEffect(() => {
    setError(null);
    const polling = startPolling(async signal => {
      setLoading(true); setError(null);
      const query = new URLSearchParams({ q, page: String(page), page_size: String(size) });
      if (status) query.set("status", status);
      try {
        const result = await api<OilServiceList>(`/maintenance/oil?${query}`, { signal });
        if (!signal.aborted) { setData(result); if (page > 1 && !result.items.length) setPage(1); }
      } catch (err) {
        if (!signal.aborted) setError(withErrorReference("Nie udało się pobrać serwisu. Ponów odczyt.", err));
        throw err;
      } finally { if (!signal.aborted) setLoading(false); }
    }, browserPollingEnvironment(), () => setLoading(false));
    return () => polling.dispose();
  }, [q, status, page, size, revision, user?.id]);
  useEffect(() => { if (!editing) opener.current?.isConnected && opener.current.focus(); }, [editing]);
  return <div className="service-page">
    <WidgetFrame title="Serwis olejowy" icon={Wrench}>
      <p className="service-note">O terminie decyduje pierwszy osiągnięty limit. Domyślnie to 10 000 km lub 365 dni od wymiany.</p>
      <div className="service-controls">
        <label>Szukaj pojazdu<input ref={searchInput} type="search" placeholder="Nazwa lub rejestracja" value={search} maxLength={100} onChange={e => setSearch(e.target.value)} /></label>
        <label>Stan serwisu<select value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}><option value="">Wszystkie</option>{Object.entries(statusLabel).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        <button className="button button-secondary" disabled={loading} onClick={() => setRevision(v => v + 1)}><RefreshCw size={15} aria-hidden="true" /> Odśwież serwis</button>
      </div>
      {!canEdit && <p>Masz dostęp tylko do odczytu. Interwały i wymiany zapisuje administrator lub edytor.</p>}
      {saved && <p role="status">Zapisano dane serwisu.</p>}
      {loading && <p role="status">Pobieranie serwisu…</p>}
      {error && <p role="alert"><ErrorText message={error} /></p>}
      {data && (data.items.length ? <ul className="service-list" aria-label="Serwis pojazdów">{data.items.map(item => {
        const label = vehicleLabel(item);
        return <li key={item.vehicle_id} data-status={item.status}>
          <div className="service-identity">
            <h3>{label.primary}</h3>
            {label.secondary && <span>{label.secondary}</span>}
            <span className="service-status" data-status={item.status}>{statusLabel[item.status]}</span>
          </div>
          <dl className="service-metrics">
            <div><dt>Ostatnia wymiana</dt>
              <dd>{day(item.last_service_day)}</dd>
              {item.last_service_odometer_km !== null && <dd>{quantity(item.last_service_odometer_km, "km")}</dd>}
            </div>
            <div><dt>Następna wymiana</dt>
              <dd>{item.next_service_day ? day(item.next_service_day) : "Brak terminu"}</dd>
              {item.next_service_odometer_km !== null && <dd>{quantity(item.next_service_odometer_km, "km")}</dd>}
            </div>
            <div><dt>Do wymiany</dt>
              <dd>{item.remaining_days !== null && item.remaining_days < 0
                ? `${-item.remaining_days} dni po terminie` : quantity(item.remaining_days, "dni")}</dd>
              <dd>{item.remaining_km !== null && item.remaining_km < 0
                ? `${number(-item.remaining_km)} km po interwale` : quantity(item.remaining_km, "km")}</dd>
            </div>
          </dl>
          <div className="service-actions">
            {actions.map(({ mode, label, icon: Icon }) => (canEdit || mode === "history") &&
              <button key={mode} type="button" className="button button-secondary" aria-label={label} title={label}
                onClick={event => {
                  opener.current = event.currentTarget;
                  setSaved(false);
                  setEditing({ item, mode });
                }}>
                <Icon size={16} aria-hidden="true" />
                {mode === "change" ? label : null}
              </button>)}
          </div>
          <details className="service-details">
            <summary>
              Przebieg i interwał
              {item.current_odometer_km != null && <> · {quantity(item.current_odometer_km, "km")}</>}
              {item.odometer_warning && <span className="service-warning"> · {warningLabel[item.odometer_warning]}</span>}
            </summary>
            <p>Przebieg z API · {timestamp(item.observed_at)} (czas polski)</p>
            <p>Od wymiany / interwał · {number(item.used_km)} / {number(item.interval_km)} km
              {" · "}{number(item.used_days)} / {item.interval_days} dni</p>
            {item.odometer_warning && <p>Termin czasowy jest oceniany niezależnie.</p>}
          </details>
        </li>;
      })}</ul> : <EmptyState icon={Wrench} title="Brak pojazdów w tym widoku" description="Zmień filtry lub dodaj pojazd do floty. Brak historii wymiany oznacza potrzebę konfiguracji." />)}
      {data && <ListPagination label="Serwis" page={page} pageSize={size} total={data.total} loading={loading} onPage={setPage} onPageSize={value => { setSize(value); setPage(1); }} />}
    </WidgetFrame>
    {editing && <ServiceDialog key={`${user?.id}:${editing.item.vehicle_id}:${editing.mode}`} {...editing} onClose={() => setEditing(null)} onSaved={() => { opener.current = searchInput.current; setEditing(null); setSaved(true); setRevision(v => v + 1); }} />}
  </div>;
}
