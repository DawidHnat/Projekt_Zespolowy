import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Search } from "lucide-react";
import { api } from "../../shared/api/client";
import { withErrorReference } from "../../shared/api/error-reference";
import {
  flattenSearchHits,
  isLatestSearch,
  normalizeSearchQuery,
  type FlatSearchHit,
  type GlobalSearchResult,
} from "../../shared/api/global-search";
import { ErrorText } from "../../shared/components/ErrorText";

export function GlobalSearch({
  onSelectHit,
}: {
  onSelectHit?: (hit: FlatSearchHit) => void;
} = {}) {
  const [rawQuery, setRawQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GlobalSearchResult | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const seqRef = useRef(0);
  const query = normalizeSearchQuery(rawQuery);

  useEffect(() => {
    if (!query) {
      seqRef.current += 1;
      setLoading(false);
      setError(null);
      setResult(null);
      return;
    }
    const seq = ++seqRef.current;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setResult(null);
    setActiveIndex(0);
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ q: query, limit: "5" });
      api<GlobalSearchResult>(`/search?${params}`, { signal: controller.signal })
        .then((data) => {
          if (!isLatestSearch(seq, seqRef.current) || controller.signal.aborted) return;
          setResult(data);
          setActiveIndex(0);
        })
        .catch((err) => {
          if (!isLatestSearch(seq, seqRef.current) || controller.signal.aborted) return;
          setResult(null);
          setError(withErrorReference("Nie udało się wykonać wyszukiwania.", err));
        })
        .finally(() => {
          if (isLatestSearch(seq, seqRef.current) && !controller.signal.aborted) {
            setLoading(false);
          }
        });
    }, 180);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const hits: FlatSearchHit[] =
    !loading && !error && result && normalizeSearchQuery(result.query) === query
      ? flattenSearchHits(result)
      : [];

  const selectHit = (hit: FlatSearchHit) => {
    if (onSelectHit) {
      onSelectHit(hit);
    } else {
      window.location.hash = hit.href;
    }
    setOpen(false);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      return;
    }
    if (!open || loading || error || !hits.length) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((idx) => (idx + 1) % hits.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((idx) => (idx - 1 + hits.length) % hits.length);
    } else if (event.key === "Enter" && hits[activeIndex]) {
      event.preventDefault();
      selectHit(hits[activeIndex]);
    }
  };

  return (
    <div style={{ position: "relative" }}>
      <label className="module-search">
        <Search size={17} aria-hidden="true" />
        <input
          type="search"
          value={rawQuery}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setRawQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={onKeyDown}
          placeholder="Szukaj pojazdu, kierowcy…"
          aria-label="Wyszukiwanie globalne"
        />
      </label>
      {open && query && (
        <section
          aria-label="Wyniki wyszukiwania globalnego"
          className="widget"
          style={{
            position: "absolute",
            top: "calc(100% + 6px)",
            right: 0,
            minWidth: 280,
            maxWidth: 360,
            zIndex: 40,
            padding: 12,
          }}
        >
          {loading && <p role="status">Wyszukiwanie…</p>}
          {error && (
            <p className="form-error" role="alert">
              <ErrorText message={error} />
            </p>
          )}
          {!loading && !error && hits.length === 0 && <p>Brak pasujących rekordów.</p>}
          {!loading && !error && hits.length > 0 && (
            <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: 6 }}>
              {hits.map((hit, idx) => (
                <li key={`${hit.group}-${hit.id}`}>
                  <button
                    type="button"
                    className={`button ${idx === activeIndex ? "button-primary" : "button-secondary"}`}
                    style={{ width: "100%", justifyContent: "space-between", textAlign: "left" }}
                    onClick={() => selectHit(hit)}
                  >
                    <span>
                      <strong>{hit.title}</strong>
                      <small style={{ display: "block" }}>{hit.subtitle}</small>
                    </span>
                    <small>
                      {hit.group === "vehicles"
                        ? "Pojazd"
                        : hit.group === "drivers"
                          ? "Kierowca"
                          : "Karta"}
                    </small>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
