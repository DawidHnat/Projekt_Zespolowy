// A source placeholder must not obscure the registration or repeat it twice.
export function vehicleLabel(vehicle: { name: string; license_plate?: string | null; number?: string | null }) {
  const name = vehicle.name.trim();
  const plate = vehicle.license_plate?.trim() || vehicle.number?.trim() || "";
  const primary = name && !/^[?\s�]+$/.test(name) ? name : plate || "Pojazd bez nazwy";
  const same = (value: string) => value.replace(/\s/g, "").toLocaleUpperCase("pl");
  return { primary, secondary: plate && same(plate) !== same(primary) ? plate : "" };
}
