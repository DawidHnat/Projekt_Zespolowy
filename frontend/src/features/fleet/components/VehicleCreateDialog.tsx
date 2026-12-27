import { Dialog } from "../../../shared/components/Dialog";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { X } from "lucide-react";
import { api, ApiError } from "../../../shared/api/client";
import { DriverPicker } from "../../drivers/components/DriverPicker";
import { DatePicker } from "../../../shared/components/DatePicker";
import { trapDialogFocus } from "../../../shared/components/dialog-focus";
import type { Vehicle } from "../model/types";

import { vehicleCardFieldMessages } from "../model/vehicle-card-validation";

const LICENSE_CATEGORIES = [
  "AM", "A1", "A2", "A", "B1", "B", "B+E", "C1", "C1+E", "C", "C+E", "D1", "D1+E", "D", "D+E", "T",
] as const;

type ManualDraft = {
  name: string;
  license_plate: string;
  make: string;
  model: string;
  year: string;
  vin: string;
  vehicle_type: string;
  fuel_type: string;
  leasing_company: string;
  leasing_contract_no: string;
  leasing_end_on: string;
  inspection_due_on: string;
  insurance_due_on: string;
  manual_odometer_km: string;
  manual_odometer_date: string;
  gross_weight_kg: string;
  passenger_seats: string;
  vehicle_length_m: string;
  tows_heavy_trailer: boolean;
  required_category_override: string;
  driver_id: string;
};

const emptyDraft = (): ManualDraft => ({
  name: "",
  license_plate: "",
  make: "",
  model: "",
  year: "",
  vin: "",
  vehicle_type: "",
  fuel_type: "",
  leasing_company: "",
  leasing_contract_no: "",
  leasing_end_on: "",
  inspection_due_on: "",
  insurance_due_on: "",
  manual_odometer_km: "",
  manual_odometer_date: "",
  gross_weight_kg: "",
  passenger_seats: "",
  vehicle_length_m: "",
  tows_heavy_trailer: false,
  required_category_override: "",
  driver_id: "",
});

