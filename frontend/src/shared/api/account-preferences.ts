import { api, apiResponse } from "./client";

export type PreferenceModule = "dashboard" | "vehicles" | "fuel-cards" | "alerts";
export type AccountPreference<T> = {
  module: PreferenceModule;
  version: number;
  value: T | null;
  updated_at: string | null;
};

export function readAccountPreference<T>(
  module: PreferenceModule,
  signal?: AbortSignal,
) {
  return api<AccountPreference<T>>(`/preferences/${module}`, { signal });
}

export function writeAccountPreference<T>(
  module: PreferenceModule,
  version: number,
  value: T,
) {
  return api<AccountPreference<T>>(`/preferences/${module}`, {
    method: "PUT",
    body: JSON.stringify({ version, value }),
  });
}

export async function readAccountBackgroundImage(id: string, signal?: AbortSignal) {
  const response = await apiResponse(`/preferences/background/${id}`, { signal });
  return response.blob();
}

export async function writeAccountBackgroundImage(id: string, image: Blob) {
  await apiResponse(`/preferences/background/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "image/webp" },
    body: image,
  });
}

export async function deleteAccountBackgroundImage(id: string) {
  await apiResponse(`/preferences/background/${id}`, { method: "DELETE" });
}
