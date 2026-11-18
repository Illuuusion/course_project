#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$PROJECT_ROOT/scripts/run_gr_simulation.sh" \
    --input examples/cat.jpg --output results/cat_received.jpg \
    --noise 0.10 --timeout 120 --keep-open "$@"
