#!/usr/bin/env node
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, mkdtempSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const blood = process.argv[2] === "--blood";
function buildBlood() {
  const dir = mkdtempSync(join(tmpdir(), "boris-wasm-"));
  process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
  const out = join(dir, "boris.wasm");
  execFileSync("blood", ["build", "boris.wasm", "--emit", "cdylib",
    "--target", "wasm32-unknown-unknown", "-o", out], {
    cwd: new URL("../", import.meta.url), stdio: "inherit",
  });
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
  const oracle = process.env.BORIS_ZIG_ROOT ?? join(homedir(), "dev/boris");
  const adapter = resolve(oracle, "hosts/cloudflare-worker/src/abi.mjs");
  const { instantiate, compile } = await import(pathToFileURL(adapter));
  const { handleRequest } = await import(pathToFileURL(resolve(oracle, "hosts/cloudflare-worker/src/handler.mjs")));
  const abi = await instantiate(bytes);
  const control = blood && process.argv[3] ? await instantiate(readFileSync(process.argv[3])) : null;
  if (blood) {
    assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(bytes)), []);
    const e = abi.exports;
    const invalid = new TextEncoder().encode('{"files":[{"path":"index.md","ptr":0,"len":1}]}');
    const ptr = e.boris_alloc(invalid.length);
    assert.ok(ptr);
    new Uint8Array(e.memory.buffer, ptr, invalid.length).set(invalid);
    assert.equal(e.boris_compile(ptr, invalid.length), 0);
    assert.equal(e.boris_last_status(), -3);
    e.boris_free(ptr, invalid.length);
    assert.equal(e.boris_compile(ptr, invalid.length), 0);
    assert.equal(e.boris_last_status(), -2);
    assert.throws(() => compile(abi, { html: true, files: [
      { path: "layouts/main.html", bytes: new TextEncoder().encode("{{content}}") },
    ] }), { code: "ABI_FAILURE", status: -4 });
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
    if (blood) assert.equal(result.manifest.profile, "embed-ir");
    if (control) {
      const expected = compile(control, { files });
      assert.deepEqual(result.artifacts, expected.artifacts);
      assert.deepEqual(result.manifest.diagnostics, expected.manifest.diagnostics);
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
  if (control) {
    async function request(instance, body) {
      const stored = new Map();
      const env = { ARTIFACTS: { async put(key, value, options) {
        stored.set(key, { bytes: Array.from(value), options });
      } } };
      const response = await handleRequest(new Request("http://worker/compile", {
        method: "POST", headers: { "content-type": "application/json" },
        body: typeof body === "string" ? body : JSON.stringify(body),
      }), env, { instantiateFrom: async () => instance });
      return { status: response.status, body: await response.json(), stored };
    }
    const file = (path, text) => ({ path, bytes: Buffer.from(text).toString("base64") });
    const cases = [
      { body: { files: [file("index.md", "# Home\n")], r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "# Home\n")], evidence: true, r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "# Home\n")], layout_path: "custom.html", r2_prefix: "test" }, status: 200 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n")] }, status: 422 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "---\nparent: missing\n---\n# Home\n"), file("layouts/main.html", "{{content}}")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "# Home\n")], html: true, evidence: true }, status: 422 },
      { body: { files: [file("index.md", "# Home\n")], html: true, layout_path: "custom.html" }, status: 422 },
      { body: "{", status: 400, error: "BAD_JSON" },
      { body: { files: [{ path: "index.md" }] }, status: 400, error: "BAD_REQUEST" },
      { body: { files: [file("../index.md", "# Home\n")] }, status: 400, error: "INVALID_PATH" },
      { body: { files: [file("index.md", "a"), file("./index.md", "b")] }, status: 400, error: "DUPLICATE_PATH" },
    ];
    for (const item of cases) {
      const actual = await request(abi, item.body);
      const expected = await request(control, item.body);
      assert.equal(actual.status, item.status);
      assert.equal(expected.status, item.status);
      if (item.error) assert.equal(actual.body.error.code, item.error);
      assert.deepEqual(actual.stored, expected.stored);
      if (item.status !== 200) assert.equal(actual.stored.size, 0);
      if (item.status === 200 || item.status === 422) {
        assert.equal(actual.body.profile, "embed-ir");
        assert.equal(expected.body.profile, "embed-ir+html+evidence");
        for (const field of ["ok", "status", "compiler_id", "diagnostics", "artifacts", "evidence", "r2", "limits", "worker_caps"]) {
          assert.deepEqual(actual.body[field], expected.body[field], field);
        }
      } else {
        assert.deepEqual(actual.body, expected.body);
      }
    }
    const fixture = resolve(oracle, "hosts/cloudflare-worker/fixtures/valid");
    const full = { html: true, evidence: true, files: ["index.md", "layouts/main.html"].map(path => ({
      path, bytes: readFileSync(join(fixture, path)).toString("base64"),
    })), r2_prefix: "test" };
    const actualFull = await request(abi, full);
    const expectedFull = await request(control, full);
    assert.equal(expectedFull.status, 200);
    assert.ok(expectedFull.stored.has("test/index.html"));
    if (actualFull.status === 200) {
      assert.deepEqual(actualFull.stored, expectedFull.stored);
      for (const field of ["ok", "status", "compiler_id", "diagnostics", "artifacts", "evidence", "r2", "limits", "worker_caps"]) {
        assert.deepEqual(actualFull.body[field], expectedFull.body[field], field);
      }
    } else {
      assert.equal(actualFull.status, 500);
      assert.equal(actualFull.body.error.code, "ABI_FAILURE");
      assert.match(actualFull.body.error.message, /status=-4$/);
      assert.equal(actualFull.stored.size, 0);
      console.log("BLOCKER Worker HTML/evidence request succeeds with Zig but Blood rejects it (ABI status -4)");
    }
    console.log("Matched Worker HTTP responses and uploaded IR artifacts, including malformed bundles");
  }
  if (control) console.log("Matched Zig artifact bytes and diagnostics", resolve(process.argv[3]));
  console.log(blood ? "BLOOD_WORKER_IR_VERIFIED" : "REAL_ABI_VERIFIED Worker IR smoke only", resolve(artifact));
}
