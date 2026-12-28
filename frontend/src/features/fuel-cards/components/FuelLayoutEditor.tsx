import { useEffect, useRef, useState } from "react";
import { Dialog, DialogHeader } from "../../../shared/components/Dialog";
import { LayoutEditorControls } from "../../dashboard/components/LayoutEditorControls";
import type { useFuelLayout } from "../model/useFuelLayout";
import type { FuelSize } from "../model/layout";

type Props = {
  layout: ReturnType<typeof useFuelLayout>;
  onSave: () => void;
};

export function FuelLayoutEditor({ layout, onSave }: Props) {
  const [options, setOptions] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const edit = useRef<HTMLButtonElement>(null);
  const settings = useRef<HTMLButtonElement>(null);
  const previous = useRef(layout.editing);
  const { config, change } = layout;
  useEffect(() => {
    if (previous.current === layout.editing) return;
    previous.current = layout.editing;
    (layout.editing ? settings : edit).current?.focus({ preventScroll: true });
  }, [layout.editing]);
  useEffect(() => {
    if (options) dialog.current?.showModal();
    else dialog.current?.close();
  }, [options]);

  return (
    <>
      <LayoutEditorControls
        title="Karty paliwowe"
        editing={layout.editing}
        editButtonRef={edit}
        optionsButtonRef={settings}
        onEdit={layout.begin}
        onSave={onSave}
        onCancel={layout.cancel}
        onReset={layout.reset}
        onOptions={() => setOptions(true)}
        disabled={!layout.loaded || layout.conflict}
        saving={layout.busy}
      />
      <Dialog
        ref={dialog}
        className="widget-settings-dialog fuel-options"
        aria-labelledby="fuel-options-title"
        onClose={() => setOptions(false)}
      >
        <DialogHeader
          id="fuel-options-title"
          title="Opcje kafelków"
          onClose={() => setOptions(false)}
        />
        <div className="widget-settings-content">
          <p>
            Ustawienia wszystkich kart na{" "}
            {layout.profile === "desktop" ? "komputerze" : "telefonie"}.
          </p>
          <div className="fuel-options-grid">
            <label>
              Widok kart
              <select
                value={config.view}
                onChange={(event) =>
                  change({
                    ...config,
                    view: event.target.value === "tiles" ? "tiles" : "list",
                  })
                }
              >
                <option value="tiles">Kafelki</option>
                <option value="list">Lista</option>
              </select>
            </label>
            <label>
              Kolumny kart
              <select
                value={config.view === "list" ? 1 : config.columns}
                disabled={config.view === "list"}
                onChange={(event) =>
                  change({ ...config, columns: Number(event.target.value) })
                }
              >
                {Array.from(
                  { length: layout.profile === "desktop" ? 4 : 2 },
                  (_, index) => (
                    <option key={index + 1}>{index + 1}</option>
                  ),
                )}
              </select>
            </label>
          </div>
          <label>
            Rozmiar wszystkich kart
            <select
              value={config.defaultSize}
              onChange={(event) =>
                change({
                  ...config,
                  defaultSize: event.target.value as FuelSize,
                  sizes: {},
                })
              }
            >
              <option value="small">Mały</option>
              <option value="medium">Średni</option>
              <option value="large">Duży</option>
            </select>
          </label>
        </div>
        <footer className="widget-settings-footer">
          <button
            className="button button-primary"
            onClick={() => setOptions(false)}
          >
            Gotowe
          </button>
        </footer>
      </Dialog>
    </>
  );
}
