// Offline layout checks. This is not an emulator of Gmail or Word-based Outlook.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const { chromium } = require('@playwright/test');
const { default: AxeBuilder } = require('@axe-core/playwright');
const [input, output] = process.argv.slice(2);
assert(input && output, 'Usage: node scripts/check_account_email_layout.mjs INPUT_DIR OUTPUT_DIR');
await mkdir(output, { recursive: true });
const browser = await chromium.launch();
const results = [];
try {
  for (const variant of ['activation', 'password-reset', 'email-confirmation', 'password-changed']) {
    const source = await readFile(path.join(input, `${variant}.html`), 'utf8');
    for (const width of [320, 390, 800]) {
      for (const mode of ['full', 'inline-only', 'large-text']) {
        const context = await browser.newContext({ viewport: { width, height: 1000 } });
        const page = await context.newPage();
        const requests = [];
        await page.route('**/*', route => {
          requests.push(route.request().url());
          return route.abort();
        });
        const html = mode === 'inline-only' ? source.replace(/<style>[\s\S]*?<\/style>/g, '') : source;
        await page.setContent(html);
        // Check the actual mail before adding test-only font overrides.
        const accessibility = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
        assert.deepEqual(accessibility.violations.map(v => v.id), [], `${variant}/${width}/${mode}: axe`);
        if (mode === 'large-text') {
          // Simulate 200% text enlargement without widening the message viewport.
          await page.evaluate(() => {
            const sizes = [...document.querySelectorAll('h1, p, a')].map(element => {
              const style = getComputedStyle(element);
              return { element, size: parseFloat(style.fontSize), line: parseFloat(style.lineHeight) };
            });
            for (const { element, size, line } of sizes) {
              element.style.setProperty('font-size', `${size * 2}px`, 'important');
              element.style.setProperty('line-height', `${line * 2}px`, 'important');
            }
          });
        }
        const layout = await page.evaluate(() => ({
          viewport: innerWidth,
          scroll: document.documentElement.scrollWidth,
          card: document.querySelector('td[bgcolor="#ffffff"]').getBoundingClientRect().width,
          links: [...document.querySelectorAll('a')].map(a => ({
            href: a.getAttribute('href'),
            width: a.getBoundingClientRect().width,
            height: a.getBoundingClientRect().height,
          })),
        }));
        assert(layout.scroll <= width + 1, `${variant}/${width}/${mode}: horizontal overflow`);
        assert(layout.card <= 600, 'Card must remain bounded on desktop');
        assert.deepEqual(requests, [], 'Mail must not fetch images, fonts or trackers');
        if (variant !== 'password-changed') {
          assert(layout.links[0].height >= 44, 'Primary action must be a usable touch target');
          assert(layout.links.every(a => a.href.startsWith('https://app.example.invalid/#')));
          await page.keyboard.press('Tab');
          assert.equal(await page.locator('a').first().evaluate(a => a === document.activeElement), true);
        } else {
          assert.equal(layout.links.length, 0);
        }
        if (mode !== 'large-text' && [320, 800].includes(width)) {
          await page.evaluate(() => document.activeElement?.blur());
          await page.screenshot({ path: path.join(output, `${variant}-${width}-${mode}.png`), fullPage: true });
        }
        results.push({ variant, width, mode, result: 'PASS', ...layout });
        await context.close();
      }
    }
  }
} finally {
  await browser.close();
}
await writeFile(path.join(output, 'results.json'), JSON.stringify(results, null, 2));
console.log(`PASS: ${results.length} offline layout/accessibility cases. Native Gmail/Outlook not tested.`);
