# Boris-in-Blood plan

Separate repo port of the Zig Boris compiler (graph-native publication:
Markdown -> validated Trunk/Satellite graph -> contracted outputs).

Definition of done (unchanged): byte-identical `dist/`, IR JSON, and
diagnostics vs the Zig oracle on fixtures + `content/`, contracts as
tests, and approved resource budgets. Cutover rules are in
[REPLACEMENT.md](REPLACEMENT.md); oracle and corpus pins are in
[ORACLE.md](ORACLE.md).

## Where we are (evidence snapshot, 2026-12-30 at `9a75a5e`)

M1-M6 are complete. The remaining work is M7 release evidence (#31),
not compiler features. This replaces the original phase checklist and
18-29 week sizing estimate, both superseded by the results below.

| Milestone | State | Evidence |
|---|---|---|
| M1 Trust the comparison | Closed | Oracle pinned at `b19bccc3` (boris/2026.12.3); `scripts/parity.py` compares isolated sites byte-for-byte and refuses any corpus not matching `docs/oracle-corpus.sha256`. See [ORACLE.md](ORACLE.md). |
| M2 Compile the graph | Closed | Frontmatter (only `parent` names a parent), graph validation, base IR 0.2.0 and relations 0.3.0 at fixture parity. |
| M3 First compatible site | Closed | Boris-owned Markdown parser/serializer (`packages/core/markdown_*.blood`); full parity 1027/1027 at `e61bc16` (darwin-arm64, CI green on ubuntu-24.04 and macos-15). See [ORACLE.md](ORACLE.md). |
| M4 Rebuild and project safely | Closed | Incremental cache (63-build comparison in `tests/incremental_cache.py`), bounded parallel jobs, multi-target isolation, RSS/sitemap/search/llms/context/RAG/graph projections. |
| M5 Publication contracts | Closed | Profiles/plans, proof verification, Pages, Textile and Cooklang adapters with recipe IR 0.4.0. Standard.site (#23) and Nostr (#24) retired from scope. |
| M6 Existing hosts | Closed | `init` starters, watch NDJSON + loopback preview, editor host, Wasm `compileBundle` Worker checks. Maintainer sign-off recorded on #26. |
| M7 Retire Zig | **Open (#31)** | Compatibility matrix closed (#32): 0 gaps in 145 CLI comparisons ([cli-matrix.md](cli-matrix.md)). #33, #34, #35 remain; see below. |

Local gate at the snapshot commit: `blood check` ok, `blood test`
330/330 passed, `blood build boris.main` ok, `blood lint` advice only.
Evidence is tied to its revision: passing results do not transfer to a
different candidate SHA.

## Remaining: M7 exit criteria

- [ ] **#33 Resource budgets.** Thresholds are approved (2.00x paired
  Blood/Zig ceilings for cold, leaf-edit, and shared-include wall time
  and peak RSS; see [RELEASE-BENCHMARK.md](RELEASE-BENCHMARK.md)) and the
  fail-closed harness exists, but only rehearsal evidence has been
  collected. Qualifying paired runs on Linux and macOS at the candidate
  revision are still needed, including a proven over-budget refusal.
- [ ] **#34 Release candidates.** The packaging rehearsal workflow and
  independent-runner archive verification exist (see
  [PACKAGING.md](PACKAGING.md)), but there is no reviewed tag yet and no
  runs on independently provisioned no-Zig hosts. Publishing stays manual.
- [ ] **#35 Cutover and rollback.** Status is **No-go** (see
  [MIGRATION-REHEARSAL.md](MIGRATION-REHEARSAL.md)): a partial macOS
  surrogate experiment passed, but the real previous deployed
  binary+assets pair is not yet identified, Linux evidence is missing,
  and named release approval is outstanding. Zig remains sole publisher.
- [ ] **#31 Parent.** Close only when #33, #34, and #35 are complete at
  one candidate revision, demonstrated on both Linux and macOS.

If qualifying #33 runs exceed budget, perf work reopens; otherwise no
new compiler features are required for cutover.

## Approved exceptions (not blockers)

Recorded in [CLI.md](CLI.md) and the issues cited there:

- Standard.site (#23) and Nostr (#24) retired, including offline metadata.
- Simultaneous parallel-build failures may differ from Zig (#126); the
  oracle is nondeterministic in that case, and Blood reports the first
  failing batch in source order.
- Blood refuses some hostile paths where the pinned oracle crashes
  (e.g. trailing-slash export paths). These are outside the parity matrix.
- The retained spike-render entry point and Bloodmark routes are
  Blood-only, outside Zig parity.

## Spike disposition (historical)

- S1 renderer parity: GO, then superseded by the Boris-owned parser (M3).
- S1b EventStream spans: resolved by the Boris-owned parser/serializer.
- S2 BIP-340 Schnorr: moot; Nostr retired (#24).
- S3 Wasm `compileBundle`: done via M6 Worker/host checks (#120).
- S4 Standard.site/ATProto: retired (#23).
- S5 Cooklang: ported (`packages/core/cooklang.blood`); Textile likewise.

## Standing rules

- Zig repo is the oracle, not the target: never edit `~/dev/boris` from
  here except by explicit user order (see `AGENTS.md`).
- Inner loop: `blood test` after edits. Finish gate once at the end:
  `blood check` + `blood lint` + `blood build`.
- Blood `std.crypto`/SHA-256 uses are pre-alpha and unaudited; the
  dependency-risk decision is part of #35 approval.
