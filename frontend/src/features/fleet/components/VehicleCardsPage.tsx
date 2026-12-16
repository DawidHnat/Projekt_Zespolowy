import { PermissionButton } from "../../../shared/components/PermissionButton";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { api } from "../../../shared/api/client";
import { driverLabel, driverNames } from "../model/driver-label";
import { useState, useEffect, useRef, memo, type KeyboardEvent } from "react";
import {
  Camera,
  GripVertical,
  ArrowLeft,
  ArrowRight,
  CarFront,
  Info,
  MapPin,
  MoveDiagonal2,
  Plus,
  Settings2,
} from "lucide-react";
import { useAuth } from "../../auth/AuthProvider";
import { useFleet } from "../model/FleetProvider";
import { useVehiclePreferences } from "../model/VehiclePreferences";
import { statusLabels, type Vehicle } from "../model/types";
import { VehiclePositionTime } from "./VehiclePositionTime";
import { useCardResize } from "./useCardResize";
import { VehiclePhoto } from "./VehiclePhoto";
import { FleetFilters, FleetPagination } from "./FleetControls";
import { FleetNotice } from "./FleetNotice";
import { VehicleSizeDialog } from "./VehicleSizeDialog";
import { VehiclePhotoDialog } from "./VehiclePhotoDialog";
import { VehicleCreateDialog } from "./VehicleCreateDialog";
import { EmptyState } from "../../../shared/components/EmptyState";

