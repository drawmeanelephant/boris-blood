# Replacing Zig Boris with Blood

> **Status note (2026-12-30):** The cutover criteria and contracts in this
> spec remain normative. "What the scout established" and the first work
> package are the 2026-12-24 baseline, kept as the historical record of
> where the port started; they no longer describe the current code.
> Current status and remaining work: [PLAN.md](PLAN.md).

Proposed 2026-12-24. **Proceed with an offline compiler slice. Keep Zig
as the release binary until the full replacement passes.** The first
milestone is a site an existing Boris user can build unchanged, not a
Markdown demo. No Zig executable, source checkout or renderer subprocess
may be required to build or run the replacement. Zig remains a test oracle.

## What the scout established

Blood 0.0.21 is installed and pinned. The CLI strips frontmatter and calls
`md.to_html_with` (GFM by default). It treats `validate` as a filename
and exits 2. There is no graph compiler yet. On [the probe](../spike/probe.md),
Blood emits a checkbox; Zig preserves `[x]` and emits the same `dup-heading`
ID twice. [S1](SPIKE-S1.md) rules out stock rendering. It does not prove
that the event stream retains all the source information Boris needs.

The local Zig binary reports `boris/0.9.0`, not the version in the S1 note.
The checkout was at `13c1604c2c00` on a benchmark branch, not local
`main` (`096f8704dbf5`). The binary's source revision is unverified.
Treat these observations as a reproduction guide, not release goldens.

With `themes/boris/` and `static/` copied into temporary site roots, the
local Zig binary produced these results:

| Input as `content/` | `validate` | `--out ir --no-rag` | Bare build |
|---|---|---|---|
| `fixtures/content/valid/` | 0 | 8 pages | 10 HTML files |
| Repository `content/` | 0 | 27 pages | 29 HTML files |
| Nine separate invalid suites from `fixtures/manifest.json` | 1 each, all expected categories | Not probed | Not probed |
| `parentEntry` or `parent_entry` as the key on line 2 | 1, `EFRONTMATTER` at 2:1 | Not probed | Not probed |

Omitting the default theme made even valid input exit 3 on layout load.
Counts are smoke checks, never substitutes for byte comparisons.

### IR cases

`--out ir --no-rag` writes a **directory**, not one JSON document.
Run from a fresh site root for each input. Compare every path and byte,
including `manifest.json`, `graph.json`, `build-report.json` and
`completion.json`. The completion index has its own format.

