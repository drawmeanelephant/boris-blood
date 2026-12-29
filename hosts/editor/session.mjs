// A single local session over a private, trusted working copy. The caller
// owns its lifetime and must exclude other writers to the working directory.
import { spawnSync } from 'node:child_process';
import { randomBytes, createHash } from 'node:crypto';
import { once } from 'node:events';
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join, relative } from 'node:path';

const secret = () => randomBytes(16).toString('hex');
const host = '127.0.0.1';
const limit = 8 * 1024 * 1024;

async function listen(handle) {
  const server = createServer(async (req, res) => {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    const reply = (status, data) => {
      res.writeHead(status, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    };
    const authority = host + ':' + server.address().port;
    if (req.headers.host !== authority || (req.headers.origin && req.headers.origin !== 'http://' + authority)) {
      return reply(403, { error: 'forbidden' });
    }
    try {
      await handle(req, res, reply);
    } catch {
      reply(500, { error: 'io_error' });
    }
  });
  server.listen(0, host);
  await once(server, 'listening');
  return server;
}

const origin = server => 'http://' + host + ':' + server.address().port;

export async function startSession(site, binary, ui) {
  const version = spawnSync(binary, ['--version'], { encoding: 'utf8', timeout: 5000 });
  if (version.status !== 0) throw Error('compiler unavailable');
  const assets = new Map();
  if (ui) {
    assets.set('/', ['text/html', readFileSync(join(ui, 'index.html'))]);
    for (const name of readdirSync(join(ui, 'assets'))) {
      const type = name.endsWith('.js') ? 'text/javascript' : 'text/css';
      assets.set('/assets/' + name, [type, readFileSync(join(ui, 'assets', name))]);
    }
  }
  const token = secret();
  const previewToken = secret();
  const report = '.boris/html-build-report.json';
  mkdirSync(join(site, '.boris'), { recursive: true });
  const files = readdirSync(join(site, 'content'), { recursive: true, withFileTypes: true })
    .filter(f => f.isFile() && f.name.endsWith('.md'))
    .map(f => relative(site, join(f.parentPath, f.name))).sort();
  const read = path => readFileSync(join(site, path));
  const json = path => JSON.parse(read(path));
  const run = args => {
    const result = spawnSync(binary, [...args, '--quiet'], { cwd: site, timeout: 30000 });
    if (result.status !== 0 && result.status !== 1) throw Error('compiler failed');
    return result.status;
  };
  let cycle = 0;
  let state = 'idle';
  let previewState = { phase: 'idle', generation: 0, message: 'Preview is not running.', preview_url: '' };
  let generation = 0;
  let pages = new Map();
  const preview = await listen((req, res, reply) => {
    const url = new URL(req.url, 'http://localhost');
    if (req.method !== 'GET' || url.searchParams.get('token') !== previewToken) {
      return reply(403, { error: 'forbidden' });
    }
    const bytes = pages.get(url.pathname === '/' ? '/index.html' : url.pathname);
    if (!bytes) return reply(404, { error: 'file_not_found' });
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8',
      'Content-Security-Policy': "sandbox; default-src 'none'", 'Referrer-Policy': 'no-referrer' });
    res.end(bytes);
  });
  function rebuild() {
    const exit = run(['build', '--input', 'content', '--incremental', '--html-dir', 'dist']);
    let routes = null;
    if (!exit) {
      const { entries } = json('dist/.boris-cache/manifest.json');
      routes = entries.map(({ entity_id, source_path, output_path }) =>
        ({ entity_id, source_path: 'content/' + source_path, output_path }));
      pages = new Map(routes.map(r => ['/' + r.output_path, read('dist/' + r.output_path)]));
      generation++;
    }
    return { generation, routes, exit_code: exit, phase: !exit ? 'success' : generation ? 'stale' : 'failed',
      stale_reason: exit && generation ? 'failed_rebuild' : null, used_stderr_fallback: false,
      message: exit ? 'Build failed' : '', preview_url: origin(preview) + '/?token=' + previewToken };
  }
  function command(mode) {
    const args = mode === 'validate' ? ['validate'] : ['build', '--html-dir', 'dist'];
    rmSync(join(site, report), { force: true });
    const exit = run([...args, '--input', 'content', '--report', report]);
    const data = json(report);
    if (mode === 'validate') {
      cycle++;
      state = exit ? 'failed' : 'success';
    }
    return { mode, exit_code: exit, failure_class: exit ? 'content' : 'success',
      compiler_id: data.compilerId, report_version: data.schemaVersion, used_stderr_fallback: false,
      findings: [], impact: [], problems: data.diagnostics.map(({ sourcePath, ...rest }) =>
        ({ ...rest, source_path: sourcePath, origin: 'build_report' })) };
  }
  function edit(path, save) {
    const bytes = read(path);
    const fingerprint = createHash('sha256').update(bytes).digest('hex');
    const content = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    const current = { path, content, fingerprint, read_only: false };
    if (!save) return { ...current, status: 'opened' };
    if (save.fingerprint !== fingerprint) return { ...current, status: 'conflict' };
    const temp = join(site, '.boris', secret());
    try {
      writeFileSync(temp, save.content, { flag: 'wx', mode: 0o600 });
      renameSync(temp, join(site, path));
    } finally {
      rmSync(temp, { force: true });
    }
    if (generation) previewState = { ...previewState, phase: 'stale', stale_reason: 'earlier_build', routes: null };
    return { ...edit(path), status: 'saved' };
  }
  async function api(req, res, reply) {
    if (req.method === 'GET' && assets.has(req.url)) {
      const [type, bytes] = assets.get(req.url);
      res.writeHead(200, { 'Content-Type': type, 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer' });
      return res.end(bytes);
    }
    if (req.headers['x-boris-editor-token'] !== token) return reply(403, { error: 'forbidden' });
    const ok = value => reply(200, value);
    if (req.method === 'GET') {
      if (req.url === '/api/health') return ok({ status: 'ok', editor_id: 'boris-blood',
        project: { content: files.length > 0, default_layout: existsSync(join(site, 'themes/boris/layouts/main.html')),
          publication_profile: existsSync(join(site, 'boris.json')), input_mode: 'markdown' } });
      if (req.url === '/api/preview/state') return ok(previewState);
      if (req.url === '/api/files') return ok({ files: files.map(path => ({ path })), last_open: null });
      if (req.url === '/api/validate-state') return ok({ cycle, state, supported: true });
      if (req.url === '/api/version') return ok({ compiler_id: version.stdout.trim(), supported: { validate_watch: false } });
    }
    if (req.method !== 'POST' || req.headers['content-type'] !== 'application/json') {
      return reply(400, { error: 'invalid_request' });
    }
    const chunks = [];
    let size = 0;
    for await (const chunk of req) {
      size += chunk.length;
      if (size > limit) return reply(413, { error: 'payload_too_large' });
      chunks.push(chunk);
    }
    let body;
    try { body = JSON.parse(Buffer.concat(chunks)); }
    catch { return reply(400, { error: 'invalid_request' }); }
    if (req.url === '/api/preview/rebuild') {
      previewState = rebuild();
      return ok(previewState);
    }
    if (req.url === '/api/commands/run' && ['validate', 'html_build'].includes(body?.mode)) {
      return ok(command(body.mode));
    }
    if (!files.includes(body?.path)) return reply(400, { error: 'invalid_path' });
    if (req.url === '/api/files/probe') {
      const file = edit(body.path);
      return ok({ ...file, status: file.fingerprint === body.fingerprint ? 'unchanged' : 'changed' });
    }
    if (req.url === '/api/files/open') return ok(edit(body.path));
    if (req.url === '/api/files/save' && typeof body.content === 'string') return ok(edit(body.path, body));
    return reply(400, { error: 'invalid_request' });
  }
  const server = await listen(api).catch(error => { preview.close(); throw error; });
  return { location: new URL(origin(server) + '/#token=' + token),
    close() { server.close(); preview.close(); } };
}
