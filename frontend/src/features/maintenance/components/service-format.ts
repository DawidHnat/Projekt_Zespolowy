export const statusLabel = { unconfigured: "Do konfiguracji", insufficient_data: "Niepełne dane", in_time: "W terminie", due: "Wymiana teraz", overdue: "Po terminie" };
export const number = (value: number | null) => value === null ? "Brak danych" : value.toLocaleString("pl-PL", { maximumFractionDigits: 1, useGrouping: true });
export const day = (value: string | null) => value ? new Intl.DateTimeFormat("pl-PL", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${value}T12:00:00Z`)) : "Brak historii";
export const timestamp = (value: string | null) => value ? new Intl.DateTimeFormat("pl-PL", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Warsaw" }).format(new Date(value)) : "Brak czasu odczytu";
export const warningLabel = { missing_odometer: "Brak odczytu przebiegu", stale_odometer: "Nieaktualny odczyt — nie potwierdza bieżącego przebiegu", before_service: "Brak odpowiedniego odczytu po wymianie" };

export const quantity = (value: number | null, unit: string) => value === null ? "Brak danych" : `${number(value)} ${unit}`;