const VehicleCard = memo(function VehicleCard({
  vehicle: v,
  onSize,
  onPhoto,
  order,
}: {
  vehicle: Vehicle;
  onSize: () => void;
  onPhoto: () => void;
  order?: { first: boolean; last: boolean; move: (id: string, target: string) => void; step: (id: string, offset: number) => void };
}) {
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const [dragging, setDragging] = useState(false);
  const f = useFleet();
  const p = useVehiclePreferences();
  const size = p.size(v.id);
  const resize = useCardResize(size, (next) => p.change(v.id, next));
  const current = resize.live ?? size;
  const openDetails = (opener: HTMLButtonElement | null) => {
    // WebKit does not focus a clicked button before the native dialog opens.
    opener?.focus({ preventScroll: true });
    f.inspect(v.id);
  };
  const keyboardResize = (e: KeyboardEvent) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key))
      return;
    e.preventDefault();
    p.focus(v.id);
    const horizontal = e.key === "ArrowLeft" || e.key === "ArrowRight";
    p.change(
      v.id,
      horizontal
        ? { width: size.width + (e.key === "ArrowLeft" ? -10 : 10) }
        : { height: size.height + (e.key === "ArrowUp" ? -10 : 10) },
    );
  };
  return (
    <article
      data-vehicle-id={v.id}
      className={`vehicle-tile widget ${dragging ? "vehicle-order-dragging" : ""} ${p.editing ? "tile-editing" : ""} ${p.isSelected(v.id) ? "tile-selected" : ""} ${resize.live ? "tile-resizing" : ""}`}
      style={{ width: current.width, height: current.height }}
      aria-label={`Kafelek ${v.name}`}
      onClick={(e) => {
        const target = e.target as Element;
        if (target.closest("button, a, input, select, label, textarea")) return;
        if (p.editing) p.toggle(v.id);
        else {
          // Pointer shortcut; keyboard users get the same action from the name button.
          openDetails(e.currentTarget.querySelector<HTMLButtonElement>(".vehicle-tile-open"));
        }
      }}
    >
      {order && <div className="vehicle-order-controls" role="group" aria-label={`Kolejność: ${v.name}`}>
        <button className="icon-button vehicle-order-handle" aria-label={`Przenieś: ${v.name}`}
          title="Przeciągnij do innego pojazdu lub użyj strzałek"
          onPointerDown={event => {
            if (event.button !== 0 || !event.isPrimary) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { x: event.clientX, y: event.clientY, moved: false };
          }}
          onPointerMove={event => {
            if (drag.current && Math.hypot(event.clientX - drag.current.x, event.clientY - drag.current.y) > 6) {
              drag.current.moved = true; setDragging(true);
            }
          }}
          onPointerUp={event => {
            const started = drag.current;
            drag.current = null; setDragging(false);
            if (!started?.moved) return;
            const target = document.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>("[data-vehicle-id]")?.dataset.vehicleId;
            if (target) order.move(v.id, target);
          }}
          onPointerCancel={() => { drag.current = null; setDragging(false); }}
          onKeyDown={event => {
            if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
            event.preventDefault();
            order.step(v.id, ["ArrowLeft", "ArrowUp"].includes(event.key) ? -1 : 1);
          }}><GripVertical size={18} /></button>
        <button className="icon-button" aria-label={`Wcześniej: ${v.name}`} disabled={order.first} onClick={() => order.step(v.id, -1)}><ArrowLeft size={16} /></button>
        <button className="icon-button" aria-label={`Później: ${v.name}`} disabled={order.last} onClick={() => order.step(v.id, 1)}><ArrowRight size={16} /></button>
      </div>}
      <VehiclePhoto src={p.photos[v.id]} name={v.name} />
      <div className="vehicle-tile-body">
        <header>
          <div>
            <h2 title={v.name}>
              {p.editing ? v.name : (
                <button type="button" className="vehicle-tile-open" onClick={event => openDetails(event.currentTarget)}>
                  {v.name}
                </button>
              )}
            </h2>
            <span>
              {v.license_plate || v.number || "Brak rejestracji"}
              {v.origin === "manual" ? " · Ręczny" : ""}
              {v.archived ? " · Archiwalny" : v.source_active === false ? " · Poza raportem WEBFLEET" : ""}
            </span>
          </div>
          <span className={`vehicle-status status-${v.status}`}>
            {statusLabels[v.status]}
          </span>
        </header>
        <dl>
          <div>
            <dt>Przebieg</dt>
            <dd>
              {v.odometer_km === null
                ? "Brak danych"
                : `${v.odometer_km.toLocaleString("pl-PL", { maximumFractionDigits: 0 })} km`}
            </dd>
          </div>
          <div>
            <dt>Kierowca</dt>
            <dd title={driverNames(v)}>
              {driverLabel(v)}
            </dd>
          </div>
        </dl>
        <small className="vehicle-tile-time">
          <VehiclePositionTime value={v.position_at} />
          {v.latitude === null && " · Brak GPS"}
        </small>
        <footer>
          <a
            className="button button-secondary"
            href="#map"
            onClick={() => f.select(v.id)}
          >
            <MapPin size={14} />
            Na mapie
          </a>
          <button
            className="icon-button"
            aria-label={`Szczegóły: ${v.name}`}
            title="Szczegóły i podróże pojazdu"
            onClick={event => openDetails(event.currentTarget)}
          >
            <Info size={17} />
          </button>
          <button
            className="icon-button"
            aria-label={`Zdjęcie: ${v.name}`}
            title="Zdjęcie pojazdu"
            disabled={p.photosLoading}
            onClick={onPhoto}
          >
            <Camera size={17} />
          </button>
        </footer>
      </div>
      {p.editing && (
        <>
          <label className="tile-selection">
            <input
              type="checkbox"
              aria-label={`Zaznacz pojazd: ${v.name}`}
              checked={p.isSelected(v.id)}
              onChange={() => p.toggle(v.id)}
            />
            <span>{p.isSelected(v.id) ? "Zaznaczony" : "Wybierz"}</span>
          </label>
          <button
            className="tile-size-button icon-button"
            aria-label={`Rozmiar: ${v.name}`}
            title="Rozmiar kafelka"
            onClick={onSize}
          >
            <Settings2 size={17} />
          </button>
          <button
            className="tile-resize-handle icon-button"
            aria-label={`Zmień rozmiar: ${v.name}`}
            title="Przeciągnij lub użyj strzałek; Enter otwiera ustawienia"
            {...resize.handle}
            onPointerDown={(e) => {
              if (e.button === 0 && e.isPrimary) p.focus(v.id);
              resize.handle.onPointerDown(e);
            }}
            onKeyDown={keyboardResize}
            onClick={(e) => {
              if (e.detail === 0) onSize();
            }}
          >
            <MoveDiagonal2 size={18} />
          </button>
        </>
      )}
    </article>
  );
});
export function VehicleCardsPage() {
  const { user } = useAuth();
  const f = useFleet();
  const p = useVehiclePreferences();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const [sizing, setSizing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [photo, setPhoto] = useState<Vehicle | null>(null);
  const [orderIds, setOrderIds] = useState<string[] | null>(null);
  const [orderError, setOrderError] = useState("");
  const [orderRetry, setOrderRetry] = useState(0);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (p.sort !== "custom") return;
    const controller = new AbortController();
    setOrderIds(null); setOrderError("");
    void api<{ ids: string[]; editable: boolean }>("/fleet/vehicle-order", { signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return;
      if (result.editable) setOrderIds(result.ids);
      else setOrderError("Własna kolejność obsługuje do 2000 pojazdów.");
    }).catch(() => {
      if (!controller.signal.aborted) setOrderError("Nie udało się pobrać kolejności. Spróbuj ponownie.");
    });
    return () => controller.abort();
  }, [p.sort, orderRetry, f.list?.total]);
  const fullOrder = orderIds ? [...new Set([...p.order.filter(id => orderIds.includes(id)), ...orderIds])] : [];
  const move = (id: string, target: string) => {
    if (id === target || !fullOrder.includes(id) || !fullOrder.includes(target)) return;
    const next = [...fullOrder], destination = next.indexOf(target);
    next.splice(next.indexOf(id), 1); next.splice(destination, 0, id);
    p.updateOrder(next);
    setNotice("Zmieniono kolejność. Zapis na koncie odbywa się automatycznie.");
  };
  const step = (id: string, offset: number) => {
    const index = fullOrder.indexOf(id), target = fullOrder[index + offset];
    if (index >= 0 && target) move(id, target);
  };
  const vehicles = [...(f.list?.items ?? [])];
  if (p.sort === "custom") {
    const ranks = new Map(fullOrder.map((id, index) => [id, index]));
    vehicles.sort((a, b) => (ranks.get(a.id) ?? Infinity) - (ranks.get(b.id) ?? Infinity));
  }
  const canReorder = p.sort === "custom" && !!orderIds && !p.editing && !p.cloud.loading && !p.cloud.conflict && !p.cloud.error && !!f.list;
  return (
    <section
      className="vehicle-gallery"
      aria-label="Kafelki pojazdów"
      aria-busy={f.loading}
    >
      <div className="vehicle-gallery-toolbar widget">
        <FleetFilters>
          <label className="vehicle-sort">
            Sortowanie
            <select
              aria-label="Sortowanie pojazdów"
              value={p.sort}
              disabled={p.cloud.loading}
              onChange={(event) => {
                p.updateSort(event.target.value as typeof p.sort);
                f.setPage(1);
              }}
            >
              <option value="custom">Własna kolejność</option>
              <option value="name-asc">Nazwa rosnąco</option>
              <option value="name-desc">Nazwa malejąco</option>
              <option value="status">Status</option>
              <option value="odometer-asc">Przebieg rosnąco</option>
              <option value="odometer-desc">Przebieg malejąco</option>
            </select>
          </label>
        </FleetFilters>
          <PermissionButton allowed={canEdit}
            disabled={p.editing}
            type="button"
            className="button button-primary"
            onClick={() => setCreating(true)}
          >
            <Plus size={16} aria-hidden="true" />
            Dodaj pojazd ręcznie
          </PermissionButton>
        <FleetNotice />
        {p.sort === "custom" && <p className="vehicle-order-note">
          Poza edycją rozmiarów przeciągnij uchwyt na kafelku lub użyj strzałek.
          Strzałki zmieniają pozycję także między stronami. Kolejność zapisuje się na Twoim koncie.
        </p>}
        {p.sort === "custom" && orderError && <FeedbackMessage tone="error">{orderError} <button className="button button-secondary" onClick={() => setOrderRetry(value => value + 1)}>Ponów kolejność</button></FeedbackMessage>}
        <span className="sr-only" role="status">{notice}</span>
        <div className="vehicle-gallery-hint">
          <span>
            {f.list ? `${f.list.total} pojazdów` : "Lista floty"} · Edytuj
            układ, aby zaznaczyć kafelki i wspólnie zmienić ich rozmiar.
          </span>
          <span>
            Zdjęcia są wspólne dla osób z dostępem do pojazdu. Układ i kolejność zapisujesz na swoim koncie.
          </span>
        </div>
      </div>
      {!f.list?.items.length ? (
        <EmptyState
          icon={CarFront}
          title={
            f.loading ? "Pobieranie pojazdów…"
              : f.error ? "Lista chwilowo niedostępna"
                : "Brak pasujących pojazdów"
          }
          description={f.loading ? "Pobieramy dane dla wybranych filtrów."
            : f.error ? "Twoje filtry zostały zachowane. Możesz ponowić pobieranie."
              : "Zmień filtry lub poczekaj na dane floty."}
        />
      ) : (
        <div className="vehicle-gallery-grid">
          {vehicles.map((v) => (
            <VehicleCard
              key={v.id}
              vehicle={v}
              order={canReorder ? { first: fullOrder[0] === v.id, last: fullOrder.at(-1) === v.id, move, step } : undefined}
              onSize={() => {
                p.focus(v.id);
                setSizing(true);
              }}
              onPhoto={() => setPhoto(v)}
            />
          ))}
        </div>
      )}
      <FleetPagination />
      <VehicleSizeDialog
        open={p.editing && sizing}
        onClose={() => setSizing(false)}
      />
      <VehiclePhotoDialog vehicle={photo} onClose={() => setPhoto(null)} />
      <VehicleCreateDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(created) => {
          setCreating(false);
          f.refresh();
          f.inspect(created.id);
        }}
      />
    </section>
  );
}
