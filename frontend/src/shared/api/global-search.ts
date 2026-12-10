export interface SearchVehicleHit {
  id: string;
  name: string;
  license_plate: string | null;
}

export interface SearchDriverHit {
  id: string;
  first_name: string;
  last_name: string;
  active: boolean;
}

export interface SearchCardHit {
  id: string;
  label: string;
  last4: string;
}

export interface GlobalSearchResult {
  query: string;
  vehicles: SearchVehicleHit[];
  drivers: SearchDriverHit[];
  cards: SearchCardHit[];
  cards_available: boolean;
}

export interface FlatSearchHit {
  group: "vehicles" | "drivers" | "cards";
  id: string;
  title: string;
  subtitle: string;
  href: string;
}

export function normalizeSearchQuery(raw: string): string {
  return raw.trim().replace(/\s+/g, " ");
}

export function isLatestSearch(requestSeq: number, activeSeq: number): boolean {
  return requestSeq === activeSeq;
}

export function flattenSearchHits(result: GlobalSearchResult): FlatSearchHit[] {
  const hits: FlatSearchHit[] = [];
  for (const v of result.vehicles) {
    hits.push({
      group: "vehicles",
      id: v.id,
      title: v.name,
      subtitle: v.license_plate ?? "Brak rejestracji",
      href: "#vehicles",
    });
  }
  for (const d of result.drivers) {
    hits.push({
      group: "drivers",
      id: d.id,
      title: `${d.first_name} ${d.last_name}`,
      subtitle: d.active ? "Aktywny kierowca" : "Nieaktywny kierowca",
      href: "#drivers",
    });
  }
  for (const c of result.cards) {
    hits.push({
      group: "cards",
      id: c.id,
      title: c.label,
      subtitle: `•••• ${c.last4}`,
      href: "#dashboard",
    });
  }
  return hits;
}
