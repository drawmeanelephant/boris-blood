# Offline CLI compatibility inventory (#32)

The [reviewed matrix](cli-matrix.md) is a historical snapshot recorded on
macOS arm64 with Blood 0.0.25 against [the pinned Zig export](ORACLE.md).
It does not establish compatibility for the current Blood 0.0.28 pin or a
release candidate; rerun the inventory at the frozen release SHA before
qualification (#200). A match includes identical refusals. HTML page rendering
uses bounded Blood workers, with results, diagnostics and publication handled
in source order by the coordinator. The jobs tests exercise worker overlap,
cache reuse, ordered failures and output preservation. The CLI inventory alone
cannot authorize cutover.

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
the complete final tree by path, type and file digest. Scan and plain validate
also must leave the entire site untouched, including a last-good dist sentinel.
It checks the corpus
pin, exact Zig help on stderr and [reference digests](cli-inputs.sha256).
It never executes commands extracted from help, contracts or release scripts.

## Scope reconciliation

- Every advertised mode and option has a probe or an explicit retirement.
  Bare invocation builds HTML. Help omits `scan`, but the pinned CLI and
  source-model contracts expose it as a read-only public command. It is
  retained; [REPLACEMENT.md](REPLACEMENT.md) now reflects that policy.
  Valid and missing-parent scan match. For a missing or non-directory input,
  both exit 3 and emit the partial JSON model with one EIO diagnostic. The
  probes include Markdown, Textile, Cooklang and a quoted input path. The
  inventory also probes `--build-info`,
  `--allow-markdown-links`, init types and proof policy flags missing from
  top-level help. `--version`, `-V`, and `--build-info` report Boris-Blood's
  own release version (`boris/0.1.1`) and `git archive`-embedded `vcsRevision`
  (validated by schema in `cli_inventory.py` and `init_parity.py`), while IR,
  HTML, and proof outputs retain `boris/2026.12.3` for byte-identical Zig
  parity until M7 closes. Both programs reject the contract's `--analysis-report`
  spelling for check, impact and build. The pinned parser accepts `--report`
  for check and impact. The Blood-only spike route is outside Zig parity.
- The literal routes in Zig's `scripts/release-gate.sh`, `test/cli-contract.sh`
  and `test/validate-contract.sh` are checked against the inventory. Probes
  include explicit IR, watch help, report and policy cases, missing input,
  profiles, strict HTML, projections and conflicts. They sample those scripts,
  without replaying every permutation. The minimal profile and synthetic
  proof report come from the parity runner.
- Standard.site (#23), Nostr (#24), and Bloodmark (#190) are retired. All
  eight Standard.site and three Nostr subcommands and their private options are
  excluded, and the Blood-only `boris bloodmark` subcommands have been removed.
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

The 120 profile comparisons cover HTML, XHTML and Strict, including body
refusals, layout errors, proof files, head metadata, and incremental switches
between HTML and XHTML. The Pages cases cover plan, build and validate with
`head.defaults.description`, a static image (`source`, `path`, `alt`) and
`twitter_card`. A page summary takes precedence over the default description.
A missing static image or a large card without an image fails before publication.
Theme and content images and per-page head overrides remain unsupported.

```sh
python3 -B tests/target_profile_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

The layout selector comparison exercises ID, glob and role precedence, tied
globs, malformed selectors, reports, profile conflicts, and incremental rule
changes. It checks that successful and refused validation leave the complete
tree untouched. Two explicitly excluded Standard.site verification metadata
builds are checked separately: Zig publishes a well-known file and verification
report while Blood refuses the profile without publishing. Standard.site and
Nostr, including their offline metadata, are retired from Blood scope (#23/#24;
see [replacement scope](REPLACEMENT.md)). These cases are not parity matches.

```sh
python3 -B tests/layout_selection_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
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
paths. Hosted Pages URLs use the declared Pages base. Blood preserves existing directories
and rejects trailing slashes. The pinned oracle crashes on a trailing slash,
so the suite checks both directory cases separately from parity. A candidate
refusal is a safety behavior, not a matching oracle result.

The publication suite covers sitemap builds, standalone RSS exports and
conflicting options. Blood rejects RSS filenames ending in `/` because the
pinned Zig compiler crashes on that input. This refusal is outside the matrix
and is not counted as parity.

```sh
python3 -B tests/llms_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
python3 -B tests/publication_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
python3 -B tests/context_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$tmp/boris"
```

Portable Unicode ID collision detection uses the pinned oracle’s Unicode 17
policy; see the [investigation](unicode-id-collision.md) for regression evidence.
Context and RAG provenance use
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
then with damage to the manifest, Doctor cache and proof reports. A separate
instrumented probe counts actual preflight body renders and checks heading-cache
invalidation, failure diagnostics and clean rebuilds.

The full parity runner reports the intentional Blood-only `spike-validate`
mismatch as a failure; explicitly skipping it does not make it a match.

## Approved parallel failure behavior (#126)

Only when multiple pages fail simultaneously in a parallel build may the
set and order of reported errors differ from Zig. Blood reports every error
in the first failing batch in source order and starts no later batch.
Serial diagnostics, single parallel failures and all other byte comparisons
remain unchanged. This decision does not authorize a release.

`tests/jobs_parity.py` builds the expected stream from individual serial
Zig diagnostics. With four workers it requires errors for b, c and d in
that order, excludes the unclaimed page e and verifies the prior output.
In the [macOS probe at fd9110f](https://github.com/drawmeanelephant/boris-blood/actions/runs/52665722507/job/162984765995),
Zig reported only b once and all three errors 29 times across 30 identical
nonquiet warm runs. Blood reported b, c and d every time.

### Earlier scheduling observations

A 30-run probe on macOS arm64 used three invalid XHTML pages with `-j 1`
and `-j 4`, with and without incremental mode and quiet mode. For every
`-j 4` combination, pinned Zig produced six distinct byte-level stream
variants; its `-j 1` runs and both Blood settings produced one variant per
combination. Every failed run left the full prior tree, including cache
files and a binary sentinel, byte-identical. The [raw observations](evidence/issue-126/jobs-failures-macos-arm64.json)
include complete stdout and stderr as base64, readable stderr, exit codes,
frequencies and a digest inventory. The oracle source revision is
`b19bccc3b3acb8be20692d6c7c32750affc982be`; the candidate was commit
`e97a85aee1cbf89863f1b6735585a7df793e9570`.

Run `python3 -B tests/jobs_failure_probe.py --oracle ZIG_BIN --candidate
BLOOD_BIN --out jobs-failures.json` to repeat this experiment. Both macOS
and Ubuntu parity jobs run it and retain the JSON in their parity artifacts.
The [Ubuntu x86_64 observations](evidence/issue-126/jobs-failures-ubuntu-x86_64.json)
from CI run 52654766994 captured three nonquiet and two quiet `-j 4` stream
variants in the clean case, and one each in the warm case. All contained
diagnostics for b.md, c.md and d.md, in varying order; the Blood stream
at that earlier candidate revision contained only b.md. All prior output trees were preserved. Zig's
worker code checks its shared error before claiming work, but already-running
workers can each emit a diagnostic before recording that error. Reproducing
one timing-dependent byte sequence cannot guarantee parity on the next run.
Blood now drains each claimed batch and reports all its failures in source
order, then stops before claiming more pages. This bounded policy avoids
reporting unclaimed pages but cannot reproduce every timing-dependent Zig
choice of which pages were in flight.

## Additional compatibility checks

1. **Incremental reuse.** Warm builds can skip unchanged adapter and
   publication head renders (#129). The preflight probe measures body renders
   separately from publication counters.
2. **Automation interface.** The minimal profile now
   matches for build, validate and plan. The sampled watch, init and
   explicit theme and target layout commands also match. CLI and profile layout
   rules support exact IDs, segment globs and resolved graph roles. Exact IDs win
   over globs, the most specific glob wins over roles, and equally specific
   matching globs are refused. The two Standard.site verification cases
   remain excluded under #23.
3. **Independent evidence.** The five hostile trees now have
   fixture-specific independent checks in `tests/hostile_invariants.py`, in
   addition to Zig byte comparisons. Bounded parser, component and renderer
   tests and their remaining gaps are recorded in `docs/FUZZ-125.md`.
   `tests/graph_properties.py` independently checks all 125 three-page
   parent graphs, four larger graphs, and duplicate IDs. Phase timings vary per run; the inventory compares the timings schema and deterministic counters instead of raw nanoseconds. Run the full
   `scripts/parity.py --skip-cases spike-validate` and
   `tests/adapter_parity.py` suites alongside this inventory on both Linux
   and macOS. Keep the intentional spike mismatch as a separate CI check.
