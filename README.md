# boris-blood

Boris (graph-native publication compiler) rewritten in Blood.
Separate-repo port; Zig Boris in ~/dev/boris is the oracle until cutover.
Plan and spike evidence: docs/PLAN.md, docs/SPIKE-S1.md.

## Run the spike CLI

    blood build boris.main -o ./boris-blood
    ./boris-blood --flavor=plain|commonmark|gfm FILE...   # or stdin

Inner loop: blood test. Finish gate: blood check + blood lint + blood build.
