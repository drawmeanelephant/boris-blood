// Assemble the Blood Worker from the pinned host and our bounded ABI adapter.
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const modules = ["worker.mjs", "handler.mjs", "abi.mjs", "base64.mjs", "paths.mjs", "limits.mjs", "r2.mjs", "wasi.mjs"];

export function buildWorkerWasm(out) {
  execFileSync("blood", ["build", "boris.wasm", "--emit", "cdylib", "--release", "--opt", "z", "--lto", "full",
    "--target", "wasm32-unknown-unknown", "-o", resolve(out)], {
    cwd: new URL("../../", import.meta.url), stdio: "inherit",
  });
}

export function stageModules(oracle, dir) {
  const src = join(oracle, "hosts/cloudflare-worker/src");
  for (const name of modules) {
    if (name === "handler.mjs") {
      const handler = readFileSync(join(src, name), "utf8");
      const decoder = "Uint8Array.from(atob(file.bytes), (c) => c.charCodeAt(0))";
      if (handler.split(decoder).length !== 2) throw new Error("Pinned Worker decoder changed");
      writeFileSync(join(dir, name), 'import { decodeBase64 } from "./base64.mjs";\n' +
        handler.replace(decoder, "decodeBase64(file.bytes)"));
      continue;
    }
    const source = name === "abi.mjs" || name === "base64.mjs" ? new URL(name, import.meta.url) : join(src, name);
    copyFileSync(source, join(dir, name));
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [oracle, wasm, destination] = process.argv.slice(2);
  if (!destination) throw new Error("Usage: node stage.mjs ORACLE WASM NEW_DIRECTORY");
  const dir = resolve(destination);
  mkdirSync(dir);
  mkdirSync(join(dir, "src"));
  stageModules(oracle, join(dir, "src"));
  copyFileSync(wasm, join(dir, "src/boris-embed-small.wasm"));
  copyFileSync(join(oracle, "hosts/cloudflare-worker/wrangler.toml"), join(dir, "wrangler.toml"));
  copyFileSync(join(oracle, "LICENSE"), join(dir, "LICENSE"));
}
