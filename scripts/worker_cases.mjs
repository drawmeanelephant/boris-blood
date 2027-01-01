import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LIMITS } from "../hosts/cloudflare-worker/limits.mjs";

export function workerCases() {
  const file = (path, text) => ({ path, bytes: Buffer.from(text).toString("base64") });
  const custom = layout => ({
    html: true, layout_path: "custom.html", r2_prefix: "test",
    files: [
      file("index.md", "---\ntitle: A & B <C>\n---\n# Home\n"),
      file("custom.html", layout),
    ],
  });
  // Hit the host's file count, per-file size and aggregate byte ceilings together.
  const boundary = { ...custom("{{content}}"), evidence: true };
  let remaining = LIMITS.maxSourceBytes - boundary.files.reduce((n, f) => n + Buffer.byteLength(f.bytes, "base64"), 0);
  while (boundary.files.length < LIMITS.maxFiles) {
    const size = Math.min(LIMITS.maxFileBytes, remaining - (LIMITS.maxFiles - boundary.files.length - 1));
    boundary.files.push(file(`index.assets/${boundary.files.length}.bin`, Buffer.alloc(size, 0xff)));
    remaining -= size;
  }
  assert.equal(remaining, 0);
  const oversized = custom("x".repeat(LIMITS.maxFileBytes - "{{content}}".length) + "{{content}}");
  for (let i = 0; i < LIMITS.maxOutputBytes / LIMITS.maxFileBytes; i++) {
    oversized.files.push(file(`page-${i}.md`, "---\nparent: index\n---\n# Page\n"));
  }
  const fixture = new URL("../hosts/cloudflare-worker/fixtures/valid/", import.meta.url);
  const full = { html: true, evidence: true, files: ["index.md", "layouts/main.html"].map(path => ({
    path, bytes: readFileSync(new URL(path, fixture)).toString("base64"),
  })), r2_prefix: "test" };
  const pages = { ...full, files: [...full.files] };
  for (let i = 0; i < LIMITS.maxFiles - full.files.length; i++) {
    pages.files.push(file(`guides/p${i}.md`, "---\nparent: index\n---\n# Guide\n\n**See** [[index]].\n"));
  }
  return { file, custom, boundary, oversized, full, pages };
}
