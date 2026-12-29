# boris-blood

[![CI](https://github.com/drawmeanelephant/boris-blood/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/drawmeanelephant/boris-blood/actions/workflows/ci.yml)

An experimental Blood port of Boris, a graph-native publication compiler.
The CLI compiles deterministic graph/IR artifacts, validates content, and
reports graph health. It also builds explicit content-only HTML layouts.
Default themes, complete output trees, shared HTML preflight, and full
Boris Markdown compatibility remain under M3; this is not yet a Zig Boris
replacement.

**Start here:** [pin the oracle and corpus](https://github.com/drawmeanelephant/boris-blood/issues/2)
or [test renderer source ranges](https://github.com/drawmeanelephant/boris-blood/issues/12) in parallel.
Track [live milestones](https://github.com/drawmeanelephant/boris-blood/milestones).

See the [milestone criteria](docs/MILESTONES.md), [replacement spec](docs/REPLACEMENT.md)
and [renderer results](docs/SPIKE-S1.md). The [engineering plan](docs/PLAN.md)
tracks the port by subsystem.

## Run the spike CLI

Install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25).
From the repository root:

    blood pkg fetch
    blood build boris.main -o ./boris-blood
    ./boris-blood --flavor=plain spike/probe.md

Choose `plain`, `commonmark` or `gfm` (default). After an explicit `--flavor`,
omit the file to read stdin. Bare invocation without a flavor selects the default
HTML build instead. Use trusted input only. The spike passes raw HTML through.

## Compile and build

    ./boris-blood
    ./boris-blood validate --input content
    ./boris-blood check --input content
    ./boris-blood --input content --out ir --no-rag
    ./boris-blood build --input content --html-dir dist --html-layout layouts/main.html --quiet

Bare and flag-only HTML invocations default to `dist/` and
`themes/boris/layouts/main.html`. `validate` accepts the same `--html-dir` and
`--html-layout` options, shares graph, include, layout, and wiki-fragment
preflight with `build`, and never creates or changes output trees. Validation
recognizes known optional slots in the shipped default theme.

Rendering uses the Boris-owned Markdown parser and serializer
(`packages/core/markdown_*.blood`). On the pinned corpus
([docs/ORACLE.md](docs/ORACLE.md)), full parity against the Zig oracle passes
1121/1121 comparisons — default and explicit-layout builds, `validate`, IR
and `check` — excluding only the intentional spike-render mismatch.
Bloodmark is Boris's structured page format that *is* Blood syntax: `.bmark` files declare typed `const DOCUMENT: Document = Document { ... }` / `const FRAGMENT: Fragment = Fragment { ... }` values (Heading/Paragraph/Include/Pony/etc.).
It is available as `boris bloodmark inspect PAGE [FRAGMENT...]` or `--input DIR` (five-line canonical output), `boris bloodmark syntax FILE` (syntax tree with spans), and `boris bloodmark build --input DIR --out DIR` (per-page `body.json`/`provenance.json`/`dependencies.json`/`sources.json`/`body.html`).
Paths fed to Bloodmark must be content-root-relative (`hello.bmark`, `includes/note.bmark`); absolute paths fail the spec's location check.
Publication commands beyond the offline compiler (profiles, Pages,
Standard.site, Nostr) remain unimplemented (M5), so this is not yet a
Zig Boris replacement.

## Contributing

Pick a milestone task, reproduce the expected behavior and add a focused
test. Run `blood test` while editing and `sh scripts/ci.sh` before opening
a pull request. Include the task number and evidence for its acceptance
criteria. Never include real credentials or private sites in fixtures.

CI tests the spike on standard Linux runners for pull requests; hosted macOS runners run on pushes to main, and local arm64 Mac runs cover pull-request changes. Parity self-tests
are required, and a separate required probe proves that the retained spike
rendering entry point treats `validate` as a filename (exit 2) while oracle
validation succeeds. The unrestricted report shows that mismatch explicitly
alongside unsupported cases. A green build is not proof of Zig parity.

To compare against the oracle locally, build it from a clean export as
described in [docs/ORACLE.md](docs/ORACLE.md), then run:

    python3 scripts/parity.py --oracle EXPORT/zig-out/bin/boris --candidate ./boris-blood --corpus EXPORT

The runner works in temporary sites, refuses a corpus that does not match
`docs/oracle-corpus.sha256`, and exits 2 rather than reporting a result if a
binary is missing, crashes, or either source tree changes.
