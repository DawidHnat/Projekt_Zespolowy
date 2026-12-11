export type FuelKind = "vehicle" | "canister" | "other";
export type FuelStatus = "active" | "inactive" | "blocked";
export const kindLabels = { vehicle: "Pojazd", canister: "Kanister", other: "Inne" };
export const statusLabels = { active: "Aktywna", inactive: "Nieaktywna", blocked: "Zablokowana" };
export type FuelPreviewProps = {
  name?: string | null;
  operator?: string | null;
  lastFour?: string | null;
  expiresOn?: string | null;
  kind: FuelKind;
  status: FuelStatus;
  expired?: boolean;
};
export function cardDisplay(props: FuelPreviewProps) {
  const name = props.name?.trim() || "Karta paliwowa";
  const operator = props.operator?.trim() || "Brak operatora";
  const lastFour = props.lastFour && /^\d{4}$/.test(props.lastFour) ? props.lastFour : null;
  const rawDate = props.expiresOn;
  const validDate = rawDate && /^\d{4}-\d{2}-\d{2}$/.test(rawDate) &&
    Number.isFinite(Date.parse(`${rawDate}T12:00:00Z`)) && new Date(`${rawDate}T12:00:00Z`).toISOString().slice(0, 10) === rawDate;
  return {
    name, operator, number: lastFour ? `•••• •••• •••• ${lastFour}` : "Brak końcówki numeru",
    validity: validDate ? new Intl.DateTimeFormat("pl-PL", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${rawDate}T12:00:00Z`)) : "Brak daty ważności",
    kind: kindLabels[props.kind], status: statusLabels[props.status], expired: props.expired === true,
  };
}
