import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "../../auth/AuthProvider";
import {
  readAccountPreference,
  writeAccountPreference,
  type AccountPreference,
} from "../../../shared/api/account-preferences";
import { api, ApiError } from "../../../shared/api/client";
import { withErrorReference } from "../../../shared/api/error-reference";
import { prepareLocalImage } from "../../../shared/media/local-image";
import {
  fromPhotoState,
  notePhotoVersions,
  photoErrorMessage,
  photoUrls,
  type PhotoKnowledge,
  type PhotoState,
} from "./vehicle-photo";
import {
  normalizeLayoutConfig,
  cardSize,
  resizeCards,
  targetSizes,
  validVehicleId,
  type CardSize,
  type VehicleLayoutConfig,
} from "./vehicle-layout";

export type VehicleArchiveScope = "active" | "archived" | "all";
type VehicleSort = "name-asc" | "name-desc" | "status" | "odometer-asc" | "odometer-desc" | "custom";
type VehicleModulePreferences = {
  layout: VehicleLayoutConfig;
  sort: VehicleSort;
  order: string[];
  filters: { q: string; status: string; archive?: VehicleArchiveScope };
  pageSize: number;
};
type VehicleCloudState = {
  loading: boolean;
  error: string | null;
  migrationAvailable: boolean;
  conflict: AccountPreference<VehicleModulePreferences> | null;
};
const pageSizes = [10, 25, 50, 100];
const sorts: VehicleSort[] = ["name-asc", "name-desc", "status", "odometer-asc", "odometer-desc", "custom"];
const statuses = ["moving", "stopped", "offline", "unknown"];
const archiveScopes: VehicleArchiveScope[] = ["active", "archived", "all"];

function serializeModulePreferences(prefs: VehicleModulePreferences): VehicleModulePreferences {
  const { q, status, archive } = prefs.filters;
  return {
    ...prefs,
    filters: archive && archive !== "active" ? { q, status, archive } : { q, status },
  };
}

function defaults(): VehicleModulePreferences {
  return {
    layout: normalizeLayoutConfig(null),
    sort: "name-asc",
    order: [],
    filters: { q: "", status: "", archive: "active" },
    pageSize: 25,
  };
}

function normalizeModulePreferences(value: unknown): VehicleModulePreferences {
  const item = value && typeof value === "object" && !Array.isArray(value)
    ? value as Partial<VehicleModulePreferences>
    : {};
  const filters: Partial<VehicleModulePreferences["filters"]> =
    item.filters && typeof item.filters === "object"
    ? item.filters
    : {};
  return {
    layout: normalizeLayoutConfig(item.layout),
    order: Array.isArray(item.order) ? [...new Set(item.order.filter(validVehicleId))].slice(0, 2000) : [],
    sort: sorts.includes(item.sort as VehicleSort)
      ? item.sort as VehicleSort
      : "name-asc",
    filters: {
      q: typeof filters.q === "string" ? filters.q.slice(0, 100) : "",
      status: statuses.includes(filters.status ?? "") ? filters.status! : "",
      archive: archiveScopes.includes(filters.archive as VehicleArchiveScope)
        ? filters.archive as VehicleArchiveScope
        : "active",
    },
    pageSize: pageSizes.includes(item.pageSize ?? 0) ? item.pageSize! : 25,
  };
}

function readLocalPreferences(scope: string) {
  try {
    const layout = localStorage.getItem(`fleet-flow.vehicles.v2.${scope}`) ??
      localStorage.getItem(`fleet-flow.vehicles.v1.${scope}`);
    const pageSize = localStorage.getItem(`fleet-flow.list-page-size.v1.${scope}`);
    return {
      value: {
        ...defaults(),
        layout: normalizeLayoutConfig(JSON.parse(layout ?? "{}")),
        pageSize: pageSizes.includes(Number(pageSize)) ? Number(pageSize) : 25,
      },
      exists: Boolean(layout || pageSize),
    };
  } catch {
    return { value: defaults(), exists: false };
  }
}

function migrationKey(scope: string) {
  return `fleet-flow.vehicles.account-migration.v1.${scope}`;
}

