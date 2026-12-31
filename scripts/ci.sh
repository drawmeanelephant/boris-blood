#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

blood --version
blood pkg fetch
BLOOD_NO_VERDICT_CACHE=1 blood test
blood check
blood lint
blood build boris.main -o "$tmp/boris-blood"
python3 -B tests/test_cli_inventory.py
python3 -B -m unittest discover -s tests/benchmark
python3 -B -m unittest tests/test_package_verifier.py tests/test_pages_rehearsal.py tests/test_rollback_rehearsal.py
python3 tests/graph_properties.py "$tmp/boris-blood"
python3 tests/fuzz_ingest.py "$tmp/boris-blood"
python3 tests/watch_integration.py "$tmp/boris-blood"

"$tmp/boris-blood" --flavor=plain spike/probe.md > "$tmp/file"
"$tmp/boris-blood" --flavor=plain < spike/probe.md > "$tmp/stdin"
cmp "$tmp/file" "$tmp/stdin"
grep -Fq 'Hello, World!' "$tmp/file"
if grep -Fq 'status: published' "$tmp/file"; then
    echo 'Rendered frontmatter in the probe' >&2
    exit 1
fi
