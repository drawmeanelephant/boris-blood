# Unicode ID collision investigation

The two unlisted collision fixtures appear to be the pinned Zig corpus
`docs/contracts/fixtures/case-id-collision/` and `unicode-id-collision/`.
Their READMEs identify three ID pairs. They use ASCII source names,
with UTF-8 IDs in frontmatter, so checkout and filesystem normalization do
not change the inputs:

- In `case-id-collision/`, `content/lower.md` has `guides/intro`;
  `content/upper.md` has `GUIDES/INTRO`.
- In `unicode-id-collision/`, `content/lower.md`: U+00E5; `content/upper.md`: U+00C5.
- In `unicode-id-collision/`, `content/nfc.md`: U+0063 U+0061 U+0066 U+00E9;
  `content/nfd.md`: U+0063 U+0061 U+0066 U+0065 U+0301.

On 2026-12-29, macOS arm64, using the pinned b19bccc3 oracle export and a
Blood 0.0.25 build before this fix, each of the three pairs was tested in a separate site
with default themes and static files. `validate` and `build --quiet` both
returned 1 from Zig and 0 from Blood. Zig emitted `EINVALIDPATH`, naming
`upper.md` for the case pairs and `nfd.md` for canonical equivalence. Blood's validation reported success;
its builds emitted an artifact-integrity warning and wrote output. Both
validation commands preserved the pre-existing `dist/sentinel.txt`; Zig's
failed builds also preserved it and wrote no other files. Blood's successful
builds retained the sentinel and added artifacts. On this case-insensitive,
normalizing filesystem, each pair produced one page file: `guides/intro.html`, `å.html`, or
`café.html`, in addition to assets and proof artifacts.

[Raw observations](unicode-id-collision-macos.jsonl) contain exact stdout and
stderr bytes as hex, exit codes, and output file hashes. Diagnostic paths are
relative to `content/`. The build output lists are observations from this
filesystem; they must not be assumed for Linux. The original `dist` contained
only `sentinel.txt`, with bytes `last-good\n` and SHA-256
`113b1729af210c4feb4ce7075e433e93b3393d0dc20932b9678362c75570968a`.

`tests/unicode_id_parity.py` reconstructs the pairs from literal code points,
checks failed-build output preservation, and includes nearby distinct IDs.
After the fix, the three collision pairs and both distinct controls match on
macOS arm64; the script also covers full-fold expansion, Hangul decomposition,
combining-mark ordering, and a distinct Turkic pair.
It requires a clean pinned corpus export, an oracle binary, and a candidate:

```sh
python3 tests/unicode_id_parity.py --corpus "$Z" --oracle "$Z/zig-out/bin/boris" --candidate "$B"
```

Linux remains unverified; this Mac result also does not establish behavior on
a case-sensitive macOS volume. Do not infer either result from these runs.
The pinned oracle uses Unicode 17 full case folding, canonical decomposition
and combining-mark ordering, with a documented dotless-i supplement. Blood now applies that policy at the final ID comparison, retaining exact-ID
diagnostic precedence and collided pages for topology checks.
