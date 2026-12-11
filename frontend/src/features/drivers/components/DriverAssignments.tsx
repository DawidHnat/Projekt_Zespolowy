import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../../shared/api/client";
import type {
  DriverAssignmentList,
  DriverAssignmentResult,
  DriverProfile,
} from "../../../shared/api/generated/contracts";
import { ListPagination } from "../../../shared/components/ListPagination";
import { VehiclePicker } from "../../fleet/components/VehiclePicker";
import { useFleet } from "../../fleet/model/FleetProvider";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

const time = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat("pl-PL", {
        timeZone: "Europe/Warsaw",
        dateStyle: "short",
        timeStyle: "short",
      }).format(new Date(value))
    : "Nieznana data";
export function DriverAssignments({
  profile,
  startRequest = 0,
  canEdit,
  onProfile,
  onDirty,
  onBusy,
}: {
  profile: DriverProfile;
  startRequest?: number;
  canEdit: boolean;
  onProfile: (value: DriverProfile) => void;
  onDirty: (value: boolean) => void;
  onBusy?: (value: boolean) => void;
}) {
  const fleet = useFleet();
  const [filter, setFilter] = useState("current");
  const [page, setPage] = useState(1);
  const [pageSize, setSize] = useState(10);
  const [data, setData] = useState<DriverAssignmentList | null>(null);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selection, setSelection] = useState<{
    id: string;
    name: string;
  } | null>(null);
  const [adding, setAdding] = useState(startRequest > 0);
  const picker = useRef<HTMLDivElement>(null);
  useEffect(() => { if (startRequest > 0) setAdding(true); }, [startRequest]);
  useEffect(() => { if (adding) picker.current?.querySelector<HTMLInputElement>("input")?.focus(); }, [adding]);
  useEffect(() => { onBusy?.(busy); return () => onBusy?.(false); }, [busy, onBusy]);
  useEffect(() => {
    onDirty(!!selection || busy);
    return () => onDirty(false);
  }, [selection, busy, onDirty]);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setData(null);
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (filter !== "all") query.set("active", String(filter === "current"));
    api<DriverAssignmentList>(`/drivers/${profile.id}/assignments?${query}`, {
      signal: controller.signal,
    })
      .then((value) => {
        if (!controller.signal.aborted) {
          setData(value);
          if (page > 1 && !value.items.length) setPage(1);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted)
          setError(withErrorReference("Nie można pobrać przypisań. Ponów odczyt.", err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [profile.id, page, pageSize, filter, revision]);
  const refresh = async () => {
    setError(null);
    setBusy(true);
    try {
      onProfile(await api<DriverProfile>(`/drivers/${profile.id}`));
      setRevision((value) => value + 1);
    } catch (err) {
      setError(withErrorReference("Nie można odświeżyć kierowcy. Zachowano widoczne dane.", err));
    } finally {
      setBusy(false);
    }
  };
  const mutate = async (assignmentId?: string) => {
    if (busy || (!assignmentId && !selection)) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api<DriverAssignmentResult>(
        assignmentId
          ? `/drivers/${profile.id}/assignments/${assignmentId}/close`
          : `/drivers/${profile.id}/assignments`,
        {
          method: assignmentId ? "PATCH" : "POST",
          body: JSON.stringify({
            version: profile.version,
            ...(!assignmentId ? { vehicle_id: selection!.id } : {}),
          }),
        },
      );
      onProfile({ ...profile, version: result.driver_version });
      setSelection(null);
      setAdding(false);
      onDirty(false);
      setNotice(
        assignmentId
          ? "Zakończono przypisanie. Historia została zachowana."
          : "Pojazd został przypisany.",
      );
      setRevision((value) => value + 1);
      try {
        onProfile(await api<DriverProfile>(`/drivers/${profile.id}`));
      } catch (err) {
        setError(withErrorReference(
          "Zapis został potwierdzony. Odśwież dane kierowcy, aby zobaczyć aktualne podsumowanie.", err,
        ));
      }
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "LICENSE_INCOMPATIBLE"
          ? `${err.message} Przypisanie z potwierdzoną niezgodnością kategorii jest zablokowane.`
          : err instanceof ApiError && err.status === 409
            ? "Dane zmieniły się lub przypisanie już istnieje. Odśwież przypisania przed ponowieniem. Twój wybór został zachowany."
            : withErrorReference("Nie udało się potwierdzić zapisu. Odśwież przypisania i sprawdź bieżący stan. Twój wybór został zachowany.", err),
      );
    } finally {
      setBusy(false);
    }
  };
  return (
    <section
      className="driver-assignments"
      aria-label="Pojazdy i historia kierowcy"
    >
      <h3>Przypisane pojazdy</h3>
      <p>
        Bieżące przypisania: {profile.vehicles_total}. Tutaj wybierasz pojazdy kierowcy. Zakończenie przypisania przenosi je do historii.
      </p>
      <div className="driver-actions">
        <div className="driver-assignment-filters" role="group" aria-label="Pokaż przypisania">
          {([["current", "Aktualne pojazdy"], ["history", "Historia"], ["all", "Wszystkie"]] as const).map(([value, label]) =>
            <button type="button" className="button button-secondary" key={value} aria-pressed={filter === value} disabled={busy}
              onClick={() => { setFilter(value); setPage(1); setData(null); }}>{label}</button>)}
        </div>
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void refresh()}
        >
          Odśwież przypisania
        </button>
        {canEdit && profile.active && (
          <button
            className="button button-primary"
            data-assign-trigger
            disabled={busy || adding}
            onClick={() => setAdding(true)}
          >
            Przypisz pojazd
          </button>
        )}
      </div>
      {error && <FeedbackMessage tone="error"><ErrorText message={error} /></FeedbackMessage>}
      {notice && <FeedbackMessage tone="success">{notice}</FeedbackMessage>}
      {adding && (
        <div ref={picker} className="driver-assign-form">
          <VehiclePicker
            selected={selection}
            onSelect={setSelection}
            disabled={busy}
            legend="Pojazd do przypisania"
            searchLabel="Znajdź pojazd do przypisania"
            paginationLabel="Pojazdy do przypisania"
          />
          <p>
            Przypisanie zacznie obowiązywać po zapisie. Pojazd może mieć także
            innych kierowców.
          </p>
          <div className="driver-actions">
            <button
              className="button button-primary"
              disabled={!selection || busy}
              onClick={() => void mutate()}
            >
              Zapisz przypisanie
            </button>
            <button
              className="button button-secondary"
              disabled={busy}
              onClick={() => {
                setAdding(false);
                setSelection(null);
              }}
            >
              Anuluj przypisanie
            </button>
          </div>
        </div>
      )}
      {loading && <FeedbackMessage tone="info">Pobieranie przypisań…</FeedbackMessage>}
      {data && (
        <>
          {!data.items.length && <p>Brak przypisań w tym widoku.</p>}
          <ul className="driver-assignment-list">
            {data.items.map((item) => (
              <li key={item.id}>
                <strong>
                  {item.vehicle.name}
                  {item.vehicle.license_plate
                    ? ` · ${item.vehicle.license_plate}`
                    : ""}
                </strong>
                <span>
                  {item.active ? "Bieżące" : "Zakończone"}
                  {item.vehicle.archived ? " · Pojazd w archiwum" : ""}
                  {!item.vehicle.active ? " · Pojazd nieaktywny" : ""}
                </span>
                <span>
                  Od: {time(item.started_at)}
                  {!item.active ? ` · Do: ${time(item.ended_at)}` : ""}
                </span>
                {item.compatibility && (
                  <span>
                    Zgodność kategorii:{" "}
                    {item.compatibility.status === "compatible"
                      ? "Zgodne"
                      : item.compatibility.status === "incompatible"
                        ? "Niezgodne"
                        : "Niezweryfikowane"}
                    {item.compatibility.required_category
                      ? ` (wymagana kat. ${item.compatibility.required_category})`
                      : ""}
                  </span>
                )}
                {item.compatibility?.historical_warning && (
                  <small>{item.compatibility.historical_warning}</small>
                )}
                {!item.start_known && (
                  <small>Początek starego przypisania nie jest znany.</small>
                )}
                <div className="driver-actions">
                  <button
                    className="button button-secondary"
                    onClick={() => fleet.inspect(item.vehicle.id)}
                  >
                    Szczegóły pojazdu
                  </button>
                  {canEdit && item.active && (
                    <button
                      className="button button-secondary"
                      disabled={busy}
                      onClick={() => void mutate(item.id)}
                    >
                      Zakończ przypisanie
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
          <ListPagination
            label="Przypisania kierowcy"
            page={page}
            pageSize={pageSize}
            total={data.total}
            loading={loading || busy}
            onPage={setPage}
            onPageSize={(size) => {
              setSize(size);
              setPage(1);
            }}
          />
        </>
      )}

    </section>
  );
}
