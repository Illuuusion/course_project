#!/bin/sh
set -eu
PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_ROOT"
case "$(uname -m)" in
    arm64) platform=osx-arm64;;
    x86_64) platform=osx-64;;
    *) echo 'Unsupported macOS CPU architecture' >&2; exit 1;;
esac
if [ -x .radio-env/bin/python ]; then
    echo 'Existing .radio-env preserved. Use scripts/check_environment.sh.'
    exit 0
fi
mkdir -p .tools
if [ ! -x .tools/bin/micromamba ]; then
    curl -fL "https://micro.mamba.pm/api/micromamba/$platform/latest" -o .tools/micromamba.tar.bz2
    tar -xf .tools/micromamba.tar.bz2 -C .tools bin/micromamba
fi
exec .tools/bin/micromamba create -y -r "$PROJECT_ROOT/.mamba" -p "$PROJECT_ROOT/.radio-env" \
    --strict-channel-priority -f environment.yml
