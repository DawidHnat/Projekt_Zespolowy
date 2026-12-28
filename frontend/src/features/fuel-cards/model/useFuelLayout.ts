import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../../shared/api/client";
import {
  readAccountPreference,
  type AccountPreference,
} from "../../../shared/api/account-preferences";
import { withErrorReference } from "../../../shared/api/error-reference";
import {
  defaultFuelLayout,
  validFuelLayout,
  type FuelLayout,
  type FuelProfile,
} from "./layout";

export function useFuelLayout(account: string | undefined) {
  const [profile, setProfile] = useState<"desktop" | "compact">(() =>
    matchMedia("(max-width: 720px)").matches ? "compact" : "desktop",
  );
  const [value, setValue] = useState(defaultFuelLayout);
  const [version, setVersion] = useState(0);
  const [draft, setDraft] = useState<FuelLayout | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const dirty = useRef(new Set<"desktop" | "compact">());
  const write = useRef<AbortController | null>(null);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const media = matchMedia("(max-width: 720px)");
    const change = () => setProfile(media.matches ? "compact" : "desktop");
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setLoaded(false);
    setError(null);
    readAccountPreference<FuelLayout>("fuel-cards", controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setValue(
          validFuelLayout(result.value) ? result.value : defaultFuelLayout(),
        );
        setVersion(result.version);
        setLoaded(true);
      })
      .catch((err) => {
        if (!controller.signal.aborted)
          setError(
            withErrorReference(
              "Nie pobrano układu kart. Ponów odczyt przed edycją.",
              err,
            ),
          );
      });
    return () => {
      controller.abort();
      write.current?.abort();
    };
  }, [account, revision]);
  const change = (next: FuelProfile) => {
    dirty.current.add(profile);
    setDraft((previous) => ({ ...(previous ?? value), [profile]: next }));
  };
  const save = async () => {
    if (!draft || busy) return;
    const controller = new AbortController();
    write.current = controller;
    setBusy(true);
    setError(null);
    try {
      const result = await api<AccountPreference<FuelLayout>>(
        "/preferences/fuel-cards",
        {
          method: "PUT",
          signal: controller.signal,
          body: JSON.stringify({ version, value: draft }),
        },
      );
      if (!controller.signal.aborted) {
        setValue(result.value!);
        setVersion(result.version);
        setDraft(null);
        dirty.current.clear();
        setConflict(false);
        return true;
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        setConflict(err instanceof ApiError && err.status === 409);
        setError(
          withErrorReference(
            "Nie zapisano układu. Szkic pozostał. Przy konflikcie wczytaj aktualną wersję przed ponowieniem.",
            err,
          ),
        );
      }
    } finally {
      write.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  };
  const rebase = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    const controller = new AbortController();
    write.current = controller;
    try {
      const result = await readAccountPreference<FuelLayout>(
        "fuel-cards",
        controller.signal,
      );
      if (controller.signal.aborted) return;
      const latest = validFuelLayout(result.value)
        ? result.value
        : defaultFuelLayout();
      const merged = { ...latest };
      for (const id of dirty.current) if (draft) merged[id] = draft[id];
      setValue(latest);
      setVersion(result.version);
      setDraft(merged);
      setConflict(false);
    } catch (err) {
      if (!controller.signal.aborted)
        setError(withErrorReference("Nie odczytano bieżącego układu.", err));
    } finally {
      write.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  };
  return {
    profile,
    config: (draft ?? value)[profile],
    savedOrder: value[profile].order,
    orderChanged: !!draft && draft[profile].order.join() !== value[profile].order.join(),
    editing: !!draft,
    loaded,
    busy,
    error,
    conflict,
    change,
    save,
    rebase,
    begin: () => {
      dirty.current.clear();
      setDraft({ ...value, [profile]: { ...value[profile], sizes: {} } });
      setError(null);
    },
    cancel: () => {
      setDraft(null);
      setConflict(false);
      setError(null);
    },
    reset: () => change(defaultFuelLayout()[profile]),
    retry: () => setRevision((v) => v + 1),
  };
}
