#!/usr/bin/env sh
set -eu

DIRECTORY=$(cd "$(dirname "$0")" && pwd)
cd "$DIRECTORY/.."

PY_CMD="${PYTHON:-python3}"
if ! command -v "$PY_CMD" >/dev/null 2>&1; then
    echo "ERROR: $PY_CMD not found on PATH. Install Python 3.10+ and retry." >&2
    exit 1
fi

"$PY_CMD" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" || {
    echo "ERROR: WEPPCLIFF requires Python 3.10 or newer." >&2
    "$PY_CMD" --version >&2
    exit 1
}

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating virtual environment in .venv ..."
    "$PY_CMD" -m venv .venv
fi

VENV_PY=".venv/bin/python"
REQ_FILE="requirements.txt"
if [ "${1:-}" = "--locked" ]; then
    REQ_FILE="requirements.lock"
fi

if [ -d "wheelhouse" ]; then
    echo "Installing WEPPCLIFF offline from wheelhouse ..."
    "$VENV_PY" -m pip install --no-index --find-links wheelhouse -r "$REQ_FILE"
    "$VENV_PY" -m pip install --no-index --find-links wheelhouse --no-deps -e .
else
    "$VENV_PY" -m pip install --upgrade pip
    echo "Installing WEPPCLIFF dependencies from $REQ_FILE ..."
    "$VENV_PY" -m pip install -r "$REQ_FILE"
    "$VENV_PY" -m pip install --no-deps -e .
fi
.venv/bin/weppcliff --version

echo ""
echo "WEPPCLIFF installation complete."
echo "Run: .venv/bin/weppcliff --help"
