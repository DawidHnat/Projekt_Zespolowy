import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { Activity, ArrowRight, CalendarClock } from "lucide-react";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { useAlerts } from "../model/useAlerts";
import { ErrorText } from "../../../shared/components/ErrorText";
import { useFleet } from "../../fleet/model/FleetProvider";
import { vehicleLabel } from "../../fleet/model/vehicle-label";
import { displayDay, dueText, KIND_LABELS } from "../model/deadlines";
import { DEFAULT_FILTERS, useDeadlines } from "../model/useDeadlines";

export function ActivityWidget() {
  const fleet = useFleet();
  const deadlines = useDeadlines({ ...DEFAULT_FILTERS, pageSize: 10 });
  const { data } = deadlines;
  const alerts = useAlerts("unread", 1, 10);
  return <WidgetFrame title="Alerty i aktywność" icon={Activity} className="activity-widget">
    <div className="activity-content" tabIndex={0} role="region" aria-label="Terminy i przekroczenia">
      <h3>Terminy OC i badań {data && <span>Otwarte · {data.total}</span>}</h3>
      {deadlines.error && <FeedbackMessage tone="error">
        <ErrorText message={deadlines.error} />
        <button className="button button-secondary" onClick={deadlines.refresh}>Ponów odczyt terminów</button>
      </FeedbackMessage>}
      {deadlines.loading && !data && <FeedbackMessage tone="info">Pobieranie terminów…</FeedbackMessage>}
      {data && (data.total ? <ul aria-label="Najpilniejsze terminy">
        {data.items.map(item => {
          const label = vehicleLabel(item.vehicle);
          return <li key={item.id}>
            <button type="button" className={`activity-case deadline-${item.urgency}`}
              onClick={() => fleet.inspect(item.vehicle.id, "service")}>
              <CalendarClock size={17} aria-hidden="true" />
              <span>
                <strong>{label.primary}{label.secondary && ` · ${label.secondary}`}</strong>
                <small>{KIND_LABELS[item.kind]} · {displayDay(item.due_on)}</small>
              </span>
              <b>{dueText(item.days_left)}</b>
            </button>
          </li>;
        })}
      </ul> : <p>Brak otwartych terminów OC i badań.</p>)}
      {alerts.loading && !alerts.data && <FeedbackMessage tone="info">Pobieranie alertów…</FeedbackMessage>}
      {alerts.error && <FeedbackMessage tone="error"><p><ErrorText message={alerts.error} /></p><button className="button button-secondary" onClick={alerts.refresh}>Ponów alerty</button></FeedbackMessage>}
      {alerts.data && alerts.data.total > 0 && <>
        <h3>Dzienny dystans <span>Nieprzeczytane · {alerts.data.total}</span></h3>
        <ul className="activity-distances">{alerts.data.items.slice(0, 3).map(item => <li key={item.id}>
          <strong>{item.vehicle_name || item.vehicle_id}</strong>
          <span>{item.distance_km.toLocaleString("pl-PL")} km · próg {item.threshold_km.toLocaleString("pl-PL")} km</span>
        </li>)}</ul>
        <p>Dystans obejmuje tylko odebrane pomiary.</p>
      </>}
    </div>
    <a className="activity-all" href="#alerts">Wszystkie alerty <ArrowRight size={15} aria-hidden="true" /></a>
  </WidgetFrame>;
}
