import { test, expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';

test.beforeEach(() => {
  execFileSync(process.env.E2E_PYTHON || 'python3', ['tests/e2e_server.py', 'reset-case'], {
    cwd: '../backend',
    env: { ...process.env, PYTHONPATH: '.', FLEET_FLOW_E2E: 'true' },
    stdio: 'pipe',
  });
});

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
      const locationBeforeEnter = page.url();
      await input.press('Enter');
      await expect(page).toHaveURL(locationBeforeEnter);
      await expect(results).toHaveCount(0);
      await input.press('ArrowDown');
      await expect(results).toBeVisible();
      await input.press('Enter');
      await expect(results).toHaveCount(0);
      await expect(page).toHaveURL(/#vehicles$/);
    });
  }
}

test('keyboard selection scrolls the active result into view and ignores stale hits', async ({ page }) => {
  const data = {
    query: 'many', cards_available: true,
    vehicles: Array.from({ length: 5 }, (_, i) => ({ id: `synthetic-v-${i}`, name: `Pojazd ${i}`, license_plate: 'TEST 001' })),
    drivers: Array.from({ length: 5 }, (_, i) => ({ id: `synthetic-d-${i}`, first_name: "Kierowca", last_name: `Test ${i}`, active: true })),
    cards: Array.from({ length: 5 }, (_, i) => ({ id: `synthetic-c-${i}`, label: `Karta ${i}`, last4: "0001" })),
  };
  await page.route('**/api/v1/search?*', route => route.fulfill({ json: data }));
  await page.goto('/');
  await page.getByLabel('Login', { exact: true }).fill('e2e-editor');
  await page.getByLabel('Hasło', { exact: true }).fill('synthetic-e2e-password');
  await page.getByRole('button', { name: 'Zaloguj się', exact: true }).click();
  const input = page.getByRole('searchbox', { name: 'Wyszukiwanie globalne' });
  await input.fill('many');
  const results = page.getByRole('region', { name: 'Wyniki wyszukiwania globalnego' });
  await expect(results.getByRole('button')).toHaveCount(15);
  const documentScroll = await page.evaluate(() => window.scrollY);
  await input.press('ArrowUp');
  await expect(results.getByRole('button').last()).toHaveAttribute('data-active', 'true');
  await expect.poll(() => results.evaluate(node => {
    const active = node.querySelector('[data-active="true"]')!.getBoundingClientRect();
    const viewport = node.getBoundingClientRect();
    return active.top >= viewport.top && active.bottom <= viewport.bottom;
  })).toBe(true);
  await expect(input).toBeFocused();
  expect(await page.evaluate(() => window.scrollY)).toBe(documentScroll);
  await input.press('ArrowDown');
  await expect(results.getByRole('button').first()).toHaveAttribute('data-active', 'true');
  await expect.poll(() => results.evaluate(node => {
    const active = node.querySelector('[data-active="true"]')!.getBoundingClientRect();
    const viewport = node.getBoundingClientRect();
    return active.top >= viewport.top && active.bottom <= viewport.bottom;
  })).toBe(true);
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/v1/search?*', async route => { await pending; await route.fulfill({ status: 503, json: {} }); });
  await input.fill('next');
  await expect(results.getByRole('status')).toBeVisible();
  const previous = page.url();
  await input.press('Enter');
  await expect(page).toHaveURL(previous);
  release();
  await expect(results.getByRole('alert')).toBeVisible();
  await input.press('Enter');
  await expect(page).toHaveURL(previous);
});
