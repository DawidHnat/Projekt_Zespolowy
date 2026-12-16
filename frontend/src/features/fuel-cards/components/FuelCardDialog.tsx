import { Dialog, DialogHeader } from "../../../shared/components/Dialog";
import { useEffect, useRef, useState } from "react";
import { api } from "../../../shared/api/client";
import type {
  FuelCard,
  FuelAssignmentList,
  FuelAuditList,
} from "../../../shared/api/generated/contracts";
import { ErrorText } from "../../../shared/components/ErrorText";
import { ListPagination } from "../../../shared/components/ListPagination";
import { useAuth } from "../../auth/AuthProvider";
import { FuelCardPreview } from "./FuelCardPreview";
import { FuelCardForm } from "./FuelCardForm";
import { FuelPinPanel } from "./FuelPinPanel";
import { fuelError, fuelTime } from "../model/messages";

export function FuelCardDialog({
  identity,
  initialMode,
  pinEnabled,
  onClose,
  onSaved,
}: {
  identity: string | null;
  initialMode: "new" | "edit" | "detail";
  pinEnabled: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { user } = useAuth();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState(initialMode);
  const [writing, setWriting] = useState(false);
  const [item, setItem] = useState<FuelCard | null>(null);
  const [history, setHistory] = useState<FuelAssignmentList | null>(null);
  const [audit, setAudit] = useState<FuelAuditList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    if (mode === "new" || mode === "edit")
      dialog.current?.querySelector<HTMLInputElement>("form input")?.focus();
  }, [mode, item?.id]);
  useEffect(() => {
    if (!identity) return;
    const controller = new AbortController();
    setError(null);
    setHistory(null);
    const tasks = [
      api<FuelCard>(`/fuel-cards/${identity}`, {
        signal: controller.signal,
      }).then((result) => {
        if (!controller.signal.aborted) setItem(result);
      }),
      api<FuelAssignmentList>(
        `/fuel-cards/${identity}/assignments?page=${page}&page_size=${size}`,
        { signal: controller.signal },
      ).then((result) => {
        if (!controller.signal.aborted) setHistory(result);
      }),
    ];
    if (user?.role === "admin")
      tasks.push(
        api<FuelAuditList>(
          `/fuel-cards/${identity}/access-log?page=1&page_size=25`,
          { signal: controller.signal },
        ).then((result) => {
          if (!controller.signal.aborted) setAudit(result);
        }),
      );
    Promise.all(tasks).catch((err) => {
      if (!controller.signal.aborted)
        setError(fuelError(err, "Nie pobrano szczegółów karty. Ponów odczyt."));
    });
    return () => controller.abort();
  }, [identity, user?.role, page, size, revision]);
  const title =
    mode === "new"
      ? "Dodaj kartę paliwową"
      : mode === "edit"
        ? "Edytuj kartę paliwową"
        : "Szczegóły karty paliwowej";
  return (
    <Dialog
      ref={dialog}
      className="fuel-dialog"
      aria-labelledby="fuel-dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!writing) onClose();
      }}
    >
      <DialogHeader id="fuel-dialog-title" title={title} disabled={writing} onClose={onClose} />
      {error && (
        <p role="alert">
          <ErrorText message={error} />
          <button
            type="button"
            className="button button-secondary"
            onClick={() => setRevision((v) => v + 1)}
          >
            Ponów odczyt karty
          </button>
        </p>
      )}
      {identity && !item && !error && <p role="status">Pobieranie karty…</p>}
      {mode === "new" ? (
        <FuelCardForm
          onBusy={setWriting}
          initial={null}
          onSaved={onSaved}
          onCancel={onClose}
        />
      ) : item && mode === "edit" ? (
        <FuelCardForm
          onBusy={setWriting}
          initial={item}
          onSaved={onSaved}
          onCancel={() => setMode("detail")}
        />
      ) : (
        item && (
          <>
            <FuelCardPreview
              name={item.name}
              operator={item.operator}
              lastFour={item.last_four}
              expiresOn={item.expires_on}
              kind={item.kind as "vehicle" | "canister" | "other"}
              status={item.status as "active" | "inactive" | "blocked"}
              expired={item.expired}
            />
            <p>
              Identyfikator: {item.identifier}
              {item.archived ? " · Archiwum" : ""}
            </p>
            <p>
              Przypisanie:{" "}
              {item.vehicle_name
                ? `${item.vehicle_name}${item.license_plate ? ` · ${item.license_plate}` : ""}`
                : "Brak przypisania do pojazdu"}
            </p>
            <div className="fuel-actions">
              {canEdit && (
                <button
                  className="button button-secondary"
                  onClick={() => setMode("edit")}
                >
                  Edytuj kartę
                </button>
              )}
              <button
                className="button button-secondary"
                onClick={() => setRevision((v) => v + 1)}
              >
                Odśwież kartę
              </button>
              <button className="button button-secondary" onClick={onClose}>
                Zamknij szczegóły
              </button>
            </div>
            {user?.role === "admin" ? (
              <FuelPinPanel
                card={item}
                enabled={pinEnabled}
                onChanged={() => setRevision((v) => v + 1)}
              />
            ) : (
              <p>
                PIN jest chroniony i dostępny wyłącznie administratorowi na
                jawną prośbę.
              </p>
            )}
            <FuelPurchases key={item.id} cardId={item.id} />
            <section aria-label="Historia przypisań">
              <h3>Historia przypisań</h3>
              {history ? (
                history.items.length ? (
                  <ol>
                    {history.items.map((entry) => (
                      <li key={entry.id}>
                        <strong>
                          {entry.vehicle_name}
                          {entry.license_plate
                            ? ` · ${entry.license_plate}`
                            : ""}
                        </strong>
                        <p>
                          {fuelTime(entry.started_at)} —{" "}
                          {entry.ended_at
                            ? fuelTime(entry.ended_at)
                            : "obecnie"}{" "}
                          · {entry.author}
                        </p>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p>Brak historii przypisań.</p>
                )
              ) : (
                !error && <p role="status">Pobieranie historii…</p>
              )}
              {history && (
                <ListPagination
                  label="Przypisania karty"
                  page={page}
                  pageSize={size}
                  total={history.total}
                  onPage={setPage}
                  onPageSize={(value) => {
                    setSize(value);
                    setPage(1);
                  }}
                />
              )}
            </section>
            {user?.role === "admin" && audit && (
              <details>
                <summary>Audyt dostępu i zmian — ostatnie 25 wpisów</summary>
                <ul>
                  {audit.items.map((entry, index) => (
                    <li key={`${entry.occurred_at}:${index}`}>
                      {(
                        {
                          created: "Utworzono kartę",
                          updated: "Zmieniono kartę",
                          archived: "Zarchiwizowano kartę",
                          restored: "Przywrócono kartę",
                          purchases_imported: "Zaimportowano zakupy karty",
                          pin_set: "Zapisano PIN",
                          pin_cleared: "Usunięto PIN",
                          pin_denied: "Odmówiono dostępu do PIN-u",
                          pin_revealed: "Ujawniono PIN",
                        } as Record<string, string>
                      )[entry.action] ?? "Zmieniono kartę"}{" "}
                      · {entry.author} · {fuelTime(entry.occurred_at)}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )
      )}
      {identity && !item && (
        <button
          type="button"
          className="button button-secondary"
          onClick={onClose}
        >
          Zamknij
        </button>
      )}
    </Dialog>
  );
}
import { FuelPurchases } from "./FuelPurchases";
