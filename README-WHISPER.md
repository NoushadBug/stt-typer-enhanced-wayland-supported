# STT Typer - Whisper Edition

A Python application that captures speech from your microphone and automatically types the transcribed text using **local Whisper models**.

## 🎯 What's New in Whisper Edition

The Whisper edition provides several major improvements over the Gemini API version:

### ✅ **Privacy-Focused**
- **100% offline operation** - No data leaves your machine
- No API calls or cloud services
- Complete privacy for sensitive conversations

### ✅ **Cost-Free**
- **Zero API costs** - No usage fees or rate limits
- No API keys required
- Unlimited transcription

### ✅ **Performance**
- **Async model loading** - Start recording immediately, model loads in background
- **Fast transcription** - Using optimized `faster-whisper` library
- **Auto model fallback** - Tries small model, falls back to tiny if OOM

### ✅ **Reliability**
- **No rate limiting** - Transcribe as much as you want
- **No internet required** - Works offline after initial model download
- **Comprehensive error handling** - Clear error messages with solutions

---

## 🖥️ Choose Your Display Server

**Select your display server to see tailored installation instructions:**

| [**🟦 Wayland Users**](#wayland-installation) | [**🪟 X11 Users**](#x11-installation) |
|:---:|:---:|
| For GNOME, KDE Plasma, Sway, Hyprland, etc. | For Xfce, LXQt, i3, Openbox, etc. |

---

## Credits

This is a fork of the original [stt-typer](https://github.com/vertuzz/stt-typer) by [vertuzz](https://github.com/vertuzz), modified to use local Whisper models instead of cloud APIs.

---

## Features

- ✅ **Local transcription** using OpenAI's Whisper models
- ✅ **Offline operation** after initial model download
- ✅ **Multiple model sizes** (tiny/base/small/medium/large)
- ✅ **GPU acceleration** with auto-detection (CUDA)
- ✅ **Multi-language support** with automatic translation
- ✅ **Bengali and English modes**
- ✅ **Wayland support** with multiple typing methods
- ✅ **Automatic model fallback** (small → tiny on OOM)
- ✅ **Async model loading** during recording
- ✅ **No API costs or rate limits**
- ✅ **Privacy-focused** - all processing happens locally

---

## 🔄 How It Works

1. **Start recording** - Audio capture begins immediately
2. **Model loading** - Whisper model loads in background while you record
3. **Stop recording** - Press Ctrl+C to stop
4. **Transcription** - Audio is transcribed locally using Whisper
5. **Typing** - Transcribed text is typed automatically

**The Whisper Edition difference:** Everything happens locally on your machine. No API calls, no internet required (after first download), complete privacy.

---

## 🎛️ Whisper Model Comparison

| Model | Parameters | RAM | Speed | Accuracy | Use Case |
|-------|-----------|-----|-------|----------|----------|
| **tiny** | 39M | ~1GB | 16x realtime | Good | Quick notes, low-end machines |
| **base** | 74M | ~1.5GB | 12x realtime | Better | General use |
| **small** ⭐ | 244M | ~2GB | 8x realtime | Great | **Recommended for most users** |
| **medium** | 769M | ~5GB | 4x realtime | Excellent | High accuracy needed |
| **large-v3** | 1550M | ~10GB | 2x realtime | Best | Maximum accuracy |

**Recommendation:** Start with `small` model. It offers the best balance of speed, accuracy, and resource usage.

---

## 🟦 Wayland Installation

> **For:** GNOME, KDE Plasma, Sway, Hyprland, Wayfire, River, etc.

### Quick Install (Recommended)

```bash
chmod +x install.sh
./install.sh
```

The installation script will automatically detect Wayland and configure everything.

### Manual Wayland Setup

#### 1. Install System Dependencies

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install python3-tk python3-dev alsa-utils pulseaudio-utils \
    scrot xclip git curl portaudio19-dev libnotify-bin libcanberra-gtk3-module
```

**Fedora/RHEL:**
```bash
sudo dnf install tkinter python3-devel alsa-utils pulseaudio-utils \
    scrot xclip git curl portaudio-devel libnotify libcanberra-gtk3
```

**Arch Linux:**
```bash
sudo pacman -S --noconfirm tk python alsa-utils pulseaudio scrot \
    xclip git curl portaudio libnotify libcanberra
```

#### 2. Install Python Dependencies

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync
```

#### 3. Configure Environment

```bash
cp .env.example .env
nano .env  # or your preferred editor
```

Configure your settings (see [Configuration](#configuration) section).

#### 4. Setup uinput Permissions

**Quick (temporary, lost on reboot):**
```bash
sudo chmod 666 /dev/uinput
```

**Permanent (recommended):**
```bash
# Add user to input group
sudo usermod -aG input $USER

# Create udev rule
echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' \
    | sudo tee /etc/udev/rules.d/99-uinput.rules

# Log out and back in for group changes to take effect
```

---

## 🪟 X11 Installation

> **For:** Xfce, LXQt, i3, Openbox, KDE (X11 session), etc.

The Whisper edition uses Wayland typing methods by default. For X11, you may need to use clipboard-based typing or install additional tools.

Follow the Wayland installation steps, then install X11-specific typing tools if needed.

---

## 📋 Configuration

Edit `.env` file to configure STT Typer:

### Whisper Settings

```bash
# Model size (tiny/base/small/medium/large/large-v2/large-v3)
WHISPER_MODEL=small

# Device for inference (auto/cpu/cuda)
WHISPER_DEVICE=auto

# Compute type (float16/int8/int16/float32)
WHISPER_COMPUTE_TYPE=int8
```

### Language Settings

```bash
# Language mode (0=English, 1=Bengali)
BENGALI_MODE=0
```

### Audio Settings

```bash
# Audio configuration
AUDIO_SAMPLE_RATE=16000
AUDIO_CHANNELS=1
AUDIO_FILE=/tmp/stt_recording.wav
```

### Retry Settings

```bash
# Maximum retry attempts
MAX_RETRY_ATTEMPTS=3

# Enable model fallback (small → tiny on OOM)
ENABLE_MODEL_FALLBACK=1
```

---

## 🚀 Usage

### Toggle Script (Start/Stop)

```bash
./toggle_stt.sh
```

- **First run:** Starts the application in background
- **Second run:** Stops the application
- Shows notification with current language mode
- Logs saved to `/tmp/stt_typer.log`

### Language Toggle Script

Switch between Bengali and English modes:

```bash
./toggle_stt_lang.sh
```

### Direct Execution

```bash
uv run main.py
```

Recording will start immediately. Stop with `Ctrl+C` to transcribe.

### System-wide Access

```bash
sudo ln -s $(pwd)/toggle_stt.sh /usr/local/bin/toggle-stt
toggle-stt
```

---

## 🔧 Troubleshooting

### Model Download Issues

**Problem:** Model fails to download

**Solution:**
```bash
# Check internet connection
# Check disk space (need ~2GB for small model)
df -h

# Manually download model (will auto-download on first use)
# Models are cached in ~/.cache/huggingface/
```

### Out of Memory Errors

**Problem:** Transcription fails with OOM error

**Solution:**
```bash
# Use smaller model in .env
WHISPER_MODEL=tiny

# Or enable auto-fallback
ENABLE_MODEL_FALLBACK=1
```

### Typing Doesn't Work

**Problem:** Text is not being typed

**Solution:**
```bash
# Check uinput permissions
ls -l /dev/uinput

# Fix permissions
sudo chmod 666 /dev/uinput

# Or add user to input group (permanent)
sudo usermod -aG input $USER
```

### Slow Transcription

**Problem:** Transcription takes too long

**Solution:**
```bash
# Use smaller model
WHISPER_MODEL=small  # or tiny

# Enable GPU if available
WHISPER_DEVICE=cuda  # requires NVIDIA GPU

# Use int8 compute type
WHISPER_COMPUTE_TYPE=int8
```

---

## 📊 Performance Benchmarks

Benchmarks on Intel i5-11300H @ 3.10GHz, 8 threads:

| Model | 30s audio | 60s audio | RAM Usage |
|-------|----------|-----------|-----------|
| tiny | ~2s | ~4s | ~1GB |
| small | ~4s | ~8s | ~2GB |
| medium | ~8s | ~15s | ~5GB |

*Actual performance may vary based on hardware and audio complexity.*

---

## 🔒 Privacy & Security

- ✅ **No data collection** - No telemetry or analytics
- ✅ **No API calls** - All processing happens locally
- ✅ **No internet required** - Works offline after model download
- ✅ **Open source** - Code is fully auditable
- ✅ **Models from official sources** - Using HuggingFace model repository

---

## 🆚 Comparison: Gemini vs Whisper

| Feature | Gemini Edition | Whisper Edition |
|---------|---------------|-----------------|
| **Privacy** | Cloud processing | Local processing ✅ |
| **Cost** | API usage fees | Free ✅ |
| **Rate Limits** | Yes | No ✅ |
| **Internet Required** | Yes | No (after download) ✅ |
| **Accuracy** | Excellent | Good to Excellent |
| **Speed** | Fast | Fast (local) |
| **Setup** | API key required | Model download |

---

## 📝 License

This fork maintains the same license as the original [stt-typer](https://github.com/vertuzz/stt-typer) project.

---

## 🔗 Links

- **Original Repository:** https://github.com/vertuzz/stt-typer
- **OpenAI Whisper:** https://github.com/openai/whisper
- **faster-whisper:** https://github.com/SYSTRAN/faster-whisper

---

> **Whisper Edition** - Privacy-focused, cost-free speech-to-text typing for Linux
