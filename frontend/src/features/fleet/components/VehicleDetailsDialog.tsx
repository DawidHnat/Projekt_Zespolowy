import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { vehicleLabel } from "../model/vehicle-label";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { CarFront, History, Users, Wrench, Route, X } from "lucide-react";
import { useFleet } from "../model/FleetProvider";
import { useVehiclePreferences } from "../model/VehiclePreferences";
import { statusLabels, type Vehicle } from "../model/types";
import { VehicleCardDetails } from "./VehicleCardDetails";
import { VehicleDocuments } from "./VehicleDocuments";
import { VehicleDriverHistory } from "./VehicleDriverHistory";
import { VehiclePhoto } from "./VehiclePhoto";
import { VehicleAuditHistory } from "../../audit/VehicleAuditHistory";
import { VehicleTrips } from "../../trips/components/VehicleTrips";
import { MaintenanceHistory } from "../../maintenance/components/MaintenanceHistory";
import { useTripDay } from "../../trips/model/useTripDay";
import { ErrorText } from "../../../shared/components/ErrorText";

const tabs = [
  {
    id: "vehicle",
    title: "Pojazd",
    icon: CarFront,
    heading: "Szczegóły pojazdu",
    description: "Tu znajdą się informacje o wybranym pojeździe.",
  },
  {
    id: "driver",
    title: "Kierowca",
    icon: Users,
    heading: "Kierowcy pojazdu",
    description: "Bieżące i zakończone przypisania kierowców tego pojazdu.",
  },
  {
    id: "service",
    title: "Przegląd",
    icon: Wrench,
    heading: "Przeglądy i serwis",
    description: "Terminy badania i OC, naprawy, opony i koszty utrzymania tego pojazdu.",
  },
  {
    id: "audit",
    title: "Historia zmian",
    icon: History,
    heading: "Historia zmian pojazdu",
    description: "Dziennik operacji na pojeździe, przypisaniach i ewidencji.",
  },
  {
    id: "trips",
    title: "Podróże",
    icon: Route,
    heading: "Podróże pojazdu",
    description: "Tu znajdą się trasy i postoje tego pojazdu z wybranego dnia.",
  },
] as const;

/** Documents (SCRUM-57/59) and the maintenance history (SCRUM-92) share one unsaved state. */
function ServiceTab({ vehicle, onUnsaved }: { vehicle: Vehicle; onUnsaved: (value: boolean) => void }) {
  const [documents, setDocuments] = useState(false);
  const [history, setHistory] = useState(false);
  useEffect(() => { onUnsaved(documents || history); }, [documents, history, onUnsaved]);
  return <>
    <VehicleDocuments vehicle={vehicle} onUnsaved={setDocuments} />
    <MaintenanceHistory vehicleId={vehicle.id} vehicleArchived={!!vehicle.archived} onUnsaved={setHistory} />
  </>;
}

function VehicleDetailsContent({ vehicle, unsaved, onUnsaved, mayLeave, initialTab }: {
  vehicle: Vehicle; unsaved: boolean; onUnsaved: (value: boolean) => void; mayLeave: () => boolean;
  initialTab?: string | null;
}) {
  const [active, setActive] = useState(() => Math.max(0, tabs.findIndex(tab => tab.id === initialTab)));
  const id = useId();
  const day = useTripDay(unsaved);
  const current = tabs[active];
  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let next: number;
    if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
    else if (event.key === "ArrowLeft") next = (index + tabs.length - 1) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    else return;
    event.preventDefault();
    if (unsaved && !mayLeave()) return;
    setActive(next);
    document.getElementById(`${id}-tab-${tabs[next].id}`)?.focus();
  };
  return (
    <>
      <div
        className="vehicle-details-tabs"
        role="tablist"
        aria-label={`Informacje o pojeździe ${vehicle.name}`}
      >
        {tabs.map(({ id: tabId, title, icon: Icon }, index) => (
          <button
            key={tabId}
            role="tab"
            id={`${id}-tab-${tabId}`}
            aria-selected={index === active}
            aria-controls={`${id}-panel-${tabId}`}
            tabIndex={index === active ? 0 : -1}
            onClick={() => { if (index === active || !unsaved || mayLeave()) setActive(index); }}
            onKeyDown={(event) => onKeyDown(event, index)}
          >
            <Icon size={16} aria-hidden="true" />
            {title}
          </button>
        ))}
      </div>
      {tabs.map((tab, index) => (
        <section
          key={tab.id}
          className="vehicle-details-content"
          role="tabpanel"
          id={`${id}-panel-${tab.id}`}
          aria-labelledby={`${id}-tab-${tab.id}`}
          hidden={index !== active}
          tabIndex={0}
        >
          {index === active && (
            <>
              {current.id === "trips" ? (
                <VehicleTrips
                  vehicleId={vehicle.id}
                  day={day.value}
                  today={day.today}
                  onDay={day.select}
                  onUnsaved={onUnsaved}
                />
              ) : current.id === "vehicle" ? (
                <VehicleCardDetails vehicle={vehicle} onUnsaved={onUnsaved} />
              ) : current.id === "audit" ? (
                <VehicleAuditHistory vehicleId={vehicle.id} />
              ) : current.id === "driver" ? (
                <VehicleDriverHistory vehicle={vehicle} />
              ) : (
                <ServiceTab vehicle={vehicle} onUnsaved={onUnsaved} />
              )}
            </>
          )}
        </section>
      ))}
    </>
  );
}

