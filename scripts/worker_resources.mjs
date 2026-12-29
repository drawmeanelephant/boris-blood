#!/usr/bin/env node
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { appendFileSync, copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";
import { buildWorkerWasm, modules, stageModules } from "../hosts/cloudflare-worker/stage.mjs";
import { workerCases } from "./worker_cases.mjs";

const oracle = resolve(process.env.BORIS_ZIG_ROOT ?? join(homedir(), "dev/boris"));
const src = join(oracle, "hosts/cloudflare-worker/src");
const { LIMITS, WORKER_CAPS } = await import(pathToFileURL(join(src, "limits.mjs")));
const { full, boundary, oversized, pages } = workerCases(oracle, LIMITS);
const workerd = process.env.WORKERD ? resolve(process.env.WORKERD) : "workerd";
const MiB = 1024 ** 2;
const ticks = process.platform === "linux" ? Number(execFileSync("getconf", ["CLK_TCK"])) : null;
// Reference from the pinned Worker README. The enforced CPU hint comes from limits.mjs.
const freeReferenceMs = 10;

// One process, one Worker. Account for all workerd threads, excluding the HTTP client.
async function cpuMs(pid, server, events) {
  if (process.platform === "linux") {
    const stat = readFileSync(`/proc/${pid}/stat`, "utf8");
    const fields = stat.slice(stat.lastIndexOf(")") + 2).split(" ");
    return 1000 * (+fields[11] + +fields[12]) / ticks;
  }
  assert.equal(process.platform, "darwin");
  server.stdin.write("cpu\n");
  const { value, done } = await events.next();
  assert.ok(!done, "workerd supervisor stopped during measurement");
  const sample = JSON.parse(value);
  assert.equal(sample.event, "cpu");
  return sample.ms;
}

function stage(dir) {
  const wasm = "boris-embed-small.wasm";
  if (process.argv[2]) copyFileSync(process.argv[2], join(dir, wasm));
  else buildWorkerWasm(join(dir, wasm));
  stageModules(oracle, dir);
  // Expose only a byte count from the disposable copy of the pinned entry.
  appendFileSync(join(dir, "worker.mjs"), "\nexport const linearBytes = () => boris.exports.memory.buffer.byteLength;\n");
  writeFileSync(join(dir, "main.mjs"), `
    import worker, { linearBytes } from "./worker.mjs";
    export default { async fetch(request) {
      let puts = 0;
      const response = await worker.fetch(request, { ARTIFACTS: { async put() { puts++; } } });
      response.headers.set("x-wasm-bytes", String(linearBytes()));
      response.headers.set("x-puts", String(puts));
      return response;
    }};
  `);
  const date = readFileSync(join(src, "../wrangler.toml"), "utf8").match(/compatibility_date = "([\d-]+)"/)[1];
  writeFileSync(join(dir, "config.capnp"), `
    using Workerd = import "/workerd/workerd.capnp";
    const config :Workerd.Config = (
      services = [(name = "boris", worker = (compatibilityDate = "${date}", modules = [
        ${["main.mjs", ...modules].map(name => `(name = "${name}", esModule = embed "${name}")`).join(",\n")},
        (name = "${wasm}", wasm = embed "${wasm}")
      ]))],
      sockets = [(name = "http", address = "127.0.0.1:0", http = (), service = "boris")]);
  `);
}

async function measure(pid, http, ws, server, events) {
  let id = 0;
  async function inspect(method) {
    ws.send(JSON.stringify({ id: ++id, method }));
    for (;;) {
      const [event] = await once(ws, "message", { signal: AbortSignal.timeout(5000) });
      const reply = JSON.parse(event.data);
      if (reply.id === id) {
        assert.ok(reply.result, JSON.stringify(reply.error));
        return reply.result;
      }
    }
  }
  async function snapshot(wasm) {
    const { usedSize, embedderHeapUsedSize, backingStorageSize } = await inspect("Runtime.getHeapUsage");
    const total = usedSize + embedderHeapUsedSize + backingStorageSize + wasm;
    assert.ok(usedSize > 0 && wasm > 0 && Number.isFinite(total));

    return total;
  }
  const misses = [];
  let measuredCpu = 0;
  let largest = 0;
  let lastWasm = 0;
  for (const [name, body, repeats] of [
    ["warmup", full, 1], ["fixture", full, 100], ["linked-pages", pages, 5],
    ["max-input", boundary, 5], ["output-rejection", oversized, 5], ["recovery", full, 100],
  ]) {
    const payload = JSON.stringify(body);
    async function run() {
      const response = await fetch(http + "/compile", { method: "POST", body: payload,
        headers: { "content-type": "application/json" }, signal: AbortSignal.timeout(LIMITS.cpuMsHint + 5000) });
      const result = await response.json();
      const wasm = Number(response.headers.get("x-wasm-bytes"));
      const puts = Number(response.headers.get("x-puts"));
      if (body === oversized) {
        assert.equal(response.status, 400);
        assert.equal(result.error.code, "LIMIT_OUTPUT_BYTES");
        assert.equal(puts, 0);
      } else {
        assert.equal(response.status, 200, JSON.stringify(result.error));
        assert.ok(result.ok && result.evidence.claims);
        assert.equal(puts, result.artifacts.length);
      }
      return wasm;
    }
    // Keep debugger commands out of the CPU interval.
    const before = await cpuMs(pid, server, events);
    let wasm;
    for (let i = 0; i < repeats; i++) wasm = await run();
    const cpu = await cpuMs(pid, server, events) - before;
    assert.ok(cpu >= 0 && cpu / repeats <= LIMITS.cpuMsHint, `${name}: ${cpu} ms for ${repeats} requests`);
    measuredCpu += cpu;
    const meanCpuMs = +(cpu / repeats).toFixed(3);
    if ((body === pages || body === boundary) && cpu / repeats >= freeReferenceMs) {
      misses.push(name + " " + meanCpuMs + " ms");
    }
    let maxSample = await snapshot(wasm);
    for (let i = 0; i < 2; i++) {
      wasm = await run();
      maxSample = Math.max(maxSample, await snapshot(wasm));
    }
    lastWasm = wasm;
    largest = Math.max(largest, maxSample);
    console.log(JSON.stringify({ name, repeats, meanCpuMs, aboveFreeReference: meanCpuMs > freeReferenceMs,
      aboveMemoryTarget: maxSample > LIMITS.isolateMemoryMib * MiB,
      maxSampleBytes: maxSample, wasmBytes: wasm }));
  }
  assert.ok(measuredCpu > 0, "workerd CPU counters did not advance");
  // workerd dispatches the pending inspector GC on a subsequent isolate turn.
  // Do this only after the unforced stress and recovery sequence.
  const pump = setInterval(() => {
    fetch(http + "/health").then(r => r.arrayBuffer()).catch(() => {});
  }, 50);
  try {
    await inspect("HeapProfiler.collectGarbage");
  } finally {
    clearInterval(pump);
  }
  const retainedBytes = await snapshot(lastWasm);
  console.log(JSON.stringify({ maxSampleBytes: largest, retainedBytes }));
  assert.ok(largest <= LIMITS.isolateMemoryMib * MiB,
    `Worker sample ${largest} bytes exceeded the ${LIMITS.isolateMemoryMib} MiB target`);
  assert.ok(retainedBytes <= LIMITS.isolateMemoryMib * MiB, "retained memory exceeded target");
  if (process.env.BORIS_REQUIRE_SUB10 === "1") {
    assert.equal(misses.length, 0, "Expected batch means below 10 ms, got " + misses.join(", "));
  }
}

console.log(execFileSync(workerd, ["--version"], { encoding: "utf8" }).trim());
console.log(JSON.stringify({ platform: process.platform, arch: process.arch, freeReferenceMs,
  cpuHintMs: LIMITS.cpuMsHint, isolateTargetMiB: LIMITS.isolateMemoryMib, isolateCapMiB: WORKER_CAPS.isolateMemoryMib }));
const dir = mkdtempSync(join(tmpdir(), "boris-workerd-"));
try {
  stage(dir);
  const supervisor = fileURLToPath(new URL("./workerd_process.py", import.meta.url));
  const server = spawn("python3", [supervisor, workerd, "serve", "config.capnp", "--control-fd", "1",
    "--inspector-addr", "127.0.0.1:0"], { cwd: dir, stdio: ["pipe", "pipe", "inherit"] });
  const exited = once(server, "exit");
  const timer = setTimeout(() => server.stdin.end(), 15000);
  const events = createInterface({ input: server.stdout })[Symbol.asyncIterator]();
  let ws;
  try {
    let http, inspector, pid;
    while (!http || !inspector || !pid) {
      const line = await events.next();
      assert.ok(!line.done, "workerd failed to start");
      const event = JSON.parse(line.value);
      if (event.event === "pid") pid = event.pid;
      if (event.event === "listen") http = "http://127.0.0.1:" + event.port;
      if (event.event === "listen-inspector") inspector = "ws://127.0.0.1:" + event.port + "/boris";
    }
    ws = new WebSocket(inspector);
    await once(ws, "open", { signal: AbortSignal.timeout(5000) });
    clearTimeout(timer);
    await measure(pid, http, ws, server, events);
  } finally {
    clearTimeout(timer);
    ws?.close();
    server.stdin.end();
    const [code] = await exited;
    assert.equal(code, 0, "workerd supervisor failed");
  }
  const usage = JSON.parse((await events.next()).value);
  assert.ok(usage.peakRssBytes > 0 && usage.totalCpuMs > 0);
  console.log(JSON.stringify(usage));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
