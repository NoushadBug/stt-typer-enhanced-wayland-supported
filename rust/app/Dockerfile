# Build environment for the stt-typer Tauri tray.
#
# Lets the tray build on any Linux machine without installing the GTK /
# WebKit development packages system-wide. The host's Rust toolchain and
# cargo cache are mounted in, so builds share them with native cargo runs.
#
# Normally used through build-in-docker.sh; manually:
#
#   docker build -t stt-typer-tray-build:24.04 - < rust/app/Dockerfile
#   docker run --rm -u "$(id -u):$(id -g)" -e HOME="$HOME" \
#     -e PATH="$HOME/.cargo/bin:/usr/bin:/bin" \
#     -v "$HOME/.cargo:$HOME/.cargo" -v "$HOME/.rustup:$HOME/.rustup" \
#     -v /path/to/stt-typer/rust:/path/to/stt-typer/rust \
#     -w /path/to/stt-typer/rust/app/src-tauri \
#     stt-typer-tray-build:24.04 cargo build --release
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
# libgtk-3-dev / libwebkit2gtk-4.1-dev / libayatana-appindicator3-dev: Tauri,
# webview and tray. libasound2-dev: stt-core records with cpal.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates pkg-config build-essential file \
      libgtk-3-dev libwebkit2gtk-4.1-dev libayatana-appindicator3-dev \
      librsvg2-dev libsoup-3.0-dev libxdo-dev \
      libasound2-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
