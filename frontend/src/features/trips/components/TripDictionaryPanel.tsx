import { useEffect, useId, useState, type FormEvent } from "react";
import { Archive, BookOpen, MapPin, Plus, RotateCcw, Tag } from "lucide-react";
import { api } from "../../../shared/api/client";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { ListPagination } from "../../../shared/components/ListPagination";
import {
  dictionaryError,
  dictionaryValidation,
  type DictionaryKind,
  type TripDictionaryEntry,
} from "../model/dictionary";

export function TripDictionaryPanel({
  canEdit,
  onPurposesChanged,
}: {
  canEdit: boolean;
  onPurposesChanged?: (purposes: TripDictionaryEntry[]) => void;
}) {
  const id = useId();
  const [kind, setKind] = useState<DictionaryKind>("purpose");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [items, setItems] = useState<TripDictionaryEntry[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editAddress, setEditAddress] = useState("");
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({
      kind,
      include_archived: String(includeArchived),
      page: String(page),
      page_size: String(pageSize),
    });
    api<{ items: TripDictionaryEntry[]; total?: number }>(`/trips/dictionary?${params}`, {
      signal: controller.signal,
    })
      .then((res) => {
        if (controller.signal.aborted) return;
        setItems(res.items);
        setTotal(typeof res.total === "number" ? res.total : res.items.length);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(dictionaryError(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [kind, includeArchived, page, pageSize, reloadTick]);

  useEffect(() => {
    if (!onPurposesChanged) return;
    const controller = new AbortController();
    const params = new URLSearchParams({
      kind: "purpose",
      include_archived: "false",
      page: "1",
      page_size: "200",
    });
    api<{ items: TripDictionaryEntry[] }>(`/trips/dictionary?${params}`, {
      signal: controller.signal,
    })
      .then((res) => {
        if (!controller.signal.aborted) {
          onPurposesChanged(res.items.filter((e) => e.kind === "purpose" && !e.archived));
        }
      })
      .catch(() => {
        // Non-blocking: list error is handled by the main effect.
      });
    return () => controller.abort();
  }, [reloadTick, onPurposesChanged]);

  const visible = items.filter(
    (entry) => entry.kind === kind && (includeArchived || !entry.archived),
  );

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    const validation = dictionaryValidation(name, kind === "place" ? address : "");
    if (validation) {
      setError(validation);
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api<TripDictionaryEntry>("/trips/dictionary", {
        method: "POST",
        body: JSON.stringify({
          kind,
          name: name.trim(),
          address: kind === "place" ? address.trim() || null : null,
        }),
      });
      setName("");
      setAddress("");
      setNotice(kind === "purpose" ? "Dodano cel do słownika." : "Dodano miejsce do słownika.");
      setReloadTick((v) => v + 1);
    } catch (err) {
      setError(dictionaryError(err));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async (entry: TripDictionaryEntry) => {
    const validation = dictionaryValidation(editName, entry.kind === "place" ? editAddress : "");
    if (validation) {
      setError(validation);
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api<TripDictionaryEntry>(`/trips/dictionary/${encodeURIComponent(entry.id)}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim(),
          ...(entry.kind === "place" ? { address: editAddress.trim() || null } : {}),
          version: entry.version,
        }),
      });
      setEditingId(null);
      setNotice("Zapisano zmianę wpisu słownika.");
      setReloadTick((v) => v + 1);
    } catch (err) {
      setError(dictionaryError(err));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleArchive = async (entry: TripDictionaryEntry) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api<TripDictionaryEntry>(`/trips/dictionary/${encodeURIComponent(entry.id)}`, {
        method: "PATCH",
        body: JSON.stringify({ archived: !entry.archived, version: entry.version }),
      });
      setNotice(entry.archived ? "Przywrócono wpis słownika." : "Zarchiwizowano wpis słownika.");
      setReloadTick((v) => v + 1);
    } catch (err) {
      setError(dictionaryError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="widget" aria-label="Słownik miejsc i celów przejazdu" aria-busy={loading || busy}>
      <header className="mileage-section-heading">
        <div>
          <h3>
            <BookOpen size={17} aria-hidden="true" /> Słownik miejsc i celów
          </h3>
          <p>
            Zapisuj powtarzalne cele i miejsca. Zmiana lub archiwizacja wpisu nie zmienia
            wcześniej zapisanych przejazdów.
          </p>
        </div>
        <div role="tablist" aria-label="Rodzaj wpisów słownika" style={{ display: "flex", gap: 8 }}>
          <button
            type="button"
            role="tab"
            aria-selected={kind === "purpose"}
            className={`button ${kind === "purpose" ? "button-primary" : "button-secondary"}`}
            onClick={() => {
              setKind("purpose");
              setPage(1);
              setEditingId(null);
              setError(null);
            }}
          >
            <Tag size={14} aria-hidden="true" /> Cele
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={kind === "place"}
            className={`button ${kind === "place" ? "button-primary" : "button-secondary"}`}
            onClick={() => {
              setKind("place");
              setPage(1);
              setEditingId(null);
              setError(null);
            }}
          >
            <MapPin size={14} aria-hidden="true" /> Miejsca
          </button>
        </div>
      </header>

      <label style={{ display: "inline-flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
        <input
          type="checkbox"
          checked={includeArchived}
          onChange={(e) => {
            setIncludeArchived(e.target.checked);
            setPage(1);
          }}
        />
        Pokaż zarchiwizowane
      </label>

      {canEdit && (
        <form
          onSubmit={handleCreate}
          aria-label={kind === "purpose" ? "Dodaj cel przejazdu" : "Dodaj miejsce"}
          style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "flex-end", marginBottom: 12 }}
        >
          <div style={{ flex: "1 1 220px" }}>
            <label htmlFor={`${id}-name`}>
              {kind === "purpose" ? "Nazwa celu" : "Nazwa miejsca"}
            </label>
            <input
              id={`${id}-name`}
              maxLength={200}
              value={name}
              disabled={busy}
              onChange={(e) => {
                setName(e.target.value);
                setError(null);
              }}
            />
          </div>
          {kind === "place" && (
            <div style={{ flex: "1 1 240px" }}>
              <label htmlFor={`${id}-address`}>Adres (opcjonalnie)</label>
              <input
                id={`${id}-address`}
                maxLength={500}
                value={address}
                disabled={busy}
                onChange={(e) => {
                  setAddress(e.target.value);
                  setError(null);
                }}
              />
            </div>
          )}
          <button className="button button-primary" type="submit" disabled={busy}>
            <Plus size={15} aria-hidden="true" /> Dodaj wpis
          </button>
        </form>
      )}

      {error && (
        <p className="form-error" role="alert">
          <ErrorText message={error} />
        </p>
      )}
      {notice && (
        <p className="auth-notice" role="status">
          {notice}
        </p>
      )}

      {!loading && visible.length === 0 && (
        <EmptyState
          icon={kind === "purpose" ? Tag : MapPin}
          title={kind === "purpose" ? "Brak zapisanych celów" : "Brak zapisanych miejsc"}
          description={
            canEdit
              ? "Dodaj pierwszy wpis powyżej, aby szybciej uzupełniać ewidencję."
              : "Słownik nie zawiera jeszcze aktywnych wpisów."
          }
        />
      )}

      {visible.length > 0 && (
        <ul aria-label="Lista wpisów słownika" style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: 8 }}>
          {visible.map((entry) => (
            <li
              key={entry.id}
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 8,
                padding: "8px 10px",
                borderRadius: 10,
                border: "1px solid var(--border)",
              }}
            >
              {editingId === entry.id ? (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, flex: 1 }}>
                  <input
                    aria-label="Edytuj nazwę wpisu"
                    maxLength={200}
                    value={editName}
                    disabled={busy}
                    onChange={(e) => setEditName(e.target.value)}
                  />
                  {entry.kind === "place" && (
                    <input
                      aria-label="Edytuj adres miejsca"
                      maxLength={500}
                      value={editAddress}
                      disabled={busy}
                      onChange={(e) => setEditAddress(e.target.value)}
                    />
                  )}
                  <button
                    className="button button-primary"
                    type="button"
                    disabled={busy}
                    onClick={() => void handleSaveEdit(entry)}
                  >
                    Zapisz
                  </button>
                  <button
                    className="button button-secondary"
                    type="button"
                    disabled={busy}
                    onClick={() => setEditingId(null)}
                  >
                    Anuluj
                  </button>
                </div>
              ) : (
                <>
                  <div>
                    <strong>{entry.name}</strong>
                    {entry.address && <small style={{ display: "block" }}>{entry.address}</small>}
                    {entry.archived && <small style={{ display: "block" }}>Zarchiwizowany</small>}
                  </div>
                  {canEdit && (
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        className="button button-secondary"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setEditingId(entry.id);
                          setEditName(entry.name);
                          setEditAddress(entry.address ?? "");
                          setError(null);
                        }}
                      >
                        Zmień
                      </button>
                      <button
                        className="button button-secondary"
                        type="button"
                        disabled={busy}
                        onClick={() => void handleToggleArchive(entry)}
                      >
                        {entry.archived ? (
                          <>
                            <RotateCcw size={14} aria-hidden="true" /> Przywróć
                          </>
                        ) : (
                          <>
                            <Archive size={14} aria-hidden="true" /> Archiwizuj
                          </>
                        )}
                      </button>
                    </div>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {total > pageSize && (
        <ListPagination
          page={page}
          pageSize={pageSize}
          total={total}
          loading={loading || busy}
          label="Wpisy słownika"
          onPage={setPage}
          onPageSize={(size) => {
            setPageSize(size);
            setPage(1);
          }}
        />
      )}
    </section>
  );
}
