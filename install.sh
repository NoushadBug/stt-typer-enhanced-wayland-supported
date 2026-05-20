#!/bin/bash
# STT Typer - Whisper Edition Automatic Installation Script
# This script automates the installation of system dependencies, Python environment,
# and configuration for the STT Typer application.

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
echo -e "${BLUE}Detecting your system...${NC}"
OS="linux"
if [[ "$OSTYPE" == "darwin"* ]]; then
    OS="macos"
fi

SESSION_TYPE="x11"
if [[ -n "$WAYLAND_DISPLAY" ]]; then
    SESSION_TYPE="wayland"
fi
echo "OS: $OS, Session: $SESSION_TYPE"

# 2. Install system dependencies
echo -e "${BLUE}Installing system dependencies...${NC}"
if [[ "$OS" == "linux" ]]; then
    if command -v apt-get &>/dev/null; then
        sudo apt-get update
        sudo apt-get install -y python3-dev portaudio19-dev libnotify-bin libcanberra-gtk3-module wtype xclip libcanberra-gtk-module wl-clipboard ffmpeg
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y python3-devel portaudio-devel libnotify libcanberra-gtk3 wtype xclip wl-clipboard ffmpeg
    elif command -v pacman &>/dev/null; then
        sudo pacman -S --noconfirm python portaudio libnotify libcanberra wtype xclip wl-clipboard ffmpeg
    else
        echo -e "${YELLOW}Warning: Unknown package manager. Please ensure portaudio, libnotify, and libcanberra are installed.${NC}"
    fi
fi

# 3. Setup Python environment
echo -e "${BLUE}Setting up Python environment...${NC}"
if ! command -v uv &>/dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    source $HOME/.cargo/env
fi

# Detect GPU
echo -e "${BLUE}Detecting GPU...${NC}"
HAS_GPU=false
if command -v lspci &>/dev/null; then
    if lspci | grep -i "nvidia\|vga.*nvidia" &>/dev/null; then
        echo -e "${GREEN}NVIDIA GPU detected!${NC}"
        HAS_GPU=true
    else
        echo -e "${YELLOW}No NVIDIA GPU detected, using CPU-only PyTorch${NC}"
    fi
else
    echo -e "${YELLOW}Could not detect GPU, using CPU-only PyTorch${NC}"
fi

# Install with appropriate PyTorch variant
if [ "$HAS_GPU" = true ]; then
    echo "Installing PyTorch with CUDA support..."
    uv sync
else
    echo "Installing CPU-only PyTorch (smaller download)..."
    # Create venv and install everything except torch from PyPI
    uv venv
    uv pip install python-dotenv pyaudio openai-whisper 'numpy<2.0.0' evdev
    # Then install torch from CPU-only index
    uv pip install torch --index-url https://download.pytorch.org/whl/cpu
fi

# 4. Configure microphone
echo -e "${BLUE}Setting up microphone...${NC}"
if [[ "$OS" == "linux" ]]; then
    sudo usermod -aG audio $USER || true
fi

# 5. Download Whisper models
echo -e "${BLUE}Downloading Whisper models (first time only)...${NC}"
uv run python3 -c "import whisper; whisper.load_model('tiny')"

# 6. Create desktop shortcuts / Keyboard bindings
echo -e "${BLUE}Creating shortcuts...${NC}"
chmod +x toggle_stt.sh toggle_stt_lang.sh

# Create a .desktop file
mkdir -p ~/.local/share/applications
cat << EOF > ~/.local/share/applications/stt-typer.desktop
[Desktop Entry]
Name=STT Typer
Exec=$(pwd)/toggle_stt.sh
Icon=audio-input-microphone
Type=Application
Categories=Utility;
Terminal=false
Comment=Toggle Speech-to-Text Typing
EOF

# 7. Setup uinput permissions for Wayland
if [[ "$SESSION_TYPE" == "wayland" ]]; then
    echo -e "${BLUE}Configuring uinput permissions for Wayland...${NC}"
    sudo usermod -aG input $USER || true
    echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules > /dev/null
    echo -e "${YELLOW}Note: You may need to reboot for uinput permissions to take effect.${NC}"
fi

# 8. Setup .env
if [ ! -f .env ]; then
    cp .env.example .env
fi

echo -e "${GREEN}✅ Installation complete!${NC}"
echo "Press Super+S (if configured) or run ./toggle_stt.sh to start recording"
echo "Check README.md for how to set up keyboard shortcuts."
