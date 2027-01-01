#!/usr/bin/env node
import { buildWorkerWasm } from "../hosts/cloudflare-worker/stage.mjs";
import { instantiate, compile } from "../hosts/cloudflare-worker/abi.mjs";
import { handleRequest, enforceOutputLimits } from "../hosts/cloudflare-worker/handler.mjs";
import { LIMITS, WORKER_CAPS } from "../hosts/cloudflare-worker/limits.mjs";
import { workerCases } from "./worker_cases.mjs";
import assert from "node:assert/strict";
import { copyFileSync, existsSync, readFileSync, readdirSync, mkdtempSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const blood = process.argv[2] === "--blood";
function buildBlood() {
  const dir = mkdtempSync(join(tmpdir(), "boris-wasm-"));
  process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
  const out = join(dir, "boris.wasm");
  buildWorkerWasm(out);
  if (process.argv[4]) copyFileSync(out, process.argv[4]);
  return out;
}

const artifact = blood ? buildBlood() : process.argv[2] ?? [
  "boris-embed-small.wasm",
  "packages/core/boris-embed-small.wasm",
].find(path => existsSync(path));

if (!artifact) {
  console.log("SKIPPED No Wasm module supplied. Pass a .wasm path to exercise the Worker adapter.");
} else {
  const bytes = readFileSync(artifact);
  const compare = blood && process.argv[3];
  const oracle = process.env.BORIS_ZIG_ROOT ?? join(homedir(), "dev/boris");
  const upstream = compare && await import(pathToFileURL(resolve(oracle, "hosts/cloudflare-worker/src/abi.mjs")));
  const upstreamHandler = compare && await import(pathToFileURL(resolve(oracle, "hosts/cloudflare-worker/src/handler.mjs")));
  // Fail even when GC masks a copy of a rejected package in the resource samples.
  for (const sizes of [
    Array(LIMITS.maxOutputFiles + 1).fill(LIMITS.maxOutputBytes),
    [LIMITS.maxOutputBytes, 1, 2],
  ]) {
    const freed = [];
    const fake = {
      memory: new WebAssembly.Memory({ initial: 1 }),
      boris_alloc: () => 64,
      boris_free: ptr => freed.push(ptr),
      boris_compile: () => 1,
      boris_result_artifact_count: () => sizes.length,
      boris_result_artifact_len: (_, i) => {
        assert.ok(sizes.length <= LIMITS.maxOutputFiles);
        return sizes[i];
      },
      boris_result_manifest_ptr: () => assert.fail("read rejected manifest"),
      boris_result_artifact_ptr: () => assert.fail("read rejected output"),
      boris_result_free: handle => freed.push(handle),
    };
    const metadata = sizes.map(length => ({ bytes: { length } }));
    assert.throws(() => compile({ exports: fake, wasiCalls: [] }, { files: [] }), error => {
      assert.throws(() => (compare ? upstreamHandler.enforceOutputLimits : enforceOutputLimits)(metadata),
        { code: error.code, message: error.message });
      return true;
    });
    assert.deepEqual(freed, [1, 64]);
  }
  const abi = await instantiate(bytes);
  const control = compare ? await upstream.instantiate(readFileSync(process.argv[3])) : null;
  if (blood) {
    assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(bytes)), []);
    const e = abi.exports;
    assert.equal(typeof e.boris_compile_worker, "function");
    const invalid = new TextEncoder().encode('{"files":[{"path":"index.md","ptr":0,"len":1}]}');
    const ptr = e.boris_alloc(invalid.length);
    assert.ok(ptr);
    const cap = WORKER_CAPS.isolateMemoryMib * 1024 * 1024;
    const before = e.memory.buffer.byteLength;
    assert.equal(e.boris_alloc(cap - invalid.length), 0);
    assert.equal(e.boris_alloc(0xffffffff), 0);
    assert.equal(e.memory.buffer.byteLength, before);
    new Uint8Array(e.memory.buffer, ptr, invalid.length).set(invalid);
    assert.equal(e.boris_compile(ptr, invalid.length), 0);
    assert.equal(e.boris_last_status(), -3);
    e.boris_free(ptr, invalid.length);
    assert.equal(e.boris_compile(ptr, invalid.length), 0);
    assert.equal(e.boris_last_status(), -2);
  }
  assert.equal(abi.exports.boris_compile(0, 0), 0);
  assert.equal(abi.exports.boris_last_status(), -2);

  function check(field, code) {
    const text = `---\ntitle: Home\n${field}---\n# Home\n`;
    const files = [{ path: "index.md", bytes: new TextEncoder().encode(text) }];
    const result = compile(abi, { files });
    assert.ok(result.version.length > 0);
    assert.equal(abi.exports.boris_last_status(), result.status);
    assert.equal(abi.exports.boris_result_status(1), -5);
    assert.equal(abi.exports.boris_result_manifest_ptr(1), 0);
    assert.equal(abi.exports.boris_result_artifact_count(1), 0);
    if (blood) assert.equal(result.manifest.profile, "embed-ir+html+evidence");
    if (control) {
      const expected = upstream.compile(control, { files });
      assert.deepEqual(result.artifacts, expected.artifacts);
      assert.deepEqual(result.manifest, expected.manifest);
    }
    assert.equal(result.status, code ? 1 : 0);
    assert.equal(result.manifest.ok, !code);
    assert.equal(result.manifest.artifacts.length, result.artifacts.length);
    const artifacts = new Map(result.artifacts.map(a => [a.path, JSON.parse(new TextDecoder().decode(a.bytes))]));
    assert.equal(artifacts.get("build-report.json").ok, !code);
    if (code) {
      assert.equal(result.artifacts.length, 1);
      assert.ok(result.manifest.diagnostics.some(d => d.code === code), code);
    } else {
      for (const path of ["manifest.json", "graph.json", "completion.json"]) {
        assert.ok(artifacts.has(path), path);
      }
    }
  }

  check("");
  check("parentEntry: missing\n", "EFRONTMATTER");
  check("parent: missing\n", "EPARENTMISSING");
  check("");
  if (blood) {
    const originalHost = control && await upstream.instantiate(bytes);
    const token = crypto.randomUUID();
    const authorization = `Bearer ${token}`;
    const unused = { instantiateFrom: () => assert.fail("unexpected compile") };
    const health = await handleRequest(new Request("http://worker/health"), {}, unused);
    assert.equal(health.status, 200);
    for (const [secret, header, status] of [
      [undefined, authorization, 503], ["", authorization, 503], ["  ", authorization, 503],
      [token, null, 401], [token, `Basic ${token}`, 401], [token, `Bearer ${crypto.randomUUID()}`, 401],
      [token, authorization, 400],
    ]) {
      const req = new Request("http://worker/compile", {
        method: "POST", body: "not json", headers: header ? { authorization: header } : {},
      });
      const response = await handleRequest(req, { BORIS_COMPILE_TOKEN: secret }, unused);
      assert.equal(response.status, status);
      assert.equal(req.bodyUsed, status === 400);
      if (status === 401) assert.equal(response.headers.get("www-authenticate"), "Bearer");
      assert.ok(!(await response.text()).includes(token));
    }
    async function request(instance, body) {
      const stored = new Map();
      const env = { BORIS_COMPILE_TOKEN: token, ARTIFACTS: { async put(key, value, options) {
        stored.set(key, { bytes: Buffer.from(value), options });
      } } };
      const handler = instance === abi ? handleRequest : upstreamHandler.handleRequest;
      const response = await handler(new Request("http://worker/compile", {
        method: "POST", headers: { "content-type": "application/json", authorization },
        body: typeof body === "string" ? body : JSON.stringify(body),
      }), env, { instantiateFrom: async () => instance });
      const result = await response.json();
      if ("elapsed_ms" in result) {
        assert.ok(Number.isFinite(result.elapsed_ms) && result.elapsed_ms >= 0);
        delete result.elapsed_ms;
      }
      return { status: response.status, body: result, stored };
    }
    const { file, custom, boundary, oversized, full, pages } = workerCases();
    const input = { ...full, files: full.files.map(({ path, bytes }) => ({ path, bytes: Buffer.from(bytes, "base64") })) };
    const ordinary = compile(abi, input);
    const worker = compile(abi, input, { worker: true });
    assert.deepEqual(worker.manifest, ordinary.manifest);
    assert.deepEqual(worker.artifacts, ordinary.artifacts);
    assert.equal(worker.evidence.claims, true);
    assert.deepEqual(worker.evidence, (await request(abi, full)).body.evidence);
    const nested = custom("{{nav}}{{breadcrumb}}{{title}}{{children}}{{content}}");
    nested.files.push(file("guides/intro.md", "---\ntitle: Intro\nparent: index\n---\n# Intro\n"));
    const assets = { ...custom("{{content}}"), evidence: true };
    assets.files.push(file("index.assets/logo.svg", '<svg width="12" height="7"/>\n'),
      file("themes/demo/assets/site.css", "body{}\n"));
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64");
    assets.files.push(file("index.assets/pixel.png", png),
      file("themes/demo/assets/font.woff2", Buffer.from([0, 255, 128, 0, 1])),
      file("assets/empty.bin", Buffer.alloc(0)));
    // Same bytes under another path must keep path-specific metadata.
    // An equal-length payload differing only at the end needs a fresh digest.
    const changed = Buffer.from(png);
    changed[changed.length - 1] ^= 1;
    assets.files.push(file("index.assets/pixel2.bin", png), file("index.assets/pixel3.bin", changed));
    const siblings = custom("{{content}}");
    siblings.evidence = true;
    for (const path of ["a.md", "b.md", "guides/a.md", "guides/b.md", "guides/sub/c.md"]) {
      siblings.files.push(file(path, "---\nparent: index\n---\n# Same\n\n[[index|Home]] <a href=\"missing.html\">missing</a>\n"));
    }
    const markdown = text => ({
      html: true, evidence: true, r2_prefix: "test",
      files: [
        file("index.md", "---\ntitle: Home\n---\n# Home\n\n" + text),
        file("guides/intro.md", "---\ntitle: Guide\nparent: index\n---\n## First steps\n\n[[index|Back]]\n"),
        file("includes/note.md", "See **[[guides/intro]]**.\n"),
        file("layouts/main.html", "<main>{{content}}</main>"),
      ],
    });
    const cases = [
      { body: markdown("[[guides/intro#first-steps|Start]] and [guide](guides/intro.md)\n"), status: 200 },
      { body: markdown("{{include includes/note.md}}\n\n`[[missing]]`\n"), status: 200 },
      { body: markdown("[[guides/intro#absent]]\n"), status: 200 },
      { body: markdown("[[absent]]\n"), status: 422 },
      { body: markdown("<Aside>\n\n*Hello*\n\n</Aside>\n"), status: 200 },
      { body: markdown("<Aside>\n</Details>\n</Aside>\n"), status: 422 },
      { body: markdown("[[]]\n"), status: 422 },
      { body: full, status: 200 },
      { body: { ...full, files: [...full.files, { path: "index.assets/raw.bin", bytes: " AAD/\nAQ " }] }, status: 200 },
      { body: { files: [{ path: "index.md", bytes: "bad!" }] }, status: 500 },
      { body: { ...nested, evidence: true }, status: 200 },
      { body: assets, status: 200 },
      { body: siblings, status: 200 },
      { body: { html: true, evidence: true, files: [
        file("index.md", "# Home\n"), file("layouts/main.html", Buffer.from([0xff])),
      ] }, status: 422 },
      { body: boundary, status: 200 },
      { body: oversized, status: 400, error: "LIMIT_OUTPUT_BYTES" },
      { body: boundary, status: 200 },
      { body: { files: [...boundary.files, file("extra.bin", "")] }, status: 400, error: "LIMIT_FILES" },
      { body: { files: [file("big.bin", Buffer.alloc(LIMITS.maxFileBytes + 1))] }, status: 400, error: "LIMIT_FILE_BYTES" },
      { body: { files: [...boundary.files.slice(0, -1), file("extra.bin", "xx")] }, status: 400, error: "LIMIT_SOURCE_BYTES" },
      { body: { ...custom('<a href="absent.html">Missing</a>{{content}}'), evidence: true }, status: 200 },
      { body: { ...custom('<div id="home"></div>{{content}}'), evidence: true }, status: 200 },
      { body: { ...custom('<a href="#missing">Jump</a>{{content}}'), evidence: true }, status: 200 },
      { body: { ...custom('{{content}}<div class="'), evidence: true }, status: 200 },
      { body: nested, status: 200 },
      { body: { ...custom("{{content}}"), layout_path: "../custom.html" }, status: 422 },
      { body: custom("<title>{{title}}</title>{{nav}}{{content}}"), status: 200 },
      { body: custom("{{title}}"), status: 422 },
      { body: custom("{{title}}{{title}}{{content}}"), status: 422 },
      { body: custom("{{content}}{{content}}"), status: 422 },
      { body: custom("{{unknown}}{{content}}"), status: 422 },
      { body: custom("{{content}}{{"), status: 422 },
      { body: { files: [file("index.md", "# Home\n")], r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "# Home\n")], evidence: true, r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "# Home\n")], layout_path: "custom.html", r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n")] }, status: 422 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n"), file("layouts/main.html", "{{content}}")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "# Home\n")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "# Home\n")], html: true, layout_path: "custom.html" }, status: 422 },
      { body: pages, status: 200 },
      { body: "{", status: 400, error: "BAD_JSON" },
      { body: { files: [{ path: "index.md" }] }, status: 400, error: "BAD_REQUEST" },
      { body: { files: [file("../index.md", "# Home\n")] }, status: 400, error: "INVALID_PATH" },
      { body: { files: [file("index.md", "a"), file("./index.md", "b")] }, status: 400, error: "DUPLICATE_PATH" },
    ];
    for (const item of cases) {
      const actual = await request(abi, item.body);
      if (control) {
        const expected = await request(control, item.body);
        const original = await request(originalHost, item.body);
        assert.deepEqual(original, expected, "pinned Worker with Blood vs Zig");
        assert.deepEqual([...actual.stored.keys()], [...expected.stored.keys()]);
        assert.deepEqual(actual, expected, "local Blood Worker vs pinned Zig Worker");
      }
      assert.equal(actual.status, item.status, JSON.stringify(actual.body.diagnostics ?? actual.body.error));
      if (item.body === boundary || item.body === oversized) {
        const used = abi.exports.memory.buffer.byteLength;
        console.log("Wasm linear memory after", item.error ?? "maximum input", used, "bytes");
        assert.ok(used <= LIMITS.isolateMemoryMib * 1024 * 1024);
      }
      if (item.error) assert.equal(actual.body.error.code, item.error);
      if (item.status === 200 && item.body.html && item.body.evidence) {
        assert.ok(actual.stored.has("test/index.html"));
        for (const report of ["artifacts", "checks", "claims", "touches"]) {
          assert.ok(actual.stored.has(`test/_boris/proof/${report}.json`), report);
        }
        const claims = JSON.parse(actual.stored.get("test/_boris/proof/claims.json").bytes).claims;
        assert.deepEqual(actual.body.evidence.claim_statuses, claims.map(({ id, status }) => ({ id, status })));
        assert.equal(actual.body.evidence.successful_claims, claims.filter(c => c.status === "verified").length);
      } else if (actual.body.evidence) {
        assert.equal(actual.body.evidence.claim_statuses, null);
        assert.equal(actual.body.evidence.successful_claims, 0);
      }
      if (item.status !== 200) assert.equal(actual.stored.size, 0);
      if (item.status === 200 || item.status === 422) {
        assert.equal(actual.body.profile, "embed-ir+html+evidence");
        assert.ok(actual.body.features.includes("evidence"));
      }
    }
    console.log("Verified", cases.length, "local Worker requests");
  }
  if (control) {
    const packages = join(oracle, "zig-pkg");
    const matches = readdirSync(packages).filter(name => name.startsWith("oliver-"));
    assert.equal(matches.length, 1, "expected the pinned Oliver package from the Zig build");
    const [oliver] = matches;
    const directory = join(packages, oliver, "tests/fixtures/markdown");
    const fixtures = readdirSync(directory).filter(name => name.endsWith(".md")).sort();
    assert.ok(fixtures.length);
    for (const name of fixtures) {
      const input = { html: true, evidence: true, files: [
        { path: "index.md", bytes: readFileSync(join(directory, name)) },
        { path: "layouts/main.html", bytes: Buffer.from('<base href="https://example.invalid/">\n{{content}}\n') },
      ] };
      const actual = compile(abi, input);
      const expected = upstream.compile(control, input);
      assert.equal(actual.status, expected.status, name);
      assert.deepEqual(actual.manifest, expected.manifest, name);
      assert.deepEqual(actual.artifacts, expected.artifacts, name);
    }
    console.log("Matched", fixtures.length, "Markdown fixtures through Wasm");
    console.log("Matched Worker diagnostics, IR, HTML and all four evidence reports");
  }
  if (control) console.log("Matched Zig artifact bytes and diagnostics", resolve(process.argv[3]));
  console.log(blood ? "BLOOD_WORKER_IR_VERIFIED" : "REAL_ABI_VERIFIED Worker IR smoke only", resolve(artifact));
}