export function VehicleCreateDialog({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (vehicle: Vehicle) => void;
}) {
  const id = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const groups = {
    terms: ["inspection_due_on", "insurance_due_on", "manual_odometer_km", "manual_odometer_date"],
    leasing: ["leasing_company", "leasing_contract_no", "leasing_end_on"],
    technical: ["gross_weight_kg", "passenger_seats", "vehicle_length_m", "required_category_override", "tows_heavy_trailer"],
  };
  const pendingFocus = useRef<string | null>(null);
  const revealErrors = (errors: Record<string, string>) => {
    pendingFocus.current = Object.keys(errors)[0] ?? null;
    setExpanded(current => ({ ...current, ...Object.fromEntries(Object.entries(groups).filter(([, keys]) => keys.some(key => errors[key])).map(([key]) => [key, true])) }));
  };
  const [draft, setDraft] = useState<ManualDraft>(emptyDraft);
  const [driverName, setDriverName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [sourceConflict, setSourceConflict] = useState(false);

  // Once per failed submit, after sections expand and before the user can focus another field.
  useLayoutEffect(() => {
    const key = pendingFocus.current;
    pendingFocus.current = null;
    if (!key || !open) return;
    const target = formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')
      ?? document.getElementById(`${id}-${key}`);
    target?.focus();
  }, [fieldErrors, id, open]);

  const dirty = Object.entries(draft).some(([key, v]) =>
    key === "tows_heavy_trailer" ? Boolean(v) : String(v).trim().length > 0,
  );

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setDraft(emptyDraft());
      setExpanded({});
      setDriverName("");
      setError("");
      setFieldErrors({});
      setSourceConflict(false);
      dialog.showModal();
      dialog.querySelector<HTMLInputElement>('input[name="name"]')?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);


  const requestClose = () => {
    if (saving) return;
    if (!dirty || window.confirm("Masz niezapisane dane nowego pojazdu. Odrzucić zmiany?")) {
      onClose();
    }
  };

  const setField = <K extends keyof ManualDraft>(key: K, value: ManualDraft[K]) => {
    setDraft((prev) => ({ ...prev, [key]: value }));
    setFieldErrors((prev) => ({ ...prev, [key]: "" }));
    if (key === "license_plate" || key === "vin") setSourceConflict(false);
  };

  const submit = async (event: FormEvent, allowSourceDuplicate = false) => {
    event.preventDefault();
    if (saving) return;
    const invalid = vehicleCardFieldMessages(draft);
    if (!draft.name.trim()) invalid.name = "Podaj nazwę pojazdu.";
    if (!draft.license_plate.trim()) invalid.license_plate = "Podaj numer rejestracyjny.";
    if ((draft.manual_odometer_km.trim() !== "") !== (draft.manual_odometer_date !== "")) {
      if (!draft.manual_odometer_km.trim())
        invalid.manual_odometer_km = "Podaj przebieg dla wybranej daty odczytu.";
      else invalid.manual_odometer_date = "Wybierz datę ręcznego odczytu przebiegu.";
    } else if (draft.manual_odometer_km.trim()) {
      const km = Number(draft.manual_odometer_km.replace(",", "."));
      if (!Number.isFinite(km) || km < 0 || km > 9999999.9)
        invalid.manual_odometer_km = "Podaj poprawny przebieg (0–9 999 999,9 km).";
    }
    setFieldErrors(invalid);
    if (Object.keys(invalid).length > 0) { revealErrors(invalid); return; }

    setSaving(true);
    setError("");
    try {
      const created = await api<Vehicle>("/fleet/vehicles", {
        method: "POST",
        body: JSON.stringify({
          name: draft.name.trim(),
          license_plate: draft.license_plate.trim(),
          make: draft.make.trim() || null,
          model: draft.model.trim() || null,
          year: draft.year.trim() ? Number(draft.year) : null,
          vin: draft.vin.trim() || null,
          vehicle_type: draft.vehicle_type.trim() || null,
          fuel_type: draft.fuel_type.trim() || null,
          leasing_company: draft.leasing_company.trim() || null,
          leasing_contract_no: draft.leasing_contract_no.trim() || null,
          leasing_end_on: draft.leasing_end_on || null,
          inspection_due_on: draft.inspection_due_on || null,
          insurance_due_on: draft.insurance_due_on || null,
          manual_odometer_km: draft.manual_odometer_km.trim()
            ? Number(draft.manual_odometer_km.replace(",", "."))
            : null,
          manual_odometer_date: draft.manual_odometer_date || null,
          gross_weight_kg: draft.gross_weight_kg.trim()
            ? Number(draft.gross_weight_kg)
            : null,
          passenger_seats: draft.passenger_seats.trim()
            ? Number(draft.passenger_seats)
            : null,
          vehicle_length_m: draft.vehicle_length_m.trim()
            ? Number(draft.vehicle_length_m.replace(",", "."))
            : null,
          tows_heavy_trailer: draft.tows_heavy_trailer,
          required_category_override: draft.required_category_override || null,
          driver_id: draft.driver_id || null,
          allow_source_duplicate: allowSourceDuplicate,
        }),
      });
      onCreated(created);
    } catch (failure) {
      if (failure instanceof ApiError) {
        if (Object.keys(failure.fields).length) { setFieldErrors(failure.fields); revealErrors(failure.fields); }
        setSourceConflict(failure.code === "SOURCE_VEHICLE_EXISTS");
        setError(failure.message);
      } else {
        setError("Nie udało się utworzyć pojazdu ręcznego. Spróbuj ponownie.");
      }
    } finally {
      setSaving(false);
    }
  };

  const errorFor = (key: string) => fieldErrors[key] && <span id={`${id}-${key}-err`} className="form-error" role="alert">{fieldErrors[key]}</span>;
  const field = (key: Exclude<keyof ManualDraft, "tows_heavy_trailer">, label: string, type = "text", required = false, limits: { min?: number; max?: number; step?: string; maxLength?: number } = {}) =>
    <label key={key} htmlFor={`${id}-${key}`} className="vehicle-form-field">
      <span>{label}{required && <span className="field-required">wymagane</span>}</span>
      <input id={`${id}-${key}`} name={key} type={type} required={required} autoFocus={key === "name"}
        {...limits} value={String(draft[key])} aria-label={label} aria-invalid={Boolean(fieldErrors[key])}
        aria-describedby={fieldErrors[key] ? `${id}-${key}-err` : undefined} readOnly={saving}
        onChange={event => setField(key, event.target.value)} />
      {errorFor(key)}
    </label>;
  const date = (key: "leasing_end_on" | "inspection_due_on" | "insurance_due_on" | "manual_odometer_date", label: string) =>
    <div className="vehicle-form-field"><span>{label}</span>
      <DatePicker id={`${id}-${key}`} label={label} value={draft[key]} onChange={value => setField(key, value)} disabled={saving} allowClear />
      {errorFor(key)}
    </div>;
  const optional = (key: string, title: string, children: ReactNode) =>
    <details className="vehicle-form-section" open={!!expanded[key]} onToggle={event => {
      const open = event.currentTarget.open;
      setExpanded(current => current[key] === open ? current : { ...current, [key]: open });
    }}>
      <summary>{title}<span>Opcjonalnie</span></summary><div className="vehicle-form-grid">{children}</div>
    </details>;
  return (
    <Dialog ref={dialogRef} className="widget-settings-dialog vehicle-create-dialog" aria-labelledby={`${id}-title`}
      onKeyDown={trapDialogFocus} onCancel={event => { event.preventDefault(); requestClose(); }}>
      {open && <>
        <header className="panel-header">
          <div><span className="eyebrow">NOWY POJAZD</span><h2 id={`${id}-title`}>Dodaj pojazd bez lokalizatora</h2></div>
          <button type="button" className="icon-button" aria-label="Zamknij formularz nowego pojazdu" disabled={saving} onClick={requestClose}><X size={20} aria-hidden="true" /></button>
        </header>
        <form ref={formRef} noValidate aria-label="Formularz nowego pojazdu ręcznego" aria-busy={saving} onSubmit={event => void submit(event)}>
          <div className="vehicle-create-content">
            <section aria-labelledby={`${id}-basic`} className="vehicle-form-basic">
              <h3 id={`${id}-basic`}>Dane podstawowe</h3>
              <p>Wymagane są nazwa i numer rejestracyjny. Pozostałe dane możesz uzupełnić później.</p>
              <div className="vehicle-form-grid">
                {field("name", "Nazwa pojazdu", "text", true, { maxLength: 200 })}
                {field("license_plate", "Numer rejestracyjny", "text", true, { maxLength: 100 })}
                {field("make", "Marka", "text", false, { maxLength: 100 })}
                {field("model", "Model", "text", false, { maxLength: 100 })}
                {field("year", "Rok produkcji", "number", false, { min: 1900, max: 2100 })}
                {field("vin", "VIN", "text", false, { maxLength: 100 })}
                {field("vehicle_type", "Typ pojazdu", "text", false, { maxLength: 100 })}
                {field("fuel_type", "Paliwo", "text", false, { maxLength: 50 })}
              </div>
            </section>
            <section className="vehicle-form-driver" aria-label="Kierowca nowego pojazdu">
              <DriverPicker label="Przypisz kierowcę (opcjonalnie)" disabled={saving} emptyLabel="Bez przypisania"
                selected={draft.driver_id ? { id: draft.driver_id, name: driverName } : null}
                onSelect={value => { setField("driver_id", value?.id ?? ""); setDriverName(value?.name ?? ""); }} />
              {errorFor("driver_id")}
            </section>
            {optional("terms", "Terminy i przebieg", <>
              {date("inspection_due_on", "Następne badanie techniczne")}
              {date("insurance_due_on", "Koniec ważności OC")}
              {field("manual_odometer_km", "Przebieg ręczny w km (opcjonalnie)", "number", false, { min: 0, max: 9999999.9, step: "0.1" })}
              {date("manual_odometer_date", "Data odczytu przebiegu")}
              <small className="vehicle-form-hint">Przebieg wymaga podania daty odczytu.</small>
            </>)}
            {optional("leasing", "Leasing", <>
              {field("leasing_company", "Firma leasingowa", "text", false, { maxLength: 200 })}
              {field("leasing_contract_no", "Nr umowy leasingu", "text", false, { maxLength: 100 })}
              {date("leasing_end_on", "Koniec leasingu")}
            </>)}
            {optional("technical", "Parametry i prawo jazdy", <>
              {field("gross_weight_kg", "DMC w kg (opcjonalnie)", "number", false, { min: 1, max: 120000, step: "1" })}
              {field("passenger_seats", "Miejsca pasażerskie (opcjonalnie)", "number", false, { min: 0, max: 120, step: "1" })}
              {field("vehicle_length_m", "Długość pojazdu w m (opcjonalnie, dla D1/D)", "number", false, { min: 0.5, max: 40, step: "0.01" })}
              <label className="vehicle-form-field" htmlFor={`${id}-category`}><span>Wymagana kategoria — wyjątek (opcjonalnie)</span>
                <select id={`${id}-category`} value={draft.required_category_override} disabled={saving} onChange={event => setField("required_category_override", event.target.value)}>
                  <option value="">Według parametrów pojazdu</option>{LICENSE_CATEGORIES.map(category => <option key={category} value={category}>{category}</option>)}
                </select>{errorFor("required_category_override")}
              </label>
              <label className="driver-checkbox"><input type="checkbox" checked={draft.tows_heavy_trailer} disabled={saving} onChange={event => setField("tows_heavy_trailer", event.target.checked)} />Przyczepa ciężka (+E)</label>
              <small className="vehicle-form-hint">Te dane służą do sprawdzania zgodności kategorii prawa jazdy kierowcy z pojazdem.</small>
            </>)}
            {error && <FeedbackMessage tone="error" className="form-error">{error}</FeedbackMessage>}
            {sourceConflict && <FeedbackMessage tone="warning"><p>Sprawdź, czy ten pojazd jest już w Twojej flocie. Możesz świadomie utworzyć osobny wpis.</p>
              <button type="button" className="button button-secondary" disabled={saving} onClick={event => void submit(event as unknown as FormEvent, true)}>Utwórz mimo istnienia w WEBFLEET</button>
            </FeedbackMessage>}
          </div>
          <footer className="vehicle-form-footer"><button className="button button-primary" disabled={saving}>{saving ? "Zapisywanie…" : "Utwórz pojazd"}</button>
            <button type="button" className="button button-secondary" disabled={saving} onClick={requestClose}>Anuluj</button>
          </footer>
        </form>
      </>}
    </Dialog>
  );
}
