# Phase 0 spike S1 — renderer parity (pkg/md vs Oliver/Boris)

> **Historical (2026-12-30):** This spike's GO verdict led to the
> EventStream plan, which M3 later superseded with the Boris-owned
> parser/serializer; see [PLAN.md](PLAN.md). Kept as the spike record.

Date: 2026-12-24. Toolchains: blood 0.0.21, zig boris v2026.12.3 oracle.
Corpus: spike/probe.md rendered by (a) Zig boris full-site build, body
fragment extracted from dist/probe.html, (b) this repo's CLI per flavor.
Reproduce: `scripts/parity.py --cases probe` (the original oracle-diff.sh was removed in M1)

## Result: GO with a custom event renderer — no stock flavor matches

| Feature | Zig Boris/Oliver | md plain (Document) | md gfm | md commonmark |
|---|---|---|---|---|
| Heading ids | slug, duplicates share id (contract) | slug, dup gets -1 suffix | none | none |
| Bare autolink https://… | not linked | not linked OK | linked BAD | not linked OK |
| Task lists | literal [x] text | checkbox input BAD | checkbox BAD | literal OK |
| Pipe tables | yes (+Boris div wrapper layer) | yes | yes | no BAD |
| Fenced code trailing newline | newline before close | missing BAD | OK | OK |
| Raw HTML inline/block | passed through | escaped; fixed by unsafe_html:true | same fix | same fix |
| ~~strike~~ | del | OK | OK | literal BAD |
| &copy; entity | decoded to © | OK | OK | OK |
| Link title/angle autolink/code span in heading | yes | yes | yes | yes |

## Decision

Build a Boris renderer over md.EventStream (Block/Inline events +
Batch.sources spans) instead of md.to_html*: own serialization gives
exact Oliver-compatible output (dup heading ids, literal tasks, code
trailing newline), source spans for wikilink/include destination
rewriting, and the plain-text projection from the same events.
Table viewport wrapper stays a Boris html-layer concern, as in Zig.

## Still unknown (next spikes)

- S2 BIP-340: pkg/secp256k1 is ECDSA-only; FFI schnorr spike pending.
- S3 wasm32 embed ABI parity pending.
- S4 ATProto OAuth/DNS/http+tls (unaudited) pending.
- Cooklang parse: no md equivalent found; port cooklang_seam or drop opt-in.
- Inline destination ranges: verify EventStream spans cover Oliver#225 needs on wikilink corpus.
