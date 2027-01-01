# Oracle pin (issue #2)

Candidate pin, built from a clean export (git archive), not a worktree:

| Field | Value |
|---|---|
| Zig Boris revision | b19bccc3b3acb8be20692d6c7c32750affc982be |
| Product version | boris/2026.12.3 (base IR schemaVersion 0.2.0) |
| Zig version (builder) | 0.17.1 (minimum in build.zig.zon: 0.17.0) |
| Oliver pin | 8ce7c34d4a57a67a8ebce6115dd26077f30e639b (oliver-1.3.1) |
| secp256k1 pin | bitcoin-core/secp256k1 6e2c8bc4 (v0.8.0 line per nostr_keys.zig) |
| Binary sha256 (darwin-arm64 build) | 1559441e706ac546818e5f34e2025d78ef1a62ffcfb4865a5a284ee3b23d37b0 |
| Candidate Blood toolchain | 0.0.28 (workspace pin) |

Rebuild: git archive <rev> | tar -x -C <export> && (cd <export> && zig build).
The export build reported boris/2026.12.3 and produced the digest above.
Second-platform (linux-x86_64) digests observed in CI run 51959913997 (2026-12-26, green on ubuntu-24.04 and macos-15): first build `ebdb43c6a1c69802d504fed68c61ed5ad730bdbe61a6a98a02ac496ce54ad13f`, second-export rebuild `e7021359d0408c6be9c45a50ad06958ca208432a98f16668302f1dd1b98e9b29`. The same run's macos-15 digests were `ac03f52d07718b9273a435a4522ccb46ee8c5488a14b56ea7fb473c0ac7e736d` and `e4962a49e1922e43f33fd9b19f405b5fdd5ef02bd74fd15222f3c326947a50b8`. Per the reproducibility note below, these are observed values, not a stable provenance check; CI proves reproducibility by behavior instead.

## Digest reproducibility note (M2 reverification)

Two later clean-export builds at different temporary paths also reported
`boris/2026.12.3` but produced different digests:
`1b865d12202b9648915ba4bf7d2ca722280c3558bf02ce9b9477500cde023ce5`
and `5b28d28eb0e26757e199d9efaaff7fd9850d7a67a511b83deeb7bb3a7e2d5a19`.
Neither matched the historical digest above. The cause is not isolated, so a
binary digest alone is not a reproducible provenance check across these builds.
Acceptance continues to pin the source revision and rebuild the oracle in CI;
behavioral differences are still blockers, but digest inequality alone is not
parity evidence.

Two rebuilds at the *same* path (Zig 0.17.1, darwin-arm64, 2026-12-26) also
differ (`344a499d...` and `c1cd7936...`), and `--release=safe` builds differ
too, so embedded export paths are not the cause. CI therefore proves
reproducibility by behavior: it builds a second clean export and requires
byte-identical `validate`, `ir` and `build` results from both binaries.
Each run records both digests in its job summary.

## Corpus pin

`docs/oracle-corpus.sha256` lists the SHA-256 of all 607 pinned inputs:
license, `build.zig.zon`, `content/`, `static/`, `themes/`, and the three
fixture roots. `scripts/parity.py` refuses any other corpus. To move the pin,
review the new Zig revision first, then run `scripts/parity.py --write-pin
--corpus EXPORT` in a change separate from port edits.

Source licenses: Zig Boris is MIT (`LICENSE`, digest in the pin file). Oliver
1.3.1 carries its own `LICENSE` in the fetched package, as does its vendored
Cooklang test corpus (`tests/cooklang/LICENSE`).

## Not the oracle

~/dev/boris/zig-out/bin/boris reports boris/0.9.0 and comes from the
codex/1183-benchmark-harness branch (13c1604c). It has fixtures/manifest.json
differences and must not be conflated with the pin above. The S1 probe
fragment (docs/SPIKE-S1.md) was produced by a b19bccc3 worktree build of
the same revision (footer: Boris 2026.12.3), predating this clean export.

