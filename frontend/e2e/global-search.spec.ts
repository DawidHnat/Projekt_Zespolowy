import { test, expect } from '@playwright/test';

for (const theme of ['light', 'dark']) {
  for (const material of ['solid', 'glass']) {
    test(`search results remain readable and selectable ${theme} ${material}`, async ({ page }) => {
      await page.route('**/api/v1/search?*', route => route.fulfill({ json: {
        query: 'bob', cards_available: false, drivers: [], cards: [],
        vehicles: Array.from({ length: 5 }, (_, i) => ({
          id: `synthetic-${i}`, name: `BOBCAT S570 ${i + 1}`, license_plate: 'TEST 001',
        })),
      } }));
      await page.goto('/');
      await page.getByLabel('Login', { exact: true }).fill('e2e-editor');
      await page.getByLabel('Hasło', { exact: true }).fill('synthetic-e2e-password');
      await page.getByRole('button', { name: 'Zaloguj się', exact: true }).click();
      const input = page.getByRole('searchbox', { name: 'Wyszukiwanie globalne' });
      await expect(input).toBeVisible();
      await page.evaluate(({ theme, material }) => {
        document.documentElement.dataset.theme = theme;
        document.documentElement.dataset.material = material;
      }, { theme, material });
      await input.fill('bob');
      const results = page.getByRole('region', { name: 'Wyniki wyszukiwania globalnego' });
      await expect(results.getByRole('button')).toHaveCount(5);
      const last = results.getByRole('button').last();
      await last.scrollIntoViewIfNeeded();
      const geometry = await results.evaluate(el => {
        const box = el.getBoundingClientRect();
        const last = el.querySelector('li:last-child button')!;
        const row = last.getBoundingClientRect();
        const style = getComputedStyle(el);
        return {
          left: box.left, right: box.right, height: box.height,
          lastBottom: row.bottom, bottom: box.bottom,
          background: style.backgroundColor, surface: getComputedStyle(document.documentElement).getPropertyValue('--surface').trim(),
          hitVisible: document.elementFromPoint(row.x + row.width / 2, row.y + row.height / 2)?.closest('button') === last,
        };
      });
      expect(geometry.left).toBeGreaterThanOrEqual(0);
      expect(geometry.right).toBeLessThanOrEqual(page.viewportSize()!.width);
      expect(geometry.height).toBeGreaterThan(100);
      expect(geometry.lastBottom).toBeLessThanOrEqual(geometry.bottom);
      expect(geometry.background).not.toContain('rgba');
      expect(geometry.hitVisible).toBe(true);
      await input.press('Escape');
      await expect(results).toHaveCount(0);
      await input.blur(); await input.focus();
      await expect(results).toBeVisible();
      await input.press('ArrowDown'); await input.press('Enter');
      await expect(results).toHaveCount(0);
      await expect(page).toHaveURL(/#vehicles$/);
    });
  }
}
