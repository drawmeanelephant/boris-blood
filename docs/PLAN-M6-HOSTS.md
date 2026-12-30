# M6 Hosts — Design Doc

> **Historical (2026-12-30):** M6 is complete and its milestone is
> closed, with maintainer sign-off recorded on #26. This pre-issue
> design sketch is kept as the record of how the work was framed.
> Current status: [PLAN.md](PLAN.md).

Date: 2026-12-26. Status: design (pre-issue).
Goal per `docs/MILESTONES.md:44-50`: run existing authoring and embedding
clients without a Zig process. Four sub-issues map 1:1 to the milestone
bullets; this doc translates each acceptance test into a harness sketch,
assigns file responsibilities, surveys prior art, and orders slices.

Minimal contracts: `docs/REPLACEMENT.md:55-72` requires Blood match Zig
via `scripts/parity.py` (isolated tmp sites, absolute binary paths,
byte-identical `dist/`+IR+diagnostics). No network writes
(`docs/REPLACEMENT.md:77,97`). `workspace.blood:2-4` pins toolchain
`0.0.25`, members `core`, `cli` and `wasm`.

---

## 1. Sub-issues + acceptance tests

### S1 — Starter sites (`init` archetypes + unsafe-overwrite rejection)

**Milestone text** `docs/MILESTONES.md:48`: compare `init` archetype trees
and rejection of unsafe overwrites in temporary directories.

**Prior art** — Zig `src/init.zig` (`~/dev/boris/src/init.zig:1-20` header):
six archetypes (`docs,garden,cookbook,blog,textile,photo-gallery`),
deterministic embedding via `@embedFile` + `init_archetype_themes`,
followed by a probe compile-and-delete step. Non-empty target dir refused
(no clobber). `src/cli.zig` routes `boris init [DIR] [--type NAME]`.

**Harness sketch**

`python
for archetype in ["docs","garden","cookbook","blog","textile","photo-gallery"]:
    tmp_zig = mkdtemp(); tmp_blood = mkdtemp()
    run(zig_bin, ["init", tmp_zig, "--type", archetype])
    run(blood_bin, ["init", tmp_blood, "--type", archetype])
    assert trees_equal(tmp_zig, tmp_blood)   # every path+byte, REPO REPLACEMENT md:59-62
    assert exit_0(tmp_zig) and exit_0(tmp_blood)  # compile probe contract
    # overwrite guards (isolated temps, never repo root)
    filled = mkdtemp(); write(filled+"/marker", "x")
    assert exit_nonzero(run(blood_bin, ["init", filled]))  # non-empty rejection
    assert exists(filled+"/marker")  # no partial clobber
`

### S2 — Authoring loop (watch NDJSON + loopback preview + reload)

**Milestone text** `docs/MILESTONES.md:49`: watch NDJSON, loopback preview
and reload through valid → failed → recovery, last-good surviving.

**Contracts** — `docs/contracts/watch-mode.md:1-35`: `--watch` implies
`--incremental`, requires HTML mode; `--watch-json` suppresses prose
stderr and emits NDJSON on stderr (hello/build-started/build-succeeded/
build-failed with `watch_events_schema:1`). `src/watch.zig` owns debounce
coalescing + `PollingWatcher` (mtime+size) + `FakeWatcher` for tests.
`src/watch_json.zig` (`~/dev/boris/src/watch_json.zig:1-25`) renders each
event via `structured_out.Sink` with stable key order. `src/preview_server.zig`
(`~/dev/boris/src/preview_server.zig:1-35`) binds `127.0.0.1:8090`, serves
`/__boris/events` SSE (reload vs stale) and `/\_\_boris/status` JSON, injects
stale banner only as an HTTP response.

**Harness sketch**

