// Node 22.18+ loads the pinned Svelte client's TypeScript without a UI build.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { cpSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';

import { startSession } from '../hosts/editor/session.mjs';

const standalone = process.argv[4] === '--standalone';
const binary = resolve(process.argv[2]);
const root = resolve(process.argv[3]);
const referenceBinary = standalone ? binary : join(root, 'zig-out/bin/boris');
const work = mkdtempSync(join(tmpdir(), 'boris-editor-'));
const site = join(work, 'site');
const oracle = join(work, 'oracle');
const read = name => readFileSync(join(site, name), 'utf8');
const reportPath = '.boris/html-build-report.json';

function output(dir, includeCache = false) {
  const dist = join(dir, 'dist');
  const files = readdirSync(dist, { recursive: true, withFileTypes: true });
  const tree = new Map();
  for (const file of files) {
    if (!file.isFile()) continue;
    const path = join(file.parentPath, file.name);
    const name = path.slice(dist.length + 1);
    // Preview may leave a private incremental cache in the editor site only.
    if (includeCache || !name.startsWith('.boris-cache/')) tree.set(name, readFileSync(path));
  }
  return tree;
}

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

  assert.equal((await request('version')).supported.validate_watch, !standalone);
  const { files, last_open } = await request('files');
  assert.equal(defaultLaunchPath(files, last_open), 'content/index.md');
  const path = 'content/guides/intro.md';
  let buffer = await request('files/open', { path });
  if (standalone) {
    assert.equal((await fetch('/api/files')).status, 403);
    const invalid = await api('/api/files/open', {
      method: 'POST', body: JSON.stringify({ path: 'content/../boris.json' }),
    });
    assert.equal(invalid.response.status, 400);
    const stale = await request('files/save', { path, content: 'wrong', fingerprint: 'expired' });
    assert.equal(stale.status, 'conflict');
  }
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
    const state = await request('validate-state');
    assert.ok(state.cycle > cycle);
    cycle = state.cycle;
    // Compare the host session with an independent one-shot invocation.
    const direct = `.boris/direct-${cycle}.json`;
    const cli = spawnSync(binary, ['validate', '--input', 'content', '--report', direct],
      { cwd: site, encoding: 'utf8', timeout: 15000 });
    assert.equal(cli.status, exit, cli.stderr);
    assert.equal(read(reportPath), read(direct));
    checkReport(result, exit);
  }

  function checkReport(result, exit) {
    assert.equal(result.exit_code, exit, JSON.stringify(result.problems));
    assert.equal(result.used_stderr_fallback, false);
    assert.equal(result.report_version, 'html-build-report-0.2.0');
    const report = JSON.parse(read(reportPath));
    assert.equal(report.ok, exit === 0);
    assert.deepEqual(result.problems.map(({ origin, source_path, severity, code, message, remediation, line, column, id }) => {
      assert.equal(origin, 'build_report');
      return { sourcePath: source_path, severity, code, message, remediation, line, column, id };
    }), report.diagnostics);
    assert.deepEqual(report.diagnostics.map(d => d.code), exit ? ['EFRONTMATTER'] : []);
  }

  const manifest = '.boris-cache/manifest.json';
  function checkManifest(preview) {
    const reference = spawnSync(referenceBinary,
      ['build', '--input', 'content', '--incremental', '--html-dir', 'oracle-dist'],
      { cwd: site, encoding: 'utf8', timeout: 15000 });
    assert.equal(reference.status, 0, reference.stderr);
    const bytes = read('dist/' + manifest);
    assert.equal(bytes, read('oracle-dist/' + manifest));
    const { entries } = JSON.parse(bytes);
    for (const entry of entries) {
      assert.equal(read('dist/' + entry.output_path), read('oracle-dist/' + entry.output_path));
    }
    assert.deepEqual(preview.routes, entries.map(({ entity_id, source_path, output_path }) =>
      ({ entity_id, source_path: 'content/' + source_path, output_path })));
    return bytes;
  }

  async function fetchPreview(preview) {
    const url = new URL(preview.preview_url);
    assert.equal(url.hostname, '127.0.0.1');
    assert.notEqual(url.origin, location.origin);
    // Follow PreviewPane.svelte's route selection while retaining its token.
    const route = preview.routes.find(entry => entry.source_path === path);
    assert.equal(route.output_path, 'guides/intro.html');
    url.pathname = '/' + route.output_path;
    if (standalone) assert.equal((await fetch(url.origin + url.pathname)).status, 403);
    const response = await fetch(url);
    assert.equal(response.status, 200);
    const html = await response.text();
    assert.equal(html, read('dist/' + route.output_path));
    return html;
  }

  async function build(exit) {
    const before = exit ? output(site, true) : null;
    const result = await request('commands/run', { mode: 'html_build' });
    assert.equal(result.mode, 'html_build');
    checkReport(result, exit);
    // Isolate the reference build from both the host's report and its dist.
    cpSync(join(site, 'content'), join(oracle, 'content'), { recursive: true });
    const reference = spawnSync(referenceBinary,
      ['build', '--input', 'content', '--html-dir', 'dist', '--report', 'report.json'],
      { cwd: oracle, encoding: 'utf8', timeout: 15000 });
    assert.equal(reference.status, exit, reference.stderr);
    assert.equal(read(reportPath), readFileSync(join(oracle, 'report.json'), 'utf8'));
    const report = JSON.parse(read(reportPath));
    if (exit) {
      assert.ok(!('proofPack' in report));
      assert.deepEqual(output(site, true), before);
    } else {
      assert.equal(report.proofPack.allPassed, true);
      assert.deepEqual(output(site), output(oracle));
    }
  }

  await validate(0);
  await build(0);
  const first = await request('preview/rebuild', {});
  assert.equal(first.phase, 'success', first.message);
  assert.equal(first.generation, 1);
  const originalManifest = checkManifest(first);
  const original = await fetchPreview(first);
  const home = read('dist/index.html');
  assert.equal(await (await fetch(first.preview_url)).text(), home);
  await save(initial.replace('title:', 'parentEntry: forbidden\ntitle:'));
  await validate(1);
  await build(1);
  const stale = await request('preview/rebuild', {});
  assert.equal(stale.phase, 'stale', stale.message);
  assert.equal(stale.stale_reason, 'failed_rebuild');
  assert.equal(stale.generation, first.generation);
  assert.equal(stale.routes, null);
  assert.equal(read('dist/index.html'), home);
  assert.equal(read('dist/' + manifest), originalManifest);
  assert.equal(await fetchPreview(first), original);
  await save(initial + '\nRecovered editor fixture.\n');
  await validate(0);
  await build(0);
  const preview = await request('preview/rebuild', {});
  assert.equal(preview.phase, 'success', preview.message);
  assert.equal(preview.generation, 2);
  assert.equal(preview.used_stderr_fallback, false);
  assert.notEqual(checkManifest(preview), originalManifest);
  assert.match(await fetchPreview(preview), /Recovered editor fixture\./);
}

try {
  cpSync(join(root, 'test/fixtures/valid-site/content'), join(site, 'content'), { recursive: true });
  for (const dir of ['themes', 'static']) {
    for (const project of [site, oracle]) cpSync(join(root, dir), join(project, dir), { recursive: true });
  }
  if (standalone) {
    const host = await startSession(site, binary);
    try {
      await session(host.location);
    } finally {
      host.close();
    }
  } else {
    await pinnedSession();
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}

async function pinnedSession() {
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
}
console.log('Editor client → host → CLI passed validation, Build HTML, invalid save, recovery and preview');
