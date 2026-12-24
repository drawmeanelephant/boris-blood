# boris-blood

[![CI](https://github.com/drawmeanelephant/boris-blood/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/drawmeanelephant/boris-blood/actions/workflows/ci.yml)

An experimental Blood port of Boris, a graph-native publication compiler.
The current CLI renders Markdown bodies. It does **not** yet validate a
site, build a publication or replace Zig Boris.

**Start here:** [pin the oracle and corpus](https://github.com/drawmeanelephant/boris-blood/issues/2)
or [test renderer source ranges](https://github.com/drawmeanelephant/boris-blood/issues/12) in parallel.
Track [live milestones](https://github.com/drawmeanelephant/boris-blood/milestones).

See the [milestone criteria](docs/MILESTONES.md), [replacement spec](docs/REPLACEMENT.md)
and [renderer results](docs/SPIKE-S1.md). The [engineering plan](docs/PLAN.md)
tracks the port by subsystem.

## Run the spike CLI

Install [Blood 0.0.21](https://github.com/anomalyco/blood/releases/tag/v0.0.21).
From the repository root:

    blood pkg fetch
    blood build boris.main -o ./boris-blood
    ./boris-blood --flavor=plain spike/probe.md

Choose `plain`, `commonmark` or `gfm` (default). Omit the file to read stdin.
Use trusted input only. The spike passes raw HTML through.

## Contributing

Pick a milestone task, reproduce the expected behavior and add a focused
test. Run `blood test` while editing and `sh scripts/ci.sh` before opening
a pull request. Include the task number and evidence for its acceptance
criteria. Never include real credentials or private sites in fixtures.

CI tests the spike on standard Linux and macOS runners. A green build is
not proof of Zig parity. The current oracle probe writes into the Zig
checkout and can ignore failures. Do not run it against a working checkout.