## Corpus inventory at b19bccc3

- fixtures/content/valid: 8 files (multi-level hierarchy, nested/deep/page, satellite-child, trunk-root, empty-no-fm)
- fixtures/content/invalid: 10 cases (file/dir units): cycle/, duplicate-id/, duplicate-key.md, invalid-page-ext-id.md, invalid-path-id.md, invalid-utf8.md, missing-parent.md, nested-mapping.md, self-parent.md, unclosed-frontmatter.md. No fixtures/manifest.json at this revision (one exists only on the benchmark branch). REPLACEMENT.md said nine suites from the local probe. That count came from `fixtures/manifest.json`, which lists nine suites and omits one of the ten units on disk. The runner compares each unit separately, so grouping does not affect acceptance.
- docs/contracts/fixtures/: valid, semantic-relations, wiki-heading-fragments, wiki-heading-missing, nostr-publication, publication-plan, cycles, self-parent, theme-site, head-metadata, theme-hooks, invalid-tags-trailing-comma (expand per-milestone)
- test/fixtures/: valid-site, html, empty-page, utf8-bom, layouts, doctor-slice-1, doc-links, doc-links-missing, component-fail
- repo content/: 27 pages smoke count per REPLACEMENT.md (validate exit 0)
- Site assets required beside content/: themes/boris/ (default layout) and static/. Omitting themes makes even valid input exit 3 on layout load (observed).

Licenses: Zig Boris MIT (LICENSE at pin); fixtures/contracts imported
with the export. Fixture import into this repo is a separate reviewed
change (see REPLACEMENT.md first work package); the runner reads the
corpus from the export dir until then.

## M3 validate preflight evidence (2026-12-24)

Issue #15 increment on darwin-arm64 against the pinned oracle above:

- 110/110 uncached Blood tests passed; `blood check` and `blood build` passed.
  `blood lint` reported only the known `boris.core.KindCounts` and `md.Entities`
  advisories.
- 46/46 full `validate` comparisons passed, including repository content and
  every pinned invalid input unit.
- 8/8 targeted default/explicit/missing/bad-layout, wiki-fragment, and output
  collision comparisons passed with before/after sentinel-tree preservation.
- 9/9 explicit HTML comparisons passed.
- Runner self-validation passed 83/83 oracle comparisons and mutation detection,
  including identical unwanted writes during read-only validation.

Local results are from macOS. Superseded 2026-12-26: full parity
(`--skip-cases spike-validate`, clean-export oracle at the pin above,
candidate at e61bc16) passes 1027/1027 on darwin-arm64, covering default
builds and every Oliver Markdown fixture. PR CI run 51959913997 passed
all Blood and Parity jobs on ubuntu-24.04 and macos-15.

## M1 spike validate CI probe (issue #5)

Evidence from 2026-12-25 on darwin-arm64:

- The required CI probe compares oracle `validate` with the candidate's
  retained spike rendering entry point, `--flavor=gfm validate`, in isolated
  identical probe sites. The candidate treats `validate` as a filename and
  exits 2 while oracle validation exits 0.
- Before per-engine command wiring, the new check failed because both engines
  ran `validate` and reported 1/1 parity. After wiring, the required shell
  check passes only for a nonzero parity result containing the exact
  `exit: oracle=0 candidate=2` mismatch.
- The unrestricted report retains `FAIL spike-validate` rather than skipping
  it. The local report was 412/444: 31 known default-build failures plus this
  intentional spike mismatch.
- Runner self-validation passed 65/65 oracle comparisons and mutation
  detection. M2 graph/IR parity passed 403/403 and explicit HTML parity 9/9.

PR CI run 51959913997 (2026-12-26) passed all Blood and Parity jobs on
ubuntu-24.04 and macos-15, including the required spike-validate probe
and the second-export oracle comparison, satisfying the #5 evidence bar
on both platforms.
