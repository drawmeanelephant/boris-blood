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
    for (const options of [{html: true}, {evidence: true}, {layout_path: "custom.html"}]) {
      assert.throws(() => compile(abi, { files: [], ...options }), { code: "ABI_FAILURE", status: -4 });
    }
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
  if (control) console.log("Matched Zig artifact bytes and diagnostics", resolve(process.argv[3]));
  console.log(blood ? "BLOOD_WORKER_IR_VERIFIED" : "REAL_ABI_VERIFIED Worker IR smoke only", resolve(artifact));
}
