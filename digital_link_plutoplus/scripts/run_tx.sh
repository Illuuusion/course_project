#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
# Guard is inside radio.py before imports/discovery; no default RF transmission.
exec "$DL_PYTHON" scripts/radio.py tx "$@"
