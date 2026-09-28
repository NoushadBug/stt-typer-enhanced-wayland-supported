# STT Typer

> **A powerful speech-to-text application that transcribes your voice and automatically types the text**

Automatically transcribe your speech and have it typed directly into any application. Perfect for dictation, hands-free typing, and accessibility needs.

---

## Quick Start

```bash
# Clone the repository
git clone <repository-url>
cd stt-typer

# Run the installer (auto-detects Wayland/X11)
chmod +x install.sh
./install.sh

# Start using it
./toggle_stt.sh
```

---

## Table of Contents

- [Features](#features)
- [How It Works](#how-it-works)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Advanced Configuration](#advanced-configuration)
- [Troubleshooting](#troubleshooting)
- [System Requirements](#system-requirements)

---

## Features

### Core Functionality
- 🎙️ **Voice Recording** - Record audio from your microphone
- 📝 **Automatic Transcription** - Transcribe speech using Google Gemini AI
- ⌨️ **Automatic Typing** - Text is automatically typed into your active window
- 🌍 **Multi-language Support** - Support for English, Bengali, and more
- 🔄 **API Key Rotation** - Automatic rotation to avoid rate limits
- 🔄 **Model Rotation** - Sequential model rotation for reliability

### Typing Control
- **Auto-typing Toggle** - Enable/disable automatic typing
- **Paste-only Mode** - Copy to clipboard without typing
- **CLI Flags** - Control typing behavior per session
- **Quick Toggle Script** - Switch modes instantly

### Enhanced Transcription
- **Smart Formatting** - Automatic punctuation, capitalization, and grammar
- **List Recognition** - Automatically formats spoken lists
- **Verbal Correction Handling** - Intelligently removes self-corrections
- **Technical Terms** - Proper capitalization of programming/API terms

### System Tray
- **Live Status Icon** - Idle (gray mic), recording (red mic), transcribing (animated spinner)
- **Language Letter** - Big blue "E" or green "ব" beside the mic, baked into the icon
- **Right-Click Menu** - Start/stop recording, switch language, toggle auto-typing, copy last output, retry a failed transcription
- **Error Attention** - Failures highlight the icon briefly via the tray's attention state
- **Failed-Recording Recovery** - When transcription fails (rate limit, API outage), the recording is kept and a **Retry last transcription** item appears in the menu
- **Compositor-Agnostic** - StatusNotifierItem over D-Bus: identical on Wayland and X11

### Platform Support
- **Wayland** - Full support for GNOME, KDE, Sway, Hyprland, etc.
- **X11** - Support for Xfce, LXQt, i3, Openbox, etc.
- **Auto-detection** - Automatically detects your display server

---

## How It Works

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  Your Voice     │ -> │  Google Gemini  │ -> │  Typed Text     │
│  (Microphone)   │    │  AI Transcription│    │  (Any App)      │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

1. **Recording**: Press the shortcut key to start recording
2. **Stop**: Press again to stop recording (Ctrl+C if running directly)
3. **Transcription**: Audio is sent to Google Gemini API — inline in the
   request (no upload step) for recordings up to 15 MB, which keeps the
   stop-press-to-text latency low; larger files fall back to the Files API
4. **Typing**: Transcribed text is automatically typed into your active application

---

## Installation

### Method 1: Automated Installation (Recommended)

The installer automatically detects your display server (Wayland/X11) and configures everything:

```bash
chmod +x install.sh
./install.sh
```

**What the installer does:**
- Detects your display server (Wayland or X11)
- Installs required system dependencies
- Sets up Python virtual environment
- Configures uinput permissions (Wayland)
- Prompts for your Google API key
- Creates configuration files
- Sets up toggle scripts

### Method 2: Manual Installation

#### Step 1: Install System Dependencies

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install python3-tk python3-dev alsa-utils pulseaudio-utils \
                 scrot xclip git curl portaudio19-dev libnotify-bin \
                 libcanberra-gtk3-module wtype
```

**Fedora/RHEL:**
```bash
sudo dnf install tkinter python3-devel alsa-utils pulseaudio-utils \
                 scrot xclip git curl portaudio-devel libnotify \
                 libcanberra-gtk3 wtype
```

**Arch Linux:**
```bash
sudo pacman -S --noconfirm tk python alsa-utils pulseaudio scrot \
                 xclip git curl portaudio libnotify libcanberra wtype
```

#### Step 2: Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd stt-typer

# Install uv (Python package manager)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install Python dependencies
uv sync
```

#### Step 3: Configure uinput Permissions (Wayland Only)

**Temporary (lost on reboot):**
```bash
sudo chmod 666 /dev/uinput
```

**Permanent (recommended):**
```bash
# Add user to input group
sudo usermod -aG input $USER

# Create udev rule
echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' | \
  sudo tee /etc/udev/rules.d/99-uinput.rules

# Log out and back in for group changes to take effect
```

#### Step 4: Configure API Key

```bash
# Create .env file from example
cp .env.example .env

# Edit .env and add your API key
nano .env  # or use your preferred editor
```

Add your Google API key:
```bash
GOOGLE_API_KEY=your_actual_api_key_here
```

**Get your API key from:** https://aistudio.google.com/app/apikey

---

## Configuration

### Environment Variables

Edit `.env` file to configure the application:

```bash
# Google API Keys (supports multiple keys for rotation)
GOOGLE_API_KEY=your_first_api_key
GOOGLE_API_KEY_2=your_second_api_key
GOOGLE_API_KEY_3=your_third_api_key

# Bengali Mode (0=English, 1=Bengali)
BENGALI_MODE=0

# Auto Typing (1=enabled, 0=disabled/paste-only)
AUTO_TYPE_ENABLED=1

# Last used model (auto-updated, don't edit manually)
LAST_USED_MODEL=gemini-2.5-flash
```

### API Key Configuration

**Single API Key:**
```bash
GOOGLE_API_KEY=your_api_key_here
```

**Multiple API Keys (for rotation):**
```bash
GOOGLE_API_KEY=your_first_api_key
GOOGLE_API_KEY_2=your_second_api_key
GOOGLE_API_KEY_3=your_third_api_key
# Add more as needed
```

**Get API Keys:** Visit [Google AI Studio](https://aistudio.google.com/app/apikey)

### Custom Model List (Optional)

By default, the app uses these models in order:
- `gemini-3.7-flash` (stable, newest and most capable Flash)
- `gemini-3.6-flash` (stable, balanced speed/multimodal)
- `gemini-3-flash-preview` (latest gen, preview)
- `gemini-3.5-flash-lite` (stable, fastest and cheapest of 3.5)
- `gemini-3.1-flash-lite` (stable, low cost)

To use custom models:
```bash
GEMINI_MODELS=gemini-3.7-flash,gemini-3.6-flash,gemini-3-flash-preview
```

---

## Usage

### Basic Usage

#### Toggle Script (Start/Stop)

```bash
./toggle_stt.sh
```

- **First run**: Starts recording in background
- **Second run**: Stops recording and transcribes
- Shows notification with current status
- Logs saved to `/tmp/stt_typer.log`

#### Direct Execution

```bash
uv run main.py
```

- Recording starts immediately
- Press `Ctrl+C` to stop and transcribe

### Language Toggle

Switch between English and Bengali transcription:

```bash
./toggle_stt_lang.sh
```

- Toggles between English and Bengali mode
- Shows notification indicating selected language
- Automatically restarts application in new mode

### Typing Control

#### Environment Variable Method

Edit `.env` file:
```bash
# Disable automatic typing (paste-only mode)
AUTO_TYPE_ENABLED=0

# Enable automatic typing
AUTO_TYPE_ENABLED=1
```

#### Quick Toggle Script

```bash
./toggle_auto_type.sh
```

- Instantly toggles between auto-typing and paste-only mode
- Shows desktop notification
- Updates `.env` file automatically

#### CLI Flags (Per Session)

```bash
# Disable automatic typing for this session
uv run main.py --no-type
uv run main.py --paste-only

# Enable automatic typing for this session
uv run main.py --type
```

**Priority Order:** CLI flags > Environment variable > Default (enabled)

### Keyboard Shortcuts

Add to your desktop environment's keyboard shortcuts:

| Action | Command | Suggested Key |
|--------|---------|---------------|
| Start/Stop Recording | `/full/path/to/toggle_stt.sh` | `Super+S` |
| Toggle Language | `/full/path/to/toggle_stt_lang.sh` | `Super+L` |
| Toggle Auto-type | `/full/path/to/toggle_auto_type.sh` | `Super+T` |

### System-wide Access

```bash
# Create symlinks for system-wide access
sudo ln -s $(pwd)/toggle_stt.sh /usr/local/bin/toggle-stt
sudo ln -s $(pwd)/toggle_stt_lang.sh /usr/local/bin/toggle-lang
sudo ln -s $(pwd)/toggle_auto_type.sh /usr/local/bin/toggle-type

# Use from anywhere
toggle-stt      # Start/stop recording
toggle-lang    # Toggle language
toggle-type    # Toggle auto-typing
```

---

## System Tray

An optional system tray icon shows the live STT state and lets you control
it from the mouse. It is a separate, very lightweight daemon (pure Python
D-Bus, no Qt/GTK) that watches the STT process — the hotkeys and
notifications work exactly as before, with or without the tray.

```
┌───────────────────────────────┐
│ Stop Recording                │  ← toggles with "Start Recording"
│ Language - Bangla             │  ← toggles with "Language - EN"
│ Auto Typing - On              │  ← toggles with "Auto Typing - Off"
│ ───────────────────────────── │
│ Copy Last Output              │
│ Retry last transcription      │  ← only while a failed recording is kept
│ Restart Service               │  ← full restart: STT session + tray
│ Quit Tray                     │
└───────────────────────────────┘
```

**Retry last transcription** appears only after a session's transcription
failed (all keys/models rate limited, API outage, ...). The failed
recording is kept at `~/.cache/stt-typer/pending-retry.wav` (with the
language it was recorded in), and clicking the item re-runs the full
pipeline on it - no new recording - then types/pastes the text as usual.
A successful retry (or any later successful session) clears the kept
recording; a failed retry keeps it, so you can try again later.

Every control is a flat toggle: the label shows the current value and
flips when clicked (start/stop takes effect immediately; the language
switch restarts a running session in the other language; auto-typing
applies from the next session). After each control click the tray
daemon refreshes itself - it quits and restarts in-place (same pid,
~0.2 s) so the icon and menu are rebuilt from current state.

### What the icon shows

| State | Icon | Detail |
|-------|------|--------|
| Idle | Gray microphone + big language letter | E (blue) / ব (green), slightly smaller than the mic |
| Recording | **White mic + white letter on a pulsing red plate that fills the icon (heartbeat animation)** | Plate swells/dims in a lub-dub rhythm |
| Transcribing | Dimmed mic + **animated spinner** | Language letter stays visible |
| Error | Big red "!" beside the dimmed mic | Tray highlights until ~2.5 s after failure |

Icons are served in native sizes (16/24/32/48 px, with bolder strokes on
the small sizes) so hosts render them crisp at their panel size. If the
icon looks too small on GNOME/Zorin, adjust the extension's display size:

```bash
gsettings set org.gnome.shell.extensions.zorin-appindicator icon-size 20
```

Left-click toggles start/stop; middle-click switches language.

### Setup

```bash
# during installation, answer "Y" to the tray prompt, or manually:
uv sync --extra tray
./stt-tray                     # run now
./stt-tray --diagnose          # inspect environment + tray host detection
```

The installer also offers to add it to autostart (`~/.config/autostart/stt-tray.desktop`).

### Requirements & compositor support

The tray speaks the freedesktop **StatusNotifierItem (AppIndicator) D-Bus
protocol**, which is served by the desktop shell rather than the display
server — that is why the same implementation works on **Wayland and X11**:

- **GNOME** — needs the [AppIndicator and KStatusNotifierItem Support](https://extensions.gnome.org/extension/615/) extension (very common; Zorin/Ubuntu often ship it)
- **KDE Plasma** — works out of the box
- **XFCE / MATE / LXQt (recent)** — work with their status-notifier plugins
- **Sway / Hyprland + waybar** — enable waybar's `tray` module

Run `./stt-tray --diagnose` to see exactly what is detected on your system.

### How it works (architecture)

```
main.py ──writes──▶ state file ──polled (300 ms)──▶ stt_tray daemon ──D-Bus──▶ desktop shell
   ▲                   ($XDG_RUNTIME_DIR)              (SNI + DBusMenu)      (tray host)
   └── reuses toggle_stt.sh / toggle_stt_lang.sh / toggle_auto_type.sh via menu actions
```

- `main.py` publishes lifecycle state (`recording`/`processing`/`idle`/`error`)
  to a tiny JSON file; the tray watches it by `stat()` and an O(1) pid
  liveness check (`os.kill(pid, 0)`) — no polling subprocesses.
- The daemon is single-instance (D-Bus name guard), survives shell restarts
  (re-registers when the StatusNotifierWatcher comes back), and reuses the
  existing toggle scripts for its menu actions so tray and hotkeys always
  behave identically.
- Source: [`stt_tray/`](stt_tray/) package — `state`, `platform`, `icons`,
  `dbusmenu`, `sni`, `controller`.
- Unit tests: `uv run --extra tray python -m unittest discover -s tests`

---

## Advanced Configuration

### API Key & Model Rotation

The application uses intelligent rotation to avoid rate limits:

**How It Works:**

1. **API Keys**: Randomly selected for load balancing
2. **Models**: Used sequentially (#1 → #2 → #3...)
3. **Failure Handling**: Failed keys/models are temporarily skipped
4. **Persistence**: Last used model saved to `.env`

**Combined Strategy:**
- When transcription fails, both the current API key AND model are marked as failed
- System retries with a new combination
- Continues until successful or all combinations exhausted

**Example with Multiple Keys:**
- 3 API keys × 5 models = 15 possible combinations
- Maximum resilience against rate limiting

### Transcription Enhancement

The app automatically enhances your transcription:

**Punctuation & Capitalization:**
- Adds periods, commas, question marks
- Capitalizes sentences and proper nouns
- Uses quotation marks for quotes

**Grammar Correction:**
- Fixes common grammatical errors
- Ensures proper sentence structure
- Removes excessive filler words

**List Formatting:**
- Detects spoken lists ("I need three things...")
- Formats as numbered lists
- Each item on separate line

**Verbal Corrections:**
- Removes self-corrections ("no sorry", "wait actually")
- Keeps only the final corrected version
- Example: "Call John, no sorry, call Jane" → "Call Jane."

**Technical Terms:**
- Properly capitalizes: API, JSON, HTTP, REST, SQL, XML
- Recognizes code-related terms
- Keeps variable/function names as spoken

### Paste-only Mode

When auto-typing is disabled (`AUTO_TYPE_ENABLED=0`):

1. Text is transcribed normally
2. Text is copied to clipboard automatically
3. Desktop notification: "Text in clipboard (paste-only mode)"
4. Manual paste with `Ctrl+V` when needed

**Use Cases:**
- Sensitive applications where auto-typing is disruptive
- Quick transcription without immediate typing
- Reviewing text before pasting
- Multi-step editing workflows

---

## Troubleshooting

### Wayland Issues

**Typing doesn't work:**
```bash
# Check uinput permissions
ls -l /dev/uinput

# Ensure user is in input group
groups

# Fix permissions temporarily
sudo chmod 666 /dev/uinput

# Check logs
tail -f /tmp/stt_typer.log
```

**Install wtype as fallback:**
```bash
sudo apt install wtype  # Ubuntu/Debian
sudo dnf install wtype  # Fedora
yay -S wtype            # Arch (AUR)
```

### X11 Issues

**Typing doesn't work:**
- Ensure you're using the correct `main.py` version
- Verify X11 automation libraries are installed
- Check logs: `tail -f /tmp/stt_typer.log`

### General Issues

**Python module not found:**
```bash
uv sync
```

**API key errors:**
- Verify `.env` file contains valid key
- Check key at: https://aistudio.google.com/app/apikey
- Try a different API key if you have multiple configured

**Microphone not working:**
```bash
# Test microphone
pactl list sources

# Check microphone volume
pactl get-default-source
```

**Permission denied errors:**
```bash
# For /dev/uinput (Wayland)
sudo chmod 666 /dev/uinput

# For audio
sudo usermod -aG audio $USER
```

**Rate limit errors:**
- The app automatically rotates keys and models
- Add more API keys to `.env` if needed
- Wait a few minutes, then use **Retry last transcription** in the tray menu - the failed recording is kept for you

### Getting Help

1. **Check logs**: `tail -f /tmp/stt_typer.log`
2. **Verify configuration**: Check `.env` file
3. **Test microphone**: Use system sound recorder
4. **Test API key**: Try it in Google AI Studio

---

## System Requirements

### Required

- **Python**: 3.13 or higher
- **Microphone**: Working microphone with system permissions
- **Display Server**: Wayland or X11
- **API Key**: Google Gemini API key

### Recommended

- **RAM**: 2GB or more
- **Network**: Stable internet connection for API calls
- **Storage**: 100MB for installation

### Supported Distributions

- Ubuntu 20.04+
- Debian 11+
- Fedora 35+
- Arch Linux
- Other Linux distributions with Wayland/X11 support

---

## License

This project maintains the same license as the original [stt-typer](https://github.com/vertuzz/stt-typer).

## Credits

Fork of the original [stt-typer](https://github.com/vertuzz/stt-typer) by [vertuzz](https://github.com/vertuzz).

### What's Different

This fork adds:
- Full Wayland support with uinput-based typing
- Multiple typing fallback methods
- API key and model rotation
- Enhanced transcription with formatting
- Auto-typing toggle functionality
- Improved list and verbal correction handling

---

## Links

- **Original Repository**: https://github.com/vertuzz/stt-typer
- **Google AI Studio**: https://aistudio.google.com/
- **Get API Key**: https://aistudio.google.com/app/apikey

---

**Version**: 2.0 (Wayland Enhanced)

> **Transform your voice into text - automatically typed into any application**
