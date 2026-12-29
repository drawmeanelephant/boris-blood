// Use the pinned UI's own Playwright installation and compiled Svelte assets.
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { startSession } from '../hosts/editor/session.mjs';

const [binary, root, ui] = process.argv.slice(2).map(path => resolve(path));
const { chromium, expect } = createRequire(join(ui, 'package.json'))('@playwright/test');
const site = mkdtempSync(join(tmpdir(), 'boris-ui-'));
let host, browser;
try {
  cpSync(join(root, 'test/fixtures/valid-site/content'), join(site, 'content'), { recursive: true });
  for (const dir of ['themes', 'static']) cpSync(join(root, dir), join(site, dir), { recursive: true });
  host = await startSession(site, binary, join(ui, 'dist'));
  browser = await chromium.launch(process.env.CHROME_BIN ? { executablePath: process.env.CHROME_BIN } : {});
  const page = await browser.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(() => { if (window === window.top) localStorage.setItem('boris-editor-density', 'review'); });
  await page.goto(host.location.href);
  const source = page.locator('#source-editor');
  const path = join(site, 'content/index.md');
  const initial = readFileSync(path, 'utf8');
  await expect(source).toHaveValue(initial);
  const button = name => page.getByRole('button', { name, exact: true });
  async function save(text) {
    await source.fill(text);
    await button('Save file').click();
    await expect.poll(() => readFileSync(path, 'utf8')).toBe(text);
  }
  await save(initial.replace('title:', 'parentEntry: forbidden\ntitle:'));
  await button('Validate project').click();
  await expect(page.getByText(/EFRONTMATTER/).first()).toBeVisible();
  await save(initial + '\nMounted editor recovery.\n');
  await button('Rebuild preview').click();
  await button('Preview this page').click();
  await expect(page.frameLocator('iframe[title="Boris site preview"]').locator('body'))
    .toContainText('Mounted editor recovery.', { timeout: 15000 });
  assert.deepEqual(errors, []);
  console.log('Mounted Svelte editor passed save, invalid validation and recovered preview');
} finally {
  await browser?.close();
  host?.close();
  rmSync(site, { recursive: true, force: true });
}
