import type { AuditEventList } from "../../shared/api/generated/contracts";
import { ENTITY_LABELS, FIELD_LABELS, OPERATION_LABELS, formatActorLabel, formatAuditTimestamp, formatAuditValue } from "./audit-labels";
import "./audit.css";

type Event = AuditEventList["items"][number];
type Change = { before?: unknown; after?: unknown };

/** One presentation for the global journal and the history in a vehicle profile. */
export function AuditEventCard({ item, showVehicle = false }: { item: Event; showVehicle?: boolean }) {
  const entries = Object.entries((item.changes ?? {}) as Record<string, Change>);
  const outcome = item.outcome === "succeeded" ? "Zapisano" : item.outcome === "denied" ? "Odmowa" : "Błąd";
  return <li className="audit-event">
    <header className="audit-event-heading">
      <div><h3>{OPERATION_LABELS[item.operation] || item.operation}</h3>
        {showVehicle && item.vehicle && <p className="audit-vehicle">{item.vehicle.name}{item.vehicle.license_plate ? ` (${item.vehicle.license_plate})` : ""}</p>}
      </div>
      <span className="audit-outcome" data-outcome={item.outcome}>{outcome}</span>
    </header>
    <dl className="audit-meta">
      <div><dt>Data i godzina</dt><dd><time dateTime={item.occurred_at}>{formatAuditTimestamp(item.occurred_at)}</time></dd></div>
      <div><dt>Autor</dt><dd>{formatActorLabel(item.actor_type, item.actor)}</dd></div>
      <div><dt>Obiekt</dt><dd>{ENTITY_LABELS[item.entity_type] || item.entity_type}</dd></div>
    </dl>
    {entries.length > 0 && <div className="audit-changes" role="table" aria-label="Zmienione wartości">
      <div className="audit-change audit-change-head" role="row"><span role="columnheader">Pole</span><span role="columnheader">Przed zmianą</span><span role="columnheader">Po zmianie</span></div>
      {entries.map(([field, delta]) => <div className="audit-change" role="row" key={field}>
        <strong role="rowheader">{FIELD_LABELS[field] || field}</strong>
        <span role="cell"><small>Przed zmianą</small>{formatAuditValue(delta?.before)}</span>
        <span role="cell"><small>Po zmianie</small>{formatAuditValue(delta?.after)}</span>
      </div>)}
    </div>}
    <details className="audit-technical"><summary>Szczegóły techniczne</summary>
      <dl><div><dt>ID obiektu</dt><dd>{item.entity_id}</dd></div><div><dt>ID powiązania</dt><dd>{item.correlation_id || "brak"}</dd></div></dl>
    </details>
  </li>;
}
