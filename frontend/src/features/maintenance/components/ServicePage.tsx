import { useEffect, useRef, useState } from "react";
import { CarFront, Wrench } from "lucide-react";
import { browserPollingEnvironment, startPolling } from "../../../shared/api/polling";
import { api } from "../../../shared/api/client";
import type { OilService, OilServiceList } from "../../../shared/api/generated/contracts";
import { withErrorReference } from "../../../shared/api/error-reference";
import { ErrorText } from "../../../shared/components/ErrorText";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ListPagination } from "../../../shared/components/ListPagination";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { useAuth } from "../../auth/AuthProvider";
import { ServiceDialog } from "./ServiceDialog";
import "./service.css";

import { statusLabel, number, quantity, day, timestamp, warningLabel } from "./service-format";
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
      <p>Wymiana po osiągnięciu pierwszej granicy: kilometrów lub dni. Domyślnie 10 000 km albo 365 dni od faktycznej wymiany. Lista jest uporządkowana według pilności.</p>
      <div className="service-controls">
        <label>Szukaj pojazdu<input ref={searchInput} type="search" value={search} maxLength={100} onChange={e => setSearch(e.target.value)} /></label>
        <label>Stan serwisu<select value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}><option value="">Wszystkie</option>{Object.entries(statusLabel).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        <button className="button button-secondary" disabled={loading} onClick={() => setRevision(v => v + 1)}>Odśwież serwis</button>
      </div>
      {!canEdit && <p>Masz dostęp tylko do odczytu. Interwały i wymiany zapisuje administrator lub edytor.</p>}
      {saved && <p role="status">Zapisano dane serwisu.</p>}
      {loading && <p role="status">Pobieranie serwisu…</p>}
      {error && <p role="alert"><ErrorText message={error} /></p>}
      {data && (data.items.length ? <ul className="service-list" aria-label="Serwis pojazdów">{data.items.map(item => <li key={item.vehicle_id} data-status={item.status}>
        <div className="service-heading"><CarFront size={24} aria-hidden="true" /><h3>{item.name}{item.license_plate ? ` · ${item.license_plate}` : ""}</h3><span className="service-status" data-status={item.status}>{statusLabel[item.status]}</span></div>
        <p className="service-reading">Przebieg z API: <strong>{number(item.current_odometer_km)}{item.current_odometer_km === null ? "" : " km"}</strong> · {timestamp(item.observed_at)} (czas polski)</p>
        {item.odometer_warning && <p className="service-warning">{warningLabel[item.odometer_warning]}. Termin czasowy jest oceniany niezależnie.</p>}
        <dl className="service-metrics">
          <div><dt>Od wymiany / interwał</dt><dd>{number(item.used_km)} / {number(item.interval_km)} km</dd></div>
          <div><dt>Czas od wymiany / interwał</dt><dd>{number(item.used_days)} / {item.interval_days} dni</dd></div>
          <div><dt>Ostatnia wymiana</dt><dd>{day(item.last_service_day)}{item.last_service_odometer_km === null ? "" : ` · ${number(item.last_service_odometer_km)} km`}</dd></div>
          <div><dt>Kolejna granica</dt><dd>{day(item.next_service_day)} · {quantity(item.next_service_odometer_km, "km")}</dd></div>
          <div><dt>Pozostałe km / dni</dt><dd>{quantity(item.remaining_km, "km")} / {quantity(item.remaining_days, "dni")}</dd></div>
        </dl>
        {(item.remaining_km !== null && item.remaining_km < 0) && <p>{number(-item.remaining_km)} km po interwale.</p>}
        {(item.remaining_days !== null && item.remaining_days < 0) && <p>{-item.remaining_days} dni po terminie.</p>}
        <div className="service-actions">{(canEdit ? ["change", "interval", "history"] : ["history"]).map(mode => <button key={mode} className="button button-secondary" onClick={e => { opener.current = e.currentTarget; setSaved(false); setEditing({ item, mode: mode as "change" | "interval" | "history" }); }}>{mode === "change" ? "Potwierdź wymianę" : mode === "interval" ? "Ustaw interwał" : "Historia wymian"}</button>)}</div>
      </li>)}</ul> : <EmptyState icon={Wrench} title="Brak pojazdów w tym widoku" description="Zmień filtry lub dodaj pojazd do floty. Brak historii wymiany oznacza potrzebę konfiguracji." />)}
      {data && <ListPagination label="Serwis" page={page} pageSize={size} total={data.total} loading={loading} onPage={setPage} onPageSize={value => { setSize(value); setPage(1); }} />}
    </WidgetFrame>
    {editing && <ServiceDialog key={`${user?.id}:${editing.item.vehicle_id}:${editing.mode}`} {...editing} onClose={() => setEditing(null)} onSaved={() => { opener.current = searchInput.current; setEditing(null); setSaved(true); setRevision(v => v + 1); }} />}
  </div>;
}
