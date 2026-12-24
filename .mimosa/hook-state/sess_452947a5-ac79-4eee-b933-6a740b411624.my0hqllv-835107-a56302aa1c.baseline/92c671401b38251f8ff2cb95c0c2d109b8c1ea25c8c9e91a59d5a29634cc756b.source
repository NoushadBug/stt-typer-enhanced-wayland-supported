#!/usr/bin/env bash
# Build the stt-typer tray (Tauri) inside Docker, so no GTK/WebKit development
# packages are needed on the host. Reuses the host's Rust toolchain and cargo
# cache; build output lands in the normal rust/app/src-tauri/target directory.
#
#   rust/app/build-in-docker.sh                 # cargo build --release
#   rust/app/build-in-docker.sh test            # any extra cargo arguments
#   rust/app/build-in-docker.sh clippy -- -D warnings
#
# Debug (non-release) builds carry no debug info and no incremental cache:
# they are for tests and linters, and with either the target directory grows
# past 4 GB. For a debuggable tray build pass: --config profile.dev.debug=true
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUST_DIR="$(cd "$APP_DIR/.." && pwd)"
IMAGE="stt-typer-tray-build:24.04"

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "building image $IMAGE (one-time)..." >&2
  docker build -t "$IMAGE" - < "$APP_DIR/Dockerfile"
fi

if [ "$#" -eq 0 ]; then
  set -- build --release
fi

# -u: files written into the mounted target/ and ~/.cargo stay owned by you.
exec docker run --rm -u "$(id -u):$(id -g)" \
  -e HOME="$HOME" \
  -e PATH="$HOME/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
  -e CARGO_TERM_COLOR=never \
  -e CARGO_PROFILE_DEV_DEBUG=0 \
  -e CARGO_PROFILE_TEST_DEBUG=0 \
  -e CARGO_INCREMENTAL=0 \
  -v "$HOME/.cargo:$HOME/.cargo" \
  -v "$HOME/.rustup:$HOME/.rustup" \
  -v "$RUST_DIR:$RUST_DIR" \
  -w "$APP_DIR/src-tauri" \
  "$IMAGE" cargo "$@"
