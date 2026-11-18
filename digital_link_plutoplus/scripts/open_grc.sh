#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
if [ "$#" -eq 0 ]; then
    set -- grc/01_link_simulation.grc grc/02_pluto_tx.grc grc/03_pluto_rx.grc
fi
exec gnuradio-companion "$@"
