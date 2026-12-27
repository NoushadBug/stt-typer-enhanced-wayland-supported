#!/usr/bin/env bash
# One-command release build & local install for stt-typer (CLI + Tauri tray app).
#
#   ./build-release.sh
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Building CLI release (stt-typer)..."
(cd "$ROOT_DIR/rust" && cargo build --release)

echo "==> Staging CLI sidecar for Tauri build..."
mkdir -p "$ROOT_DIR/rust/app/src-tauri/binaries"
cp "$ROOT_DIR/rust/target/release/stt-typer" \
  "$ROOT_DIR/rust/app/src-tauri/binaries/stt-typer-x86_64-unknown-linux-gnu"

echo "==> Building UI (Svelte)..."
(cd "$ROOT_DIR/rust/app/ui" && npm run build)

echo "==> Building tray app release (stt-typer-tray via Docker)..."
"$ROOT_DIR/rust/app/build-in-docker.sh"

echo "==> Installing locally to ~/.local/bin..."
"$ROOT_DIR/rust/install-local.sh"

echo "==> Starting stt-typer-tray..."
pkill -x stt-typer-tray 2>/dev/null || true
nohup "$HOME/.local/bin/stt-typer-tray" >/dev/null 2>&1 &
disown

echo "Done! stt-typer-tray is running."
