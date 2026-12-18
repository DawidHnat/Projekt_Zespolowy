import { Dialog } from "../../../shared/components/Dialog";
import { PermissionButton } from "../../../shared/components/PermissionButton";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { DriverPhoto, DriverPhotoEditor } from "./DriverPhoto";
import { formatPhone } from "../model/phone";
import { X, UserRound, Car, Mail, Phone } from "lucide-react";
import { api } from "../../../shared/api/client";
import type { DriverProfile } from "../../../shared/api/generated/contracts";
import { trapDialogFocus } from "../../../shared/components/dialog-focus";
import { useAuth } from "../../auth/AuthProvider";
import { useDrivers } from "../model/DriverContext";
import { DriverForm } from "./DriverForm";
import { DriverAssignments } from "./DriverAssignments";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

export type DriverPanel = {
  id: string | null;
  mode: "view" | "edit" | "assignments" | "create";
};
export function DriverDetailsPanel({
  panel,
  onClose,
}: {
  panel: DriverPanel;
  onClose: () => void;
}) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [assignRequest, setAssignRequest] = useState(0);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [formBusy, setFormBusy] = useState(false);
  const [assignmentBusy, setAssignmentBusy] = useState(false);
  const busy = photoBusy || formBusy || assignmentBusy;
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const { user } = useAuth();
  const { refresh } = useDrivers();
  const canEdit = user?.role === "admin" || user?.role === "editor";
  const [mode, setMode] = useState(panel.mode);
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [loading, setLoading] = useState(!!panel.id);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [formDirty, setFormDirty] = useState(false);
  const [assignmentDirty, setAssignmentDirty] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  useLayoutEffect(() => {
    const node = dialog.current;
    node?.showModal();
    return () => node?.close();
  }, []);
  useEffect(() => {
    if (!panel.id) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<DriverProfile>(`/drivers/${panel.id}`, { signal: controller.signal })
      .then((value) => {
        if (!controller.signal.aborted) setProfile(value);
      })
      .catch((err) => {
        if (!controller.signal.aborted)
          setError(withErrorReference("Nie można pobrać kierowcy. Nie pokazujemy danych innej osoby.", err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [panel.id, revision]);
  useEffect(() => {
    if (mode === "view" && profile && !tabs.current.some(tab => tab === document.activeElement)) {
      heading.current?.focus();
    }
  }, [mode, profile?.id]);
  const close = () => {
    if (busy) return;
    if (
      (!formDirty && !assignmentDirty && !photoBusy) ||
      window.confirm(
        "Masz niezapisane dane kierowcy lub wybór pojazdu. Odrzucić zmiany?",
      )
    )
      onClose();
  };
  const updated = useCallback(
    (value: DriverProfile) => {
      setProfile(value);
      refresh();
    },
    [refresh],
  );
  const saved = (value: DriverProfile) => {
    updated(value);
    setMode("view");
    setFormDirty(false);
    setNotice("Dane kierowcy zostały zapisane.");
  };
  return (
    <Dialog
      ref={dialog}
      className="widget-settings-dialog driver-details-dialog"
      data-mode={mode}
      aria-labelledby={titleId}
      onKeyDown={trapDialogFocus}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <header className="panel-header">
        <div className="driver-profile-heading">
          {profile && <DriverPhoto profile={profile} />}
          <div><span className="eyebrow">KIEROWCA</span>
          <h2 ref={heading} tabIndex={-1} id={titleId}>
            {profile?.display_name ||
              (mode === "create" ? "Nowy kierowca" : "Dane kierowcy")}
          </h2>
          {profile && <p className="driver-profile-meta">
            {profile.identifier || "Identyfikator do uzupełnienia"}
            <span className="driver-status" data-active={profile.active}>
              {profile.active ? "Aktywny" : "Nieaktywny"}
            </span>
          </p>}</div>
        </div>
        <button
          className="icon-button"
          aria-label="Zamknij panel kierowcy"
          disabled={busy}
          onClick={close}
        >
          <X size={20} aria-hidden="true" />
        </button>
      </header>
      {profile && <div className="driver-profile-tabs" role="tablist" aria-label="Profil kierowcy">
        {(["Dane kierowcy", "Pojazdy"] as const).map((label, index) => {
          const selected = index === 1 ? mode === "assignments" : mode !== "assignments";
          const switchTab = () => {
            if (busy) return;
            if ((formDirty || assignmentDirty) && !window.confirm("Masz niezapisane zmiany. Odrzucić je?")) return;
            setFormDirty(false); setAssignmentDirty(false); setAssignRequest(0); setMode(index === 1 ? "assignments" : "view");
          };
          return <button key={label} ref={node => { tabs.current[index] = node; }} role="tab" type="button"
            disabled={busy} id={`${titleId}-tab-${index}`} aria-controls={`${titleId}-content-${index}`}
            aria-selected={selected} tabIndex={selected ? 0 : -1} onClick={switchTab}
            onKeyDown={event => { if (["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) {
              event.preventDefault(); const target = event.key === "Home" ? 0 : event.key === "End" ? 1 : 1 - index;
              tabs.current[target]?.focus(); tabs.current[target]?.click();
            } }}>
            {index === 0 ? <UserRound size={18} aria-hidden="true" /> : <Car size={18} aria-hidden="true" />}
            {label}{index === 1 && <span className="driver-count">{profile.vehicles_total}</span>}
          </button>;
        })}
      </div>}
      <div className="driver-panel-content">
        {notice && <FeedbackMessage tone="success">{notice}</FeedbackMessage>}
        {loading && <FeedbackMessage tone="info">Pobieranie danych kierowcy…</FeedbackMessage>}
        {error && (
          <FeedbackMessage tone="error">
            <p><ErrorText message={error} /></p>
            <button
              className="button button-secondary"
              onClick={() => setRevision((value) => value + 1)}
            >
              Ponów kierowcę
            </button>
          </FeedbackMessage>
        )}
        <div role={profile ? "tabpanel" : undefined} id={`${titleId}-content-0`} aria-labelledby={profile ? `${titleId}-tab-0` : undefined} hidden={mode === "assignments"}>
        {((mode === "create" && !panel.id) || (mode === "edit" && profile)) &&
        canEdit ? (
          <DriverForm
            key={profile?.id || "new"}
            profile={profile}
            onBusy={setFormBusy}
            onDirty={setFormDirty}
            onSaved={saved}
            onCancel={() => {
              setFormDirty(false);
              if (profile) setMode("view");
              else onClose();
            }}
          />
        ) : (
          profile && (
            <>
              <div className="driver-section-heading"><h3>Dane kontaktowe i uprawnienia</h3></div>
              {profile.needs_completion && <p>Dane do uzupełnienia</p>}
              <dl className="driver-profile-fields">
                <div>
                  <dt>Imię</dt>
                  <dd>{profile.first_name || "Do uzupełnienia"}</dd>
                </div>
                <div>
                  <dt>Nazwisko</dt>
                  <dd>{profile.last_name || "Do uzupełnienia"}</dd>
                </div>
                <div>
                  <dt>Identyfikator</dt>
                  <dd>{profile.identifier || "Do uzupełnienia"}</dd>
                </div>
                <div>
                  <dt><Phone size={14} aria-hidden="true" />Telefon</dt>
                  <dd>
                    {profile.phone ? (
                      <a href={`tel:${profile.phone.replace(/[^+0-9]/g, "")}`}>
                        {formatPhone(profile.phone)}
                      </a>
                    ) : (
                      "Nie podano"
                    )}
                  </dd>
                </div>
                <div>
                  <dt><Mail size={14} aria-hidden="true" />E-mail</dt>
                  <dd>
                    {profile.email ? (
                      <a href={`mailto:${encodeURIComponent(profile.email)}`}>
                        {profile.email}
                      </a>
                    ) : (
                      "Nie podano"
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Wpisane kategorie</dt>
                  <dd>
                    {profile.categories.join(", ") ||
                      "Brak wpisanych kategorii"}
                  </dd>
                </div>
              </dl>
              <p className="driver-compatibility">
                Uprawnienia względem bieżących pojazdów:{" "}
                <strong>
                  {profile.compatibility.status === "compatible"
                    ? "Zgodne"
                    : profile.compatibility.status === "incompatible"
                      ? "Niezgodne"
                      : "Niezweryfikowane"}
                </strong>
                {profile.compatibility.message
                  ? ` — ${profile.compatibility.message}`
                  : ""}{" "}
                Brak danych nie oznacza zgody.
              </p>
              <div className="driver-actions">
              {canEdit && profile.active && <button className="button button-secondary" disabled={busy} onClick={() => {
                if (busy) return;
                setMode("assignments"); setAssignRequest(value => value + 1);
              }}>Przejdź do przypisania pojazdu</button>}
              <PermissionButton allowed={canEdit} disabled={busy}
                  className="button button-primary"
                  onClick={() => {
                    if (busy) return;
                    if (
                      assignmentDirty &&
                      !window.confirm(
                        "Masz niezapisany wybór pojazdu. Odrzucić zmiany?",
                      )
                    )
                      return;
                    setMode("edit");
                    setNotice(null);
                  }}
                >
                  Edytuj kierowcę
                </PermissionButton>
              </div>
              {canEdit && <DriverPhotoEditor profile={profile} onProfile={updated} onBusy={setPhotoBusy} />}
            </>
          )
        )}
        </div>
        {profile && <section role="tabpanel" id={`${titleId}-content-1`} aria-labelledby={`${titleId}-tab-1`} hidden={mode !== "assignments"}>
          {mode === "assignments" && <DriverAssignments
            startRequest={assignRequest}
            profile={profile}
            canEdit={canEdit}
            onProfile={updated}
            onBusy={setAssignmentBusy}
            onDirty={setAssignmentDirty}
          />}
        </section>}
      </div>
    </Dialog>
  );
}
