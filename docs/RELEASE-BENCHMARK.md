# Release benchmark (rehearsal only)

Issue [#33](https://github.com/drawmeanelephant/boris-blood/issues/33) approves
2.00 paired Blood/Zig ceilings for wall time and RSS, independently for cold,
leaf, and shared-include builds, and an approved measurement protocol. No
qualification is claimed by this implementation. `benchmark_release.py`
collects **rehearsal** evidence only; `benchmark_gate.py` always blocks release.
Do not use a rehearsal result as qualification evidence.

Provide a clean site tree with `content` and the required layout/assets, two
existing relative edit paths, replacement files, and two built executables:

```sh
python3 scripts/benchmark_release.py --fixture SITE --zig ZIG_BINARY --blood BLOOD_BINARY \
  --leaf content/leaf.md --leaf-bytes LEAF_REPLACEMENT \
  --shared content/includes/shared.md --shared-bytes SHARED_REPLACEMENT \
  --candidate-sha SHA --oracle-revision REV --blood-toolchain VERSION \
  --zig-toolchain VERSION --host-details DETAILS --archive NEW_DIRECTORY
python3 scripts/benchmark_gate.py --candidate-sha SHA --macos NEW_DIRECTORY
```

The collector copies the fixture into private working directories. It performs
one warm-up and ten alternating pairs for each scenario, initializes separate
incremental state for each edit run, compares the complete `dist` file manifests
between engines, and compares edit output with a clean rebuild of each engine.
The archive contains process stdout/stderr, exit status, commands, timings,
RSS, SHA-256 manifests, input/edit and executable digests, declared toolchains,
and per-scenario statistics. A failed or partial run is not a passing archive.
The archive directory must not already exist. Cold refers to a clean output and
state, not a cleared OS cache. Never benchmark an untrusted fixture or executable.

The evaluator uses the median of ten paired ratios, inclusive ceilings, and
MAD/median > 0.15 as inconclusive. It supports one full retry with a reason; the
collector does not yet orchestrate retries. Any exceeded median is a failure.

## Outstanding before qualification

- Implement exact host, isolation, power and filesystem checks, immutable pinned
  oracle and candidate provenance, effective build flags and environment records.
- Define and pin the oracle fixture export and deterministic 1,999-page fixture,
  shared-include and leaf edits, and validate the expected fixture inventory.
- Verify complete output **and proof** inventories, including proof outputs outside
  `dist` where applicable, and retain the clean and comparison evidence.
- Validate process-tree peak RSS and the absence of renderer subprocesses on both
  platforms. `/usr/bin/time` RSS here has not been established to cover the
  process tree, so it cannot establish compliance.
- Implement full-set retry orchestration, persistent incomplete/failure verdicts,
  and a release gate validating complete archives and per-fixture platform results.
- Conduct approved qualifying runs on the specified hosts and carry the measured
  candidate SHA into packaging. No result from this harness currently satisfies
  these prerequisites.
