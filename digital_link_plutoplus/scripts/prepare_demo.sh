#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
rm -f results/demo/manifest.json
./scripts/compile_grc.sh
"$DL_PYTHON" scripts/export_demo_schema.py
exec "$DL_PYTHON" scripts/prepare_demo.py "$@"
