#!/usr/bin/env bash
# Build the standalone mlyrics binary against the SYSTEM PySide6/Qt instead of
# the pip wheel. Use this when the distro-installed platform theme (e.g. the
# 'kde' theme from Arch's 'kdeintegration' package) is rejected by the wheel's
# bundled Qt as version-incompatible, so that bundled Qt == system Qt.
#
# Requires: system packages 'pyside6' and 'qt6-base', and network for pip.
set -euo pipefail
cd "$(dirname "$0")/.."

PY="python3"
VENV=".venv-system"
if [[ ! -x "$VENV/bin/python" ]]; then
    "$PY" -m venv --system-site-packages "$VENV"
fi
PY="$VENV/bin/python"
if ! "$PY" -c "import PyInstaller" 2>/dev/null; then
    "$PY" -m pip install -r requirements-build.txt
fi

"$PY" packaging/process_icon.py
"$PY" -m PyInstaller --noconfirm --clean packaging/mlyrics.spec

echo
echo "Built (system Qt): $(pwd)/dist/mlyrics"
echo "Copy dist/mlyrics, packaging/mlyrics.png and packaging/mlyrics.desktop"
echo "to the target device, then run packaging/install.sh there."
