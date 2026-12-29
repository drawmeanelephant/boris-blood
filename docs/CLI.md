# Offline CLI compatibility inventory (#32)

The [reviewed matrix](cli-matrix.md) records the reviewed comparisons against [the pinned Zig export](ORACLE.md).
A match includes identical refusals. The expanded audit exposes gaps and cannot authorize cutover. The `-j` probes compare parsing and output; Blood does not schedule parallel work, which remains a release blocker.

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
the complete final tree by path, type and file digest. For scan and plain
validate it also verifies each compiler leaves the entire site untouched,
including a last-good `dist` sentinel, even when both write identically. It checks the corpus
pin, exact Zig help on stderr and [reference digests](cli-inputs.sha256).
It never executes commands extracted from help, contracts or release scripts.

## Scope reconciliation

- The pinned source-model and CLI contracts expose `scan` as a read-only
  public JSON command even though help omits it. The earlier internal-only
  policy conflicted with that contract; scan is retained. Valid scan matches,
  including explicit JSON; unsupported format and report conflict match as
  refusals. Missing input exits 3 in both but Zig also emits a partial JSON
  model. On the missing-parent fixture both exit 1, but Blood omits Zig's
  stderr diagnostic and its JSON reports a frozen graph. Both are blockers.
- `--analysis-report` is mentioned in a contract table but the pinned parser
  accepts `--report` for check and impact. Both compilers reject the former
  spelling for each command. The inventory compares those refusals and the
  supported report paths, including policy failure; this is not evidence
  that the stale spelling works.
- `-j 1` and `-j 2` match output on the valid fixture; zero and duplicate
  options match as refusals. Blood parses and stores jobs but does not use it
  for scheduling. Serial-versus-parallel execution remains unverified and
  unimplemented, despite the matching output.
- Pages location flags match for the sampled HTML build. The hosted `--llms`
  case remains a blocker: Zig succeeds and writes `llms.txt`, Blood rejects
  the options with exit 2. This is an offline URL projection, not live Pages
  publication; root sites, custom domains and other projections need further
  coverage.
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

## Target profiles

Use `--target-profile default=xhtml` for one XHTML target. To build an
HTML 4.01 Strict site, select a compatible layout and the Strict profile.

```sh
boris build --theme themes/html4-strict --target-profile default=html4-strict
boris validate --theme themes/html4-strict --target-profile default=html4-strict
```

In a publication profile, set `"html_profile": "html4_strict"` on the target.
With head metadata enabled, Strict omits optional OpenGraph and article
properties and emits `WHEADOGP`. Requiring OpenGraph produces `EHEAD`.

The compiler checks the assembled page, including the selected layout and
generated slots, against Boris’s conservative Strict subset. An
`EHTML4STRICT` refusal identifies the page and layout. Document errors
include the line and byte column in the assembled HTML. Strict builds
also check the generated proof page before publication.

The 111 profile comparisons cover HTML, XHTML and Strict, including body
refusals, layout errors, proof files, head metadata, and incremental switches
between HTML and XHTML.

```sh
python3 -B tests/target_profile_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

## Offline exports

Run `boris --context` for a full bundle or `boris --context-dir bundle --scope home`
for a scoped export. Use a dedicated output directory. A successful export replaces
its contents. The same replacement behavior applies to `--rag` working packs
and `--rag --complete` catalogs. Set their destination with `--rag-dir`.
The context suite compares repeated exports, scope, split sizes,
hostile inputs and failed publication against the pinned compiler.

Run `boris --llms` to write a local documentation index to `llms.txt`, or
`boris --llms-path offline/ai.txt` to choose a file. Links use root-relative
paths. Hosted Pages URLs remain open. Blood preserves existing directories
and rejects trailing slashes. The pinned oracle crashes on a trailing slash,
so the suite checks both directory cases separately from parity. A candidate
refusal is a safety behavior, not a matching oracle result.

The publication suite covers sitemap builds, standalone RSS exports and
conflicting options. Blood rejects RSS filenames ending in `/` because the
pinned Zig compiler crashes on that input. This case is outside the matrix;
the refusal is not counted as parity.

```sh
python3 -B tests/llms_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
python3 -B tests/publication_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
python3 -B tests/context_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

Portable Unicode ID collision detection remains incomplete. Two collision
fixtures differ in diagnostics and exit status. Context and RAG provenance use
Blood’s pre-alpha, unaudited SHA-256 implementation.

## Incremental builds

Blood verifies the manifest fingerprint, route, layout, size and SHA-256
digest before skipping an HTML render. A change propagates through parents,
wiki references, includes and Markdown links. A verified page reports
`cached` when skipped and `unchanged` when a dependency triggers a render
that produces identical bytes.

Doctor scans and search sections are keyed by HTML digest. Proof reports
can be reused when the compiler, target, artifact inventory and all five
report digests match. In that case a damaged Doctor cache stays untouched
until evidence needs regeneration. Use `--refresh-evidence` to force fresh
analysis and reports. Cache verification uses Blood’s pre-alpha, unaudited
SHA-256 implementation.

Run `python3 tests/incremental_cache.py "$tmp/boris" "$Z"` to compare
stderr, four render counters and every output file across 63 builds.
The seven sites cover the valid fixture, two experimental-theme sites,
wiki fragments, nested includes, semantic relations and duplicate headings.
Each runs cold, warm, refreshed, edited, with corrupt and missing HTML,
then with damage to the manifest, Doctor cache and proof reports.

The intentional `spike-validate` mismatch is kept separate in
`scripts/parity.py`: it exercises the Blood-only spike rather than the
production validation route. The full runner reports it as a failure; the
explicit skip does not make it a match. `bloodmark` is also Blood-only.

## Release blockers in priority order

1. **Resolve the CLI gaps.** Missing-input and invalid-tree scan output, hosted
   Pages llms projection, and actual parallel scheduling remain open as above.
2. **Extend incremental reuse.** Adapter inputs and publication head metadata
   still use rendered fingerprints. Fragment targets still render during
   preflight to collect headings. The heading cache is written but not read.
3. **Restore the automation interface.** The minimal profile now
   matches for build, validate and plan. The sampled watch, init and
   explicit theme and target layout commands also match. CLI layout rules support
   exact page IDs. Glob and role selectors and CLI rule combinations with
   profiles remain unsupported. Explicit theme builds with profile
   verification metadata remain unsupported.
4. **Complete independent evidence.** All five hostile trees run through
   validation, HTML, IR, working and complete RAG, and context. These probes
   compare bytes against Zig. Independent output checks remain open. Zig's deterministic
   parser, tokenizer and renderer properties in `src/fuzz.zig` still need
   Blood equivalents. `tests/graph_properties.py` independently checks all
   125 three-page parent graphs, including missing parents, self-parenting,
   cycles and combinations of those errors; duplicate IDs and larger graphs
   remain outside that check. Phase timings vary per run; the inventory compares the timings schema and deterministic counters instead of raw nanoseconds. Run the full
   `scripts/parity.py --skip-cases spike-validate` and
   `tests/adapter_parity.py` suites alongside this inventory on both Linux
   and macOS. Keep the intentional spike mismatch as a separate CI check.
