# Offline CLI compatibility inventory (#32)

The [reviewed matrix](cli-matrix.md) records **42 matches and 75 gaps** on
macOS arm64, Blood 0.0.25 at `12bff8b`, against [the pinned Zig export](ORACLE.md).
A match includes identical refusals. This inventory cannot authorize cutover.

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

Each invocation uses fresh copies of the same site, closed stdin and a
15-second timeout. The runner compares raw stdout, stderr, exit status and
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
  options only. Daemon events, recovery and loopback serving remain unverified.

## Release blockers in priority order

1. **Reject unsafe Unicode before writing artifacts.** On the pinned
   `unicode-smuggling` tree, Zig reports `EUNICODE` at
   `bidi-override.md:3:18` and exits 1. Blood exits 0 for validation, build
   and IR, writing HTML and completion data. Preserve the successful
   `legitimate-punctuation` cases. On `line-separator`, Blood emits a literal
   U+2028 where Zig escapes it in `ir/completion.json`.
2. **Check successful builds for silent drift.** Both exit 0 with
   `--static-dir static` but proof inventory bytes differ. Blood's
   `--incremental` build omits the cache directory.
3. **Restore the automation interface.** Help, short version, build info,
   structured reports, profile execution, target selection, Pages, themes,
   layout rules and strict output remain gaps. Planning the minimal profile
   succeeds. Watch, init, scan and export modes also need work.
4. **Complete independent evidence.** All five hostile trees run through
   validation, HTML, IR, working and complete RAG, and context. Unsupported
   exporters prevent checking their output invariants. Zig's deterministic
   parser, tokenizer, renderer and topology properties in `src/fuzz.zig`
   still need Blood equivalents. Timing values vary per run and will need
   a separate schema and counter check when supported. Run the full
   `scripts/parity.py --skip-cases spike-validate` and
   `tests/adapter_parity.py` suites alongside this inventory on both Linux
   and macOS. Keep the intentional spike mismatch as a separate CI check.
