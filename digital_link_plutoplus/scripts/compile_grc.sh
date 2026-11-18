#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
mkdir -p grc/generated
grcc -o grc/generated grc/01_link_simulation.grc grc/02_pluto_tx.grc grc/03_pluto_rx.grc
grcc -o grc/generated grc/04_arq_simulation.grc grc/05_arq_pluto_tx.grc grc/06_arq_pluto_rx.grc
"$DL_PYTHON" -m compileall -q src scripts tests grc/generated
