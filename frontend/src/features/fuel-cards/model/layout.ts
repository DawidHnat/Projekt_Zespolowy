export type FuelSize = "small" | "medium" | "large";
export type FuelProfile = {
  view: "list" | "tiles";
  columns: number;
  defaultSize: FuelSize;
  sizes: Record<string, FuelSize>;
  order: string[];
};
export type FuelLayout = { desktop: FuelProfile; compact: FuelProfile };
export function defaultFuelLayout(): FuelLayout {
  return {
    desktop: {
      view: "tiles",
      columns: 2,
      defaultSize: "medium",
      sizes: {},
      order: [],
    },
    compact: {
      view: "list",
      columns: 1,
      defaultSize: "medium",
      sizes: {},
      order: [],
    },
  };
}
const uuid = /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i;
export function validFuelLayout(value: unknown): value is FuelLayout {
  if (!value || typeof value !== "object") return false;
  const data = value as FuelLayout;
  return (["desktop", "compact"] as const).every((profile) => {
    const part = data[profile];
    return (
      part &&
      ["list", "tiles"].includes(part.view) &&
      ["small", "medium", "large"].includes(part.defaultSize) &&
      Number.isInteger(part.columns) &&
      part.columns >= 1 &&
      part.columns <= (profile === "desktop" ? 4 : 2) &&
      part.sizes &&
      Object.keys(part.sizes).length <= 1000 &&
      Object.entries(part.sizes).every(
        ([id, size]) =>
          uuid.test(id) && ["small", "medium", "large"].includes(size),
      ) &&
      Array.isArray(part.order) &&
      part.order.length <= 1000 &&
      new Set(part.order).size === part.order.length &&
      part.order.every((id) => typeof id === "string" && uuid.test(id))
    );
  });
}
