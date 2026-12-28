# M6 Hosts — Design Doc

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

**Remaining blockers.** The pinned Zig host still owns launch, authentication,
safe writes, daemon supervision and preview delivery. Replace it behind the
same contract and run the mounted Svelte shell and host conformance suite
without Zig. The Node test exercises the client's transport and startup file
selection and mirrors the preview pane's route lookup. Fingerprint parity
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

**S4 feasibility scaffold**

The native Blood entry point in `packages/core/embed.blood` accepts bundle-relative
paths. Both source helpers return a Result. A bad path, canonical duplicate
or unsupported configuration rejects the bundle without artifacts.
Successful HTML requests return `UnsupportedConfig`. Evidence and layout options
are ignored when HTML is disabled, as in Zig. Graph validation failures publish
only a failed build report and leave the manifest string empty, even when HTML
and evidence were requested.
Run `blood test` for the direct compiler cases.

Run `node scripts/wasm_probe.mjs --blood [zig-control.wasm]` with the
unchanged Worker adapter at `BORIS_ZIG_ROOT` (default `~/dev/boris`). The
probe builds a fresh freestanding Blood module, requires zero imports and
exercises malformed requests, freed inputs, unsupported options, a valid
IR build, two validation failures and recovery on the same instance.
Supplying the optional Zig module also compares artifact bytes, paths,
media types and diagnostics. With that control, it also drives the unchanged
Worker HTTP handler through successful and invalid IR compilations, malformed
JSON, invalid and duplicate paths, and compares response fields and R2 upload
bytes. Profile, feature and version fields differ intentionally for the IR-only
scaffold. Only a successful fresh build and run prints
`BLOOD_WORKER_IR_VERIFIED`. Passing a module path alone tests that module
independently. A missing default module reports `SKIPPED`.

**Issue #30 blocker:** the Worker fixture requesting HTML and evidence succeeds
with the pinned Zig module, but Blood returns HTTP 500 / `ABI_FAILURE` (ABI
status `-4`) and uploads nothing. The probe reports this separately from IR
parity; it is not evidence of full Worker compatibility. Once supported, the
same probe compares the resulting response and uploaded artifacts with Zig.

To keep the module, run
`blood build boris.wasm --emit cdylib --target wasm32-unknown-unknown -o boris.wasm`.
This target depends only on core. Blood owns the input buffers and one
result slot per instance. The local C bridge stores the opaque state handle
and returns linear memory offsets. Nonempty references must name entire
live allocations. The next compile or result free invalidates output views.
Malformed requests return -2, invalid source references or UTF-8 return -3,
and rejected bundles return -4 via `boris_last_status`.

---

## 2. Prior-art survey

| Surface | Zig owner (`~/dev/boris/src/...`) | Blood status | Portable insight |
|---|---|---|---|
| `init` | `init.zig` (archetype table, embed) | missing — CLI spike only `packages/cli/main.blood:35-75` (`boris core.body_of` + flavors) | Six archetypes + probe-compile invariant; themes embedded not authored. Defer `photo-gallery` PNGs to last slice. |
| `watch`/`watch-json` | `watch.zig` (debounce/Polling/Fake), `watch_json.zig`, `source_provider.zig` | dep graph `packages/core/dependencies.blood` + `core/core.blood:scanTwelve` already wired; no watch yet | Tests must use `FakeWatcher` path for determinism; `-1 ms` mtimes explicit. Error index survives locally for recovery. |
| Preview | `preview_server.zig` | absent | Loopback-only, staged-port 0, SSE broadcast on generation bump; overlays gated by `inject_overlays`. |
| Editor host | `editor/src/{file_api,validation_daemon,main}.zig` + `editor/ui` (Svelte) | absent | Host owns loopback/auth/token; Boris owns parse. Reuse `editor/ui` verbatim, point `--boris` at Blood bin. |
| Embed/Wasm | `embed.zig` (pure core) → `embed_wasm.zig` (WASI→wasm) + `render_wasm.zig` | scaffold seam exists (`packages/cli/markdown_blocks.blood` owns render) | Split pure core (`embed.blood`) from `caps [.Fs,.Http]` watch/preview and Wasm shims. Worker host stays thin. |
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
- `packages/wasm/` — freestanding Worker exports for the IR profile.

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

Extend the IR-only profile to HTML, evidence and custom layouts. Verify
larger bundles, memory limits and allocation failure behavior before
deployment. The smoke test exercises the Worker ABI adapter in Node.
