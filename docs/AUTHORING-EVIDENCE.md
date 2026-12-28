# Authoring loop evidence (issue #28)

The watch integration suite exercises watch NDJSON, loopback preview and SSE
reload through successful edits, a failed edit, and recovery. It compares the
entire output tree before and after a failed rebuild and checks that preview
serves the last good page with a stale marker. It also covers validation,
layout and static-file changes, restarts, and unsafe output paths.

On macOS arm64, at Boris Blood commit `60fd88c00635611736eff3f97ade81564fe653db`,
the suite passed on both Blood 0.0.25 and a clean export of the pinned Zig
oracle (`b19bccc3b3acb8be20692d6c7c32750affc982be`, built with Zig 0.17.1).
The reproducible commands, from this repository, are:

```sh
oracle=$(mktemp -d)
git -C ~/dev/boris archive b19bccc3b3acb8be20692d6c7c32750affc982be | tar -x -C "$oracle"
(cd "$oracle" && zig build)
blood build boris.main -o /tmp/boris-blood-watch
python3 tests/watch_integration.py /tmp/boris-blood-watch
python3 tests/watch_integration.py "$oracle/zig-out/bin/boris"
```

[PR #114](https://github.com/drawmeanelephant/boris-blood/pull/114) added the
oracle run to CI. Its [successful Linux run](https://github.com/drawmeanelephant/boris-blood/actions/runs/52363221620)
ran the Blood suite and the same suite against a clean pinned oracle. The
post-merge two-platform CI run was queued when this evidence was recorded;
the macOS result above is a local run.
