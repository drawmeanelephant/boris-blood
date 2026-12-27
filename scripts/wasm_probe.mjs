#!/usr/bin/env node
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const artifact = process.argv[2] ?? [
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
  assert.equal(abi.exports.boris_compile(0, 0), 0);
  assert.equal(abi.exports.boris_last_status(), -2);

  function check(field, code) {
    const text = `---\ntitle: Home\n${field}---\n# Home\n`;
    const files = [{ path: "index.md", bytes: new TextEncoder().encode(text) }];
    const result = compile(abi, { files });
    assert.ok(result.version.length > 0);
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
  console.log("REAL_ABI_VERIFIED Worker IR smoke only", resolve(artifact));
}
