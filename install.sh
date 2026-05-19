#!/bin/bash

# 🎙️ STT Typer - Whisper Edition Automatic Installer
# This script makes installation completely automatic

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🎙️ STT Typer - Whisper Edition${NC}"
echo "Installing..."

# 1. Detect system
echo "Detecting your system..."
if [[ -n "$WAYLAND_DISPLAY" ]]; then
    SESSION_TYPE="wayland"
else
    SESSION_TYPE="x11"
fi
echo "Detected $SESSION_TYPE session."

# 2. Install system dependencies
echo "Installing system dependencies..."
if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y portaudio19-dev libnotify-bin libcanberra-gtk3-module python3-evdev wtype xclip xdotool
elif command -v dnf >/dev/null; then
    sudo dnf install -y portaudio-devel libnotify libcanberra-gtk3 python3-evdev wtype xclip xdotool
elif command -v pacman >/dev/null; then
    sudo pacman -S --noconfirm portaudio libnotify libcanberra python-evdev wtype xclip xdotool
else
    echo -e "${YELLOW}Warning: Unknown package manager. Please ensure portaudio, libnotify, and libcanberra are installed.${NC}"
fi

# 3. Setup Python environment
echo "Setting up Python environment..."
if ! command -v uv >/dev/null; then
    echo "Installing uv package manager..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi

# Install dependencies
uv sync

# 4. Configure uinput permissions for typing
echo "Setting up uinput permissions..."
sudo usermod -aG input "$USER" || true
echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules > /dev/null
sudo chmod 666 /dev/uinput || true

# 5. Create .env if not exists
if [ ! -f .env ]; then
    echo "Creating default .env configuration..."
    cat > .env << EOF
WHISPER_MODEL=small
WHISPER_DEVICE=auto
WHISPER_COMPUTE_TYPE=int8
BENGALI_MODE=0
AUDIO_FILE=/tmp/stt_recording.wav
LOG_FILE=/tmp/stt_typer.log
TYPING_DELAY=0.01
EOF
fi

# 6. Pre-download Whisper model (optional but recommended for UX)
echo "Pre-downloading Whisper model (small)... this might take a minute."
uv run python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"

# 7. Make scripts executable
chmod +x toggle_stt.sh toggle_stt_lang.sh

# 8. Create Desktop Entry
echo "Creating desktop entry..."
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/stt-typer.desktop" << EOF
[Desktop Entry]
Name=STT Typer
Exec=$(pwd)/toggle_stt.sh
Icon=audio-input-microphone
Terminal=false
Type=Application
Categories=Utility;
Comment=Whisper-based Speech-to-Text Typer
EOF

# 9. Show success message
echo -e "${GREEN}✅ Installation complete!${NC}"
echo ""
echo "USAGE:"
echo "1. Press Super+S (or run ./toggle_stt.sh) to start/stop recording"
echo "2. Press Super+L (or run ./toggle_stt_lang.sh) to toggle language"
echo "3. STT Typer is now in your application menu!"
echo ""
echo -e "${YELLOW}KEYBOARD SHORTCUT INSTRUCTIONS:${NC}"
echo "To make it truly seamless, add these as system keyboard shortcuts:"
echo "- Start/Stop: $(pwd)/toggle_stt.sh  -> Assign to Super+S"
echo "- Toggle Language: $(pwd)/toggle_stt_lang.sh -> Assign to Super+L"
echo ""
echo "IMPORTANT: You may need to log out and back in for uinput permissions to take effect."
echo "If typing doesn't work, try: sudo chmod 666 /dev/uinput"
