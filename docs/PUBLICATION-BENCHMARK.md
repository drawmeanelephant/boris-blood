# HTML page staging on macOS arm64

PR #119 compares two Blood 0.0.25 release builds. Build the parent
(`7a9d478`) and this change separately with
`blood build boris.main --release -o PATH`, then run
`python3 scripts/benchmark_publication.py BEFORE AFTER`.

The harness warms the output tree once and alternates five full builds per
binary. Each build must stage 1,999 unique pages and match every output
byte. The timer includes process startup and exit. It excludes fixture
creation and the independent output comparison.

| Build | Wall seconds in run order | Median seconds |
| --- | --- | --- |
| Parent | 27.182, 19.239, 20.908, 22.438, 21.406 | 21.406 |
| Candidate | 2.229, 2.536, 2.144, 2.262, 2.192 | 2.229 |

The candidate averaged 1.12 ms per page at the median. This is amortized
throughput for the small content-only layout. It does not measure individual
page latency or a sub-10 ms site build. Parity jobs shared the machine.
All ten timed builds succeeded and matched the warm-up tree.

In a separate profile, macOS sample found 973 of 1,091 samples in fcntl
under the staged write path. Blood's write_text performs durable file
and parent-directory flushes. AtomicFile.commit retains close and rename
error handling and mode 0600 without those flushes. A failed build still
discards its private stage. Page data has no per-file power-loss durability
guarantee. Live-tree collision checks and incremental reuse are unchanged.
