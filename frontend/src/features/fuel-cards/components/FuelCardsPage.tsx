import { useEffect, useRef, useState, type CSSProperties } from "react";
import { CreditCard, Plus, RefreshCw, SlidersHorizontal } from "lucide-react";
import { api } from "../../../shared/api/client";
import {
  browserPollingEnvironment,
  startPolling,
} from "../../../shared/api/polling";
import type {
  FuelCard,
  FuelCardList,
  FuelOperators,
} from "../../../shared/api/generated/contracts";
import { WidgetFrame } from "../../../shared/components/WidgetFrame";
import { EmptyState } from "../../../shared/components/EmptyState";
import { ErrorText } from "../../../shared/components/ErrorText";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useAuth } from "../../auth/AuthProvider";
import { useFuelLayout } from "../model/useFuelLayout";
import { fuelDay, fuelError } from "../model/messages";
import { kindLabels, statusLabels } from "../model/card-display";
import type { FuelSize } from "../model/layout";
import { FuelCardPreview } from "./FuelCardPreview";
import { FuelCardDialog } from "./FuelCardDialog";
import "./fuel-register.css";

export function FuelCardsPage({
  requestedCardId,
  onCardRequestHandled,
}: {
  requestedCardId: string | null;
  onCardRequestHandled: () => void;
}) {
  const { user } = useAuth();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const layout = useFuelLayout(user?.id);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [operator, setOperator] = useState("");
  const [kind, setKind] = useState("");
  const [assigned, setAssigned] = useState("");
  const [archived, setArchived] = useState("false");
  const [expired, setExpired] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [data, setData] = useState<FuelCardList | null>(null);
  const [operators, setOperators] = useState<FuelOperators>({
    items: [],
    pin_enabled: false,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<{
    identity: string | null;
    mode: "new" | "edit" | "detail";
  } | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const refresh = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!requestedCardId) return;
    opener.current = null;
    setSaved(false);
    setDialog({ identity: requestedCardId, mode: "detail" });
    onCardRequestHandled();
  }, [requestedCardId, onCardRequestHandled]);
  useEffect(() => {
    const query = search.trim();
    if (query === q) return;
    const timer = setTimeout(() => {
      setQ(query);
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [search, q]);
  useEffect(() => {
    if (!dialog) {
      const target = opener.current?.isConnected
        ? opener.current
        : refresh.current;
      target?.focus();
    }
  }, [dialog]);
  useEffect(() => {
    setData(null);
    setError(null);
    const polling = startPolling(
      async (signal) => {
        setLoading(true);
        setError(null);
        const params = new URLSearchParams({
          q,
          sort,
          page: String(page),
          page_size: String(size),
          profile: layout.profile,
        });
        for (const [key, value] of Object.entries({
          status,
          operator,
          kind,
          assigned,
          archived,
          expired,
        }))
          if (value !== "") params.set(key, value);
        try {
          const [cards, meta] = await Promise.all([
            api<FuelCardList>(`/fuel-cards?${params}`, { signal }),
            api<FuelOperators>("/fuel-cards/operators", { signal }),
          ]);
          if (!signal.aborted) {
            setData(cards);
            setOperators(meta);
            if (page > 1 && !cards.items.length) setPage(1);
          }
        } catch (err) {
          if (!signal.aborted)
            setError(
              fuelError(err, "Nie pobrano kart paliwowych. Ponów odczyt."),
            );
          throw err;
        } finally {
          if (!signal.aborted) setLoading(false);
        }
      },
      browserPollingEnvironment(),
      () => setLoading(false),
    );
    return () => polling.dispose();
  }, [
    q,
    status,
    operator,
    kind,
    assigned,
    archived,
    expired,
    sort,
    page,
    size,
    layout.profile,
    revision,
  ]);
  const open = (
    identity: string | null,
    mode: "new" | "edit" | "detail",
    button: HTMLButtonElement,
  ) => {
    opener.current = button;
    setSaved(false);
    setDialog({ identity, mode });
  };
  const config = layout.config;
  const items = data ? [...data.items] : [];
  if (layout.editing && config.order.length)
    items.sort((a, b) => {
      const ia = config.order.indexOf(a.id),
        ib = config.order.indexOf(b.id);
      return (ia < 0 ? 1001 : ia) - (ib < 0 ? 1001 : ib);
    });
  const move = (item: FuelCard, direction: number) => {
    const ids = [...config.order];
    for (const row of items) if (!ids.includes(row.id)) ids.push(row.id);
    const index = ids.indexOf(item.id),
      target = index + direction;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    layout.change({ ...config, order: ids.slice(0, 1000) });
  };
  const filter = (setter: (value: string) => void, value: string) => {
    setter(value);
    setPage(1);
  };
  const activeAdvancedFilters = [
    operator, kind, assigned, expired,
    archived !== "false" ? archived : "",
    sort !== "newest" ? sort : "",
  ].filter(Boolean).length;
  const advancedFilters = <>
    <label>
      Operator
      <select
        aria-label="Operator"
        value={operator}
        onChange={(event) => filter(setOperator, event.target.value)}
      >
        <option value="">Wszyscy</option>
        {operators.items.map((value) => (
          <option key={value}>{value}</option>
        ))}
      </select>
    </label>
    <label>
      Rodzaj
      <select
        aria-label="Rodzaj"
        value={kind}
        onChange={(event) => filter(setKind, event.target.value)}
      >
        <option value="">Wszystkie</option>
        {Object.entries(kindLabels).map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
    <label>
      Przypisanie
      <select
        aria-label="Przypisanie"
        value={assigned}
        onChange={(event) => filter(setAssigned, event.target.value)}
      >
        <option value="">Wszystkie</option>
        <option value="true">Przypisane do pojazdu</option>
        <option value="false">Nieprzypisane do pojazdu</option>
      </select>
    </label>
    <label>
      Archiwum
      <select
        aria-label="Archiwum"
        value={archived}
        onChange={(event) => filter(setArchived, event.target.value)}
      >
        <option value="false">Bieżące</option>
        <option value="true">Archiwalne</option>
      </select>
    </label>
    <label>
      Ważność
      <select
        aria-label="Ważność"
        value={expired}
        onChange={(event) => filter(setExpired, event.target.value)}
      >
        <option value="">Wszystkie</option>
        <option value="true">Wygasłe</option>
        <option value="false">Niewygasłe lub bez daty</option>
      </select>
    </label>
    <label>
      Sortowanie kart
      <select
        aria-label="Sortowanie kart"
        value={sort}
        onChange={(event) => filter(setSort, event.target.value)}
      >
        <option value="newest">Najnowsze</option>
        <option value="oldest">Najstarsze</option>
        <option value="expiry-asc">Najbliższa ważność</option>
        <option value="expiry-desc">Najdalsza ważność</option>
        <option value="custom">Własna kolejność</option>
      </select>
    </label>
  </>;
  return (
    <div className="fuel-page">
      <WidgetFrame title="Rejestr kart paliwowych" icon={CreditCard}>
        <div className="fuel-actions">
          {canEdit && (
            <button
              className="button button-primary"
              onClick={(event) => open(null, "new", event.currentTarget)}
            >
              <Plus size={16} aria-hidden="true" /> Dodaj kartę
            </button>
          )}
          <button
            ref={refresh}
            className="button button-secondary"
            disabled={loading}
            onClick={() => setRevision((v) => v + 1)}
          >
            <RefreshCw size={15} aria-hidden="true" /> Odśwież karty
          </button>
          <button
            className="button button-secondary"
            disabled={!layout.loaded || layout.busy || layout.editing}
            onClick={layout.begin}
          >
            <SlidersHorizontal size={15} aria-hidden="true" /> Zmień układ kart
          </button>
        </div>
        {layout.error && (
          <p role="alert">
            <ErrorText message={layout.error} />
            <button
              className="button button-secondary"
              onClick={
                layout.conflict ? () => void layout.rebase() : layout.retry
              }
            >
              {layout.conflict
                ? "Odczytaj układ i zachowaj szkic"
                : "Ponów odczyt układu"}
            </button>
          </p>
        )}
        {layout.editing && (
          <fieldset className="fuel-layout-editor">
            <legend>
              Układ kart —{" "}
              {layout.profile === "desktop" ? "komputer" : "telefon"}
            </legend>
            <label>
              Widok kart
              <select
                aria-label="Widok kart"
                value={config.view}
                disabled={layout.busy}
                onChange={(event) =>
                  layout.change({
                    ...config,
                    view: event.target.value as "list" | "tiles",
                  })
                }
              >
                <option value="list">Lista</option>
                <option value="tiles">Kafelki</option>
              </select>
            </label>
            <label>
              Kolumny kart
              <select
                aria-label="Kolumny kart"
                value={config.columns}
                disabled={layout.busy}
                onChange={(event) =>
                  layout.change({
                    ...config,
                    columns: Number(event.target.value),
                  })
                }
              >
                {Array.from(
                  { length: layout.profile === "desktop" ? 4 : 2 },
                  (_, i) => (
                    <option key={i + 1}>{i + 1}</option>
                  ),
                )}
              </select>
            </label>
            <label>
              Domyślny rozmiar kart
              <select
                aria-label="Domyślny rozmiar kart"
                value={config.defaultSize}
                disabled={layout.busy}
                onChange={(event) =>
                  layout.change({
                    ...config,
                    defaultSize: event.target.value as FuelSize,
                  })
                }
              >
                <option value="small">Mały</option>
                <option value="medium">Średni</option>
                <option value="large">Duży</option>
              </select>
            </label>
            <div className="fuel-actions">
              <button
                className="button button-primary"
                disabled={layout.busy || layout.conflict}
                onClick={() =>
                  void layout.save().then((saved) => {
                    if (saved) {
                      setSort("custom");
                      setPage(1);
                      setRevision((v) => v + 1);
                    }
                  })
                }
              >
                Zapisz układ kart
              </button>
              <button
                className="button button-secondary"
                disabled={layout.busy}
                onClick={layout.cancel}
              >
                Anuluj układ kart
              </button>
              <button
                className="button button-secondary"
                disabled={layout.busy}
                onClick={layout.reset}
              >
                Resetuj układ kart
              </button>
            </div>
            <p>
              Kolejność i rozmiar zmienisz poniżej klawiaturą. Reset dotyczy
              bieżącego profilu; zapis nie zmienia Pulpitu ani Pojazdów.
            </p>
          </fieldset>
        )}
        <div className="fuel-controls fuel-primary-controls">
          <label>
            Szukaj kart
            <input
              type="search"
              maxLength={100}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <label>
            Status
            <select
              aria-label="Status"
              value={status}
              onChange={(event) => filter(setStatus, event.target.value)}
            >
              <option value="">Wszystkie</option>
              {Object.entries(statusLabels).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {layout.profile === "compact" ? (
          <details className="fuel-filter-details">
            <summary>Filtry dodatkowe{activeAdvancedFilters > 0 && ` (${activeAdvancedFilters})`}</summary>
            <div className="fuel-controls">{advancedFilters}</div>
          </details>
        ) : <div className="fuel-controls fuel-advanced">{advancedFilters}</div>}
        {saved && <p role="status">Zapisano kartę paliwową.</p>}
        {loading && <p role="status">Pobieranie kart…</p>}
        {error && (
          <p role="alert">
            <ErrorText message={error} />
          </p>
        )}
        {data &&
          (items.length ? (
            <ul
              className={`fuel-register fuel-register-${config.view}`}
              style={
                {
                  "--fuel-columns": config.columns,
                  "--fuel-large-span": Math.min(2, config.columns),
                } as CSSProperties
              }
              aria-label="Karty paliwowe"
            >
              {items.map((item) => (
                <li
                  key={item.id}
                  data-size={config.sizes[item.id] ?? config.defaultSize}
                >
                  {config.view === "tiles" ? (
                    <FuelCardPreview
                      name={item.name}
                      operator={item.operator}
                      lastFour={item.last_four}
                      expiresOn={item.expires_on}
                      kind={item.kind as "vehicle" | "canister" | "other"}
                      status={item.status as "active" | "inactive" | "blocked"}
                      expired={item.expired}
                    />
                  ) : (
                    <div>
                      <h3>
                        {item.name} · {item.operator}
                      </h3>
                      <p>
                        {item.last_four
                          ? `•••• ${item.last_four}`
                          : "Brak końcówki numeru"}{" "}
                        · {fuelDay(item.expires_on)} ·{" "}
                        {statusLabels[item.status as keyof typeof statusLabels]}
                        {item.expired ? " · Wygasła" : ""}
                      </p>
                    </div>
                  )}
                  <div className="fuel-meta">
                    <p>
                      Identyfikator: {item.identifier}
                      {item.archived ? " · Archiwum" : ""}
                    </p>
                    <p>
                      {item.vehicle_name
                        ? `${item.vehicle_name}${item.license_plate ? ` · ${item.license_plate}` : ""}`
                        : "Brak przypisania do pojazdu"}
                    </p>
                  </div>
                  <div className="fuel-actions">
                    <button
                      className="button button-secondary"
                      onClick={(event) =>
                        open(item.id, "detail", event.currentTarget)
                      }
                    >
                      Szczegóły karty
                    </button>
                    {canEdit && (
                      <button
                        className="button button-secondary"
                        onClick={(event) =>
                          open(item.id, "edit", event.currentTarget)
                        }
                      >
                        Edytuj kartę
                      </button>
                    )}
                  </div>
                  {layout.editing && (
                    <div className="fuel-card-controls">
                      <label>
                        Rozmiar: {item.identifier}
                        <select
                          aria-label={`Rozmiar: ${item.identifier}`}
                          value={config.sizes[item.id] ?? config.defaultSize}
                          disabled={layout.busy}
                          onChange={(event) =>
                            layout.change({
                              ...config,
                              sizes: {
                                ...config.sizes,
                                [item.id]: event.target.value as FuelSize,
                              },
                            })
                          }
                        >
                          <option value="small">Mały</option>
                          <option value="medium">Średni</option>
                          <option value="large">Duży</option>
                        </select>
                      </label>
                      <button
                        className="button button-secondary"
                        disabled={layout.busy}
                        onClick={() => move(item, -1)}
                      >
                        Przesuń wcześniej: {item.identifier}
                      </button>
                      <button
                        className="button button-secondary"
                        disabled={layout.busy}
                        onClick={() => move(item, 1)}
                      >
                        Przesuń później: {item.identifier}
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              icon={CreditCard}
              title="Brak kart w tym widoku"
              description="Dodaj pierwszą kartę lub zmień wybrane filtry."
            />
          ))}
        {data && (
          <ListPagination
            label="Karty paliwowe"
            page={page}
            pageSize={size}
            total={data.total}
            loading={loading}
            onPage={setPage}
            onPageSize={(value) => {
              setSize(value);
              setPage(1);
            }}
          />
        )}
        {!canEdit && (
          <p>
            Masz dostęp do rejestru tylko do odczytu. Możesz personalizować
            własny układ.
          </p>
        )}
      </WidgetFrame>
      {dialog && (
        <FuelCardDialog
          key={`${user?.id}:${dialog.identity}:${dialog.mode}`}
          identity={dialog.identity}
          initialMode={dialog.mode}
          pinEnabled={operators.pin_enabled}
          onClose={() => setDialog(null)}
          onSaved={() => {
            opener.current = refresh.current;
            setDialog(null);
            setSaved(true);
            setRevision((v) => v + 1);
          }}
        />
      )}
    </div>
  );
}
