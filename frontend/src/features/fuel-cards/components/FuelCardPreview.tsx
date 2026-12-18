import { CreditCard } from "lucide-react";
import { cardDisplay, type FuelPreviewProps } from "../model/card-display";
import "./fuel-preview.css";

// Only the explicitly selected display fields reach the DOM. No API calls or CRUD.
export function FuelCardPreview(props: FuelPreviewProps) {
  const display = cardDisplay(props);
  return <section className="fuel-preview" data-state={display.expired ? "expired" : props.status} aria-label={`Podgląd: ${display.name}`}>
    <div className="fuel-preview-top"><CreditCard size={24} aria-hidden="true" /><strong>{display.operator}</strong></div>
    <h3>{display.name}</h3>
    <p className="fuel-preview-number" aria-label={`Numer karty: ${display.number}`}>{display.number}</p>
    <dl><div><dt>Ważność</dt><dd>{display.validity}</dd></div><div><dt>Rodzaj</dt><dd>{display.kind}</dd></div></dl>
    <p className="fuel-preview-status">{display.status}{display.expired ? " · Wygasła" : ""}</p>
  </section>;
}
