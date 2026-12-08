import { useEffect, useRef, useState } from "react";
import { Check, Grip, RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { useFleet } from "../model/FleetProvider";
import { useVehiclePreferences } from "../model/VehiclePreferences";
import { CARD_PRESETS } from "../model/vehicle-layout";
import { VehicleSizeDialog } from "./VehicleSizeDialog";
import { AccountPreferenceNotice } from "../../../shared/components/AccountPreferenceNotice";

export function VehicleLayoutEditorControls() {
  const f = useFleet();
  const p = useVehiclePreferences();
  const [sizing, setSizing] = useState(false);
  const [options, setOptions] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const saveLayout = async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      await p.save();
    } finally {
      setSubmitting(false);
    }
  };
  const dialog = useRef<HTMLDialogElement>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const optionsButton = useRef<HTMLButtonElement>(null);
  const wasEditing = useRef(p.editing);
  useEffect(() => {
    if (p.editing !== wasEditing.current) {
      (p.editing ? optionsButton : editButton).current?.focus({
        preventScroll: true,
      });
      wasEditing.current = p.editing;
    }
  }, [p.editing]);
  useEffect(() => {
    if (options && p.editing) dialog.current?.showModal();
    else dialog.current?.close();
  }, [options, p.editing]);
  const visibleIds = f.list?.items.map((vehicle) => vehicle.id) ?? [];
  const enabled = p.editScope === "all" || p.selectedIds.length > 0;
  return (
    <div className="vehicle-layout-editor">
      <div
        className="vehicle-layout-actions"
        role={p.editing ? "group" : undefined}
        aria-label={p.editing ? "Edycja układu — Pojazdy" : undefined}
      >
        {p.editing ? (
          <>
            <button
              ref={optionsButton}
              className="icon-button"
              aria-label="Opcje kafelków"
              title="Opcje kafelków"
              aria-haspopup="dialog"
              disabled={submitting}
              onClick={() => setOptions(true)}
            >
              <SlidersHorizontal size={20} aria-hidden="true" />
            </button>
            <button
              className="icon-button"
              aria-label="Przywróć układ tego widoku"
              title="Przywróć układ tego widoku"
              disabled={submitting}
              onClick={p.reset}
            >
              <RotateCcw size={19} aria-hidden="true" />
            </button>
            <button
              className="icon-button"
              aria-label="Anuluj"
              title="Anuluj edycję układu"
              disabled={submitting}
              onClick={p.cancel}
            >
              <X size={20} aria-hidden="true" />
            </button>
            <button
              className="icon-button button-primary"
              aria-label={submitting ? "Zapisywanie…" : "Zapisz układ"}
              title={submitting ? "Zapisywanie…" : "Zapisz układ"}
              disabled={submitting || p.cloud.loading}
              onClick={() => void saveLayout()}
            >
              <Check size={20} aria-hidden="true" />
            </button>
          </>
        ) : (
          <button
            ref={editButton}
            className="icon-button button-primary"
            aria-label="Edytuj układ"
            title="Edytuj układ"
            disabled={p.cloud.loading || p.saving}
            onClick={p.start}
          >
            <Grip size={24} aria-hidden="true" />
          </button>
        )}
      </div>
      <dialog
        ref={dialog}
        className="widget-settings-dialog vehicle-layout-dialog"
        aria-labelledby="vehicle-layout-title"
        onClose={() => {
          setOptions(false);
          if (!sizing) optionsButton.current?.focus({ preventScroll: true });
        }}
      >
        {options && p.editing && (
          <>
            <header className="panel-header">
              <h2 id="vehicle-layout-title">Opcje kafelków</h2>
              <button
                className="icon-button"
                aria-label="Zamknij opcje kafelków"
                onClick={() => setOptions(false)}
              >
                <X size={20} aria-hidden="true" />
              </button>
            </header>
            <div className="widget-settings-content">
              <div className="vehicle-layout-actions">
                {p.editing && (
                  <div
                    className="vehicle-edit-scope"
                    role="group"
                    aria-label="Zakres edycji kafelków"
                  >
                    <button
                      aria-pressed={p.editScope === "all"}
                      onClick={() => p.setEditScope("all")}
                    >
                      Wszystkie pojazdy
                    </button>
                    <button
                      aria-pressed={p.editScope === "selected"}
                      onClick={() => p.setEditScope("selected")}
                    >
                      Zaznaczone <span>{p.selectedIds.length}</span>
                    </button>
                  </div>
                )}
              </div>
              {p.editing && (
                <>
                  <div className="vehicle-layout-options">
                    <div className="vehicle-selection-actions">
                      <button
                        onClick={() => p.selectVisible(visibleIds)}
                        disabled={!visibleIds.length}
                      >
                        Zaznacz widoczne
                      </button>
                      <button
                        onClick={p.clearSelection}
                        disabled={
                          p.editScope === "selected" && !p.selectedIds.length
                        }
                      >
                        Wyczyść wybór
                      </button>
                    </div>
                    <select
                      className="button button-secondary vehicle-size-picker"
                      aria-label="Rozmiar kafelków"
                      aria-describedby="vehicle-layout-status"
                      disabled={!enabled}
                      value=""
                      onChange={(event) => {
                        if (event.target.value === "custom") {
                          setOptions(false);
                          setSizing(true);
                        } else {
                          const preset = CARD_PRESETS.find(
                            (size) => size.name === event.target.value,
                          );
                          if (preset)
                            p.changeGroup({
                              width: preset.width,
                              height: preset.height,
                            });
                        }
                      }}
                    >
                      <option value="" disabled>
                        Rozmiar kafelków
                      </option>
                      {CARD_PRESETS.map(({ name }) => (
                        <option key={name} value={name}>
                          {name}
                        </option>
                      ))}
                      <option value="custom">Własny rozmiar…</option>
                    </select>
                  </div>
                  <p
                    className="vehicle-layout-status"
                    id="vehicle-layout-status"
                    role="status"
                  >
                    {p.editScope === "all"
                      ? "Cała flota, również poza tą stroną i filtrami."
                      : p.selectedIds.length
                        ? `Wybrano: ${p.selectedIds.length}. Wybór pozostaje przy zmianie strony i filtrów.`
                        : "Kliknij kafelki, które chcesz wspólnie dopasować."}
                  </p>
                </>
              )}
            </div>
            <footer className="widget-settings-footer">
              <button
                className="button button-primary"
                onClick={() => setOptions(false)}
              >
                Gotowe
              </button>
            </footer>
          </>
        )}
      </dialog>
      <div className="vehicle-layout-feedback">
        <AccountPreferenceNotice
          title="Pojazdy"
          loading={p.cloud.loading}
          error={p.cloud.error}
          saving={p.saving}
          migrationAvailable={false}
          conflict={p.cloud.conflict}
          onRetry={() => void (p.editing ? saveLayout() : p.retrySave())}
          onReload={() => p.resolveConflict("reload")}
          onOverwrite={() => void p.resolveConflict("overwrite")}
        />
      </div>
      <VehicleSizeDialog
        open={p.editing && sizing}
        onClose={() => {
          setSizing(false);
          optionsButton.current?.focus({ preventScroll: true });
        }}
      />
    </div>
  );
}
