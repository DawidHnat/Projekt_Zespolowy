import { expect, test } from "@playwright/test";

// SCRUM-90: trip dictionary (places & purposes), purpose picker, custom text, and archived purpose.

test("SCRUM-90: editor manages dictionary, picks purpose or custom text, and archived purpose stays hidden", async ({ page }) => {
  const entries = [
    {
      id: "00000000-0000-4000-8000-000000000001",
      kind: "purpose",
      name: "Dostawa do klienta",
      address: null,
      archived: false,
      archived_at: null,
      version: 1,
      updated_at: "2026-11-20T08:00:00Z",
    },
    {
      id: "00000000-0000-4000-8000-000000000002",
      kind: "purpose",
      name: "Stary cel archiwalny",
      address: null,
      archived: true,
      archived_at: "2026-11-20T09:00:00Z",
      version: 2,
      updated_at: "2026-11-20T09:00:00Z",
    },
  ];
  let savedPurpose = "Stary cel archiwalny";
  let annotationVersion = 2;

  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname.endsWith("/auth/me")) {
      return route.fulfill({
        json: { user: { id: "u1", username: "ed", display_name: "Edytor", role: "editor" } },
      });
    }
    if (url.pathname.endsWith("/fleet/vehicles")) {
      return route.fulfill({
        json: {
          items: [{ id: "v1", name: "Pojazd E2E", license_plate: "GD 90001", status: "stopped" }],
          page: 1, page_size: 25, total: 1,
        },
      });
    }
    if (url.pathname.endsWith("/trips/mileage")) {
      return route.fulfill({
        json: {
          items: [{
            id: "t1",
            vehicle_id: "v1",
            start_at: "2026-11-20T08:00:00Z",
            end_at: "2026-11-20T08:30:00Z",
            distance_km: 12.5,
            start_address: "Baza",
            end_address: "Klient",
            driver_id: null,
            annotation: { purpose: savedPurpose, description: null, version: annotationVersion, updated_at: null, updated_by: null },
          }],
          page: 1, page_size: 10, total: 1,
          summary: { known_km: 12.5, missing_purpose: 0, missing_distance: 0 },
          coverage: {
            state: "complete",
            basis: "utc_day",
            requested_days: 1,
            covered_days: ["2026-11-20"],
            failed_days: [],
            last_success_at: "2026-11-20T10:00:00Z",
          },
        },
      });
    }
    if (url.pathname.endsWith("/trips/t1/annotation") && method === "PATCH") {
      const body = route.request().postDataJSON();
      savedPurpose = body.purpose;
      annotationVersion += 1;
      return route.fulfill({
        json: { purpose: savedPurpose, description: body.description, version: annotationVersion, updated_at: "2026-11-20T10:00:00Z", updated_by: { display_name: "Edytor" } },
      });
    }
    if (url.pathname.endsWith("/trips/dictionary") && method === "GET") {
      const kindParam = url.searchParams.get("kind");
      const includeArchived = url.searchParams.get("include_archived") === "true";
      const filtered = entries.filter(
        (entry) =>
          (!kindParam || entry.kind === kindParam) &&
          (includeArchived || !entry.archived),
      );
      return route.fulfill({
        json: { items: filtered, page: 1, page_size: 200, total: filtered.length },
      });
    }
    if (url.pathname.endsWith("/trips/dictionary") && method === "POST") {
      const body = route.request().postDataJSON();
      const created = {
        id: `00000000-0000-4000-8000-00000000000${entries.length + 1}`,
        kind: body.kind,
        name: body.name,
        address: body.address ?? null,
        archived: false,
        archived_at: null,
        version: 1,
        updated_at: "2026-11-20T10:00:00Z",
      };
      entries.push(created);
      return route.fulfill({ status: 201, json: created });
    }
    return route.fulfill({ json: {} });
  });

  await page.goto("/#mileage");
  const dict = page.getByRole("region", { name: "Słownik miejsc i celów przejazdu" });
  await expect(dict).toContainText("Dostawa do klienta");
  await expect(dict).not.toContainText("Stary cel archiwalny");

  // Add a new purpose via keyboard
  await dict.getByLabel("Nazwa celu").fill("Serwis okresowy");
  await dict.getByRole("button", { name: "Dodaj wpis" }).click();
  await expect(dict).toContainText("Serwis okresowy");

  // Select vehicle and trip; archived purpose stays intact on the trip, picker hides archived entry
  await page.getByRole("button", { name: "Pojazd: Wybierz pojazd", exact: true }).click();
  await page.getByRole("radio", { name: /Pojazd E2E/ }).check();
  await page.getByRole("button", { name: /Baza/ }).click();

  const editor = page.getByRole("form", { name: "Cel i opis przejazdu" });
  await expect(editor.getByLabel("Cel przejazdu")).toHaveValue("Stary cel archiwalny");

  // Clear and pick a saved purpose from dictionary suggestions
  await editor.getByLabel("Cel przejazdu").fill("");
  const suggestions = editor.getByRole("group", { name: "Podpowiedzi ze słownika celów" });
  await expect(suggestions).not.toContainText("Stary cel archiwalny");
  await suggestions.getByRole("button", { name: "Dostawa do klienta" }).click();
  await expect(editor.getByLabel("Cel przejazdu")).toHaveValue("Dostawa do klienta");

  // Also verify custom text entry works and saves
  await editor.getByLabel("Cel przejazdu").fill("Własny cel niestandardowy");
  await editor.getByRole("button", { name: "Zapisz zmiany" }).click();
  await expect(page.locator(".mileage-trip-row").getByRole("status")).toContainText("Zapisano zmiany");
  await expect(page.locator(".mileage-trip-row")).toContainText("Własny cel niestandardowy");
});
