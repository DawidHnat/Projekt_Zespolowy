import { useState } from "react";
import { Camera, UserRound, Trash2 } from "lucide-react";
import type { DriverProfile } from "../../../shared/api/generated/contracts";
import { api, ApiError } from "../../../shared/api/client";
import { photoErrorMessage } from "../../fleet/model/vehicle-photo";
import { FeedbackMessage } from "../../../shared/components/FeedbackMessage";
import { ErrorText } from "../../../shared/components/ErrorText";
import { withErrorReference } from "../../../shared/api/error-reference";

export function DriverPhoto({ profile }: { profile: DriverProfile }) {
  const [failed, setFailed] = useState("");
  const url = `/api/v1/drivers/${encodeURIComponent(profile.id)}/photo/content?v=${profile.photo_version}`;
  return <span className="driver-photo" role="img" aria-label={`Zdjęcie kierowcy ${profile.display_name}`}>
    {profile.has_photo && failed !== url
      ? <img src={url} alt="" onError={() => setFailed(url)} />
      : <UserRound size={36} aria-hidden="true" />}
  </span>;
}

export function DriverPhotoEditor({ profile, onProfile, onBusy }: {
  profile: DriverProfile; onProfile: (value: DriverProfile) => void; onBusy: (busy: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const change = async (file?: File) => {
    if (busy) return;
    if (file && (file.size > 10 * 1024 * 1024 || !["image/png", "image/jpeg", "image/webp"].includes(file.type))) {
      setError("Wybierz zdjęcie JPG, PNG lub WebP do 10 MB."); return;
    }
    if (!file && !window.confirm("Usunąć zdjęcie kierowcy?")) return;
    setBusy(true); onBusy(true); setError(""); setNotice("");
    const body = file ? new FormData() : undefined;
    if (file) body!.append("file", file, "driver-photo." + (file.type === "image/jpeg" ? "jpg" : file.type === "image/png" ? "png" : "webp"));
    try {
      const saved = await api<{ photo_version: number }>(`/drivers/${profile.id}/photo`, { method: file ? "PUT" : "DELETE", body });
      onProfile({ ...profile, photo_version: saved.photo_version, has_photo: !!file });
      setNotice(file ? "Zdjęcie kierowcy zostało zapisane." : "Zdjęcie kierowcy zostało usunięte.");
    } catch (err) {
      const fallback = file ? "Nie zapisano zdjęcia. Spróbuj ponownie." : "Nie usunięto zdjęcia. Spróbuj ponownie.";
      setError(withErrorReference(err instanceof ApiError ? photoErrorMessage(err.code, fallback) : fallback, err));
    } finally { setBusy(false); onBusy(false); }
  };
  return <section className="driver-photo-editor" aria-label="Zdjęcie kierowcy">
    <div><h3>Zdjęcie kierowcy</h3><p>JPG, PNG lub WebP do 10 MB. Zdjęcie będzie widoczne w kartotece dla osób z dostępem do floty.</p></div>
    <div className="driver-actions">
      <label className="button button-secondary photo-upload"><Camera size={16} aria-hidden="true" />{busy ? "Zapisywanie…" : profile.has_photo ? "Zmień zdjęcie" : "Dodaj zdjęcie"}
        <input type="file" aria-label="Plik zdjęcia kierowcy" accept="image/jpeg,image/png,image/webp" disabled={busy}
          onChange={event => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ""; if (file) void change(file); }} />
      </label>
      {profile.has_photo && <button className="button button-secondary" disabled={busy} onClick={() => void change()}><Trash2 size={16} aria-hidden="true" />Usuń zdjęcie</button>}
    </div>
    {error && <FeedbackMessage tone="error"><ErrorText message={error} /></FeedbackMessage>}
    {notice && <FeedbackMessage tone="success">{notice}</FeedbackMessage>}
  </section>;
}
