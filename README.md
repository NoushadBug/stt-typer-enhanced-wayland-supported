# STT Typer - Whisper Edition

🎙️ **Offline speech-to-text typing for Linux using local AI**

STT Typer is a dead-simple, privacy-focused application that captures speech from your microphone and automatically types it into any active window. It uses the `faster-whisper` implementation of OpenAI's Whisper models for high-speed, local transcription.

## Features
- ✅ **100% Offline** - No API calls, no usage fees, no data leaves your machine.
- ✅ **Private** - All processing happens locally on your computer.
- ✅ **Fast** - Uses optimized `faster-whisper` with optional GPU acceleration.
- ✅ **Multi-language** - Supports Bengali (বাংলা) and English modes.
- ✅ **Auto-Typing** - Automatically types transcribed text into any application.
- ✅ **Visual/Audio Feedback** - Notifications and sounds for all states.

## Quick Start

### 1. Install
Download the project and run the automatic installer:
```bash
chmod +x install.sh
./install.sh
```

### 2. Configure Keyboard Shortcuts (Recommended)
For the best experience, add these commands to your system's keyboard shortcuts (e.g., in GNOME, KDE, or Sway settings):

- **Toggle Recording:** `path/to/stt-typer/toggle_stt.sh` (Suggested: `Super+S`)
- **Toggle Language:** `path/to/stt-typer/toggle_stt_lang.sh` (Suggested: `Super+L`)

### 3. Usage
1. Press your "Toggle Recording" shortcut.
2. Speak clearly into your microphone.
3. Press the shortcut again to stop.
4. The application will transcribe your speech and type it out automatically!

## System Requirements
- **OS:** Linux (Wayland or X11)
- **Memory:** 2GB RAM minimum (4GB recommended for 'small' model)
- **Disk:** ~2GB for model caching
- **Software:** `python3`, `portaudio`, `libnotify`, `libcanberra`

## Configuration
You can customize the application by editing the `.env` file:
- `WHISPER_MODEL`: Choose between `tiny`, `base`, `small` (default), `medium`, or `large-v3`.
- `WHISPER_DEVICE`: Set to `cuda` for GPU acceleration or `cpu` (default).
- `BENGALI_MODE`: Set to `1` for Bengali output, `0` for English.

## Troubleshooting
- **Typing doesn't work on Wayland:** Ensure you have `wtype` installed or that you have set up `uinput` permissions (the installer attempts this).
- **No audio captured:** Check your system's default microphone and volume levels.
- **App is slow:** The first run downloads the models. Subsequent runs are much faster.

## License
MIT