`python
site = stage_valid_fixture()            # copy fixtures/content/valid → content/
proc = spawn(blood_bin, ["watch","--watch-json","--html-dir",site+"/dist"], cwd=site)
assert ndjson_event(proc.stderr, "hello")["watch_events_schema"] == 1  # watch-mode md §8
assert ndjson_event(..., "build-succeeded")
prev = read(site+"/dist/index.html")
mutate(site+"/content/index.md", bad_frontmatter_parent_entry)  # EFRONTMATTER diag
assert ndjson_event(..., "build-failed")["recoverable"] == True
assert read(site+"/dist/index.html") == prev   # last-good survives
assert sse_sequence(preview_events) contains "stale"
fix(site+"/content/index.md", valid_edit)
assert ndjson_event(..., "build-succeeded")
assert sse_sequence(preview_events) contains "reload"
assert fetch("http://127.0.0.1:<port>/__boris/status")["state"] == "failed_then_ok"
proc.terminate(); assert proc.wait() == 0  # SIGINT/TERM 0 per watch-mode md §1
`

Preview reload observed via SSE client on `/\_\_boris/events` and via
`/\_\_boris/status` polling; HTML stale banner checked as server-generated
response, not a file write (`preview_server.zig:10-18`).

### S3 — Editor host (Svelte client via CLI diagnostics)

**First integration for #29.** Run from the Blood checkout with Node 22.18+
and Zig 0.17.1. The export and fixture are disposable. The editor source,
client and contract come from the same revision as the parity corpus.

```sh
work=$(mktemp -d)
git -C "$HOME/dev/boris" archive b19bccc3b3acb8be20692d6c7c32750affc982be | tar -xf - -C "$work"
(cd "$work" && zig build -Dvcs-revision= && zig build --build-file editor/build.zig)
blood pkg fetch
blood build boris.main -o "$work/boris-blood"
node tests/editor_integration.mjs "$work/boris-blood" "$work"
```

The test imports the Svelte client's `editor/ui/src/lib/api.ts` in Node.
It supplies the launch location and relative URL resolution. The client
chooses the default file and sends the session token over real loopback HTTP.
The test drives the requests made by `App.svelte`, `problems.svelte.ts` and
`preview.svelte.ts` under the pinned `docs/contracts/editor-host.md` §§3–8.

- Open the valid-site fixture through `/api/files/open` and save through
  `/api/files/save` with the fingerprint returned by the host.
- Demand validation through `/api/commands/run` after opening, introducing
  `parentEntry` and repairing the page. Check that `/api/validate-state`
  advances and compare every forwarded diagnostic field with the compiler
  report. A separate one-shot Blood `validate --input content --report PATH`
  must match the supervised validation daemon's report byte for byte.
- Run Build HTML through `/api/commands/run` with mode `html_build` at each
  edit. Compare the report byte for byte with an isolated pinned Zig build.
  Compare published files on success, excluding Preview's private cache.
  On failure the report must omit stale proof checks and every file under
  `dist/`, including the cache, must retain its previous bytes.
- Rebuild via `/api/preview/rebuild`, which runs `build --input content
  --incremental --html-dir dist`. Compare the published manifest and all
  three HTML pages byte for byte with a separate pinned Zig build. Resolve
  `content/guides/intro.md` through the host routes and fetch its tokened
  URL on the preview origin. A failed rebuild clears the host routes and
  preserves the last good generation, HTML and manifest. Repeat the byte
  comparisons and route lookup after recovery.

