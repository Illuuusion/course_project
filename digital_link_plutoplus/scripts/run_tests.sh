#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
"$DL_PYTHON" -m pytest -q --junitxml=results/tests.xml
"$DL_PYTHON" -m compileall -q src scripts tests
