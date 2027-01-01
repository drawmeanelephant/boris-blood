#!/usr/bin/env node
import assert from "node:assert/strict";
import { createHash, randomUUID } from "node:crypto";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { workerCases } from "./worker_cases.mjs";

const { Miniflare } = createRequire(import.meta.url)("miniflare");
if (!process.argv[2]) throw new Error("Usage: node scripts/worker_r2.mjs STAGED_DIRECTORY");
const root = resolve(process.argv[2]);
const config = readFileSync(join(root, "wrangler.toml"), "utf8");
const setting = name => config.match(new RegExp(`^${name} = "([^"]+)"`, "m"))[1];
const token = randomUUID();
const { full, file } = workerCases();
const source = { ...full, include_sha256: true, r2_prefix: "test/run/" };
const modules = {};
for (const name of readdirSync(join(root, "src"))) {
  const wasm = name.endsWith(".wasm");
  modules[`src/${name}`] = {
    type: wasm ? "wasm" : "esm",
    contents: readFileSync(join(root, "src", name), wasm ? null : "utf8"),
  };
}
const workerConfig = {
  name: setting("name"),
  compatibilityDate: setting("compatibility_date"),
  compatibilityFlags: ["nodejs_compat"],
  manifest: { mainModule: setting("main"), modulesRoot: root, modules },
  env: {
    BORIS_COMPILE_TOKEN: { type: "text", value: token },
    [setting("binding")]: { type: "r2", name: setting("bucket_name") },
  },
  exports: {},
};
const storage = mkdtempSync(join(tmpdir(), "boris-r2-"));
const start = () => new Miniflare({
  cf: false, enableDevRegistry: false, resourcePersistencePath: storage,
  workers: [{ config: workerConfig, dev: { rootPath: root } }],
});

async function compile(worker, body, secret = token) {
  return worker.dispatchFetch("http://localhost/compile", {
    method: "POST",
    headers: { authorization: `Bearer ${secret}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function write() {
  const worker = start();
  try {
    const bucket = await worker.getR2Bucket("ARTIFACTS");
    assert.equal((await compile(worker, source, randomUUID())).status, 401);
    const invalid = { ...source, files: [file("index.md", "---\nparent: missing\n---\n# Broken\n")] };
    assert.equal((await compile(worker, invalid)).status, 422);
    assert.deepEqual((await bucket.list()).objects, []);

    const response = await compile(worker, source);
    const result = await response.json();
    assert.equal(response.status, 200, JSON.stringify(result.error));
    assert.ok(result.artifacts.some(a => a.path === "index.html"));
    assert.ok(result.artifacts.some(a => a.path === "_boris/proof/claims.json"));
    assert.deepEqual(result.r2.keys, result.artifacts.map(a => `test/run/${a.path}`));
    return result.artifacts;
  } finally {
    await worker.dispose();
  }
}

async function verify(artifacts) {
  const worker = start();
  try {
    const bucket = await worker.getR2Bucket("ARTIFACTS");
    assert.equal((await bucket.list()).objects.length, artifacts.length);
    for (const artifact of artifacts) {
      assert.equal(artifact.r2_key, `test/run/${artifact.path}`);
      const object = await bucket.get(artifact.r2_key);
      assert.ok(object, artifact.path);
      assert.equal(object.httpMetadata.contentType, artifact.media_type);
      const bytes = Buffer.from(await object.arrayBuffer());
      assert.equal(bytes.length, artifact.bytes);
      assert.equal(createHash("sha256").update(bytes).digest("hex"), artifact.sha256);
    }
    console.log(`Verified ${artifacts.length} local R2 objects after restart`);
  } finally {
    await worker.dispose();
  }
}

try {
  await verify(await write());
} finally {
  rmSync(storage, { recursive: true, force: true });
}