**Standalone editor session (#29).** The same transport test also runs
against a Node loopback host with Blood as its only subprocess. It checks
stale write conflicts, invalid paths and missing tokens. The standalone
reference builds use the same Blood CLI in isolation. The pinned-host test
above retains independent Zig comparisons.

Run these commands after exporting the pinned source into a clean temporary
directory named by `work`. No Zig build is needed. Only the UI copy uses
the existing editor lockfile and Playwright dependency.

```sh
blood build boris.main -o "$work/boris-blood"
node tests/editor_integration.mjs "$work/boris-blood" "$work" --standalone
ui="$work/editor/ui"
(cd "$ui" && npm ci --ignore-scripts --no-audit --no-fund && npm run build && ./node_modules/.bin/playwright install chromium --only-shell)
node tests/editor_ui.mjs "$work/boris-blood" "$work" "$ui"
```

The mounted Chromium test opens the fixture in the pinned Svelte shell,
saves an invalid parent field, checks the visible EFRONTMATTER diagnostic,
repairs the page and checks the new text inside the preview frame.
The host supports a private, trusted, single-writer Markdown working copy
and serves only manifest pages on the separate preview origin. It uses
one-shot validation. Persistent daemon supervision, recovery snapshots,
general project management and full editor-host conformance remain outside
this fixture demonstration. Fingerprint parity
covers the editor fixture. Pages with rewritten dependencies, documentation
link candidates, relation chrome, head configuration or adapters use a
Blood-specific key including the rendered digest. Profile and adapter sessions remain unverified.

### S4 — Wasm ABI (`compileBundle` feasibility probe + Worker)

**Milestone text** `docs/MILESTONES.md:51`: feasibility probe early,
existing Worker against Blood `compileBundle` for success+malformed bundles.

**Prior art** —
- Embedding seam (`~/dev/boris/src/embed.zig:1-15`) — closed
  `CompileConfig{input_format, html, evidence, layout_path}` → `Pipeline.run`
  over `source_provider.Memory` + `artifact_sink.Memory`, no FS/dir writes.
  `pipeline.Result` carries `ok` + diagnostics + artifact bytes.
- Wasm exports (`~/dev/boris/src/embed_wasm.zig:30-90`):
  `boris_version/len/alloc/free/last_status/compile`; request JSON contains
  `{html,evidence,layout_path, files:[{path,ptr,len}]}` (pointers into
  linear memory, bytes not base64 in-module). Status codes `-1`.. `-4`
  distinguish OOM/bad-path/internal.
- Worker host (`~/dev/boris/hosts/cloudflare-worker/README.md:1-45`):
  `POST /compile` → instantiate `boris-embed-small.wasm` (WASI trap stubs),
  enforce count/size limits first (128 files/256 KiB each/2 MiB total), bridge
  base64↔linear-memory, collect artifact manifest, upload to R2.
  `GET /health` limits-only. Node smoke: `node hosts/cloudflare-worker/test.mjs`.

**S4 Worker coverage**

The native Blood entry point in `packages/core/embed.blood` accepts bundle-relative
paths. Bad source paths and canonical duplicates reject the bundle without
artifacts. Graph failures produce only a failed build report. When HTML is
requested, the compiler looks up the layout after publishing IR. A missing,
invalid or malformed layout preserves that IR and returns a diagnostic.
The CLI and embed compiler share the layout parser, diagnostics and slot
renderer in `packages/core/html_layout.blood` and `packages/core/html_slots.blood`.
The shared page planner expands includes, rewrites Markdown source links and
resolves wiki links before rendering each page with `boris.markdown`. The
memory host emits links to missing fragments and reports them in the HTML
audit when evidence is enabled. The CLI also validates against harvested
heading IDs before rendering. Missing wiki targets fail graph validation in
both hosts. Run `blood test` for direct compiler cases.

Run `node scripts/wasm_probe.mjs --blood [zig-control.wasm]` with the
pinned host at `BORIS_ZIG_ROOT` (default `~/dev/boris`). The probe runs both modules through the unmodified pinned Worker and ABI
adapter. It compares HTTP status, response JSON (excluding elapsed time),
and R2 keys, metadata and bytes for every case. A third run exercises
Blood through the same host staged with the bounded
adapter in `hosts/cloudflare-worker/abi.mjs`. To assemble that Worker locally,
run `node hosts/cloudflare-worker/stage.mjs "$BORIS_ZIG_ROOT" module.wasm new-directory`.
The adapter checks the artifact count and sums all lengths before copying
the manifest or payloads. It frees the result on both success and rejection.
Staging replaces the pinned handler's per-character base64 conversion with
`hosts/cloudflare-worker/base64.mjs`. It uses native typed-array decoding
where available and falls back to `atob` for older engines and malformed
input. Staging fails if the upstream decoder expression changes.
The probe builds a fresh freestanding Blood module, requires zero imports and
exercises malformed requests, freed inputs, a valid IR build, two validation
failures and recovery on the same instance. With a Zig control it also drives
the Worker HTTP handler and compares diagnostics and R2 uploads, including
a nested custom layout with navigation, breadcrumbs, children and escaped
titles. Invalid paths, missing layouts, unknown, unclosed and duplicate
markers must yield the same errors and no uploads.

The `embed-ir+html+evidence` profile emits four reports when both HTML and
evidence are requested and compilation succeeds. The inventory covers HTML,
content assets and theme assets. The CLI and memory target share payload
hashing, HTML checks and the checks, claims and touches serializers. Memory
builds omit search, so its check is not applicable and its claim stays
unverified. A failed HTML audit is recorded in the reports even when the
compile succeeds. Blood's pre-alpha, unaudited `std.crypto.sha256` supplies
the artifact and report digests.

With a Zig control, the probe compares every uploaded byte, artifact metadata
and claim statuses for the Worker fixture, nested pages, text and binary assets,
broken routes and fragments, duplicate IDs and malformed HTML. It also runs
each Markdown fixture from the pinned Zig build's Oliver package through
both Wasm modules and compares diagnostics and every output byte.
`BLOOD_WORKER_IR_VERIFIED` indicates a successful fresh build and probe.
Passing a module path alone tests that module independently. A missing
default module reports `SKIPPED`.

To keep the module, run
`blood build boris.wasm --release --opt z --lto full --emit cdylib --target wasm32-unknown-unknown -o boris.wasm`.
This target depends only on core. Blood owns the input buffers and one
result slot per instance. The local C bridge stores the opaque state handle
and returns linear memory offsets. Nonempty references must name entire
live allocations. The next compile or result free invalidates output views.
Malformed requests return -2, invalid source references return -3, and
rejected bundles return -4 via `boris_last_status`. Invalid UTF-8 in Markdown
sources produces an `EINVALIDUTF8` diagnostic and a failed build report.
The Wasm adapter passes raw `BundleFile` buffers to `compile_bytes`.
Native callers can still use `compile_bundle` with text inputs. Both entry
points return `EmbedArtifact.bytes` as `std.bytes.Bytes`. Asset publication,
image dimensions and digests use the original bytes, including empty files.

The probe exercises the pinned Worker's limits with 128 files totaling
2 MiB, including 256 KiB assets. It checks file count, file size, total
input size and expanded output size rejections, verifies zero uploads on
failure and retries a maximum input on the same instance. The 96 MiB
check measures Wasm linear memory only. The ABI rejects allocations that
would bring live input buffers alone to the 128 MiB isolate cap. This
early rejection does not guarantee recovery from runtime heap exhaustion.

**Local Worker resource tests**

Run `node scripts/worker_resources.mjs [module.wasm]` from the repo with
Node 22.24, Python 3 and the pinned Zig export in `BORIS_ZIG_ROOT`.
Set `WORKERD` to the absolute path of the standalone workerd executable
or put it on PATH. Without a module argument the test builds Blood Wasm
with the same toolchain as the ABI probe. CI pins workerd 1.20261223.1
by archive digest and measures the exact module from the ABI comparison.
The parity reports include `worker-resources.txt`.

The test runs one local isolate on loopback. A disposable copy of the
Worker exposes the Wasm memory size. A local R2 stand-in counts uploads.
The workload covers the valid fixture, 127 linked pages, the maximum input
bundle, repeated output-limit failures with zero uploads and recovery.
The load generator runs outside workerd. The ABI comparison reuses the
same linked pages and maximum input to check uploaded bytes against Zig.

Set `BORIS_REQUIRE_SUB10=1` to fail if either heavy batch averages 10 ms
or more. The default CI run reports the Free reference and enforces the
pinned host's 25 s CPU hint. CPU includes user and system time across all
workerd threads, divided by timed requests. macOS uses Mach ticks from
`proc_pid_rusage` and Linux uses clock ticks from `/proc`. Linux counters
can round a five-request mean by several milliseconds.

Ten alternating runs per build on macOS arm64 with workerd 1.20261223.1
gave these medians of batch means in ms per request (range in parentheses).
The baseline used the previous size-optimized build with native base64.
Both used the same process counter, workload order and warmup.

| Workload | Previous | Full LTO and within-build reuse |
| --- | --- | --- |
| 127 linked pages | 19.98 (18.79–31.42) | 9.37 (7.72–10.07) |
| 2 MiB input | 15.51 (14.70–23.83) | 7.84 (7.40–9.05) |
| Small fixture, first 100 requests | 1.05 (0.98–1.28) | 2.93 (2.65–3.63) |

Nine of ten runs passed both strict targets. The small fixture slowed down.
These measurements include runtime compilation and cannot predict billed
CPU. The linked pages share Markdown and the binary bundle repeats asset
bytes. Distinct content can cost more. Each request compiles from scratch.

The memory renderer can reuse a successful body in the same output directory
when the Markdown matches and contains neither includes nor inline document
links. Identical HTML can share scan results while resolving references and
reporting findings per route. The compiler compares payload bytes exactly
before reusing independently computed inventory and verification digests.
Each path still gets its own metadata, proof entry and upload.

- After each batch and two additional requests, the inspector samples V8
  used heap, embedder heap and backing storage. The estimate adds Wasm
  linear memory separately. The largest sample can miss in-request peaks.
  The supervisor also reports OS peak RSS for the entire workerd process,
  including native runtime and inspector overhead.
- Both the largest sample and the retained estimate must fit the 96 MiB
  target, leaving 32 MiB below the pinned isolate cap. Forced collection
  runs only after recovery. On macOS arm64 the same module and workload
  reached 106.7 MiB with the original adapter and 56.5 MiB with the
  length check. These are local samples, not deployed peak measurements.

---

## 2. Prior-art survey

| Surface | Zig owner (`~/dev/boris/src/...`) | Blood status | Portable insight |
|---|---|---|---|
| `init` | `init.zig` (archetype table, embed) | missing — CLI spike only `packages/cli/main.blood:35-75` (`boris core.body_of` + flavors) | Six archetypes + probe-compile invariant; themes embedded not authored. Defer `photo-gallery` PNGs to last slice. |
| `watch`/`watch-json` | `watch.zig` (debounce/Polling/Fake), `watch_json.zig`, `source_provider.zig` | dep graph `packages/core/dependencies.blood` + `core/core.blood:scanTwelve` already wired; no watch yet | Tests must use `FakeWatcher` path for determinism; `-1 ms` mtimes explicit. Error index survives locally for recovery. |
| Preview | `preview_server.zig` | absent | Loopback-only, staged-port 0, SSE broadcast on generation bump; overlays gated by `inject_overlays`. |
| Editor host | `editor/src/{file_api,validation_daemon,main}.zig` + `editor/ui` (Svelte) | absent | Host owns loopback/auth/token; Boris owns parse. Reuse `editor/ui` verbatim, point `--boris` at Blood bin. |
| Embed/Wasm | `embed.zig` (pure core) → `embed_wasm.zig` (WASI→wasm) + `render_wasm.zig` | shared renderer in `packages/core/markdown_*.blood` | Split pure core (`embed.blood`) from `caps [.Fs,.Http]` watch/preview and Wasm shims. Worker host stays thin. |
| Bloodmarks | Blood-new, no Zig ancestor; landed in `feat/m5-adapters-harvest` (`packages/core/bloodmark_*.blood` — lexer/parser/body/expand/mapping/projection/records/etc., see branch diff) | ✅ landed | Confirms adapter posture: opt-in borrow → fork under `third_party/` when drift (`AGENTS.md:15`). M6 must not drag Bloodmarks into Wasm core. |

`docs/PLAN.md:20-25` left hosts out of phase tracking; this doc replaces that gap.
The referenced `docs/PLAN-M5-REMAINDER` did not exist in-tree at spinoff
(`docs/` lists only MILESTONES/REPLACEMENT/PLAN/SPIKE-*`), so citations fall back
to branch history (`packages/core/bloodmark_*.blood`) and Zig oracle tables above.

---

## 3. File responsibilities map

New Blood (`.blood` under `packages/*/ `, enumerate for parity proveability):

- `packages/core/embed.blood` — pure-compile façade: `compileBundle(source_provider.Memory, artifact_sink.Memory)` → `pipeline.Result` + manifest. Counterpart to Zig `src/embed.zig` (`embed.zig:30-55`). No caps beyond `Fs` in tests via Memory. Depends only on `boris.core` pipeline + `diagnostic.blood`.
- `packages/core/source_provider_memory.blood` — if not already split from `source_provider`, the in-memory provider for embeds (Zig `source_provider.Memory`, `source_provider.zig:55-110`).
- `packages/core/artifact_sink_memory.blood` — in-memory sink (Zig `artifact_sink.Memory`) collecting artifacts as `Vec<{path, bytes, mediaType}>`.
- `packages/cli/init.blood` — deterministic archetype materializer + unsafe-overwrite guard; embeds archetype constants + `themes/boris/**` bytes (Zig `init_archetype_themes` pattern). Caps `[.Fs]`.
- `packages/cli/watch_json.blood` — NDJSON renderers (`hello/build-started/succeeded/failed`) with stable key order via `structured_out.Sink` style. Counterpart Zig `src/watch_json.zig`.
- `packages/cli/watch.blood` + `preview_server.blood` — coordinator + loopback server (Zig `watch.zig`+ `preview_server.zig`); caps `[.Fs,.Http]` or equivalent. Kept behind a `watch` feature flag so bulk of tests stay `Fs`-only.
- `packages/wasm/` — freestanding Worker exports for IR, HTML and evidence.

Host invoker (not `boris.core`, not on product build graph):

- `hosts/cloudflare-worker/src/worker.mjs` (borrowed, if updating): limit checks + WASI-trap instantiation + base64↔memory bridge + R2 upload. Per [`hosts/cloudflare-worker/README.md:25-45`] limits table. Or re-use in place by pointing `copy-wasm.sh` at Blood `boris-embed-small.wasm`.
- `editor/ui` (Svelte, borrowed verbatim) + thin Zig/Blood host shim that preserves launch-line contract (`editor/README.md:28-45`).

CI probe / harness:

- `scripts/m6_probe.py` (extends `scripts/parity.py` style) — drives S1 temp-dir trees + S2 NDJSON/SSE expectations; invoked from `.github/workflows/`.
- `scripts/wasm_probe.mjs` — runs Worker IR smoke cases on a supplied module or reports SKIPPED.

Caps discipline: compiler owns parse/graph/validate/render/assemble
(`AGENTS.md:8`). Watch/preview are CLI modes that invoke the pipeline; they
must not leak into `core`. Wasm shim is additive target (`render_wasm.zig`
pattern), not a default build.

---

## 4. Slice order (sharpest cut first)

Weighing a 2 h budget:

| Order | Slice | Scope | Checks | Risk |
|---|---|---|---|---|
| 1 | **Wasm ABI probe** | Native memory bundle + Worker smoke harness | Blood IR smoke and optional Zig comparison | Test compiler and adapter separately |
| 2 | `init --type docs` minimal | One archetype + overwrite guard | `check test` groundness + user-facing CLI | Legal room |
| 3 | `watch --watch-json` NDJSON core | `(watch_json + watch) with locking queue + ExpXS looping` | Valid→fail→recover + last-good, existing auth check | Concentrates risk |
| 4 | Loopback preview | `preview_server` SSE/status + overlay wiring | Reload/stale status match + cache headers | Fine for bundling side-effects |
| 5 | Editor host Svelte reuse | Point `editor/ui` at Blood diagnostics | open/edit/validate/preview round-trip | Customer attention |
| 6 | Remaining `init` archetypes | `garden/cookbook/blog/textile/photo-gallery` | Cross-archetype parity | Scale (scale triggers assumption pitfalls) |

Check-count section: 6 exits (vs. 4-cut alternative that collapses 2+3 into a weekend sprint); each is independently GDL-able.

**Remaining S4 work**

Reduce transient memory during repeated output rejection, verify resource
usage on the deployed platform, and test recovery from heap exhaustion
during rendering. Local process counters do not establish deployment limits.