export function VehicleDetailsDialog() {
  const fleet = useFleet();
  const preferences = useVehiclePreferences();
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [unsaved, setUnsaved] = useState(false);
  const mayLeave = () => !unsaved || window.confirm("Masz niezapisane zmiany. Odrzucić zmiany?");
  const vehicle = fleet.selected?.id === fleet.selectedId ? fleet.selected : null;
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (fleet.detailsOpen && fleet.selectedId && !dialog.open) dialog.showModal();
    else if ((!fleet.detailsOpen || !fleet.selectedId) && dialog.open) dialog.close();
  }, [fleet.detailsOpen, fleet.selectedId]);
  return (
    <dialog
      ref={ref}
      className="widget-settings-dialog vehicle-details-dialog"
      aria-labelledby={titleId}
      onClose={event => { if (!event.currentTarget.open) fleet.closeDetails(); }}
      onKeyDown={event => {
        if (event.key !== "Tab") return;
        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
          'button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
        )).filter(element => element.tabIndex >= 0 && element.getClientRects().length > 0);
        const target = event.shiftKey ? controls.at(-1) : controls[0];
        const boundary = event.shiftKey ? controls[0] : controls.at(-1);
        if (target && (document.activeElement === boundary || document.activeElement === event.currentTarget)) {
          event.preventDefault();
          target.focus();
        }
      }}
      onCancel={event => {
        event.preventDefault();
        if (mayLeave()) fleet.closeDetails();
      }}
    >
      {fleet.detailsOpen && (
        <>
          <header className="vehicle-details-header">
            {vehicle && (
              <VehiclePhoto
                src={preferences.photos[vehicle.id]}
                name={vehicle.name}
              />
            )}
            <div className="vehicle-details-identity">
              <span className="eyebrow">TWOJA FLOTA</span>
              <h2 id={titleId}>{vehicle ? vehicleLabel(vehicle).primary : "Ładowanie pojazdu…"}</h2>
              {vehicle && (
                <div>
                  <span>
                    {vehicle.license_plate || vehicle.number || "Brak rejestracji"}
                  </span>
                  <span className={`vehicle-status status-${vehicle.status}`}>
                    {statusLabels[vehicle.status]}
                  </span>
                  {vehicle.origin === "manual" && (
                    <span className="vehicle-status status-unknown">
                      Ręczny
                    </span>
                  )}
                  {vehicle.archived && (
                    <span className="vehicle-status status-offline">
                      Archiwalny
                    </span>
                  )}
                  {!vehicle.archived && vehicle.source_active === false && (
                    <span className="vehicle-status status-offline">
                      Poza raportem WEBFLEET
                    </span>
                  )}
                </div>
              )}
            </div>
            <button
              className="icon-button"
              aria-label="Zamknij szczegóły pojazdu"
              title="Zamknij"
              onClick={() => { if (mayLeave()) fleet.closeDetails(); }}
              autoFocus
            >
              <X size={20} aria-hidden="true" />
            </button>
          </header>
          {fleet.detailsError && (
            <FeedbackMessage tone="error" className="fleet-notice vehicle-details-error">
              <span><ErrorText message={fleet.detailsError} /></span>
              <button type="button" onClick={fleet.retryDetails}>Spróbuj ponownie</button>
            </FeedbackMessage>
          )}
          {vehicle ? (
            <VehicleDetailsContent key={`${vehicle.id}:${fleet.detailsTab ?? ""}`} vehicle={vehicle} unsaved={unsaved}
              onUnsaved={setUnsaved} mayLeave={mayLeave} initialTab={fleet.detailsTab} />
          ) : fleet.detailsLoading ? (
            <div className="vehicle-details-loading" role="status">
              Pobieranie danych pojazdu…
            </div>
          ) : null}
        </>
      )}
    </dialog>
  );
}
