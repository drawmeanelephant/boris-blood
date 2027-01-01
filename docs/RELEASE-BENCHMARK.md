# Release benchmark and qualification

Issue [#33](https://github.com/drawmeanelephant/boris-blood/issues/33) approves
2.00 paired Blood/Zig ceilings for wall time and RSS, independently for cold,
leaf, and shared-include builds. No candidate is qualified by this record.
`benchmark_release.py` collects evidence. `benchmark_gate.py` runs in
rehearsal mode by default. Only `--qualify` can produce a passing release
verdict after review of the complete dual-platform evidence.

## Approved RSS protocol (2026-12-31)

The operator approved Option A for
[#174](https://github.com/drawmeanelephant/boris-blood/issues/174):
`single-process-rss-with-proc-diagnostics`. Measure single-process maximum
RSS with `/usr/bin/time` in timed runs. Collect separate untimed process
diagnostics with `--collect-proc-diagnostics` for both engines and all three
scenarios on both fixtures and platforms. Use `EVFILT_PROC` on macOS arm64
and `ptrace` on Linux x86-64. Missing, invalid or child-positive evidence
blocks qualification. Do not report simultaneous process-tree peak RSS.

Approval covers the method, not a particular run. After reviewing the four
archives, the operator must set `rss_protocol.method` to the identifier above
and `rss_protocol.approved` to `true` in the candidate's attestation.
The draft remains unsigned. Earlier rehearsals do not become qualifying runs.

## Collect rehearsal evidence

Run `python3 -B scripts/release_preflight.py benchmark` on each host before
building the candidate. Use the same account, CPU allocation and `TMPDIR`
as the collector. The command checks the actual temporary filesystem and
reports power, CPU and memory observations without running a benchmark.
Exit `1` means an observed condition blocks qualification. Exit `0` means
`unverified`, not approved. The collector repeats the screen at run time.

Use one host per platform for both engines and both fixtures. Record the
actual CPU, memory, storage and power observations. The release comparison
does not prescribe a CPU model, core count, RAM size, filesystem or disk
type. This supersedes the hardware prerequisites in historical rehearsals
below. Review competing workloads and confirm the host used for each suite;
matching metadata alone cannot identify a machine.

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
qualification pending, and rehearsal mode exits nonzero in every case.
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

- Verify both engines ran on the same host across both fixtures per platform.
  Check the build provenance and recorded conditions before accepting the run.
- Verify fixture provenance and approved edit coverage in qualifying runs;
  the pinned export and deterministic fixture have rehearsal pins and local
  untimed oracle smoke comparisons, not qualifying measurements.
- Confirm the six-file proof inventory, verify clean no-Zig operation and
  review the required process diagnostics for the measured binaries.
- Attest to the exact archives and run `benchmark_gate.py --qualify`.
  Archive hashes do not establish the operator's identity.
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
metadata. It also requires each recorded prime, measured and clean process
(including warm-ups) to match the expected compiler command (`--incremental`
omitted for `cold` and present for `leaf`/`shared`) and to report valid
positive wall time within the timeout and integer peak RSS. Qualification
remains pending even when all rehearsal checks pass.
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
The gate compares the full observed host record and host description across
both fixtures. Different observations invalidate the suite, even if both
hosts would pass preflight separately.
The collector also observes host power settings before and after collection,
outside measured runs, without storing battery percentages or device
identifiers: macOS reads `pmset -g batt` (AC vs. battery) and `pmset -g`
(`lowpowermode`); Linux reads `/sys/class/power_supply` and allocated CPU
`cpufreq/scaling_governor` values. A change between start and end fails
collection. The screen rejects battery power, Low Power Mode, mixed
governors and malformed observations. Unknown power settings remain
unverified. A uniform Linux governor need not be named `performance`.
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

## Why the approved metric is not process-tree RSS

On Linux, [`getrusage(RUSAGE_CHILDREN)`](https://man7.org/linux/man-pages/man2/getrusage.2.html)
reports the maximum of individual children, not the peak for the process tree.
The [cgroup memory controller](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)
accounts categories including file cache and kernel allocations; its peak is not
therefore the requested process-tree RSS. On macOS, the local `getrusage(2)`
manual describes the current process or terminated children and does not
establish a simultaneous tree peak. Apple describes
[`task_info` as measuring a single task](https://developer.apple.com/forums/thread/712940).
Polling process RSS can miss short-lived children or peaks, and summing individual
lifetime maxima can combine peaks from different times. The separate
diagnostics cannot prove that every timed invocation behaved identically.
The operator accepted this limitation for the single-process metric.

## Darwin process-event diagnostic

`scripts/benchmark_darwin_proc.c` is an independent, untimed diagnostic. It
starts one command suspended in a new process group, registers Darwin
`EVFILT_PROC` fork/exec/exit notifications, resumes it, and emits one JSON
record. The collector runs it outside timed measurements and the gate checks
the archived record. `observed-no-child` means only that this invocation
produced no fork or exec notification. Notification losslessness is unverified.

On macOS, build and run it with an absolute executable path. Arguments after
the executable are passed through to that process:

```sh
cc -Wall -Wextra -Werror scripts/benchmark_darwin_proc.c -o /tmp/benchmark-darwin-proc
/tmp/benchmark-darwin-proc 30 0 -- /absolute/path/to/compiler --version
```

The JSON records the exact argument vector, raw event flags, system and kernel
strings, exit status, `wait4` max RSS (bytes on Darwin), whether the leader was
reaped, setup time from just before `posix_spawn` through event registration
and resume, and time
from just before `posix_spawn` through the exit event. The optional delay
allows events to accumulate before reading and is capped at 1000 ms. A fork or
exec event, abnormal/missing exit, setup/event error, or timeout is rejected.
Rejected live children receive SIGKILL by process group and PID; cleanup
drains for a bounded interval and then makes bounded `wait4` attempts for the
leader. `cleanup_attempted`, `group_kill_errno`, `cleanup_seconds`, and
`reaped` expose the result. Descendants cannot be reaped by this process after
they are reparented, but process-group termination is attempted. The JSON is
diagnostic output, not a complete process-tree accounting protocol.

Run the no-dependency regression tests on macOS with:

```sh
python3 -B -m unittest tests/benchmark/test_darwin_proc.py
```

They cover a thread-only command, short fork and `posix_spawn` commands with a
delayed event read, an exec command, a process-group cleanup case and a
timeout. The thread-only case is explicitly inconclusive; it is not asserted
as proof that a compiler is single-process. Other operating systems skip these
Darwin-specific tests.

For an untimed smoke run of both built compiler executables against the pinned
fixture, first prepare it using the pinned oracle export and make separate
pristine copies so one compiler's generated files cannot affect the other:

```sh
python3 scripts/benchmark_pinned_fixture.py /path/to/zig-export /tmp/pinned-site /tmp/pinned-evidence
cp -R /tmp/pinned-site /tmp/pinned-blood-site
cp -R /tmp/pinned-site /tmp/pinned-zig-site
cc -Wall -Wextra -Werror scripts/benchmark_darwin_proc.c -o /tmp/benchmark-darwin-proc
cd /tmp/pinned-blood-site
/tmp/benchmark-darwin-proc 120 0 -- /absolute/path/to/blood-binary build --quiet --input content --html-dir dist
cd /tmp/pinned-zig-site
/tmp/benchmark-darwin-proc 120 0 -- /absolute/path/to/zig-binary build --quiet --input content --html-dir dist
```

Use the release compiler binaries corresponding to the pinned revisions. The
JSON records the exact command line; retain each record with the executable
digest alongside it. A build that exits without observed fork/exec remains only
an inconclusive diagnostic;
the collector, approved protocol, qualification and release status are
unchanged. The smoke commands are manual and do not create benchmark archives.

## Linux process-event diagnostic

`scripts/benchmark_linux_proc.c` is the standalone, untimed Linux counterpart
to `scripts/benchmark_darwin_proc.c`. It starts one command in a new process
group using `fork` + `setpgid(0, 0)` + `PTRACE_TRACEME` before `execv`, so the
target stops synchronously on its initial `execv` before executing any
user-space instruction. At that stop, the diagnostic installs
`PTRACE_O_TRACEFORK`, `PTRACE_O_TRACEVFORK`, `PTRACE_O_TRACECLONE`,
`PTRACE_O_TRACEEXEC`, `PTRACE_O_TRACEEXIT`, and `PTRACE_O_EXITKILL`, resumes
the target, and emits one JSON record in the same shape as the Darwin
diagnostic. The collector runs it outside timed measurements. The gate checks
the archived record, not a standalone invocation.

On Linux, build and run it with an absolute executable path. Arguments after
the executable are passed through to that process:

```sh
cc -Wall -Wextra -Werror scripts/benchmark_linux_proc.c -o /tmp/benchmark-linux-proc
/tmp/benchmark-linux-proc 30 0 -- /absolute/path/to/compiler --version
```

The JSON records the exact argument vector, raw `1 << PTRACE_EVENT_*` event
flags, system and kernel strings, exit status, `wait4` max RSS converted from
Linux `ru_maxrss` KiB to `maxrss_bytes` (`ru_maxrss * 1024`), whether the
leader was reaped, setup time from just before `fork` through option
registration and resume, and elapsed time through the leader's exit.
`PTRACE_EVENT_CLONE` checks `/proc/<tid>/status` (`Tgid`) to distinguish
in-process threads (`Tgid == pid`, allowed and kept traced so a worker thread's
`fork`/`exec` is still caught) from new processes (`Tgid != pid`, rejected);
missing or unreadable `/proc` metadata fails closed. A fork, vfork, new-process
clone, exec, abnormal/missing exit, setup/event error, or timeout is rejected.
Rejected live children receive `SIGKILL` by process group (`-pid`) and PID,
with bounded `wait4(-1, ..., WNOHANG | __WALL)` draining and reaping.

Run the no-dependency regression tests on Linux with:

```sh
python3 -B -m unittest tests/benchmark/test_linux_proc.py
```

They mirror `tests/benchmark/test_darwin_proc.py`: thread-only (inconclusive),
short `fork` and `posix_spawn` with delayed event reads, `exec`, abnormal exit,
non-UTF-8 command escaping, process-group cleanup, and timeout. Non-Linux hosts
skip these tests.

What this Linux diagnostic cannot prove:

- It is an intrusive `ptrace` observer that stops the tracee on signals, thread
  creation, and traced events and sets `TracerPid` in `/proc/self/status`; it
  cannot be run during timed benchmark measurements and cannot prove that an
  untraced qualifying run behaves identically.
- `observed-no-child` means only that this single invocation did not produce a
  traced process-creation or `execve` event; qualification remains `pending`.
- `wait4` `ru_maxrss` reports only the reaped leader's peak RSS (or the max of
  individual waited children), not a simultaneous process-tree peak. Use the
  timed `/usr/bin/time` result for the approved RSS metric.
- `PTRACE_TRACEME` requires an environment that permits tracing direct children
  (blocked under `kernel.yama.ptrace_scope >= 2` or restrictive seccomp/container
  policies); it fails closed rather than bypassing restrictions.
- Descendants that escape the process group before `SIGKILL` (for example via
  `setsid`) or are reparented cannot be guaranteed to be killed or reaped by
  this process.

### Collector and gate integration (`--collect-proc-diagnostics`)

`benchmark_release.py --collect-proc-diagnostics` compiles the host platform's
diagnostic (`scripts/benchmark_darwin_proc.c` on macOS,
`scripts/benchmark_linux_proc.c` on Linux) outside timed execution and runs one
untimed diagnostic invocation per scenario (`cold`, `leaf`, `shared`) and
engine (`zig`, `blood`) under the same sanitized runtime environment. Raw JSON
records are archived under `process-diagnostics/<scenario>/<engine>.json` with
their SHA-256 digests and the C source SHA-256 recorded in `metadata.json`.
Any fork, vfork, new-process clone, exec, abnormal exit, or timeout retains the
raw JSON record and fails collection.

`benchmark_gate.py` validates archived process-event diagnostics fail-closed
whenever `metadata.json` marks `process_diagnostics: true` (checking source
and record SHA-256 digests, schema, `diagnostic == "observed-no-child"`,
exact compiler command, host OS, exit status, and reaping). Passing
`--require-proc-diagnostics` to `benchmark_gate.py` rejects archives that do
not include validated process-event diagnostics; in suite mode, both fixtures
must agree on `process_diagnostics` and `process_diagnostics_source_sha256`.
Because these runs remain untimed diagnostics whose notification losslessness
(Darwin) and untraced-run equivalence (Linux `ptrace`) are unverified,
`qualification` remains `pending` and the gate still exits nonzero.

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

## Suite-mode rehearsal record (2026-12-30, macOS arm64)

A full end-to-end suite-mode rehearsal was executed on the local Apple M4
rehearsal workstation on 2026-12-30 using `benchmark_build.py`,
`benchmark_pinned_fixture.py`, `benchmark_fixture.py`, `benchmark_release.py`,
and `benchmark_gate.py`. Nothing was tuned to make the gate pass.

### Rehearsal inputs and provenance

- **Candidate (Blood)**: `0023cfcdca8f5589de763e39d5acf14372908ef3`
  - Toolchain: `blood 0.0.28 (#43475fb3, store vintage #b6a0044a)`
  - Build command: `blood build boris.main --release -o boris`
  - Artifact SHA-256: `acf6e48f5dd0a6f7c962b5e84dde8ce9e7efd704bfa9927294f057d7e97b60c3`
- **Oracle (Zig)**: `b19bccc3b3acb8be20692d6c7c32750affc982be` (clean local clone)
  - Toolchain: `0.17.1`
  - Build command: `zig build -Doptimize=ReleaseSafe`
  - Artifact SHA-256: `687bbdf83dd79bf54a9d385dcfbc4763797829eef0f064c491cf706afdde7b1a`
- **Fixture pins** (both matched `TRUSTED_FIXTURE_PINS` in `benchmark_gate.py`):
  - `pinned`: `90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194`
  - `generated`: `c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32`
- **Observed host** (`metadata.json` `observed_host`, identical across both archives):
  - `Darwin` `27.4.0`, `arm64`, `Apple M4`, `17179869184` bytes RAM (16 GiB), `10` physical cores
  - `build_filesystem`: `apfs`, `local: true`, `rotational: false`
  - `power`: `power_source: "ac"`, `low_power_mode: false`, `cpu_governors: null`
- **Operational note**: Invoking `python3 scripts/benchmark_build.py` without
  `-B` writes `scripts/__pycache__/*.pyc` inside the candidate checkout, which
  is not in `.gitignore` and causes `clean_revision` to reject the checkout as
  dirty. All rehearsal commands were run with `python3 -B` after removing
  `scripts/__pycache__`.
- **Parity and archive integrity**: Both `macos-pinned` (236 MiB) and
  `macos-generated` (2.5 GiB) completed all warm-ups, ten alternating pairs,
  clean rebuilds, post-build input checks, and `--require-boris-proof` checks
  with zero output or proof mismatches, and passed `benchmark_gate.py` suite
  validation without exposing any gate bugs.

### Gate verdict and exit code

```sh
python3 -B scripts/benchmark_gate.py \
  --candidate-sha 0023cfcdca8f5589de763e39d5acf14372908ef3 \
  --macos-pinned /tmp/boris-rehearsal-33/archives/macos-pinned \
  --macos-generated /tmp/boris-rehearsal-33/archives/macos-generated
```

- **Exit code**: `1`
- **Top-level verdict**: `fail` (`qualification: "pending"`)
- **`macos-arm64` platform verdict**: `fail` (`reason: "rehearsal cannot qualify"`)
- **`linux-x86_64` platform verdict**: `pending` (`reason: "missing platform suite"`)

### Per-fixture scenario results (`macos-arm64`)

| Fixture | Scenario | Verdict | Blood wall median | Zig wall median | Wall ratio (<= 2.00) | Wall relMAD (<= 0.15) | Blood RSS median | Zig RSS median | RSS ratio (<= 2.00) | RSS relMAD (<= 0.15) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pinned` | `cold` | `fail` | `0.1406 s` | `0.0418 s` | `3.311x` | `0.0171` | `11.39 MiB` | `8.78 MiB` | `1.297x` | `0.0000` |
| `pinned` | `leaf` | `fail` | `0.1804 s` | `0.0357 s` | `5.071x` | `0.0114` | `12.95 MiB` | `8.59 MiB` | `1.507x` | `0.0006` |
| `pinned` | `shared` | `fail` | `0.1780 s` | `0.0387 s` | `4.575x` | `0.0116` | `12.62 MiB` | `8.44 MiB` | `1.495x` | `0.0006` |
| `generated` | `cold` | `fail` | `1.5779 s` | `0.3359 s` | `4.711x` | `0.0220` | `28.45 MiB` | `30.27 MiB` | `0.940x` | `0.0003` |
| `generated` | `leaf` | `fail` | `2.7215 s` | `0.2039 s` | `13.327x` | `0.0175` | `36.16 MiB` | `30.31 MiB` | `1.193x` | `0.0000` |
| `generated` | `shared` | `fail` | `1.8717 s` | `0.5563 s` | `3.364x` | `0.0163` | `33.41 MiB` | `32.64 MiB` | `1.023x` | `0.0028` |

### Recorded rejection, inconclusive, and pending reasons

- **Rejections (`fail`)**:
  - All six `macos-arm64` fixture/scenario wall-time median ratios exceeded the
    `2.00` ceiling (`3.311x` to `13.327x`; notably `generated`/`leaf`
    incremental builds regressed slower than `generated`/`cold` in Blood:
    `2.7215 s` vs `1.5779 s`).
- **Inconclusive (`inconclusive`)**:
  - None. Every scenario had `relative_mad <= 0.0220` (well below the `0.15`
    noise threshold), so no retry set was required.
- **Pending / unverified (`pending` / `unverified`)**:
  - `linux-x86_64`: `pending` — `"missing platform suite"`.
  - `macos-arm64`: `reason: "rehearsal cannot qualify"`; `host_screen.status: "unverified"` (`reasons: []`), with unverified items:
    - `specific approved host identity`
    - `dedicated host and core allocation`
    - `installed RAM where not observable`
    - `filesystem and local SSD`
    - `power settings and competing workload`
  - Top-level `qualification: "pending"` and unconditional nonzero exit (`1`).

### Unmet qualification prerequisites

1. **Wall-time budget compliance**: Blood must meet the `<= 2.00x` paired
   Blood/Zig wall-time ceiling across all three scenarios (`cold`, `leaf`,
   `shared`) on both approved fixtures; all six failed in this rehearsal.
2. **Paired same-hardware Linux `x86_64` suite**: No Linux suite was collected.
   Qualification requires paired same-hardware runs for both fixtures on the
   approved 4-physical-core Intel Xeon `x86_64` host with `ext4` local SSD, AC
   power, and `performance` CPU scaling governors.
3. **Approved dedicated host isolation and clean no-Zig verification**: This
   rehearsal ran on a local developer workstation with interactive/background
   activity and both toolchains installed; physical host identity, dedicated
   isolation, thermal/turbo stability, and clean no-Zig runtime/packaging
   verification remain unmet.
4. **Process-tree peak RSS and subprocess absence**: `/usr/bin/time -l` reports
   only single-process maximum RSS, not simultaneous process-tree peak RSS, and
   does not establish absence of renderer subprocesses during timed runs on
   either platform.
5. **Complete proof inventory**: `--require-boris-proof` checked the six
   standard files in `dist/_boris/proof`, but whether additional proof outputs
   outside `dist` are required for qualification is not yet established.
6. **Immutable provenance and qualification-capable release gate**: The current
   build records and gate validate rehearsal consistency only; they cannot
   cryptographically attest build inputs, host identity, or execution history,
   nor carry a qualified candidate SHA into release packaging.

## Suite-mode rehearsal record (2026-12-30, macOS arm64, post-PR #171)

A follow-up full 10-pair suite-mode rehearsal was executed on the same local
Apple M4 rehearsal workstation on 2026-12-30 after PR #171 (wall-time fixes for
#170 / #33) merged on `main`, using `benchmark_build.py`,
`benchmark_pinned_fixture.py`, `benchmark_fixture.py`, `benchmark_release.py`
(`--require-boris-proof`), and `benchmark_gate.py`. No qualification is claimed.

### Rehearsal inputs and provenance

- **Candidate (Blood)**: `035b35272004138b82ebb423ce9e7bea345e73ac`
  - Toolchain: `blood 0.0.28 (#43475fb3, store vintage #b6a0044a)`
  - Build command: `blood build boris.main --release -o boris`
  - Artifact SHA-256: `0ad13393bf6a3e51d55d0e294bdaec3b018245bb6a573abed81be1b40bf4147c`
- **Oracle (Zig)**: `b19bccc3b3acb8be20692d6c7c32750affc982be` (clean local clone)
  - Toolchain: `0.17.1`
  - Build command: `zig build -Doptimize=ReleaseSafe`
  - Artifact SHA-256: `370d91a8c575f61fdfb613c22f290020b9b6413b1380c87cab16df4a04892289`
- **Fixture pins** (both matched `TRUSTED_FIXTURE_PINS` in `benchmark_gate.py`):
  - `pinned`: `90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194`
  - `generated`: `c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32`
- **Observed host** (`metadata.json` `observed_host`, identical across both archives):
  - `Darwin` `27.4.0`, `arm64`, `Apple M4`, `17179869184` bytes RAM (16 GiB), `10` physical cores
  - `build_filesystem`: `apfs`, `local: true`, `rotational: false`
  - `power`: `power_source: "ac"`, `low_power_mode: false`, `cpu_governors: null`
  - Pre-run load average (`uptime`): `3.20 2.64 2.43` (10 cores; alternating pairs)
- **Parity and archive integrity**: Both `macos-pinned` (236 MiB) and
  `macos-generated` (2.5 GiB) completed all warm-ups, ten alternating pairs,
  clean rebuilds, post-build input checks, and `--require-boris-proof` checks
  with 100% `dist/` and `dist/_boris/proof` byte parity, and passed
  `benchmark_gate.py` suite validation with zero archive or parity errors.

### Gate verdict and exit code

```sh
python3 -B scripts/benchmark_gate.py \
  --candidate-sha 035b35272004138b82ebb423ce9e7bea345e73ac \
  --macos-pinned /tmp/boris-rehearsal-33-pr171/archives/macos-pinned \
  --macos-generated /tmp/boris-rehearsal-33-pr171/archives/macos-generated
```

- **Exit code**: `1` (fail-closed rehearsal gate)
- **Top-level verdict**: `pending` (`qualification: "pending"`)
- **`macos-arm64` platform verdict**: `pending` (`reason: "rehearsal cannot qualify"`)
- **`linux-x86_64` platform verdict**: `pending` (`reason: "missing platform suite"`)

### Per-fixture scenario results (`macos-arm64`)

| Fixture | Scenario | Verdict | Blood wall median | Zig wall median | Wall ratio (<= 2.00) | Wall relMAD (<= 0.15) | Blood RSS median | Zig RSS median | RSS ratio (<= 2.00) | RSS relMAD (<= 0.15) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pinned` | `cold` | `pass` | `0.0341 s` | `0.0411 s` | `0.823x` | `0.0082` | `11.42 MiB` | `8.77 MiB` | `1.303x` | `0.0000` |
| `pinned` | `leaf` | `pass` | `0.0323 s` | `0.0352 s` | `0.914x` | `0.0188` | `12.86 MiB` | `8.58 MiB` | `1.499x` | `0.0006` |
| `pinned` | `shared` | `pass` | `0.0351 s` | `0.0391 s` | `0.903x` | `0.0046` | `12.48 MiB` | `8.42 MiB` | `1.482x` | `0.0000` |
| `generated` | `cold` | `pass` | `0.3601 s` | `0.3268 s` | `1.099x` | `0.0100` | `28.47 MiB` | `30.25 MiB` | `0.941x` | `0.0000` |
| `generated` | `leaf` | `pass` | `0.1579 s` | `0.2049 s` | `0.772x` | `0.0062` | `35.92 MiB` | `30.30 MiB` | `1.186x` | `0.0000` |
| `generated` | `shared` | `pass` | `0.5934 s` | `0.5534 s` | `1.076x` | `0.0141` | `33.32 MiB` | `32.62 MiB` | `1.021x` | `0.0002` |

### Recorded rejection, inconclusive, and pending reasons

- **Rejections (`fail`)**:
  - None. All six `macos-arm64` wall-time median ratios (`0.772x` to `1.099x`)
    and all six RSS median ratios (`0.941x` to `1.499x`) passed the `<= 2.00x`
    ceiling.
- **Inconclusive (`inconclusive`)**:
  - None. Every scenario had wall `relative_mad <= 0.0188` and RSS
    `relative_mad <= 0.0006` (well below the `0.15` noise threshold), with zero
    retry sets required.
- **Pending / unverified (`pending` / `unverified`)**:
  - `linux-x86_64`: `pending` — `"missing platform suite"`.
  - `macos-arm64`: `reason: "rehearsal cannot qualify"`; `host_screen.status: "unverified"` (`reasons: []`), with unverified items:
    - `specific approved host identity`
    - `dedicated host and core allocation`
    - `installed RAM where not observable`
    - `filesystem and local SSD`
    - `power settings and competing workload`
  - Top-level `qualification: "pending"` and unconditional nonzero exit (`1`).

### Unmet qualification prerequisites

No qualification is claimed by this rehearsal. Remaining blockers before #33
can qualify:

1. **Paired same-hardware Linux `x86_64` suite**: Both approved fixtures on the
   approved 4-physical-core Intel Xeon `x86_64` host (`ext4` local SSD, AC
   power, `performance` CPU scaling governors).
2. **Approved dedicated host isolation and clean no-Zig verification**: Physical
   host identity, dedicated isolation, thermal/turbo stability, and clean no-Zig
   runtime/packaging verification remain unverified.
3. **Process-tree peak RSS and subprocess absence**: `/usr/bin/time -l` reports
   single-process maximum RSS only, not simultaneous process-tree peak RSS, and
   does not establish absence of renderer subprocesses on either platform.
4. **Complete proof inventory**: Confirming whether additional proof outputs
   outside `dist` are required for qualification.
5. **Immutable provenance and qualification-capable release gate**: Attesting
   build inputs, host identity, and execution history, and carrying the measured
   candidate SHA into release packaging.

## Proof inventory audit (#175)

Source inspection of both the Blood compiler (`packages/cli/compiler_cli.blood`
and `packages/cli/proof.blood`) and the pinned Zig oracle
(`b19bccc3b3acb8be20692d6c7c32750affc982be`, `src/artifact_inventory.zig`)
confirms that `boris build --quiet --input content --html-dir dist` (with or
without `--incremental`) emits exactly six publication proof files, all inside
`dist/_boris/proof/`:

- `artifacts.json`
- `checks.json`
- `claims.json`
- `touches.json`
- `proof-pack.json`
- `index.html`

No proof artifacts are written outside `dist/`. Incremental builds also stage
internal cache state under `dist/.boris-cache/`, which is already covered by
the full `dist/` byte-for-byte tree comparison, and `benchmark_release.py`
verifies via `post-input-manifest.json` after every stage (`prime`, `measured`,
`clean`) that no files outside `dist` and `.boris` are created or modified.
Operator sign-off on this inventory is recorded in the qualification
attestation (`proof_inventory.complete: true`).

## Qualification-mode release gate (#176)

By default, `scripts/benchmark_gate.py` remains strictly fail-closed in
rehearsal mode (`qualification: "pending"`, exit code `1`).

Once dual-platform suites (`linux-x86_64` and `macos-arm64`), both approved
fixtures (`pinned` and `generated`), and validated untimed process-event
diagnostics (`--collect-proc-diagnostics`) are available, an operator can
generate an unsigned attestation template pre-populated with the verified
`candidate_sha`, `oracle_revision`, `observed_host_sha256`, binary digests,
and a `suite_sha256` for each platform:

```sh
python3 -B scripts/benchmark_gate.py \
  --candidate-sha FULL_40_HEX_SHA \
  --linux-pinned LINUX_PINNED --linux-generated LINUX_GENERATED \
  --macos-pinned MACOS_PINNED --macos-generated MACOS_GENERATED \
  --draft-attestation ATTESTATION-DRAFT.json
```

Keep drafts, attestations, verdicts and redirected logs outside the four
fixture archives. The gate hashes each archive's regular-file manifest
(relative paths, byte counts and SHA-256 digests), then hashes the map from
`pinned` and `generated` to those manifest digests using canonical JSON.
Moving an archive preserves `suite_sha256`. Changing even one captured log
requires a new draft and review. Regenerate drafts that lack `suite_sha256`.
These hashes bind the reviewed files, not the identity of the approver.

All operator sign-off fields in the draft default to `false` or `""`, so an
unreviewed draft fails `--qualify` closed until the operator explicitly
verifies and completes it. Once signed off, run the qualification gate:

```sh
python3 -B scripts/benchmark_gate.py \
  --candidate-sha FULL_40_HEX_SHA \
  --linux-pinned LINUX_PINNED --linux-generated LINUX_GENERATED \
  --macos-pinned MACOS_PINNED --macos-generated MACOS_GENERATED \
  --qualify --attestation ATTESTATION.json --emit-verdict VERDICT.json
```

`--qualify` fails closed (exit code `1`, `qualification: "rejected"`, and no
verdict file written) unless all of the following hold:

- Both `linux-x86_64` and `macos-arm64` suites are supplied and valid, with
  both approved fixtures (`pinned`, `generated`) and all three scenarios
  (`cold`, `leaf`, `shared`) passing `<= 2.00x` wall time and RSS with
  `relMAD <= 0.15` and zero `ineligible` host-screen reasons.
- Process-event diagnostics (`process_diagnostics: true`) are validated on
  every archive (`require_proc_diagnostics=True`).
- The collector records single-process RSS from `/usr/bin/time`. Only
  `single-process-rss-with-proc-diagnostics` can match this evidence, and
  the operator must confirm its use for the reviewed archives. The gate rejects
  `process-tree-rss` because the collector does not measure it.
- The attestation JSON binds to the exact `candidate_sha`, `PINNED_ORACLE`,
  and each platform's `suite_sha256`, `observed_host_sha256`, `blood_binary_sha256`, and
  `zig_binary_sha256`. For each platform, record the host ID, confirm
  `same_host_verified` for both engines and fixtures and confirm
  `clean_no_zig_verified` on a separate clean installation. Regenerate old
  drafts. Complete proof inventory and RSS method approval remain mandatory.

On pass (exit code `0`), `--emit-verdict` writes a self-verifying
`boris-benchmark-qualification-verdict` JSON artifact carrying `candidate_sha`,
`oracle_revision`, per-platform suite and binary digests, scenario ratios, and a
canonical `payload_sha256`. Release packaging can bind and verify this artifact
via `scripts/package_rehearsal.py --qualification-verdict VERDICT.json` and
`scripts/verify_package.py ... --qualification-verdict VERDICT.json`.

Regression coverage in `tests/benchmark/test_qualification_gate.py` verifies
that default rehearsal mode stays fail-closed, valid dual-platform suites with
attestation pass and emit a verifiable verdict, deliberately over-budget
candidates (`> 2.00x` wall time or RSS) fail with exit code `1` and emit no
verdict, and missing platforms, noisy sets, ineligible hosts, or mismatched
attestations/verdicts are rejected.

## Real-binary macOS `arm64` process-event diagnostics validation (2026-12-31, `#174`)

After PR #177 (`ecfa63b`) and PR #180 (`f11b42a`) merged, a real-binary paired
`pinned` rehearsal was executed on the local Apple M4 16 GiB macOS `arm64` host
with `--require-boris-proof --collect-proc-diagnostics` against Blood `f11b42a9`
(`blood 0.0.28`, `blood build boris.main --release -o boris`) and pinned Zig
`b19bccc3` (`0.17.1`, `zig build -Doptimize=ReleaseSafe`):

- **Process-event diagnostics (`scripts/benchmark_darwin_proc.c`, `EVFILT_PROC`)**:
  All 6 untimed scenario/engine runs (`cold`, `leaf`, `shared` × `blood`, `zig`)
  completed with `diagnostic: "observed-no-child"`, `exit_observed: true`,
  `reaped: true`, and `wait_status: 0` (zero `fork`/`vfork`/`exec` events
  observed).
- **Paired ratios (`pinned`, 10 pairs, 100% output and proof parity)**:
  - `cold`: wall `0.827x` (`relMAD 0.0144`), RSS `1.301x` (`relMAD 0.0000`)
  - `leaf`: wall `0.913x` (`relMAD 0.0124`), RSS `1.496x` (`relMAD 0.0000`)
  - `shared`: wall `0.900x` (`relMAD 0.0244`), RSS `1.481x` (`relMAD 0.0006`)
- **Gate validation**: `scripts/benchmark_gate.py --candidate-sha f11b42a9bd7a6ea5fd4cf558b799e84416425e15 --macos ... --require-proc-diagnostics`
  validated all 6 diagnostic records and all 3 scenarios while remaining
  fail-closed (`verdict: "pending"`, `qualification: "pending"`, exit `1`).
  This rehearsal preceded the Option A decision and remains non-qualifying.

## Suite-mode rehearsal record (2026-12-31, Linux x86-64, candidate 9dcbf24)

A full 10-pair suite-mode rehearsal was executed on the available Factory remote
host against the same candidate as the macOS record below, using clean Git
export build records, both approved fixtures, `benchmark_release.py`
`--require-boris-proof --collect-proc-diagnostics`, and `benchmark_gate.py`.
Both fixture pins matched `TRUSTED_FIXTURE_PINS`. One warm-up and ten alternating
pairs were collected per scenario, with no retry or selective outlier removal.
No qualification is claimed.

### Inputs and provenance

- **Candidate (Blood)**: `9dcbf2401cec49285ef7c791cfe5ec4c13bac67c`
  - Toolchain: `blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)`, `blood build boris.main --release -o boris`
  - Artifact SHA-256: `e57909ca6378ddb74ba67c386480a581a2f5ae736b238559b8be99a167313494`
  - Merge commit `349a9816b5d29332034121a4c82e7072d53bc26b` has the identical full Git tree.
- **Oracle (Zig)**: `b19bccc3b3acb8be20692d6c7c32750affc982be`
  - Toolchain: `0.17.1`, `zig build -Doptimize=ReleaseSafe`
  - Artifact SHA-256: `c3af29592b3005a78d22ec981f1602ed4de68dc2c35414ad5c243005d2f7ae62`
- **Observed host**: `blood`, Factory KVM guest, Ubuntu 24.04.5 LTS, Linux
  6.1.190+ x86-64, Intel Xeon with 4 logical vCPUs on 2 physical cores, 7.77 GiB
  RAM, and ext4 on rotational virtio storage. AC power and CPU governor were
  unobservable. Load was 0.08, 0.04, 0.13 before collection and 0.96, 0.89, 0.55
  at the final recording. This is a non-approved substitute host.
- **Evidence**: [issue #173 comment](https://github.com/drawmeanelephant/boris-blood/issues/173#issuecomment-8260116998)
  contains the complete environment and provenance. Raw archives are retained on
  `blood` under `/home/factory-user/blood-linux-20261231.QHs0PGw9/archives/` as
  `linux-9dcbf24-pinned` and `linux-9dcbf24-generated`.

### Per-fixture scenario results (`linux-x86_64`)

| Fixture | Scenario | Verdict | Blood wall median | Zig wall median | Wall ratio (<= 2.00) | Wall relMAD (<= 0.15) | Blood RSS median | Zig RSS median | RSS ratio (<= 2.00) | RSS relMAD (<= 0.15) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pinned` | `cold` | `pass` | 0.054414 s | 0.104287 s | 0.538740x | 0.107176 | 10.166 MiB | 10.504 MiB | 0.968012x | 0.002107 |
| `pinned` | `leaf` | `pass` | 0.047692 s | 0.077252 s | 0.611518x | 0.022066 | 11.445 MiB | 9.949 MiB | 1.150373x | 0.002074 |
| `pinned` | `shared` | `pass` | 0.050742 s | 0.087513 s | 0.575334x | 0.066799 | 11.109 MiB | 10.043 MiB | 1.106226x | 0.005061 |
| `generated` | `cold` | `pass` | 0.189487 s | 0.448814 s | 0.420684x | 0.060951 | 26.527 MiB | 35.785 MiB | 0.741254x | 0.001380 |
| `generated` | `leaf` | `pass` | 0.188728 s | 0.299677 s | 0.638250x | 0.064716 | 29.105 MiB | 32.391 MiB | 0.898577x | 0.000463 |
| `generated` | `shared` | `pass` | 0.365699 s | 0.630927 s | 0.561569x | 0.093559 | 28.367 MiB | 36.752 MiB | 0.771855x | 0.002065 |

All six wall-time ratios (0.420684x–0.638250x) and RSS ratios
(0.741254x–1.150373x) pass the 2.00x ceilings. Maximum wall relMAD was 0.107176
and maximum RSS relMAD was 0.005061, below the 0.15 limit.

### Gate verdict and parity

- The gate exited 1 as expected: top-level `fail`, `qualification: "pending"`.
  Both archives were accepted and all six scenario verdicts were `pass`.
- Full `dist/` and `dist/_boris/proof/` parity passed, including clean rebuilds.
  All 12 untimed Linux process diagnostics reported `observed-no-child`.
- Linux `host_screen.status` was `ineligible` with reasons `Linux allocation is
  not four physical cores` and `build storage is rotational`.
- macOS arm64 was `pending`, `missing platform suite` in this Linux-only gate
  invocation. The macOS record below is separate; its raw archives were not
  available for independent reproduction here.

This records candidate `9dcbf24` only. It is not a qualification result for
subsequent main revisions and does not close
[issue #173](https://github.com/drawmeanelephant/boris-blood/issues/173) or
[issue #33](https://github.com/drawmeanelephant/boris-blood/issues/33).

## Suite-mode rehearsal record (2026-12-31, macOS arm64, candidate 9dcbf24 / PR #182)

A full 10-pair suite-mode rehearsal was executed on the same local Apple M4
rehearsal workstation against candidate
`9dcbf2401cec49285ef7c791cfe5ec4c13bac67c` (the `perf/profile-hotspots` commit
merged by PR #182; the merge commit `349a981` tree is identical for
`packages/`, `scripts/` and `tests/benchmark/`, verified by empty diff), using
`benchmark_build.py` provenance records, both approved fixtures,
`benchmark_release.py --require-boris-proof --collect-proc-diagnostics`, and
`benchmark_gate.py` in rehearsal mode. No qualification is claimed.

### Inputs and provenance

- **Candidate (Blood)**: `9dcbf2401cec49285ef7c791cfe5ec4c13bac67c`
  - Toolchain: `blood 0.0.28 (#43475fb3, store vintage #b6a0044a)`, `blood build boris.main --release -o boris`
  - Artifact SHA-256: `1bd26fdb5db523ebe88493d3de744103344c55173f56caf191d0031dbe062d5d`
- **Oracle (Zig)**: `b19bccc3b3acb8be20692d6c7c32750affc982be`
  - Toolchain: `0.17.1`, `zig build -Doptimize=ReleaseSafe`
  - Artifact SHA-256: `546e5d39d7c7f3722e5276ebbdaa7009fcde1731a6359961149371fb9da41cbe`
- **Fixture pins** (matched `TRUSTED_FIXTURE_PINS`): `pinned` `90caeb0aa842c07b4a009bf32522d845b7b1d336101426a19b8b96730c3a7194`, `generated` `c56b67fc75b22fe27b6d5de5962b7ef4a303716a8601e9bba14837c883ee1b32`
- **Observed host** (identical across both archives): Darwin `27.4.0` arm64,
  Apple M4, 16 GiB RAM, 10 physical cores, APFS local non-rotational SSD,
  AC power, low power mode off. Load averages during collection were
  ~4.3–4.8 on 10 cores (interactive workstation; alternating pairs).
- **Parity**: every recorded sample (warm-ups, 10 alternating pairs, clean
  rebuilds) reports success with 100% `dist/` and `dist/_boris/proof` byte
  parity between engines; post-build input checks passed. Archives:
  `macos-pinned` (237 MiB), `macos-generated` (2.5 GiB), retained locally.

### Gate verdict

- At the time of the macOS-only gate invocation: top-level `pending`
  (`qualification: "pending"`), `macos-arm64`: `pending`
  (`"rehearsal cannot qualify"`), and `linux-x86_64`: `pending`
  (`"missing platform suite"`).
- `host_screen.status: "unverified"` with zero ineligible reasons; unverified:
  specific approved host identity, dedicated host/core allocation, installed
  RAM where not observable, filesystem/local SSD, power settings/competing
  workload.
- Process diagnostics: `observed-no-child`, qualification `pending` (#174).

### Per-fixture scenario results (`macos-arm64`)

| Fixture | Scenario | Verdict | Blood wall median | Zig wall median | Wall ratio (<= 2.00) | Wall relMAD (<= 0.15) | Blood RSS median | Zig RSS median | RSS ratio (<= 2.00) | RSS relMAD (<= 0.15) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pinned` | `cold` | `pass` | 0.0324 s | 0.0430 s | 0.762x | 0.0260 | 11.44 MiB | 8.77 MiB | 1.305x | 0.0000 |
| `pinned` | `leaf` | `pass` | 0.0321 s | 0.0365 s | 0.861x | 0.0263 | 12.79 MiB | 8.58 MiB | 1.491x | 0.0006 |
| `pinned` | `shared` | `pass` | 0.0348 s | 0.0402 s | 0.863x | 0.0124 | 12.46 MiB | 8.42 MiB | 1.480x | 0.0006 |
| `generated` | `cold` | `pass` | 0.2182 s | 0.3296 s | 0.660x | 0.0227 | 28.03 MiB | 30.25 MiB | 0.927x | 0.0009 |
| `generated` | `leaf` | `pass` | 0.1546 s | 0.2022 s | 0.766x | 0.0135 | 34.89 MiB | 30.30 MiB | 1.152x | 0.0000 |
| `generated` | `shared` | `pass` | 0.4547 s | 0.5481 s | 0.833x | 0.0051 | 32.92 MiB | 32.62 MiB | 1.009x | 0.0000 |

All six wall-time ratios (0.660x–0.863x) and RSS ratios (0.927x–1.491x) pass
the 2.00x ceilings with relMAD <= 0.0263. Versus the #172 record at `035b352`,
`generated` cold improved 1.099x -> 0.660x and shared 1.076x -> 0.833x,
consistent with the PR #182 staged-write fix measured in that PR.

### Superseded battery attempt (same day, same candidate)

A first collection against the same candidate and binaries ran on battery
power. The gate reported every scenario `pass` on ratios (wall medians
0.651x–0.866x) but `macos-arm64` verdict `fail`: `host_screen` was
`ineligible` with reason `host is running on battery power`. That attempt is
superseded by the AC-power collection above and is not qualification-usable;
it is retained locally only. No ratios from it are used above.

### Unmet qualification prerequisites for candidate 9dcbf24

1. Approved-host paired Linux x86_64 suite for this candidate
   ([issue #173](https://github.com/drawmeanelephant/boris-blood/issues/173)).
   The Linux rehearsal above passed all six scenario budgets, but its host was
   ineligible, so approved-host recollection remains required.
2. Approved dedicated host isolation/identity on both platforms
   ([issue #175](https://github.com/drawmeanelephant/boris-blood/issues/175)).
3. Clean no-Zig runtime and packaging verification on both platforms
   ([issue #175](https://github.com/drawmeanelephant/boris-blood/issues/175)).
4. Complete proof-inventory confirmation, including whether additional outputs
   outside `dist` are required
   ([issue #175](https://github.com/drawmeanelephant/boris-blood/issues/175)).
5. Review the per-run evidence under the approved
   [RSS protocol](#approved-rss-protocol-2026-12-31).
6. Operator attestation sign-off and `--qualify` verdict
   ([issue #175](https://github.com/drawmeanelephant/boris-blood/issues/175) and
   [issue #176](https://github.com/drawmeanelephant/boris-blood/issues/176)).
