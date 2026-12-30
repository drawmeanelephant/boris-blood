# Release benchmark (rehearsal only)

Issue [#33](https://github.com/drawmeanelephant/boris-blood/issues/33) approves
2.00 paired Blood/Zig ceilings for wall time and RSS, independently for cold,
leaf, and shared-include builds, and an approved measurement protocol. No
qualification is claimed by this implementation. `benchmark_release.py`
collects **rehearsal** evidence only; `benchmark_gate.py` validates saved rehearsal evidence and always blocks release.
Do not use a rehearsal result as qualification evidence.

Collectors take a nonblocking advisory lock in the current account's private
home-directory lock folder before touching an archive. It is shared across
checkouts and TMPDIR settings for cooperating collectors using this account;
a contender fails without changing its archive. The lock is released on
process exit, and its stable file is retained to avoid splitting the lock.
This does not establish host-wide isolation or exclude other users, unrelated
workloads, or programs that do not cooperate with the lock. Host and workload
approval remain unverified.

The gate reports recomputed per-scenario results (and per-fixture results in
suite mode). An exceeded wall-time or RSS ceiling is a rehearsal failure;
otherwise a noisy result is inconclusive. Failure takes precedence over
inconclusive and missing evidence. Passing rehearsal results still leave
qualification pending, and the command exits nonzero in every case.
In suite mode a wholly absent OS remains pending; a partially supplied or
invalid platform suite fails. A failure takes precedence over pending.

Once an archive directory is created, `collection-status.json` records an
incomplete marker and the current scenario, set, pair and engine. Caught
failures and interruptions record the exception and traceback while retaining
raw evidence; abrupt termination leaves the latest incomplete marker. A
failure before archive creation leaves no archive. These records do not make
an incomplete collection valid qualification evidence.

Provide a clean site tree with `content` and the required layout/assets, two
existing relative edit paths, replacement files, and two built executables:

```sh
python3 scripts/benchmark_release.py --fixture SITE --zig ZIG_BINARY --blood BLOOD_BINARY \
  --leaf content/leaf.md --leaf-bytes LEAF_REPLACEMENT \
  --shared content/includes/shared.md --shared-bytes SHARED_REPLACEMENT \
  --candidate-sha SHA --oracle-revision REV --blood-toolchain VERSION \
  --zig-toolchain VERSION --host-details DETAILS --proof-path PROOF_DIR --archive NEW_DIRECTORY
python3 scripts/benchmark_gate.py --candidate-sha SHA --macos NEW_DIRECTORY
```

The collector copies the fixture into private working directories. It performs
one warm-up and ten alternating pairs for each scenario, initializes separate
incremental state for each edit run, compares complete `dist` directory structures and bytes between engines, and
compares edit output with a clean rebuild of each engine. Output and optional
proof trees, including clean rebuilds, are archived and rechecked byte for byte
by the archive validator. This can use substantial storage.
Every prime, measured and clean process receives only `PATH=/usr/bin:/bin`,
`LC_ALL=C`, `TZ=UTC`, and fresh private `HOME` and `TMPDIR` directories. The
same private paths are reused after clearing between processes; setup and
cleanup are outside timing. The archive records normalized placeholders for
those paths, and suite validation requires the settings on every process.
Ambient variables, including secrets and runtime overrides, are not passed.
Raw process logs remain unmodified. Operating systems or programs may add
their own process-local environment values; these records are not an
attestation of the full execution environment.
Outside timed execution, the collector checks the private input tree after
each successful prime, measured and clean build. It records post-build input
manifests and, on mismatch, the changed paths alongside process logs. `dist`
and `.boris` are treated as output/state; an explicit external proof directory
is also excluded only if it does not overlap fixture input. These checks detect
persistent regular-file changes, not transient writes or filesystem effects
outside the private site. Suite validation requires the post-build manifests.
The archive retains fixture and edit bytes and the optional fixture pin; the
validator checks them against the recorded manifest and digests. Rehearsal
archives made before these fields were added fail validation because they do
not contain this evidence.
The archive contains process stdout/stderr, exit status, commands, timings,
RSS, SHA-256 manifests, input/edit and executable digests, declared toolchains,
and per-scenario statistics. It observes CPU, RAM and kernel where supported,
and screens for observable mismatches, but a matching screen does not verify
host eligibility or isolation. An optional
`--expected-input-manifest` requires the fixture to match a previously pinned
JSON manifest; fixture and executable digests are checked again at the end. A failed or partial run is not a passing archive.
The archive directory must not already exist. Cold refers to a clean output and
state, not a cleared OS cache. Never benchmark an untrusted fixture or executable.

If `--proof-path` is provided, the collector also compares that site-relative
proof directory byte for byte between engines and against clean rebuilds.
`--require-boris-proof` instead selects `dist/_boris/proof` and requires the
six standard files used by the default publication proof output; any additional
files are also compared. This is not a complete inventory for all targets and
options. The evaluator uses
the median of ten paired ratios, inclusive ceilings, and MAD/median > 0.15 as
inconclusive. With `--interactive-retry`, a noisy set prompts for a load
investigation reason and then runs one entire replacement set, retaining both.
Without it, a noisy result remains inconclusive. Any exceeded median is a failure.

## Outstanding before qualification

- Implement exact host, isolation, power and filesystem checks, immutable pinned
  oracle and candidate provenance, effective build flags and environment records.
- Verify fixture provenance and approved edit coverage in qualifying runs;
  the pinned export and deterministic fixture have rehearsal pins and local
  untimed oracle smoke comparisons, not qualifying measurements.
- Establish complete output **and proof** inventories, including any proof
  outputs outside `dist`; a supplied proof path is compared and retained but is
  not yet known to cover every required proof artifact.
- Validate process-tree peak RSS and the absence of renderer subprocesses on both
  platforms. `/usr/bin/time` RSS here has not been established to cover the
  process tree, so it cannot establish compliance.
- Build a qualification-capable release gate validating per-fixture platform
  results and provenance. Rehearsal collection records incomplete and failure
  status, but cannot establish that operator-supplied metadata is authentic.
- Conduct approved qualifying runs on the specified hosts and carry the measured
  candidate SHA into packaging. No result from this harness currently satisfies
  these prerequisites.

## Deterministic fixture and revision checks

`python3 scripts/benchmark_fixture.py SITE EVIDENCE` creates fixture version 1
with seed 33, 1,999 pages and a shared include. Both output paths must be new.
The generated `fixture.json` SHA-256 is
`c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32`.
Use `--expected-fixture EVIDENCE/fixture.json` to pin both input and edit
manifests, `--leaf content/p0001.md --leaf-bytes EVIDENCE/leaf.md` and
`--shared content/includes/shared.md --shared-bytes EVIDENCE/shared.md`.
Untimed local clean, leaf and shared-edit smoke checks matched both compilers;
they do not establish qualification.

Prepare the pinned content, themes and static assets from a clean export of
`b19bccc3b3acb8be20692d6c7c32750affc982be` using:

```sh
python3 scripts/benchmark_pinned_fixture.py EXPORT PINNED_SITE PINNED_EVIDENCE
```

The export is checked against `docs/oracle-corpus.sha256`. Both output paths
must be new and outside the export. The prepared fixture uses
`content/guides/publishing.md` as its leaf and the real
`content/includes/identity.md` shared by multiple pages. Supply its
`fixture.json`, `leaf.md` and `shared.md` to the existing collector as for
the generated fixture. Collect each fixture separately on the same host,
using the same candidate, oracle and binaries. The suite validator expects
the exact pinned fixture and generated fixture pin bytes, not operator labels.

```sh
python3 scripts/benchmark_gate.py --candidate-sha SHA \
  --linux-pinned LINUX_PINNED --linux-generated LINUX_GENERATED \
  --macos-pinned MACOS_PINNED --macos-generated MACOS_GENERATED
```

Suite mode checks both archives and all three scenarios per fixture, their
recorded input manifests, and matching host, toolchain, revision and binary
metadata. Qualification remains pending even when all rehearsal checks pass.
Over-budget results fail and noisy results are inconclusive. Matching
host metadata is not proof of physical host identity or isolation. Existing
single-archive `--linux` and `--macos` validation remains available.
Suite archives require both build records, matching across the two fixtures.
The toolchain fields must match the captured tool `--version` output for Blood
and `version` output for Zig. Blood's required command is
`blood build boris.main --release`. The pinned Zig release HTML smoke and
Pages workflow use `zig build -Doptimize=ReleaseSafe`, required here. The
separate performance regression workflow uses ReleaseFast. The gate checks
record consistency but cannot authenticate execution.
The collector observes the filesystem containing its actual temporary build
directory, outside measured runs. It records filesystem type and, when
observable, network/local and rotational properties without storing the mount
path or disk identifier. Linux uses the longest matching mountinfo entry and
sysfs rotational information; macOS uses `df` and `diskutil` information.
Unknown or ambiguous values remain unverified. The suite recomputes its host
screen from observations and rejects non-APFS macOS, non-ext4 Linux, known
network storage and known rotational storage. Matching observations do not
establish approved host identity, local SSD, isolation or qualification.
For each suite archive, collect with `--require-boris-proof`; this selects
`dist/_boris/proof` and requires all six standard proof files. The suite checks
the retained proof bytes against the corresponding output subtree for every
measured and clean build, including warm-ups. Untimed local builds of both
approved fixtures emitted those six files; this does not establish whether
additional proof artifacts outside `dist` are required for qualification.

Optional `--candidate-repo` and `--oracle-repo` require clean Git worktrees at
the supplied full commit SHAs before and after collection. This verifies
checkout state, not that either binary was built from that checkout, nor its
build flags or toolchain. These limitations keep qualification blocked.

## Rehearsal build provenance

The `benchmark_build.py` command exports a clean Git revision to a
temporary directory and builds there, leaving the checkout untouched. It stores
the source tar, source revision and tree, command and flags, selected environment,
build tool digest, logs and binary. The Blood build runs `blood pkg fetch` in the isolated export
and rejects lockfile changes. An explicit `-o` must match `--artifact`.

```sh
python3 scripts/benchmark_build.py --repo BLOOD_CHECKOUT --revision FULL_SHA \
  --artifact boris --archive BLOOD_BUILD_RECORD -- blood build boris.main --release -o boris
python3 scripts/benchmark_build.py --repo ZIG_CHECKOUT --revision ORACLE_SHA \
  --artifact zig-out/bin/boris --archive ZIG_BUILD_RECORD -- zig build -Doptimize=ReleaseSafe
```

Use both `--candidate-build-record` and `--oracle-build-record` with the
collector, pointing the binaries at the corresponding `artifact` files. Supply
`--candidate-repo` and `--oracle-repo` to compare each saved source export with
the clean checkout. The record is not an attestation: it does not capture all
toolchain dependencies, prove the host or execution history, or prevent an
operator from fabricating an archive. Qualifying provenance remains unimplemented.

## Why RSS is not qualifying

On Linux, [`getrusage(RUSAGE_CHILDREN)`](https://man7.org/linux/man-pages/man2/getrusage.2.html)
reports the maximum of individual children, not the peak for the process tree.
The [cgroup memory controller](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)
accounts categories including file cache and kernel allocations; its peak is not
therefore the requested process-tree RSS. On macOS, the local `getrusage(2)`
manual describes the current process or terminated children and does not
establish a simultaneous tree peak. Apple describes
[`task_info` as measuring a single task](https://developer.apple.com/forums/thread/712940).
Polling process RSS can miss short-lived children or peaks, and summing individual
lifetime maxima can combine peaks from different times. A validated mechanism
covering all descendants and the agreed RSS semantics is still needed on both
platforms. Until then, `/usr/bin/time` is retained only as rehearsal evidence.

## Process-creation experiments

`python3 scripts/benchmark_process_probe.py` runs untimed Darwin canaries under
`/usr/bin/sandbox-exec` with `process-fork` denied. On the local Apple M4
rehearsal machine, fork and `posix_spawn` were denied and a thread succeeded.
The script always reports qualification pending. The canaries do not run or
monitor the benchmark binary and do not prove coverage of every process-creation
path, successful sandbox installation for a future run, or unchanged benchmark
behavior. Chromium notes that Apple does not provide an official SBPL
specification, and `sandbox-exec` is deprecated; neither makes this a supported
qualifying method. [Chromium sandbox design](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/sandbox/mac/seatbelt_sandbox_design.md),
[Apple containerization issue](https://github.com/apple/containerization/issues/737).

On Linux, a seccomp filter could reject process creation before it occurs, but
thread creation and process creation share `clone`, and `clone3` passes its flags
through a pointer. [Kernel seccomp BPF documentation](https://docs.kernel.org/6.11/userspace-api/seccomp_filter.html)
says filters cannot dereference pointers; rejecting `clone3` outright can also
reject thread creation and change or invalidate a run. A correct implementation
would need validated syscall coverage, fail-closed behavior, target-host testing,
and evidence that restrictions do not silently alter either compiler. No Linux
filter is implemented or claimed here. Neither proposed restriction proves a
benchmark can run unchanged with zero descendants, so the single-process RSS
shortcut remains unavailable.

### Reproducing the RSS blocker

`python3 scripts/benchmark_rss_probe.py` runs a synthetic parent and child,
each holding a 128 MiB allocation while the other is alive. It records their
individual `getrusage` maxima and `/usr/bin/time`'s result. On the local M4
rehearsal machine, the parent reported 149,372,928 bytes, the child 146,489,344
bytes, and time reported 149,389,312 bytes. This demonstrates that the reported
number is not the sum of those two individual process maxima. Individual peaks
are not a measured simultaneous aggregate and shared pages complicate summing
RSS; the experiment is evidence against assuming `/usr/bin/time` provides the
requested tree metric, not a substitute for one. The diagnostic always reports
qualification pending and is not a benchmark or qualifying run.

The gate rejects archives supplied under a platform that contradicts the
recorded OS or architecture. These recorded values are not a host attestation.

The owner approved the available Apple M4 Mac with 16 GiB RAM as a substitute
for the proposed M2 host, conditional on the gate being ready and host isolation
being verified. A matching model is only a screening result; it does not prove
the machine is the approved host or that the conditions are met. Linux and all
other protocol requirements remain unchanged. No qualifying run has been made.
