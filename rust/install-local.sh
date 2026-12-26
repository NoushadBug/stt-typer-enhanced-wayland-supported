#!/usr/bin/env bash
# User-local install of the Rust stt-typer: the CLI, the tray app and a
# launcher for the app grid. No sudo; nothing outside your home directory.
#
#   rust/install-local.sh
#
# Expects the release binaries to exist:
#   rust/target/release/stt-typer                      (cargo build --release in rust/)
#   rust/app/src-tauri/target/release/stt-typer-tray   (rust/app/build-in-docker.sh)
#
# Starting the tray at login is a checkbox in the settings window.
set -euo pipefail

RUST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI="$RUST_DIR/target/release/stt-typer"
TRAY="$RUST_DIR/app/src-tauri/target/release/stt-typer-tray"
ICONS="$RUST_DIR/app/src-tauri/icons"
BIN="$HOME/.local/bin"
DATA="$HOME/.local/share"

for binary in "$CLI" "$TRAY"; do
  if [[ ! -x "$binary" ]]; then
    echo "missing $binary — build it first (see rust/README.md)" >&2
    exit 1
  fi
done

install -Dm755 "$CLI" "$BIN/stt-typer"
install -Dm755 "$TRAY" "$BIN/stt-typer-tray"
for size in 48 64 128 256 512; do
  install -Dm644 "$ICONS/app-icon-$size.png" \
    "$DATA/icons/hicolor/${size}x${size}/apps/stt-typer.png"
done

install -Dm644 /dev/stdin "$DATA/applications/stt-typer.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=STT Typer Pro
Comment=Voice dictation - system tray and settings
Exec=stt-typer-tray
Icon=stt-typer
Terminal=false
Categories=Utility;
StartupWMClass=stt-typer
DESKTOP

update-desktop-database "$DATA/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$DATA/icons/hicolor" 2>/dev/null || true

if [[ ":$PATH:" != *":$BIN:"* ]]; then
  echo "note: $BIN is not on your PATH" >&2
fi
echo "installed:"
echo "  $BIN/stt-typer       command line: stt-typer toggle | retry | last | lang | type | doctor"
echo "  $BIN/stt-typer-tray  the tray app (also in your app grid as 'stt-typer')"