With `docs/contracts/fixtures/valid/content` copied to `content/`, the
local binary emitted `0.2.0` in the graph, manifest and build report.
With `docs/contracts/fixtures/semantic-relations/content` it emitted
`0.3.0`. The public [IR contract](https://github.com/drawmeanelephant/boris/blob/b19bccc3b3acb8be20692d6c7c32750affc982be/docs/contracts/ir-schema.md)
also specifies `0.4.0` for Cooklang recipes, including those with relations.
Test recipes in M5. That case was not part of the local probe.

The [public invalid corpus](https://github.com/drawmeanelephant/boris/tree/b19bccc3b3acb8be20692d6c7c32750affc982be/fixtures/content/invalid)
includes `invalid-page-ext-id.md` and has no `fixtures/manifest.json` at
that revision. These links are research references, not the release pin.
Resolve the revision in [the oracle task](https://github.com/drawmeanelephant/boris-blood/issues/2)
and record its actual suite inventory before accepting goldens.

## First work package: make failures observable

1. **Pin a reference.** Select a reviewed Zig release commit, not a moving
   checkout. Build from a clean export outside the oracle repo. Record the
   commit, Zig and Oliver pins, binary digest per platform, CLI version and
   base IR `0.2.0`. Import contracts, fixtures, content and required site
   assets from that same revision with origin and license information.
   Include `docs/contracts/fixtures/` and `test/fixtures/`, not just
   `fixtures/`. Review any baseline refresh separately from port edits.
2. **Replace the probe as a gate.** Done: the original `oracle-diff.sh`
   deleted and recreated `.probe-s1` under the oracle, ignored Zig and diff
   failures, and stripped HTML around two delimiters. It is removed;
   [parity.py](../scripts/parity.py) replaces it. Give the runner explicit absolute binary
   paths and a corpus root. Create fresh temporary sites for each command
   and engine, with identical relative paths, environment, assets and input
   bytes. Never infer the site from the binary path. Keep the old flavor
   experiment separate from acceptance.
3. **Exercise real commands.** Run the first two table rows and the probe
   through all three commands. For each invalid suite, copy only its
   files relative to `fixtures/content/invalid/`, retaining subdirectories.
   Treat each top-level file or directory as one case unless the pinned
   release tests group inputs differently.
   Add both rejected parent spellings and a missing-layout case. Assert the
   expected status and diagnostic category against Zig before comparing
   Blood. Require `validate` to leave the site unchanged, including an
   existing output tree. Test failure with sentinel output as well.
4. **Compare without cleanup of the data.** Capture status, stdout, stderr,
   IR and the sorted relative output tree including assets. Compare raw
   bytes, including whitespace, diagnostic order and paths. Run Zig twice
   first. If timestamps, paths or progress vary, control the inputs or
   isolate the nondeterminism before accepting a baseline. Never rewrite
   diagnostics or reserialize JSON to make a diff pass.
5. **Prove the runner.** Zig against itself must pass. A changed byte,
   extra or missing file, wrong exit, unexpected write or absent binary
   must fail. Report the case, command and first difference; retain failed
   artifacts outside both checkouts. The present Blood CLI must fail the
   `validate` comparison. Keep runner self-tests separate from the full
   parity result. An unimplemented command is not a pass.

From the workspace root, run `blood test`, `blood check`, `blood lint`
and `blood build boris.main -o ./boris-blood` on macOS and Linux. Bare
`blood build` needs a member package. Require parity for each completed
slice in CI and publish the
full outstanding diff. Never use a partial suite to authorize cutover.

## Implementation order and exit tests

| Slice | Deliverable | Evidence required to move on |
|---|---|---|
| S1b, alongside the runner | Trace `md.EventStream` events back to original source bytes. Test repeated destinations, UTF-8, CRLF, escaped links, code spans, included files and wiki heading fragments. | Rewrite only intended byte ranges and match Zig HTML, plain text and diagnostic locations. If spans are insufficient, resolve the parser seam before writing the renderer. |
| Core | Hosts supply source bytes and paths. `boris.core` owns identity, frontmatter, Trunk/Satellite topology, relations, diagnostics and IR. Only `parent` names a parent. Asides remain in-page tokens. | Exact opt-in IR and negative diagnostics. Match `check` findings and exit policy separately. The pinned public `scan` command exposes the source model read-only; invalid-input parity remains open (see CLI.md). |
| First usable site | Render from events, then assemble layouts, navigation, themes and local assets. Share prepublication checks between `validate` and build. | Match the entire table, probe, contract fixtures and full `dist/`. A bad layout must fail validation even with a valid graph. No partial publication on failure. |
| Build and projections | Add incremental builds, jobs, isolated targets, feeds, search, context, RAG, graph and impact reports. | Compare clean, warm, edited, deleted and failed rebuilds. Check stale asset removal, target isolation and serial versus parallel output. |
| Publication and adapters | Port profiles, plans, proof verification, Pages, Textile, Cooklang and `recipe-scale`. | Compare offline artifacts first. Standard.site and Nostr retired from Blood scope (2026-12-26, #23/#24). Require explicit review of native dependencies and unaudited Blood crypto/TLS before live use. No real publication in parity CI. |
| Hosts and packaging | Match `init`, watch NDJSON, loopback preview, editor host with existing Svelte UI, and Wasm `compileBundle` with its Worker consumer. | Run existing clients against Blood, including invalid edits and recovery. Smoke-test packaging on a machine without Zig. Inventory any remaining shipped Zig helpers before declaring retirement. |

Start the Schnorr, Wasm, TLS and Cooklang feasibility checks early, but
do not block offline compiler work on them. A blocked feature blocks full
replacement unless explicitly retired. Standalone labs are not compiler
dependencies. Reconcile the shipped command list with the pinned binary's
help and release tests before freezing scope.

## Switch and rollback

Before timing Blood, agree on cold build, incremental edit and peak memory
budgets against pinned Zig on the same inputs and hardware. Record the
thresholds before judging results. No performance target is established yet.

Run both binaries on the same release inputs, with Zig alone publishing.
Require zero unexplained contract conflicts, zero byte differences on the
required corpus, passing hostile and host tests, approved dependency risks
and met performance budgets. Record the language boundary change and get
explicit release approval. Switch the packaged `boris` entry point, not the
content format. Keep the prior binary and matching assets available. On a
mismatch, restore that pair, rebuild from clean inputs and compare again.
Never replay external writes as part of rollback.
