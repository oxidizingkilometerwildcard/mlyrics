#!/usr/bin/env bash
# Remove build artifacts and Python bytecode caches from the project tree.
# Keeps .venv/ and the source untouched. Run before copying the source tree.
set -euo pipefail
cd "$(dirname "$0")/.."

rm -rf build dist
find . -path ./.venv -prune -o -type d -name "__pycache__" -exec rm -rf {} +
find . -path ./.venv -prune -o -type f -name "*.pyc" -delete

echo "Cleaned build/ dist/ __pycache__/ and *.pyc"
