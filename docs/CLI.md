# Offline CLI compatibility inventory (#32)

The [reviewed matrix](cli-matrix.md) records **90 matches and 27 gaps** on
macOS arm64, Blood 0.0.25 at revision `df0d635`, against [the pinned Zig export](ORACLE.md).
A match includes identical refusals. The `-j` probe checks argument parsing and output. Parallel scheduling remains unimplemented. This inventory cannot authorize cutover.

## Reproduce

Set `Z` to the clean export of `b19bccc3b3acb8be20692d6c7c32750affc982be`
built with `zig build -Dvcs-revision=`. From the Blood checkout run

```sh
blood pkg fetch
tmp=$(mktemp -d)
blood build boris.main -o "$tmp/boris"
python3 -B tests/test_cli_inventory.py
python3 -B scripts/cli_inventory.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

Default mode fails on changes to the reviewed rows, including improvements,
omissions, exit codes and which channels differ. Add `--strict` to fail on
any gap, `--verbose` for first differing lines and paths, or `--print` to
review fresh Markdown on stdout. Exit 2 indicates an invalid run. Compare
fresh output before updating the matrix. Changes within an already differing
channel can leave its classification unchanged.

Each pair runs with the same absolute working directory and `boris` as
`argv[0]`. The runner deletes the oracle site after recording its final tree
and rebuilds the fixture at the same path for Blood. This keeps paths in
profile diagnostics and init instructions comparable without rewriting any
output. Each process has closed stdin and a 15-second timeout.

The runner compares raw stdout, stderr, exit status and
the complete final tree by path, type and file digest. It checks the corpus
pin, exact Zig help on stderr and [reference digests](cli-inputs.sha256).
It never executes commands extracted from help, contracts or release scripts.

## Scope reconciliation

- Every advertised mode and option has a probe or an explicit retirement.
  Bare invocation builds HTML. Help omits `scan`, but the pinned CLI and
  source-model contracts specify it and Zig emits JSON. Resolve the conflict
  with the internal scanning policy in [REPLACEMENT.md](REPLACEMENT.md)
  before closing #32. Blood exits 2. The inventory also probes `--build-info`,
  `--allow-markdown-links`, init types and proof policy flags missing from
  top-level help. Both programs reject the contract's `--analysis-report`
  spelling. Blood-only spike and bloodmark routes are outside Zig parity.
- The literal routes in Zig's `scripts/release-gate.sh`, `test/cli-contract.sh`
  and `test/validate-contract.sh` are checked against the inventory. Probes
  include explicit IR, watch help, report and policy cases, missing input,
  profiles, strict HTML, projections and conflicts. They sample those scripts,
  without replaying every permutation. The minimal profile and synthetic
  proof report come from the parity runner.
- Standard.site (#23) and Nostr (#24) are retired. All eight Standard.site
  and three Nostr subcommands and their private options are excluded.
  Shared flags still have active probes. No login, signing, relay, live
  publication or server is needed. Watch probes cover help and invalid
  options only. Run `python3 tests/watch_integration.py "$tmp/boris"` for
  daemon events, recovery and loopback serving.

The `line-separator`, `unicode-smuggling` and `legitimate-punctuation` fixtures
match Zig for validation, HTML and IR. The IR serializer escapes U+0085,
U+2028 and U+2029 while preserving ordinary punctuation.

## Context exports

Run `boris --context` for a full bundle or `boris --context-dir bundle --scope home`
for a scoped export. Use a dedicated output directory. A successful export replaces
its contents. The context suite compares repeated exports, scope, split sizes,
hostile inputs and failed publication against the pinned compiler.

```sh
python3 -B tests/context_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

Portable Unicode ID collision detection remains incomplete. Two collision
fixtures differ in diagnostics and exit status. Context provenance uses
Blood’s pre-alpha, unaudited SHA-256 implementation.

## Release blockers in priority order

1. **Reuse incremental analysis.** The valid and theme fixture output files
   match Zig across cold, warm and edited builds, including the Doctor binary.
   Blood writes that cache but still recomputes the analysis. Warm runs can
   report `unchanged` where Zig reports `cached`. The fragment test excludes
   the manifest because wiki and include fingerprints retain the rendered
   fallback. A separate starter site using the experimental theme still
   differs in three manifest fingerprints. Cache digests use Blood’s pre-alpha,
   unaudited SHA-256. Run `python3 tests/incremental_cache.py "$tmp/boris" "$Z"`
   to repeat the file comparisons.
2. **Restore the automation interface.** Pages, target profiles, strict
   output, scan, RAG and llms exports remain gaps. The minimal profile now
   matches for build, validate and plan. The sampled watch, init and
   explicit theme and target layout commands also match. CLI layout rules support
   exact page IDs. Glob and role selectors and CLI rule combinations with
   profiles remain unsupported. Explicit theme builds with profile
   verification metadata remain unsupported.
3. **Complete independent evidence.** All five hostile trees run through
   validation, HTML, IR, working and complete RAG, and context. Unsupported
   exporters prevent checking their output invariants. Zig's deterministic
   parser, tokenizer, renderer and topology properties in `src/fuzz.zig`
   still need Blood equivalents. Timing values vary per run and will need
   a separate schema and counter check when supported. Run the full
   `scripts/parity.py --skip-cases spike-validate` and
   `tests/adapter_parity.py` suites alongside this inventory on both Linux
   and macOS. Keep the intentional spike mismatch as a separate CI check.
