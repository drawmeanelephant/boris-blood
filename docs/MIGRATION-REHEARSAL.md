# Migration and rollback rehearsal status

**No-go.** This record is preparation and a partial local experiment, not the
#35 release rehearsal. Zig remains the sole authorized publisher. No default,
release tag, publication or content was changed. A named release approval is
required before any switch.

## Approved rollback baseline (2026-12-31)

For the first Zig-to-Blood cutover, the operator approved a source-built
baseline for [#35](https://github.com/drawmeanelephant/boris-blood/issues/35).
Build a clean export of `b19bccc3b3acb8be20692d6c7c32750affc982be` with
Zig `0.17.1` and `zig build -Dvcs-revision=` on each platform. Use `themes/`,
`static/` and clean `content/` from that same revision. This is the tested
oracle configuration, not a claim to reproduce the historical Pages binary.
The `ReleaseSafe` benchmark build is not the rollback baseline.

Record the toolchain digest, source revision, build command, binary and asset
digests, deployment configuration and clean output baseline. Preserve that
exact built pair for recovery. Independent Zig rebuilds can differ in bytes.
For subsequent Blood releases, retain verified release archives and checksums
and restore the prior archive directly.

This decision supersedes the historical requirement below to locate the
deployed Zig binary. It does not approve a candidate or waive the two-platform
recovery rehearsal, dependency review or named release approval.

## Inputs and outstanding gates

The [#34 packaging record](https://github.com/drawmeanelephant/boris-blood/issues/34)
links [workflow run 52554360514](https://github.com/drawmeanelephant/boris-blood/actions/runs/52554360514)
for Blood source `cdd8740c57d0a724933c41c761a3d7484c1d25a0`. Both hosted jobs
completed, and the #34 record reports independent verification of the artifact
archives and their packaged files:

| Platform | Archive SHA-256 | Binary SHA-256 |
| --- | --- | --- |
| Linux x86-64 | `6397f1f6ba753869739730de2a013d7abad5a08da9e01584bcdcac7389c7effa` | `c9d0ad386c7b1a0b15262ffcac531402406c8a74cd57b6d10492a3a77ba0169c` |
| macOS arm64 | `67c9c97d62bc7f09633362c5b941d0198cec9ba0c6008ba5788d5060447167eb` | `64df0462fde3b48751965d0760884687608cc0b5da7a81f877b5db971dad15cd` |

Both lockfiles hash to `1ce4e719fdfa5df525329b96ea1d02000411a8e6d8fd2dc41256370e9ecbaac5`.
These archives are rehearsals, not reviewed release candidates. They have not
been run on independently provisioned no-Zig hosts; the hosted tests restrict
PATH but do not prove Zig is absent. Their 13-file starter smoke is not full
parity. A reviewed tag, #33 qualifying resource results, dependency risk
decisions and release approval remain outstanding. (#26 maintainer
sign-off is recorded and #32 compatibility is closed; see [PLAN.md](PLAN.md).)
The main branch has advanced since this artifact SHA; do
not transfer results to a different revision.

The [latest Zig release](https://github.com/drawmeanelephant/boris/releases/tag/v2026.12.3)
reports no attached release assets. Its tag resolves to
`74fb935308a5bf7a5b86b85ff084634d1b8092c3`, not the pinned oracle
`b19bccc3b3acb8be20692d6c7c32750affc982be`. Neither a source tag nor a
fresh oracle build identifies the deployed pair. The pin's `content/`,
`themes/`, `static/` and fixtures are test inputs; they are not proof of the
assets accompanying the deployed binary. The corpus manifest SHA-256 is
`3ab20b85cdc884b719f68dccc939e778a05804bd877058cbb7fa88f187ebf2af`.

### Previous deployed binary and asset search (2026-12-30: negative result)

A read-only search on 2026-12-30 found **no** retained previous deployed Boris
executable and matching asset pair for either Linux x86-64 or macOS arm64.
What was searched:

- **GitHub Releases**: All 13 published `drawmeanelephant/boris` releases
  (`v2026.12.3` through `v0.5.2`) have zero attached assets (`assets: []`).
  `drawmeanelephant/boris-blood` and `drawmeanelephant/boris.filed.fyi` have 0
  releases.
- **GitHub Deployments and Actions artifacts**: All 136
  `drawmeanelephant/boris` deployments target `github-pages` only (newest:
  deployment `8770346691`, run `51155580418`, source `b19bccc3`, built from
  source on Ubuntu with Zig 0.17.0 via `zig build -Doptimize=ReleaseSafe`).
  Across all 1,560 `drawmeanelephant/boris` Actions artifacts (110
  `boris-github-pages-evidence-*` archives plus benchmark, editor, HTML-smoke
  and standalone-tools summaries), no compiler binary or release archive is
  retained. `drawmeanelephant/boris-blood` has 0 deployments and only Blood
  packaging, parity and surrogate-rollback artifacts.
- **Site deployment repositories**: Workflows in `boris.filed.fyi`,
  `droids.filed.fyi`, `muse.filed.fyi` and `squirrel.filed.fyi` (`deploy.yml`,
  `publish-atproto.yml`, `.github/actions/setup-boris/action.yml`) all build
  Boris from source at pinned commits (`ef23e377` or `5ef49ae2`, Zig 0.16.0)
  rather than fetching a released executable.
- **GitHub Packages**: `users/drawmeanelephant/packages?package_type=container`
  returned HTTP 403 (`read:packages` scope missing on the active `gh` token)
  and remains unverified.
- **Local paths and handoff kits**: Checked `~/.local/bin`, `~/.local/src`,
  `/usr/local/bin`, `/opt/homebrew/bin`, `~/Downloads`, `~/dev/Downloads`,
  `~/Desktop`, `~/t3` (absent; referenced by `~/.local/bin/boris-refresh`) and
  `~/dev/boris*`. No Linux x86-64 binary was found anywhere; every local
  candidate below is `Darwin-arm64` and none is proven to be a deployed binary
  with matching deployed assets:

| Candidate / origin | Platform | Version | Binary SHA-256 | Notes |
| --- | --- | --- | --- | --- |
| `~/dev/boris-agent-kit/boris-agent-kit/bin/boris` (kit `boris-agent-kit-26d4ef243f79.tar.gz`, archive SHA-256 `17091a6378fc10e721449842d5243cd6a40d443a2c4ab4d829e0f26e55d8b038`; commit `26d4ef243f79cea668657c3633efbb976232638b` / `v2026.12.2`, branch `t3/pack-agent-binaries`, Zig 0.17.1) | `Darwin-arm64` | `boris/2026.12.2` | `5ac61b6c38751206018077a40192e22e16ef48346d876728e50dd5e816ae0308` | Agent handoff kit; no bundled site/theme/static assets, no Linux pair, predates deployed `b19bccc3` |
| `~/.local/bin/boris` (byte-identical to `~/.local/src/boris-0.9.0/zig-out/bin/boris`, commit `66efcfb586b4342fe69d5a51962cb6d201e4dfc2` / `v0.9.0`) | `Darwin-arm64` | `boris/0.9.0` | `e6e860e6c93328ce307350882a295355a9eec1115eb01975697e7e5f157755b8` | Local workstation install, not a deployed release |
| `~/dev/boris/zig-out/bin/boris` (local checkout HEAD `13c1604c2c00d987b62480da7720e52a3adcbeec`) | `Darwin-arm64` | `boris/0.9.0` | `53346c62923e3c7e5afdb6fdd537e7cb8b4adedfe71daf27bde8b7189974bd9a` | Local working-tree build, not a deployed artifact |
| `~/dev/boris-shithouse/zig-out/bin/boris` (local checkout HEAD `13c1604c2c00d987b62480da7720e52a3adcbeec`, branch `factory/shithouse-embed-projections`) | `Darwin-arm64` | `boris/0.9.0` | `4be93ecee2cd3afac86250a40eccf088e9989c8a5e1b061caf08e684df108fac` | Local working-tree build, not a deployed artifact |
| `~/Desktop/puff-pieces/union/bin/boris` (agent kit, commit `c03052155588606b4b94b2482b97c24134c59819`, branch `t3code/binary-kit-custom-site-prompt`, Zig 0.16.0) | `Darwin-arm64` | `boris/0.8.2` | `aba412bd4207a4060f1a64ff80fc7c4c39ad981adf5c76c1033f2c360099c3d2` | Older handoff kit, not a deployed release |
| `~/Desktop/puff-pieces/squirrel.filed.fyi/boris-agent-kit/bin/boris` (agent kit, commit `a8ef247eca407384081ac9d016981df5caa3087f`, branch `afterparty`, Zig 0.16.0) | `Darwin-arm64` | `boris/0.8.1` | `19a0a364a3e1854c0ba941fda203989f1ba6e2d1298667eb8a42e94bd5eeca45` | Older handoff kit, not a deployed release |
| `~/Desktop/puff-pieces/*/boris` (7 identical standalone copies in `hy3`, `freebuff-dsflash0731`, `freebuff-mimo`, `freebuff-mimo/mimo-site`, `grok-boris-site`, `freebuff-dspro0813`, `opencode-dsflash0731`) | `Darwin-arm64` | `boris/0.8.1` | `e72b3265172e00595410153acd763fe1319e96b0f460119ef3e096db3843ce40` | Unprovenanced older local copies, not a deployed release |

The negative search led to the approved source-built baseline above.

## Partial macOS experiment

On macOS 27.4 (26D5036l), arm64, Zig 0.17.1, a clean `git archive` of the
pinned oracle was built with `zig build -Dvcs-revision=`. Its binary SHA-256
was `bd2a6438b396e05f3fa35d61dab2543d45033bf085b6b34e22d6a3d64f7a38a9`;
Zig binary builds are not reproducible by digest (see ORACLE.md). The hosted
macOS archive above was rechecked against its checksum, unpacked and its binary
hash matched. Using the **cdd8740** copy of the parity runner and manifest,
the following compared isolated sites, including exit status, raw stdout and
stderr and complete tree snapshots:

```sh
cd "$BLOOD_CDD_CHECKOUT"
python3 scripts/parity.py --oracle "$ORACLE/zig-out/bin/boris" \
  --candidate "$CANDIDATE/boris" --corpus "$ORACLE" \
  --cases repo-content,proof-verify-report,proof-verify-missing,proof-verify-tampered \
  --keep "$EVIDENCE/differences" > "$EVIDENCE/parity.log" 2>&1
python3 "$THIS_CHECKOUT/scripts/restore_probe.py" --oracle-root "$ORACLE" \
  --candidate "$CANDIDATE/boris" > "$EVIDENCE/restore.log" 2>&1
```

The first command passed 25/25 comparisons: repository-content build, IR,
validation, diagnostics and checks plus the selected proof verification
fixtures. [Parity log](evidence/issue-35/macos-partial-parity.log), SHA-256
`bfc730b3eb1c8eaea58b40553815c2b15f839800ca56d337fe64c37825a129c8`.
The second deliberately substituted the candidate binary, mutated a theme file
and a built output, detected those differences, then restored a **surrogate**
pair consisting of the locally built oracle and pinned themes/static, rebuilt
from a fresh copy of the pinned content, and matched stdout, stderr and hashes
of 40 dist files. [Restore log](evidence/issue-35/macos-partial-restore.log),
SHA-256 `9cfaabfdf293e82fddf41d5dc2736ec7df68b66c9f4f27b6e4d40019ee12fca1`.
The probe uses temporary directories and runs only local builds. It does not
compare directories or symlinks, exercise a publisher, or restore the actual
previous release. It is not Linux evidence, a complete corpus run, a release
input inventory, or a verified two-platform rollback.

## Required qualification sequence

1. Prepare the approved rollback baseline on each platform. Verify the
   retained binary and asset digests after transfer. Pin the complete
   release input and configuration manifests.
2. Complete #26, #32 and #33 on the same reviewed candidate, then produce #34
   packages for that revision and independently verify archive, binary and asset
   hashes on clean Linux and macOS hosts without Zig. Retain host, toolchain,
   commands, logs and checksums. Requalify affected gates if the SHA changes.
3. Run the exact verified packages and baseline executable against identical pinned
   release inputs in separate clean roots, with external publication disabled.
   Compare complete `dist/`, IR, raw diagnostics, exit codes and proof outputs;
   retain manifests and logs. Stop for any unexplained difference. Only Zig is
   authorized to publish; do not replay any external writes in a rehearsal.
4. In isolated copies inject a detectable mismatch. Restore the retained baseline
   executable and matching assets together, verify their hashes, rebuild from
   clean inputs and compare all outputs with the retained clean baseline on
   both platforms. Preserve the mismatch and recovery evidence. The surrogate
   probe above is not a substitute for this step.
5. Record the candidate SHA/tag, oracle, both platform results, resource verdict,
   package and rollback digests, dependency risk decisions, language boundary
   change and named approval in #31 and #35. Only an explicit release decision
   can authorize a later entry-point switch; keep content unchanged.

## Historical follow-up: deployed Pages provenance

Read-only inspection on 2026-12-29 found that the newest listed Boris GitHub
Pages deployment, [deployment 8770346691](https://github.com/drawmeanelephant/boris/deployments),
succeeded in [run 51155580418](https://github.com/drawmeanelephant/boris/actions/runs/51155580418)
for source `b19bccc3b3acb8be20692d6c7c32750affc982be`. This identifies the
source used for that site's deployment, not a retained deployable executable or
all Boris installations. At that commit the workflow builds on Ubuntu with
Zig 0.17.0 and `zig build -Doptimize=ReleaseSafe`; the publication plan uses
`content`, `themes/boris` and `static`. The source export is pinned by the corpus
manifest above. The deployment publishes a site artifact, not the compiler.

The retained [evidence artifact](https://github.com/drawmeanelephant/boris/actions/runs/51155580418/artifacts/17587484357)
was downloaded with `gh api repos/drawmeanelephant/boris/actions/artifacts/17587484357/zip`
and its SHA-256 was `6f22235d74d44556e7aff7bb8ff3b85eeb756c7dd2a6a4437736d040df3aec9d`,
matching GitHub's reported digest. Its nine files include the plan and proof
reports, not an executable. It records 38 public files, inventory SHA-256
`888c10da98f62104d4ef2ce8dfd0564344705f4db99ceb6b587b546b234c06c7`
and public manifest SHA-256
`5aabfcc437060c86ff24ddbf048c47710aa32ed878a9f83bf7fe7f8ad09400cc`.
The evidence itself says deployment verification was not performed; the
separate deployment status reports success. No retained Pages artifact appeared
in the run artifact listing. These observations do not establish a binary digest
or provide a restorable copy of that build.

A local adjacent `boris-agent-kit` contains a Darwin arm64 binary with SHA-256
`5ac61b6c38751206018077a40192e22e16ef48346d876728e50dd5e816ae0308`;
its own checksum file verifies and its manifest identifies source
`26d4ef243f79cea668657c3633efbb976232638b`, Zig 0.17.1 and version 2026.12.2.
It is an agent handoff kit, not evidence that this binary or its associated
assets were deployed to Pages. No matching Linux/macOS deployment pair was
identified. The original rollback and approval blockers therefore remain open.

## Earlier automated surrogate rehearsal for a453f39

The earlier manual-only `Surrogate rollback rehearsal` workflow downloaded the
#34 build artifacts from run 52661876002, checks the GitHub artifact ZIP and
archive SHA-256 against fixed values, validates embedded source and inventory,
and builds the pinned Zig oracle on Linux and macOS with Zig 0.17.1. It runs
only local compiler commands and uploads logs; it never publishes a site.
Artifact expiration makes the workflow fail closed. It does not establish a
reviewed release candidate or actual deployed rollback.

To reproduce with a verified archive, an independently rebuilt pinned oracle,
and an evidence directory outside both checkouts:

```sh
python3 scripts/rollback_rehearsal.py --archive "$ARCHIVE" --platform macos \
  --oracle-root "$ORACLE" --evidence "$EVIDENCE" \
  --expected-source-sha "$CANDIDATE_SHA" --expected-archive-sha256 "$ARCHIVE_SHA"
```

Use `--platform linux` on Linux. The parity runner validates the pinned corpus.
The candidate comparison and the restored surrogate comparison each cover the
repository-content case and three proof-verification fixtures, including raw
stdout, stderr, exit codes and complete site tree snapshots. The separate
restore probe injects an output mismatch and replaces the executable and changes
a theme asset; it restores its surrogate binary and themes/static together,
then compares a clean build's output file hashes and raw logs. The proof
fixtures are verification inputs, not a comparison of all generated proof
packs. Neither this focused comparison nor its surrogate proves actual
release-input parity, external publication, or restoration of the deployed
binary. The previous executable and assets, qualification gates, and approval
remain outstanding.

Local macOS 27.4 arm64 check: candidate and restored parity both passed 25/25;
restore matched 40 output files. Appending a byte to the archive and selecting
the wrong platform each failed at the checksum check. The [hosted Linux and macOS runs](https://github.com/drawmeanelephant/boris-blood/actions/runs/52665722715) passed this focused surrogate rehearsal; the macOS result was a retry. The cancelled attempt is not evidence.


## Historical pinned Pages profile: red reproduction

The manual workflow also runs the exact Pages profile from the pinned
`.github/workflows/github-pages.yml`, using the base URL, origin and path
recorded in [deployment evidence](https://github.com/drawmeanelephant/boris/actions/runs/51155580418/artifacts/17587484357).
It runs plan, build, proof verify, IR and profile validation in sequential
clean copies at the same absolute path (avoiding path-dependent diagnostics
without changing output), captures raw stdout/stderr and status, and compares
complete dist and IR trees including generated proofs. It retains both trees
and diagnostics on failure in a new exclusive evidence directory. Temporary
work roots are owned by the probe; the proof corruption uses a disposable copy. A deliberately corrupted oracle `checks.json`
is detected by the tree comparator; this does not claim `proof verify` detects
that mutation. The workflow fails on mismatch.

On macOS 27.4 arm64, the verified #34 a453f39 archive failed the pinned
profile: Blood plan, build and validation exited 2 with `error: invalid
publication profile: unknown key "defaults" in targets[0].head`; Zig exited 0.
Blood proof verify exited 3 because the build produced no proof report; Zig
proof verify exited 0. Both IR invocations exited 0. Thus no candidate proof
pack exists to compare, and this is a release blocker, not a passing proof
comparison. An oracle-against-itself control passed and the deliberate proof
corruption was detected. The earlier hosted surrogate results do not cover
this profile.

[Compact local red evidence](evidence/issue-35/pages-macos-red.txt) retains
raw candidate diagnostics and both exit-code sets; SHA-256
`d19d9644ff5df097c55d629a20ddc8b484d2382d6788fe45d62214938224baa9`.
The workflow retains full raw trees and outputs as run artifacts. The original
archive was inspected and removed because it contained an unnecessary local
temporary path and full generated trees. No credential patterns were found.
The locally rebuilt Zig binary was a surrogate. The deployed executable and
matching assets, full qualification and release approval remain outstanding.


## Corrected package rehearsal

The workflow now uses the independently verified #34 artifacts from
[run 52700642123](https://github.com/drawmeanelephant/boris-blood/actions/runs/52700642123),
source `fced6ab5713befd6994288ad9303d4c533f771d2`, whose tree matches
merge `e708801`. The Linux archive SHA-256 is
`458706daef58a4d19fd2de7e1a16986300ce15cf28ecda004f5e7ba42864f4d1`;
the macOS archive SHA-256 is
`9bf7019d827b4e3810602ceaf8487a5cc01e834f85e20ddabd42456ec65b7d45`.
Both remain rehearsal packages, not reviewed release candidates.

On macOS 27.4 arm64, the complete local rehearsal passed: candidate and
restored surrogate each passed 25/25 focused comparisons; the restored
Zig binary and assets reproduced 40 files and captured output. The pinned
Pages plan, build, proof verification, IR, diagnostics and complete output
trees matched, including 45 dist files. The proof corruption control was
detected by tree comparison. [Pages log](evidence/issue-35/pages-fced-macos.txt).
The prior a453f39 failure above remains historical evidence; it does not
describe this corrected package. The new workflow has not yet run on hosted
Linux or macOS. The rebuilt oracle was a surrogate, not the deployed binary.
The later baseline decision does not qualify these historical packages.
