#!/bin/sh
# Source from launchers after setting PROJECT_ROOT. Never changes the user's HOME.
: "${PROJECT_ROOT:?Set PROJECT_ROOT first}"
if [ -z "${DL_PYTHON:-}" ]; then
    if [ -x "$PROJECT_ROOT/.radio-env/bin/python" ]; then
        DL_PYTHON="$PROJECT_ROOT/.radio-env/bin/python"
    elif [ -n "${CONDA_PREFIX:-}" ] && [ -x "$CONDA_PREFIX/bin/python" ]; then
        DL_PYTHON="$CONDA_PREFIX/bin/python"
    elif [ -x "$PROJECT_ROOT/../.venv/bin/python" ]; then
        DL_PYTHON="$PROJECT_ROOT/../.venv/bin/python"
    else
        echo 'No project Python. Run scripts/setup_macos.sh or set DL_PYTHON.' >&2
        return 1
    fi
fi
DL_ENV_BIN=$(dirname "$DL_PYTHON")
export DL_PYTHON
export PATH="$DL_ENV_BIN:$PATH"
export PYTHONPATH="$PROJECT_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export GRC_BLOCKS_PATH="$PROJECT_ROOT/grc/blocks${GRC_BLOCKS_PATH:+:$GRC_BLOCKS_PATH}"
export XDG_CACHE_HOME="$PROJECT_ROOT/results/.cache"
export XDG_STATE_HOME="$PROJECT_ROOT/results/.state"
export XDG_CONFIG_HOME="$PROJECT_ROOT/results/.config"
export MPLCONFIGDIR="$PROJECT_ROOT/results/.mplcache"
export GRC_HIER_PATH="$PROJECT_ROOT/results/.grc_hier"
# GNU Radio 3.10 paths::tmp() reads TMP (not macOS TMPDIR).
export TMP="$PROJECT_ROOT/results/.tmp"
mkdir -p "$XDG_CACHE_HOME" "$XDG_STATE_HOME" "$XDG_CONFIG_HOME" "$MPLCONFIGDIR" "$GRC_HIER_PATH" "$TMP"
cd "$PROJECT_ROOT"
