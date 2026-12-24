#!/usr/bin/env bash
# System packages for building the stt-typer tray natively on Ubuntu 24.04
# (and derivatives such as Zorin 17/18). Not needed for the Docker build
# (rust/app/build-in-docker.sh) — that one needs no system packages.
#
#   rust/install-linux-deps.sh
#
# This changes system packages with sudo. Read the note about libxtst6
# below before running it.
set -euo pipefail

PACKAGES=(
  libgtk-3-dev
  libwebkit2gtk-4.1-dev
  libayatana-appindicator3-dev
  librsvg2-dev
  libsoup-3.0-dev
  libasound2-dev
  pkg-config build-essential
)

# libxtst-dev (pulled in by libgtk-3-dev) requires libxtst6 at exactly the
# version Ubuntu ships. If a third-party .deb installed a different build of
# libxtst6 (Ubuntu then refuses the whole install with "held broken
# packages"), pin it to the Ubuntu version — same library, same soname.
UBUNTU_LIBXTST6="2:1.2.3-1.1ubuntu0.1"
PIN=()
if dpkg-query -W -f='${Version}\n' libxtst6 2>/dev/null | grep -qx "$UBUNTU_LIBXTST6"; then
  :
elif apt-get install -s --allow-downgrades "libxtst6=$UBUNTU_LIBXTST6" "${PACKAGES[@]}" >/dev/null 2>&1; then
  echo "note: libxtst6 will be replaced with Ubuntu's build ($UBUNTU_LIBXTST6)."
  PIN=("libxtst6=$UBUNTU_LIBXTST6")
fi

echo "simulating the install first…"
apt-get install -s --allow-downgrades "${PIN[@]}" "${PACKAGES[@]}" >/dev/null

echo "installing: ${PIN[*]:-} ${PACKAGES[*]}"
sudo apt-get install -y --allow-downgrades "${PIN[@]}" "${PACKAGES[@]}"

echo "done. Build with:"
echo "  cd rust/app/src-tauri && cargo build --release"
