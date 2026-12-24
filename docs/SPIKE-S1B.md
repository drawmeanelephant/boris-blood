# Phase 0 spike S1b — EventStream source ranges (issue #12)

Date: 2026-12-24. Blood 0.0.21 (workspace pin), pkg/md locked.
Code: packages/cli/eventstream_spike_tests.blood (6 tests, all pass).

## Verdict: parser seam is sufficient

Proven against md.parse_events (.Document flavor):

- Para normalized span maps through Batch.source_span to exact
  original bytes for LF multi-line text.
- CRLF list item: source_span == 2..15 on "- alpha\r\n  beta\r\n"
  (container prefix and CRLF handled).
- Heading: Batch.sources[i] is the raw range including "# " marker;
  source_span(text) is the heading text only, exact under multibyte
  UTF-8 (Japanese title in test).
- Repeated destinations: "[x](/a) and [x](/a)" — para range exact,
  and both Link dests recoverable in order via Inlines.parse.
- Escaped syntax and code spans containing link-like text do not
  shift the para range.
- Wikilink source "[[probe#Hello]]" survives verbatim inside the
  mapped para range.

## Design consequence

Zig Boris rewrites wikilinks/includes at source level before
rendering markdown segments (contracts/heading-ids.md), so the
renderer does not need inline destination spans from the parser:
rewrite the source segment, then parse. EventStream block ranges +
source_span give diagnostic locations and segment boundaries.
Inline.Link dest bytes are available to the renderer itself.

## Not proven here (Phase 3 work, not parser blockers)

- Include splicing across files (Boris-layer segment assembly;
  spans are per-segment source strings by design).
- EREFERENCEMISSING for wiki-heading-missing (resolver diagnostic,
  wikilink.zig analog in packages/core).
- Table cell spans (TableColumn.cell indexes table text slice;
  compose via text.start + cell.start per upstream tests).
