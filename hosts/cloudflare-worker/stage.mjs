import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, realpathSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const modules = ["worker.mjs", "handler.mjs", "abi.mjs", "base64.mjs", "paths.mjs", "limits.mjs", "r2.mjs", "wasi.mjs"];

export function buildWorkerWasm(out) {
  execFileSync("blood", ["build", "boris.wasm", "--emit", "cdylib", "--release", "--opt", "z", "--lto", "full",
    "--target", "wasm32-unknown-unknown", "-o", resolve(out)], {
    cwd: new URL("../../", import.meta.url), stdio: "inherit",
  });
}

export function stageModules(dir, legacyDir) {
  // Older callers passed an oracle checkout before the destination.
  const destination = legacyDir ?? dir;
  for (const name of modules) {
    copyFileSync(new URL(name, import.meta.url), join(destination, name));
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  if (!args.length || args.length > 3) throw new Error("Usage: node stage.mjs [WASM] NEW_DIRECTORY");
  const dir = resolve(args.at(-1));
  const src = join(dir, "src");
  mkdirSync(dir);
  mkdirSync(src);
  const target = join(src, "boris-embed-small.wasm");
  if (args.length === 1) buildWorkerWasm(target);
  else copyFileSync(args.at(-2), target);
  stageModules(src);
  copyFileSync(new URL("wrangler.toml", import.meta.url), join(dir, "wrangler.toml"));
  copyFileSync(new URL("../../LICENSE", import.meta.url), join(dir, "LICENSE"));
}
