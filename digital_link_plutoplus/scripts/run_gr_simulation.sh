#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
"$PROJECT_ROOT/scripts/compile_grc.sh"
exec "$DL_PYTHON" scripts/run_gr_simulation.py "$@"
