import { type ReactNode, useRef } from "react";
import { Search, X } from "lucide-react";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useFleet } from "../model/FleetProvider";
import type { VehicleArchiveScope } from "../model/VehiclePreferences";
import { statusLabels, type VehicleStatus } from "../model/types";

export function FleetFilters({ children }: { children?: ReactNode }) {
  const f = useFleet();
  const search = useRef<HTMLInputElement>(null);
  return (
    <div className="fleet-filters">
      <label className="fleet-search">
        <Search size={16} />
        <input
          ref={search}
          type="search"
          aria-label="Szukaj pojazdu"
          placeholder="Nazwa lub rejestracja…"
          maxLength={100}
          value={f.q}
          disabled={f.preferencesLoading}
          onChange={(e) => f.setQ(e.target.value)}
        />
      </label>
      <select
        aria-label="Status pojazdu"
        value={f.status}
        disabled={f.preferencesLoading}
        onChange={(e) => f.setStatus(e.target.value as VehicleStatus | "")}
      >
        <option value="">Wszystkie statusy</option>
        {Object.entries(statusLabels).map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <select
        aria-label="Archiwum pojazdów"
        value={f.archive}
        disabled={f.preferencesLoading}
        onChange={(e) => f.setArchive(e.target.value as VehicleArchiveScope)}
      >
        <option value="active">Bieżąca flota</option>
        <option value="archived">Archiwum</option>
        <option value="all">Bieżące i archiwalne</option>
      </select>
      {children}
      {(f.q || f.status || f.archive !== "active") && (
        <button
          className="button button-secondary fleet-clear-filters"
          disabled={f.preferencesLoading}
          onClick={() => {
            f.clearFilters();
            search.current?.focus();
          }}
        >
          <X size={14} aria-hidden="true" /> Wyczyść filtry
        </button>
      )}
    </div>
  );
}
export function FleetPagination() {
  const f = useFleet();
  return (
    <ListPagination
      page={f.page}
      pageSize={f.pageSize}
      total={f.total}
      loading={f.loading || f.preferencesLoading}
      label="pojazdy"
      onPage={f.setPage}
      onPageSize={f.setPageSize}
    />
  );
}
