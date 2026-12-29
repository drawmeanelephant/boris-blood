# Boris-in-Blood plan

Separate repo port of the Zig Boris compiler (graph-native publication:
Markdown -> validated Trunk/Satellite graph -> contracted outputs).
Definition of done: byte-identical dist/, IR JSON and diagnostics vs
the Zig oracle on fixtures + content/, contracts as tests, preset perf
gates. See the [replacement spec](REPLACEMENT.md) for the baseline,
first work package and cutover criteria. The current diff script is a
renderer probe, not a gate.

## Phase 0 — spikes (riskiest first)
- [x] S1 renderer parity: GO via custom renderer over md.EventStream (docs/SPIKE-S1.md)
- [ ] S1b EventStream spans cover wikilink/include rewriting needs
- [ ] S2 BIP-340 schnorr FFI spike (pkg/secp256k1 is ECDSA-only)
- [ ] S3 wasm32-unknown compileBundle ABI + Worker host retest
- [ ] S4 ATProto/Standard.site over pkg/http+tls (unaudited crypto/TLS risk decision)
- [ ] S5 Cooklang parser: port from cooklang_seam.zig or drop opt-in adapter

## Phase 1 — scaffold + oracle harness
- [x] workspace (core+cli), toolchain pin 0.0.21, caps least-privilege
- [x] CLI spike binary renders via pkg/md; blood test/check green
- [x] scripts/parity.py compares isolated sites over the pinned corpus + content/
- [ ] copy contracts+fixtures in as spec; CI macos+linux blood check/lint/test/build

## Phase 2 — core slice
- [ ] scanner/identity/paths/source-provider
- [ ] frontmatter grammar: parent only, parentEntry -> EFRONTMATTER, diagnostics
- [ ] graph validation, base IR 0.2.0 and semantic relations 0.3.0
- [ ] internal scan, base IR and graph reports at fixture parity; complete validate with HTML preflight in Phase 3

## Phase 3 — render slice
- [x] Boris-owned Markdown parser and serializer (`packages/core/markdown_*.blood`), replacing the S1 EventStream plan
- [ ] includes/wikilinks/doclinks/aside pre-render rewrites via source spans
- [ ] html assembly: nav/toc/head/themes/layouts/content-local assets
- [ ] gate: default build byte-identical dist/ on fixtures

## Phase 4 — build machinery
- [ ] pipeline, cache/incremental fingerprints, parallel jobs (par_map)
- [ ] multi-target isolation; RSS/sitemap/search/llms/context/RAG/graph

## Phase 5 — publication
- [ ] profile/plan; evidence inventory->checks->claims->touches->proof pack
- [ ] GitHub Pages; Standard.site/ATProto; Nostr plan/sign/publish (S2)
- [ ] Textile/Cooklang opt-in adapters and recipe IR 0.4.0

## Phase 6 — hosts
- [ ] watch + watch-json, preview server
- [ ] editor host port (Svelte UI reused); embed/Wasm; job_runner deferred
- [ ] tools/ standalone: explicitly out of scope unless re-justified

## Phase 7 — hardening + cutover
- [ ] hostile fixtures, fuzz, diagnostic exactness, perf vs Zig baseline
- [ ] record boundary exception; dual-run; cutover decision

## Sizing (revisited after S1)
Initial solo estimates: spikes 1-2wk, scaffold 1wk, core 3-5wk, render
4-6wk, publication 4-8wk, hosts 3-4wk, hardening 2-3wk. These total
18-29 weeks sequentially, excluding Phase 4. Re-estimate after the first
end-to-end slice before setting a cutover date.
