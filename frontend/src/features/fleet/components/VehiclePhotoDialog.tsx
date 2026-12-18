import { Dialog } from "../../../shared/components/Dialog";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useRef } from "react";
import { Camera, X, Trash2 } from "lucide-react";
import type { Vehicle } from "../model/types";
import { useVehiclePreferences } from "../model/VehiclePreferences";
import { photoStatusText } from "../model/vehicle-photo";
import { useAuth } from "../../auth/AuthProvider";
import { VehiclePhoto } from "./VehiclePhoto";

export function VehiclePhotoDialog({
  vehicle,
  onClose,
}: {
  vehicle: Vehicle | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const p = useVehiclePreferences();
  const { user } = useAuth();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const vehicleId = vehicle?.id;
  const { loadPhoto, clearPhotoError } = p;
  useEffect(() => {
    if (vehicle && !ref.current?.open) ref.current?.showModal();
    if (!vehicle) ref.current?.close();
  }, [vehicle]);
  useEffect(() => {
    if (!vehicleId) return;
    clearPhotoError();
    void loadPhoto(vehicleId);
    // Load once per opened vehicle; the functions come from the same provider.
  }, [vehicleId]); 
  return (
    <Dialog
      ref={ref}
      className="widget-settings-dialog"
      aria-labelledby="vehicle-photo-title"
      onClose={onClose}
    >
      {vehicle && (
        <>
          <header className="panel-header">
            <div>
              <span className="eyebrow">ZDJĘCIE POJAZDU</span>
              <h2 id="vehicle-photo-title">{vehicle.name}</h2>
            </div>
            <button
              className="icon-button"
              aria-label="Zamknij zdjęcie pojazdu"
              onClick={onClose}
            >
              <X size={20} />
            </button>
          </header>
          <div className="vehicle-photo-settings">
            <VehiclePhoto src={p.photos[vehicle.id]} name={vehicle.name} />
            <p>
              To samo zdjęcie zobaczysz na kafelku i jako znacznik na mapie.
            </p>
            <p>
              Zdjęcie jest zapisane w Fleet-Flow i widzą je wszyscy użytkownicy
              z dostępem do floty, na każdym urządzeniu.
            </p>
            {photoStatusText(p.photoStates[vehicle.id] ?? null) && (
              <p role="status">{photoStatusText(p.photoStates[vehicle.id] ?? null)}</p>
            )}
            {!canEdit && <p>Masz dostęp tylko do odczytu. Zdjęcie zmienia Administrator lub Kierownik floty.</p>}
            {canEdit && <label className="button button-primary photo-upload">
              <Camera size={17} />
              {p.busy === vehicle.id
                ? "Zapisywanie…"
                : p.photos[vehicle.id]
                  ? "Zmień zdjęcie"
                  : "Dodaj zdjęcie"}
              <input
                type="file"
                aria-label="Zdjęcie pojazdu"
                accept="image/jpeg,image/png,image/webp"
                disabled={!!p.busy || p.photosLoading}
                onChange={(e) => {
                  const file = e.currentTarget.files?.[0];
                  e.currentTarget.value = "";
                  if (file) void p.upload(vehicle.id, file);
                }}
              />
            </label>}
            {canEdit && p.photos[vehicle.id] && (
              <button
                className="button button-secondary"
                disabled={!!p.busy || p.photosLoading}
                onClick={() => void p.remove(vehicle.id)}
              >
                <Trash2 size={16} />
                Usuń zdjęcie
              </button>
            )}
            {p.photoError && (
              <FeedbackMessage tone="error" className="photo-error">
                {p.photoError}
              </FeedbackMessage>
            )}
            <small>
              JPG, PNG lub WebP · do 10 MB. Przed zapisem zdjęcie jest
              zmniejszane do 1024 px i sprawdzane przez kontrolę bezpieczeństwa.
              Odrzucona zmiana nie usuwa poprzedniego zdjęcia.
            </small>
          </div>
          <footer className="widget-settings-footer">
            <button
              className="button button-primary"
              disabled={!!p.busy}
              onClick={onClose}
            >
              Gotowe
            </button>
          </footer>
        </>
      )}
    </Dialog>
  );
}
