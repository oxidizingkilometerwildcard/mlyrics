#!/usr/bin/env bash
# Build the standalone mlyrics binary.
# Requires: python venv with requirements.txt + requirements-build.txt installed.
set -euo pipefail
cd "$(dirname "$0")/.."

PY="python3"
if [[ -x .venv/bin/python ]]; then
    PY=".venv/bin/python"
fi

"$PY" packaging/process_icon.py
"$PY" -m PyInstaller --noconfirm --clean packaging/mlyrics.spec

echo
echo "Built: $(pwd)/dist/mlyrics"
echo "Copy dist/mlyrics, packaging/mlyrics.png and packaging/mlyrics.desktop"
echo "to the target device, then run packaging/install.sh there."
