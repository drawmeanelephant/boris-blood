// Node 22.18+ loads the pinned Svelte client's TypeScript without a UI build.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { cpSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';

const binary = resolve(process.argv[2]);
const root = resolve(process.argv[3]);
const site = mkdtempSync(join(tmpdir(), 'boris-editor-'));
const read = name => readFileSync(join(site, name), 'utf8');
const reportPath = '.boris/html-build-report.json';

async function session(location) {
  // Supply only the two browser facilities used by api.ts. All HTTP goes
  // to the real host, including the token header set by the client itself.
  globalThis.window = { location };
  const fetchUrl = globalThis.fetch;
  globalThis.fetch = (path, options) => fetchUrl(new URL(path, location.origin), {
    ...options, signal: AbortSignal.timeout(15000),
  });
  const { api, defaultLaunchPath } = await import(pathToFileURL(join(root, 'editor/ui/src/lib/api.ts')));
  async function request(path, body) {
    const { response, data } = await api('/api/' + path, body && {
      method: 'POST', body: JSON.stringify(body),
    });
    assert.equal(response.status, 200, path + ' ' + data.error);
    return data;
  }

  assert.equal((await request('version')).supported.validate_watch, true);
  const { files, last_open } = await request('files');
  const path = defaultLaunchPath(files, last_open);
  assert.equal(path, 'content/index.md');
  let buffer = await request('files/open', { path });
  const initial = buffer.content;
  assert.equal(initial, read(path));
  async function save(content) {
    buffer = await request('files/save', { path, content, fingerprint: buffer.fingerprint, recreate: false });
    assert.equal(buffer.content, content);
    assert.equal(read(path), content);
  }

  let cycle = 0;
  async function validate(exit) {
    const result = await request('commands/run', { mode: 'validate' });
    assert.equal(result.exit_code, exit, JSON.stringify(result.problems));
    assert.equal(result.used_stderr_fallback, false);
    assert.equal(result.report_version, 'html-build-report-0.2.0');
    const state = await request('validate-state');
    assert.ok(state.cycle > cycle);
    cycle = state.cycle;
    // Compare the supervised daemon with an independent one-shot invocation.
    const direct = `.boris/direct-${cycle}.json`;
    const cli = spawnSync(binary, ['validate', '--input', 'content', '--report', direct],
      { cwd: site, encoding: 'utf8', timeout: 15000 });
    assert.equal(cli.status, exit, cli.stderr);
    assert.equal(read(reportPath), read(direct));
    const report = JSON.parse(read(reportPath));
    assert.equal(report.ok, exit === 0);
    assert.deepEqual(result.problems.map(({ origin, source_path, severity, code, message, remediation, line, column, id }) => {
      assert.equal(origin, 'build_report');
      return { sourcePath: source_path, severity, code, message, remediation, line, column, id };
    }), report.diagnostics);
    assert.deepEqual(report.diagnostics.map(d => d.code), exit ? ['EFRONTMATTER'] : []);
  }

  await validate(0);
  const first = await request('preview/rebuild', {});
  assert.equal(first.phase, 'success', first.message);
  assert.equal(first.generation, 1);
  const original = read('dist/index.html');
  await save(initial.replace('title:', 'parentEntry: forbidden\ntitle:'));
  await validate(1);
  const stale = await request('preview/rebuild', {});
  assert.equal(stale.phase, 'stale', stale.message);
  assert.equal(stale.stale_reason, 'failed_rebuild');
  assert.equal(stale.generation, first.generation);
  assert.equal(read('dist/index.html'), original);
  await save(initial + '\nRecovered editor fixture.\n');
  await validate(0);
  const preview = await request('preview/rebuild', {});
  assert.equal(preview.phase, 'success', preview.message);
  assert.equal(preview.generation, 2);
  assert.equal(preview.used_stderr_fallback, false);
  const url = new URL(preview.preview_url);
  assert.equal(url.hostname, '127.0.0.1');
  assert.notEqual(url.origin, location.origin);
  const page = await fetch(url);
  assert.equal(page.status, 200);
  const html = await page.text();
  assert.equal(html, read('dist/index.html'));
  assert.match(html, /Recovered editor fixture\./);
  console.log('Preview route mapping:', preview.routes === null ? 'unavailable' : 'available');
}

try {
  cpSync(join(root, 'test/fixtures/valid-site/content'), join(site, 'content'), { recursive: true });
  for (const dir of ['themes', 'static']) cpSync(join(root, dir), join(site, dir), { recursive: true });
  const host = spawn(join(root, 'editor/zig-out/bin/boris-editor'), [site, '--boris', binary], {
    env: { ...process.env, HOME: site, XDG_CACHE_HOME: site }, stdio: ['ignore', 'ignore', 'pipe'],
  });
  const exited = once(host, 'exit');
  const lines = createInterface({ input: host.stderr });
  try {
    const [line] = await Promise.race([once(lines, 'line', { signal: AbortSignal.timeout(10000) }), exited]);
    assert.match(line, /^BORIS_EDITOR_URL=http:\/\/127\.0\.0\.1:\d+\/#token=[0-9a-f]{32}$/);
    await session(new URL(line.slice('BORIS_EDITOR_URL='.length)));
  } finally {
    host.kill('SIGTERM');
    const deadline = setTimeout(() => host.kill('SIGKILL'), 5000);
    const [code] = await exited;
    clearTimeout(deadline);
    assert.equal(code, 0);
  }
} finally {
  rmSync(site, { recursive: true, force: true });
}
console.log('Editor client → host → CLI passed validation, invalid save, recovery and preview');
