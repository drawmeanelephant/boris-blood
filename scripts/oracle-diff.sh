#!/bin/sh
# Render spike/probe.md with Blood boris (all flavors) and, if given a
# Zig boris binary, with the oracle; extract the body fragment and diff.
# Usage: scripts/oracle-diff.sh [/path/to/zig-boris] [flavor]
set -eu
cd "$(dirname "$0")/.."
flavor=${2:-plain}
mkdir -p spike-out
blood build boris.main -o ./boris-blood >/dev/null 2>&1
./boris-blood --flavor=$flavor spike/probe.md > spike-out/blood-$flavor.html
if [ $# -ge 1 ] && [ -n "${1:-}" ]; then
  zigbin=$1
  repo=$(cd "$(dirname "$zigbin")/../.." && pwd)
  probe="$repo/.probe-s1"
  rm -rf "$probe"; mkdir -p "$probe/content"
  cp spike/probe.md "$probe/content/probe.md"
  (cd "$repo" && "$zigbin" --input .probe-s1/content --html-dir .probe-s1/dist >/dev/null 2>&1) || true
  python3 - "$probe/dist/probe.html" spike-out/oracle-fragment.html <<'PY'
import re,sys
html=open(sys.argv[1]).read()
frag=html.split('</dl>',1)[1].split('<div class="graph-links"',1)[0]
open(sys.argv[2],'w').write(frag.strip()+"\n")
PY
  rm -rf "$probe"
  echo "diff oracle vs blood($flavor):"
  diff -u spike-out/oracle-fragment.html spike-out/blood-$flavor.html || true
else
  echo "blood($flavor) -> spike-out/blood-$flavor.html (pass zig boris path for oracle diff)"
fi
