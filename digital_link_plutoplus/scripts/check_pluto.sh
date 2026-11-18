#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$PROJECT_ROOT/scripts/env.sh"
iio_info -V
# libiio 1.0 uses -S; v0 utilities use -s. Do not assume one CLI API.
case "$(iio_info --help 2>&1)" in
    *'-S, --scan'*) iio_info -S usb,ip -T 3000 || true;;
    *) iio_info -s || true;;
esac
exec "$DL_PYTHON" -m digital_link.pluto "$@"
