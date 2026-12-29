# Migration and rollback rehearsal status

**No-go.** This record is preparation and a partial local experiment, not the
#35 release rehearsal. Zig remains the sole authorized publisher. No default,
release tag, publication or content was changed. A named release approval is
required before any switch.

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
parity. A reviewed tag and matching #26 host sign-off, #32 compatibility,
#33 qualifying resource results, dependency risk decisions and release approval
remain outstanding. The main branch has advanced since this artifact SHA; do
not transfer results to a different revision.

The [latest Zig release](https://github.com/drawmeanelephant/boris/releases/tag/v2026.12.3)
reports no attached release assets. Its tag resolves to
`74fb935308a5bf7a5b86b85ff084634d1b8092c3`, not the pinned oracle
`b19bccc3b3acb8be20692d6c7c32750affc982be`. The operator must identify and
retain the actual previous executable and its matching assets, origin, platform,
version, digests and deployment configuration. Neither a source tag nor a
fresh oracle build identifies the deployed pair. The pin's `content/`,
`themes/`, `static/` and fixtures are test inputs; they are not proof of the
assets accompanying the deployed binary. The corpus manifest SHA-256 is
`3ab20b85cdc884b719f68dccc939e778a05804bd877058cbb7fa88f187ebf2af`.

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

1. Identify the real previous executable and complete matching assets for each
   platform, preserve trusted digests and provenance, and verify restoration
   inputs after transfer. Pin the complete release input and configuration
   manifests. Reconcile the Zig tag and oracle revision with the actual deployed
   release; do not infer equivalence from version strings.
2. Complete #26, #32 and #33 on the same reviewed candidate, then produce #34
   packages for that revision and independently verify archive, binary and asset
   hashes on clean Linux and macOS hosts without Zig. Retain host, toolchain,
   commands, logs and checksums. Requalify affected gates if the SHA changes.
3. Run the exact verified packages and prior executable against identical pinned
   release inputs in separate clean roots, with external publication disabled.
   Compare complete `dist/`, IR, raw diagnostics, exit codes and proof outputs;
   retain manifests and logs. Stop for any unexplained difference. Only Zig is
   authorized to publish; do not replay any external writes in a rehearsal.
4. In isolated copies inject a detectable mismatch. Restore the actual previous
   executable and matching assets together, verify their hashes, rebuild from
   clean inputs and compare all outputs with the retained previous baseline on
   both platforms. Preserve the mismatch and recovery evidence. The surrogate
   probe above is not a substitute for this step.
5. Record the candidate SHA/tag, oracle, both platform results, resource verdict,
   package and rollback digests, dependency risk decisions, language boundary
   change and named approval in #31 and #35. Only an explicit release decision
   can authorize a later entry-point switch; keep content unchanged.
