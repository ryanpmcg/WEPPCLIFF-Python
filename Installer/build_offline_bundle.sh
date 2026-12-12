#!/usr/bin/env sh
# Build an offline wheelhouse bundle for air-gapped Linux/macOS installations.
set -eu

OUT_DIR="${1:-wheelhouse}"
REQ_FILE="${2:-requirements.lock}"
REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO_ROOT"

PY="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PY" ]; then
    PY="python3"
fi

mkdir -p "$OUT_DIR"
echo "Building wheels into $OUT_DIR from $REQ_FILE ..."
"$PY" -m pip wheel --wheel-dir "$OUT_DIR" setuptools wheel -r "$REQ_FILE"
"$PY" -m pip wheel --no-deps --wheel-dir "$OUT_DIR" .

echo "Offline wheelhouse ready in: $REPO_ROOT/$OUT_DIR"
echo "Target machine install: copy wheelhouse/ alongside the repo and run sh Installer/Install.sh --locked"
