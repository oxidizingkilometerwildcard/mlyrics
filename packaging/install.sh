#!/usr/bin/env bash
# Install mlyrics on the target device (Arch Linux / any freedesktop Linux).
# Run from the unpacked bundle directory, i.e. the directory containing
# dist/, packaging/ and ico to use/. Installs the binary + icon into
# /opt/mlyrics and registers a launcher in the current user's app menu.
set -euo pipefail
cd "$(dirname "$0")/.."

PREFIX="/opt/mlyrics"
DESKTOP_FILE="$HOME/.local/share/applications/mlyrics.desktop"

if [[ ! -x dist/mlyrics ]]; then
    echo "dist/mlyrics not found. Copy the build output here first." >&2
    exit 1
fi
if [[ ! -f packaging/mlyrics.png ]]; then
    echo "packaging/mlyrics.png not found. Copy the processed icon here." >&2
    exit 1
fi

sudo install -d "$PREFIX"
sudo install -m 755 dist/mlyrics "$PREFIX/mlyrics"
sudo install -m 644 packaging/mlyrics.png "$PREFIX/mlyrics.png"

install -d "$HOME/.local/share/applications"
sed -e "s|/opt/mlyrics/mlyrics|$PREFIX/mlyrics|g" \
    -e "s|/opt/mlyrics/mlyrics.png|$PREFIX/mlyrics.png|g" \
    packaging/mlyrics.desktop > "$DESKTOP_FILE"

update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Installed. Launch 'mlyrics' from your app menu (or run $PREFIX/mlyrics)."
