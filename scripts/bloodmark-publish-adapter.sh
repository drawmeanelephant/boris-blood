#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
bin=${BORIS_BIN:-"$root/.build/boris"}
exec "$bin" bloodmark publish "$@"
