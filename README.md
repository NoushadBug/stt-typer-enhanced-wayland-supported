# STT Typer - Wayland Edition

> **Fork of [vertuzz/stt-typer](https://github.com/vertuzz/stt-typer) with full Wayland support**

A Python application that captures speech from your microphone and automatically types the transcribed text using GLM Audio API.

---

## 🖥️ Choose Your Display Server

**Select your display server to see tailored installation instructions:**

| [**🟦 Wayland Users**](#wayland-installation) | [**🪟 X11 Users**](#x11-installation) |
|:---:|:---:|
| For GNOME, KDE Plasma, Sway, Hyprland, etc. | For Xfce, LXQt, i3, Openbox, etc. |

---

## Credits

This is a fork of the original [stt-typer](https://github.com/vertuzz/stt-typer) by [vertuzz](https://github.com/vertuzz).

### What's Changed in This Fork

The original version was designed for X11. This fork adds **full Wayland support** with:

- **uinput-based typing** - Direct kernel input for Wayland compatibility
- **Multiple fallback methods** - wtype, ydotool, and clipboard-based typing
- **Unified installation script** - `install.sh` auto-detects Wayland/X11 and installs accordingly
- **Auto-detection & file swapping** - Installation script detects your session (Wayland/X11) once and swaps files accordingly
- Original file preserved as `main.py.backup` (X11 version)
- Modified `main.py` for Wayland (includes typing fallbacks)
- **GLM Audio API integration** - Uses Z.AI's GLM-ASR-2512 model for transcription

---

## Features

- Record audio from microphone with manual control (Ctrl+C to stop)
- Transcribe recorded audio using GLM Audio API (GLM-ASR-2512)
- Automatic typing of transcribed text
- **Full Wayland support** with multiple input methods
- **One-time session detection** during installation - swaps files automatically
- Multi-language support for transcription
- Toggle script for easy start/stop control
- Background operation with logging
- **API Key Rotation** - Avoid rate limits with automatic rotation

---

## 🔄 API Key Rotation

This application includes intelligent rotation of API keys to avoid rate limiting and ensure continuous operation.

### How Rotation Works

**API Keys (Random Rotation):**
- Multiple API keys are randomly selected for load balancing
- Failed keys (5xx/502/529 errors or timeouts) are temporarily skipped
- Keys are automatically reset when all keys have failed

**Combined Strategy:**
When a transcription fails due to rate limits or server errors, the system:
1. Marks the current API key as failed
2. Retries with a different API key
3. Continues until successful or all keys exhausted

### Supported Model

The GLM-ASR-2512 model is used for audio transcription:

| Model | Type | Description |
|-------|------|-------------|
| `glm-asr-2512` | Stable | Z.AI's audio transcription model |

### Configuration

Add to your `.env` file:

```bash
# API Keys (supports unlimited keys for rotation)
GLM_API_KEY=your_first_api_key
GLM_API_KEY_2=your_second_api_key
GLM_API_KEY_3=your_third_api_key
# Add more as needed: GLM_API_KEY_4, GLM_API_KEY_5, etc.

# Alternative: Comma-separated list
# GLM_API_KEYS=key1,key2,key3
```

### Example Scenarios

**Single API Key:**
- System uses the single API key
- Retries on transient failures (timeouts, 5xx errors)

**Multiple API Keys:**
- 3 API keys = 3 possible retry options
- System tries each key until one works
- Maximum resilience against rate limiting

---

---

<a name="wayland-installation"></a>
## 🟦 Wayland Installation

> **For:** GNOME, KDE Plasma, Sway, Hyprland, Wayfire, River, etc.

### Quick Install (Recommended)

The installation script automatically detects Wayland and configures everything:

```bash
chmod +x install.sh
./install.sh
```

**What the script does for Wayland:**
- Detects your Wayland session
- Installs Wayland-specific dependencies
- Sets up uinput permissions for typing
- Prompts for your GLM API key
- Configures `main.py` with Wayland support
- Sets up toggle script

### Manual Wayland Setup

#### 1. Install System Dependencies

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install python3-tk python3-dev alsa-utils pulseaudio-utils scrot xclip git curl portaudio19-dev libnotify-bin libcanberra-gtk3-module
```

**Fedora/RHEL:**
```bash
sudo dnf install tkinter python3-devel alsa-utils pulseaudio-utils scrot xclip git curl portaudio-devel libnotify libcanberra-gtk3
```

**Arch Linux:**
```bash
sudo pacman -S --noconfirm tk python alsa-utils pulseaudio scrot xclip git curl portaudio libnotify libcanberra
```

#### 2. Install Optional Wayland Typing Tools

The app includes uinput-based typing by default. You can also install these optional tools for additional fallback methods:

```bash
# wtype - recommended Wayland typing tool
sudo apt install wtype  # Ubuntu/Debian
sudo dnf install wtype  # Fedora
yay -S wtype            # Arch (AUR)

# ydotool - alternative Wayland input tool
sudo apt install ydotool  # Ubuntu/Debian
sudo dnf install ydotool  # Fedora
yay -S ydotool           # Arch (AUR)
```

#### 3. Setup uinput Permissions

> **Note:** The `install.sh` script does this automatically.

**Quick (temporary, lost on reboot):**
```bash
sudo chmod 666 /dev/uinput
```

**Permanent (recommended):**
```bash
# Add user to input group
sudo usermod -aG input $USER

# Create udev rule
echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules

# Log out and back in for group changes to take effect
```

#### 4. Install Python Dependencies

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync
```

#### 5. Configure API Key

```bash
cp .env.example .env
nano .env  # or your preferred editor
```

Add your GLM API key:
```
GLM_API_KEY=your_actual_api_key_here
```

Get your key from: https://z.ai/manage-apikey/apikey-list

#### 6. Ensure Correct main.py

The installation script should have already configured this. Verify `main.py` contains Wayland typing functions (check for `type_text_uinput` or `type_text_wayland`).

### Wayland Typing Methods

The app tries multiple typing methods in order:

1. **uinput (evdev)** - Primary method, works at kernel level
2. **wtype** - Command-line Wayland typing tool
3. **ydotool** - Alternative Wayland input tool
4. **Clipboard** - Copy-paste fallback using wl-clipboard

[↑ Back to top](#-choose-your-display-server)

---

<a name="x11-installation"></a>
## 🪟 X11 Installation

> **For:** Xfce, LXQt, i3, Openbox, KDE (X11 session), etc.

### Quick Install (Recommended)

The installation script automatically detects X11 and configures everything:

```bash
chmod +x install.sh
./install.sh
```

**What the script does for X11:**
- Detects your X11 session
- Installs X11-compatible dependencies
- Swaps `main.py.backup` to `main.py` (original X11 version)
- Prompts for your GLM API key
- Sets up toggle script

### Manual X11 Setup

#### 1. Install System Dependencies

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install python3-tk python3-dev alsa-utils pulseaudio-utils scrot xclip git curl portaudio19-dev libnotify-bin libcanberra-gtk3-module
```

**Fedora/RHEL:**
```bash
sudo dnf install tkinter python3-devel alsa-utils pulseaudio-utils scrot xclip git curl portaudio-devel libnotify libcanberra-gtk3
```

**Arch Linux:**
```bash
sudo pacman -S --noconfirm tk python alsa-utils pulseaudio scrot xclip git curl portaudio libnotify libcanberra
```

#### 2. Install Python Dependencies

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync
```

#### 3. Configure API Key

```bash
cp .env.example .env
nano .env  # or your preferred editor
```

Add your GLM API key:
```
GLM_API_KEY=your_actual_api_key_here
```

Get your key from: https://z.ai/manage-apikey/apikey-list

#### 4. Ensure Correct main.py

The installation script should have already configured this. For X11, you want the original `main.py` (without Wayland typing functions).

[↑ Back to top](#-choose-your-display-server)

---

## Usage (Both Wayland & X11)

### Toggle Script (Recommended)

```bash
./toggle_stt.sh
```

- **First run:** Starts the application in background
- **Second run:** Stops the application
- Logs are saved to `/tmp/stt_typer.log`

### Direct Execution

```bash
uv run main.py
```

Recording will start immediately. Stop recording with `Ctrl+C` to transcribe and type the audio.

### System-wide Access

```bash
sudo ln -s $(pwd)/toggle_stt.sh /usr/local/bin/toggle-stt
toggle-stt
```

### Keyboard Shortcut

Add to your desktop environment's keyboard shortcuts:

| Setting | Value |
|---------|-------|
| **Command** | `/full/path/to/your/project/toggle_stt.sh` |
| **Key combination** | Your choice (e.g., `Super+S`) |

### Switching Between Wayland & X11

If you switch display servers, re-run the installation:
```bash
./install.sh
```

The script will detect your new session type and swap files accordingly.

---

## How It Works

The application records audio from your microphone until you stop it with Ctrl+C. It then uploads the audio file to GLM Audio API (glm-asr-2512) for transcription and automatically types the transcribed text. The system supports multiple languages for transcription.

### How File Swapping Works

**During installation** (`./install.sh`):

| Session Type | Action |
|-------------|--------|
| **Wayland detected** | Ensures `main.py` is the Wayland version (swaps if needed) |
| **X11 detected** | Swaps `main.py.backup` → `main.py` (puts Wayland version as backup) |

The session check happens **once during installation** - no need to detect every time you run the app. The files remain swapped appropriately.

---

## System Requirements

- **Python**: 3.13 or higher
- **Microphone**: Working microphone with proper system permissions
- **Display Server**: Wayland or X11
- **API Key**: GLM API key from [Z.AI](https://z.ai/manage-apikey/apikey-list)

---

## Troubleshooting

### Wayland Issues

**Typing doesn't work:**
1. Check uinput permissions: `ls -l /dev/uinput`
2. Ensure user is in `input` group: `groups`
3. Try installing `wtype` as a fallback
4. Check logs: `tail -f /tmp/stt_typer.log`

**Permission denied on /dev/uinput:**
```bash
sudo chmod 666 /dev/uinput
# For permanent fix, see the uinput setup section above
```

### X11 Issues

**Typing doesn't work:**
- Ensure you're using the original `main.py` (not Wayland version)
- Check that X11 automation libraries are working
- Check logs: `tail -f /tmp/stt_typer.log`

### General Issues

**Python module not found:**
```bash
uv sync
```

**API key errors:**
- Verify `.env` file contains a valid key
- Get a new key from: https://z.ai/manage-apikey/apikey-list

**Transcription fails with rate limit errors:**
- Add more API keys (GLM_API_KEY_2, GLM_API_KEY_3, etc.) to your `.env` file
- The system will automatically rotate through available keys

---

## License

This fork maintains the same license as the original [stt-typer](https://github.com/vertuzz/stt-typer) project.

## Links

- **Original Repository**: https://github.com/vertuzz/stt-typer
- **Z.AI API Management**: https://z.ai/manage-apikey/apikey-list
- **GLM Documentation**: https://docs.z.ai/llms.txt

---

[↑ Back to top](#-choose-your-display-server)
