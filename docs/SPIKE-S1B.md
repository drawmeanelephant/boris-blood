# Phase 0 spike S1b — EventStream source ranges (issue #12)

> **Historical (2026-12-30):** The EventStream route investigated here
> was superseded by the Boris-owned Markdown parser/serializer built
> for M3; see the spike disposition in [PLAN.md](PLAN.md). Kept as the
> spike record.

Date: 2026-12-24. Boris workspace pin: Blood/pkg-md 0.0.21. Parser patch:
`feat/md-inline-source-spans`, commit `5f52f75`, based on Blood v0.0.21
(`37743b769c9addf5c6ed0357caede6d6e8979992`). Upstream proposal:
[anomalyco/blood#4450](https://github.com/anomalyco/blood/issues/4450).
Direct push to anomalyco was denied. The branch is published on
[drawmeanelephant/blood](https://github.com/drawmeanelephant/blood/tree/feat/md-inline-source-spans),
but GitHub denied `CreatePullRequest`; no upstream PR or Boris dependency
change has been published.

Code: `packages/cli/eventstream_spike_tests.blood` (6 tests with the locked
package), the local upstream `pkg/md` suite (146 tests), and a temporary,
uncommitted Boris path-dependency integration suite (5 rewrite tests).

## Verdict: root ranges and an include/wiki HTML slice are proven; issue #12 remains open

The locked `md.Inline` API has no source spans. The local additive
`Inlines.link_sources` API now proves exact active-link and active-image
ranges for root document text. Composing those ranges with
`Batch.source_span` proves original-byte destination edits for repeated
URLs, UTF-8, CRLF, escaped/entity destinations, angle destinations, code
spans and fences, references, nested activation, and collapsed images.

The local Boris increment now also proves occurrence-aware include expansion,
origin-mapped wiki rewriting, rendered-heading fragment validation, and exact
missing-heading diagnostics in the explicit-layout HTML slice. This is still
not complete issue #12 evidence. Reference-definition editing, table-cell
mapping, ordinary documentation-link rewriting, full Markdown rendering,
plain-text projection, and the complete output/diagnostic matrix remain
unimplemented or unproven.

## Why the parser patch was needed

For `[x](/a) and [x](/a)`, locked `md.Inline.Link` exposes `dest == "/a"`
twice but no source span on any inline variant. The enclosing paragraph
range cannot distinguish the first destination bytes from the second.
Searching for the decoded value would be ambiguous and could rewrite both
destinations or the wrong occurrence.

Blood v0.0.22 was inspected on 2026-12-24 and has the same span-less
`md.Inline` API, so upgrading alone does not resolve this seam.

## Local additive API

`Inlines.link_sources(text)` returns `InlineLinkSource` records in source
order. Each record contains:

- `kind`: active `.Link` or `.Image`;
- `link`: the half-open whole-link span;
- `raw_dest`: the authored destination payload before escape/entity
  decoding, excluding optional angle brackets, or `.None` for a reference;
- `angle`: whether the direct destination was angle-delimited.

Records come from the same active `.Open` tokens as existing inline
parsing. Inactive direct destinations and code spans do not produce
records. A collapsed image reports the outer active destination. Existing
`Inlines.parse` and `parse_cell` behavior keeps source capture disabled.

All spans index the exact normalized text passed to `link_sources`. For a
block text span `text`, compose an original range with
`batch.source_span(Span { start: text.start + raw.start, end: text.start +
raw.end })`. Reference-style links deliberately have no `raw_dest`; their
definition destination ranges are not exposed by this patch.

## Evidence

- Local upstream `pkg/md`: 146/146 tests, `blood check pkg/md` passed, and
  lint reported zero findings for the changed implementation/test files.
- Tests compare one-shot EventStream parsing with every fixed chunk size
  from one byte through the complete input for the new range cases.
- Temporary Boris path-dependency integration: 5/5 destination-rewrite
  tests and 86/86 Boris CLI/core tests passed. The rewrite tests assert
  exact original ranges and byte-identical output outside edited payloads.
- With that temporary candidate, M2 oracle parity passed 403/403 and the
  explicit HTML slice passed 9/9.
- An independent static review found no source-arena, activation,
  coordinate-space, or collapsed-image correctness issue.

The temporary Boris manifest, lockfile, and integration tests are not a
published dependency pin or a landed Boris implementation.

## Local Boris include/wiki increment

`packages/core/include_expand.blood` splices active include directives without
boundary newline changes, strips included frontmatter, and enforces the oracle
depth, source-size, directive-count, and expanded-byte limits. Every expanded
byte has an occurrence/path/original-range run. Repeated includes receive fresh
occurrence identities, and `locate_bytes` verifies the physical source bytes
before returning an edit location. HTML rendering uses this expansion directly;
`validate` uses the same preflight, while `check` and IR retain their graph-only
behavior.

`packages/core/wiki.blood` scans the expanded Markdown once and retains each
whole wiki token's physical origin. A bootstrap rewrite renders all pages, raw
serialized `h1`–`h6` `id` attributes are harvested, and a second rewrite checks
fragment membership without changing IR validation. Included links and included
target headings participate. Missing headings fail closed with the physical
source location and the full `entity#fragment` diagnostic detail. Tokens assembled
across physical sources are rejected rather than partially edited.

The rewrite preserves unrelated expanded bytes, escapes Markdown labels and
structurally unsafe destinations, builds page-relative hrefs, and percent-encodes
fragments. The explicit HTML renderer then applies Oliver's URL-byte policy.
Final evidence includes 103/103 uncached workspace tests, 403/403 M2 comparisons,
9/9 explicit HTML comparisons, and four byte-identical routes from the oracle wiki
fixture. Root and included missing-heading diagnostics match the oracle exactly,
as does the 4097-directive `validate` failure. Runner self-validation passed
65/65 oracle comparisons plus mutation detection. The unrestricted report remains
412/443 with only the 31 known bare/default-build failures. `blood check` and
`blood build` pass; lint reports only the two known advisories. These changes are
local and uncommitted.

## Remaining blockers

- The include/wiki implementation is an explicit-layout HTML vertical slice,
  not full Boris HTML, plain-text, publication, or proof-artifact parity.
- Reference-style destination definitions need a separate safe editing
  contract; `raw_dest == .None` must not trigger decoded-value searching.
- Ordinary Markdown documentation-link resolution, table-cell destination
  mapping, complete Markdown block/inline support, and full diagnostic-location
  coverage remain unimplemented or unproven.
- The additive parser API is still not a landed Boris dependency. The
  unrestricted oracle report still has 31 known bare/default-build failures.
