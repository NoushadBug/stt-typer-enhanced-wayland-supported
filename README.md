# STT Typer - Whisper Edition 🎙️

**Dead simple, user-friendly Speech-to-Text (STT) typing for Linux using local Whisper AI.**

Press a shortcut, speak, and your words are automatically typed into any application. Works 100% offline with no privacy concerns or API costs.

## Features
- ✅ **Offline Privacy** - Everything stays on your machine
- ✅ **Zero Cost** - No API fees or subscription
- ✅ **Extreme Ease of Use** - One-command installation
- ✅ **Fast & Accurate** - Uses optimized `faster-whisper`
- ✅ **Wayland & X11 Support** - Works on modern Linux desktops
- ✅ **Bengali & English** - Support for multiple languages with translation
- ✅ **Desktop Integration** - Appears in your application menu

## Quick Start (3 steps)

### 1. Install
```bash
chmod +x install.sh
./install.sh
```

### 2. Configure Shortcuts (Recommended)
Add these commands as system keyboard shortcuts:
- **Start/Stop Recording**: `/path/to/stt-typer/toggle_stt.sh` (e.g., assign to `Super+S`)
- **Toggle Language**: `/path/to/stt-typer/toggle_stt_lang.sh` (e.g., assign to `Super+L`)

### 3. Done!
Press your shortcut, speak, and your words appear instantly.

## Configuration

Settings are stored in the `.env` file:

- `WHISPER_MODEL`: tiny, base, small (default), medium, large-v3
- `WHISPER_DEVICE`: auto, cpu, cuda
- `BENGALI_MODE`: 0 (English), 1 (Bengali)
- `TYPING_DELAY`: Delay between characters during typing (default: 0.01)

## Requirements
- Linux (Ubuntu, Fedora, Arch, etc.)
- Python 3.13 or higher
- At least 2GB of RAM (4GB+ recommended)
- Working microphone

## Troubleshooting

**Typing doesn't work:**
- Ensure you've logged out and back in after installation.
- Run `sudo chmod 666 /dev/uinput` and restart the application.
- Check that `wtype` (Wayland) or `xdotool` (X11) is installed.

**Microphone issues:**
The app automatically attempts to unmute and set your microphone volume to 100%. If it fails, check your system's sound settings.

**Transcription is slow:**
The first run downloads the model. If it's still slow, try using a smaller model like `tiny` in your `.env` file.

## License
MIT
