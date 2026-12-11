const typeLabels: Record<string, string> = {
  car: "Samochód osobowy", passenger_car: "Samochód osobowy", van: "Samochód dostawczy",
  lightweight_truck: "Samochód dostawczy", truck: "Samochód ciężarowy", heavyweight_truck: "Samochód ciężarowy",
  heavyweight_truck_trailer: "Zestaw ciężarowy", trailer: "Przyczepa", bus: "Autobus",
  coach: "Autokar", tractor: "Ciągnik", motorcycle: "Motocykl", motorbike: "Motocykl",
};
const fuelLabels: Record<string, string> = {
  diesel: "Olej napędowy", petrol: "Benzyna", gasoline: "Benzyna", electric: "Elektryczny",
  hybrid: "Hybryda", hydrogen: "Wodór", lpg: "LPG", cng: "CNG",
};
export function readableVehicleField(key: string, value: string | null | undefined): string | null {
  const text = value?.trim();
  if (!text || /^[?\s�]+$/.test(text)) return null;
  if (key === "vehicle_type") return typeLabels[text.toLowerCase()] ?? text.replaceAll("_", " ");
  if (key === "fuel_type") return fuelLabels[text.toLowerCase()] ?? text;
  return text;
}