function migrationCompleted(scope: string) {
  try {
    return localStorage.getItem(migrationKey(scope)) === "completed";
  } catch {
    return false;
  }
}

function markMigrationCompleted(scope: string) {
  try {
    localStorage.setItem(migrationKey(scope), "completed");
  } catch {
    // The account-scoped server preference remains authoritative.
  }
}

function usePreferences(scope: string) {
  const [initial] = useState(() => readLocalPreferences(scope));
  const [saved, setSaved] = useState<VehicleModulePreferences>(defaults);
  const [draft, setDraft] = useState<VehicleLayoutConfig | null>(null);
  const [editScope, setEditScope] = useState<"all" | "selected">("selected");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [cloud, setCloud] = useState<VehicleCloudState>({
    loading: true,
    error: null,
    migrationAvailable: false,
    conflict: null,
  });
  const [saving, setSaving] = useState(false);
  const [photoKnowledge, setPhotoKnowledge] = useState<Record<string, PhotoKnowledge>>({});
  const [photoStates, setPhotoStates] = useState<Record<string, PhotoState>>({});
  const [orderRevision, setOrderRevision] = useState(0);
  const [photoError, setPhotoError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const mounted = useRef(false);
  const operation = useRef(0);
  const revision = useRef(0);
  const conflictRef = useRef<AccountPreference<VehicleModulePreferences> | null>(null);
  const savedRef = useRef(saved);
  savedRef.current = saved;
  const saveQueue = useRef<Promise<boolean>>(Promise.resolve(true));
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setCloud({ loading: true, error: null, migrationAvailable: false, conflict: null });
    void readAccountPreference<VehicleModulePreferences>("vehicles", controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        revision.current = result.version;
        if (result.value) {
          const next = normalizeModulePreferences(result.value);
          savedRef.current = next;
          setSaved(next);
          markMigrationCompleted(scope);
        } else {
          savedRef.current = defaults();
          setSaved(defaults());
        }
        setCloud({
          loading: false,
          error: null,
          migrationAvailable:
            result.version === 0 &&
            result.value === null &&
            initial.exists &&
            !migrationCompleted(scope),
          conflict: null,
        });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setCloud({
          loading: false,
          error: error instanceof Error ? error.message : "Nie można pobrać ustawień konta.",
          migrationAvailable: false,
          conflict: null,
        });
      });
    return () => controller.abort();
  }, [scope, initial.exists]);

  const writeValue = (
    getValue: () => VehicleModulePreferences,
    expectedVersion?: number,
  ): Promise<boolean> => {
    const task = saveQueue.current.then(async () => {
      if (
        cloud.loading ||
        (conflictRef.current && expectedVersion === undefined)
      )
        return false;
      setSaving(true);
      setCloud((current) => ({ ...current, error: null }));
      try {
        const result = await writeAccountPreference(
          "vehicles",
          expectedVersion ?? revision.current,
          serializeModulePreferences(getValue()),
        );
        revision.current = result.version;
        setOrderRevision(value => value + 1);
        conflictRef.current = null;
        markMigrationCompleted(scope);
        setCloud({ loading: false, error: null, migrationAvailable: false, conflict: null });
        return true;
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) {
          try {
            const latest = await readAccountPreference<VehicleModulePreferences>("vehicles");
            revision.current = latest.version;
            conflictRef.current = latest;
            setCloud({ loading: false, error: null, migrationAvailable: false, conflict: latest });
          } catch (readError) {
            setCloud((current) => ({
              ...current,
              error: readError instanceof Error
                ? readError.message
                : "Nie można odczytać bieżących ustawień konta.",
            }));
          }
        } else {
          setCloud((current) => ({
            ...current,
            error: error instanceof Error ? error.message : "Nie udało się zapisać ustawień konta.",
          }));
        }
        return false;
      } finally {
        setSaving(false);
      }
    });
    saveQueue.current = task;
    return task;
  };

  const scheduleWrite = () => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      saveTimer.current = null;
      // A layout save already in the queue can update preferences before this write runs.
      void writeValue(() => savedRef.current);
    }, 500);
  };

  const updateSettings = (patch: Partial<VehicleModulePreferences>) => {
    if (cloud.loading) return;
    const next = { ...savedRef.current, ...patch };
    savedRef.current = next;
    setSaved(next);
    scheduleWrite();
  };

  const chooseMigration = async () => {
    if (!cloud.migrationAvailable) return;
    const next = initial.value;
    if (await writeValue(() => next, 0)) {
      savedRef.current = next;
      setSaved(next);
      markMigrationCompleted(scope);
    }
  };

  const resolveConflict = async (action: "reload" | "overwrite") => {
    const conflict = conflictRef.current;
    if (!conflict) return;
    if (action === "reload") {
      if (!conflict.value) return;
      const latest = normalizeModulePreferences(conflict.value);
      savedRef.current = latest;
      setSaved(latest);
      setDraft(null);
      setOrderRevision(value => value + 1);
      conflictRef.current = null;
      setCloud({ loading: false, error: null, migrationAvailable: false, conflict: null });
      return;
    }
    const layoutDraft = draft;
    const layout = layoutDraft ? normalizeLayoutConfig(layoutDraft) : savedRef.current.layout;
    if (await writeValue(() => ({ ...savedRef.current, layout }), conflict.version)) {
      const next = { ...savedRef.current, layout };
      savedRef.current = next;
      setSaved(next);
      setDraft((current) => current === layoutDraft ? null : current);
    }
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (saveTimer.current) clearTimeout(saveTimer.current);
    };
  }, [scope]);

  const photos = useMemo(() => photoUrls(photoKnowledge), [photoKnowledge]);

  const learnPhoto = (id: string, state: PhotoState | undefined) => {
    if (!state || typeof state.version !== "number") return;
    setPhotoStates(values => ({ ...values, [id]: state }));
    setPhotoKnowledge(values => {
      const current = values[id];
      if (current && current.version > state.version) return values;
      return { ...values, [id]: fromPhotoState(state) };
    });
  };

  // The dialog reads the server state, so a pending check or rejection is visible to the editor.
  const loadPhoto = async (id: string) => {
    try {
      const state = await api<{ photo: PhotoState }>(`/fleet/vehicles/${encodeURIComponent(id)}/documents`);
      if (mounted.current) learnPhoto(id, state.photo);
    } catch (error) {
      if (mounted.current)
        setPhotoError(withErrorReference("Nie można sprawdzić stanu zdjęcia. Spróbuj ponownie.", error));
    }
  };

  const upload = async (id: string, file: File) => {
    if (busy) return;
    const revisionId = ++operation.current;
    setBusy(id);
    setPhotoError("");
    try {
      const image = await prepareLocalImage(file, 1024);
      if (!mounted.current || operation.current !== revisionId) return;
      const body = new FormData();
      body.append("file", image.blob, "zdjecie.webp");
      const state = await api<PhotoState>(`/fleet/vehicles/${encodeURIComponent(id)}/photo`, { method: "PUT", body });
      if (!mounted.current) return;
      learnPhoto(id, state);
    } catch (error) {
      if (!mounted.current) return;
      if (error instanceof ApiError)
        setPhotoError(withErrorReference(photoErrorMessage(error.code, "Nie udało się zapisać zdjęcia. Poprzednie zdjęcie zostało zachowane."), error));
      else setPhotoError(error instanceof Error ? error.message : "Nie udało się dodać zdjęcia.");
    } finally {
      if (mounted.current && operation.current === revisionId) setBusy(null);
    }
  };

  const remove = async (id: string) => {
    if (busy) return;
    setBusy(id);
    setPhotoError("");
    try {
      const result = await api<{ ok: true; photo_version: number }>(
        `/fleet/vehicles/${encodeURIComponent(id)}/photo`, { method: "DELETE" });
      if (!mounted.current) return;
      learnPhoto(id, { available: false, version: result.photo_version, status: "none" });
    } catch (error) {
      if (mounted.current)
        setPhotoError(withErrorReference(photoErrorMessage(
          error instanceof ApiError ? error.code : undefined,
          "Nie udało się usunąć zdjęcia. Spróbuj ponownie."), error));
    } finally {
      if (mounted.current) setBusy(null);
    }
  };

  return {
    photos,
    photosLoading: false,
    photoStates,
    photoError,
    clearPhotoError: () => setPhotoError(""),
    loadPhoto,
    notePhotos: (seen: Array<{ id: string; photo_version?: number }>) =>
      setPhotoKnowledge(values => notePhotoVersions(values, seen)),
    busy,
    upload,
    remove,
    cloud,
    saving,
    retrySave: () => writeValue(() => savedRef.current),
    sort: saved.sort,
    order: saved.order,
    orderRevision,
    updateOrder: (order: string[]) => updateSettings({ order: [...new Set(order.filter(validVehicleId))].slice(0, 2000), sort: "custom" }),
    filters: saved.filters,
    pageSize: saved.pageSize,
    updateFilters: (filters: VehicleModulePreferences["filters"]) => updateSettings({ filters }),
    updateSort: (sort: VehicleSort) => updateSettings({ sort }),
    updatePageSize: (pageSize: number) => updateSettings({ pageSize }),
    chooseMigration,
    resolveConflict,
    editing: draft !== null,
    editScope,
    selectedIds,
    setEditScope,
    isSelected: (id: string) =>
      draft !== null && (editScope === "all" || selectedIds.includes(id)),
    groupSize: targetSizes(
      draft ?? saved.layout,
      editScope === "all" ? "all" : selectedIds,
    ),
    toggle: (id: string) => {
      if (!draft || !validVehicleId(id)) return;
      if (editScope === "all") {
        setEditScope("selected");
        setSelectedIds([id]);
      } else
        setSelectedIds((ids) =>
          ids.includes(id) ? ids.filter((value) => value !== id) : [...ids, id],
        );
    },
    selectVisible: (ids: string[]) => {
      setEditScope("selected");
      setSelectedIds((previous) => [
        ...new Set([...previous, ...ids.filter(validVehicleId)]),
      ]);
    },
    clearSelection: () => {
      setEditScope("selected");
      setSelectedIds([]);
    },
    focus: (id: string) => {
      if (editScope === "selected" && !selectedIds.includes(id))
        setSelectedIds([id]);
    },
    size: (id: string) => cardSize(draft ?? saved.layout, id),
    start: () => {
      if (draft || cloud.loading || saving) return;
      setEditScope("selected");
      setSelectedIds([]);
      setDraft(saved.layout);
    },
    change: (id: string, patch: Partial<CardSize>) =>
      setDraft((previous) =>
        previous
          ? resizeCards(
              previous,
              editScope === "all"
                ? "all"
                : selectedIds.includes(id)
                  ? selectedIds
                  : [id],
              patch,
            )
          : previous,
      ),
    changeGroup: (patch: Partial<CardSize>) =>
      setDraft((previous) =>
        previous
          ? resizeCards(previous, editScope === "all" ? "all" : selectedIds, patch)
          : previous,
      ),
    reset: () => setDraft((previous) => previous ? normalizeLayoutConfig(null) : previous),
    cancel: () => setDraft(null),
    save: async (overwrite = false) => {
      if (!draft) return false;
      const layoutDraft = draft;
      const layout = normalizeLayoutConfig(layoutDraft);
      if (!await writeValue(
        () => ({ ...savedRef.current, layout }),
        overwrite ? conflictRef.current?.version : undefined,
      )) return false;
      const next = { ...savedRef.current, layout };
      savedRef.current = next;
      setSaved(next);
      setDraft((current) => current === layoutDraft ? null : current);
      return true;
    },
  };
}

const Context = createContext<ReturnType<typeof usePreferences> | null>(null);

function ScopedPreferences({ scope, children }: { scope: string; children: ReactNode }) {
  return <Context value={usePreferences(scope)}>{children}</Context>;
}

export function VehiclePreferencesProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user ? (
    <ScopedPreferences key={user.id} scope={user.id}>
      {children}
    </ScopedPreferences>
  ) : null;
}

export function useVehiclePreferences() {
  const value = useContext(Context);
  if (!value) throw new Error("VehiclePreferencesProvider required");
  return value;
}
