# AI Programmer Prompt: Whisper-based STT Typer Implementation

## Project Overview

Implement a **dead simple, user-friendly** Speech-to-Text (STT) typing application for Linux that captures microphone audio and automatically types the transcribed text using local Whisper AI models. This is a complete replacement for cloud-based APIs (Gemini/GLM) with a focus on **extreme ease of use** - anyone should be able to install and use this without technical knowledge.

**Core Philosophy:** Make it as simple as installing a mobile app. No manual configuration, no technical setup, no command-line expertise required.

## Core Requirements

### 0. **Extreme Ease of Use** (MOST IMPORTANT)

**Installation must be automatic:**
- Single `./install.sh` command that does everything
- Auto-detect system (Wayland/X11, Python version, etc.)
- Auto-install all system dependencies
- Auto-setup Python environment
- Auto-configure microphone permissions
- Download Whisper models automatically
- Create desktop shortcuts/keyboard bindings
- Test everything during installation

**User experience after installation:**
- Press keyboard shortcut → App starts working
- No configuration files to edit
- No terminal commands needed
- No technical knowledge required
- "Just works" like a mobile app

### 1. **Privacy & Cost**
- 100% offline operation after initial model download
- No API calls, no usage fees, no rate limits
- All processing happens locally on the user's machine

### 2. **Performance**
- Async model loading during recording (no waiting)
- Fast transcription using optimized Whisper implementation
- GPU acceleration with auto-detection (CUDA support)
- Automatic model fallback on memory errors (small → tiny)

### 3. **Language Support**
- Bengali mode: Output in Bengali (বাংলা), translate other languages to Bengali
- English mode: Translate everything to English
- Auto-detect source language when needed

### 4. **User Experience**
- Instant recording start (no warmup delay)
- Clear visual/audio feedback for all states
- Graceful error handling with helpful solutions
- Background operation with logging

## Technical Specifications

### **Architecture Requirements**

**Installation & Setup (CRITICAL - Make This Foolproof):**

**install.sh must handle:**
```bash
#!/bin/bash
# This script must make installation completely automatic

echo "🎙️ STT Typer - Whisper Edition"
echo "Installing..."

# 1. Detect system
echo "Detecting your system..."
# Detect Wayland vs X11
# Detect Python version
# Detect available dependencies

# 2. Install system dependencies
echo "Installing system dependencies..."
# Auto-install: portaudio, libnotify, canberra, etc.
# Use appropriate package manager (apt/dnf/pacman)

# 3. Setup Python environment
echo "Setting up Python environment..."
# Install uv if needed
# Create virtual environment
# Install Python dependencies

# 4. Configure microphone
echo "Setting up microphone..."
# Test microphone access
# Set volume to 100%
# Configure permissions

# 5. Download Whisper models
echo "Downloading Whisper models (first time only)..."
# Download in background with progress bar
# Show download progress

# 6. Create desktop shortcuts
echo "Creating shortcuts..."
# Add to application menu
# Create keyboard shortcuts (Super+S or similar)
# Make scripts executable

# 7. Test installation
echo "Testing installation..."
# Run quick test
# Verify microphone works
# Verify typing works

# 8. Show success message
echo "✅ Installation complete!"
echo "Press Super+S to start recording"
```

**User guide should be:**
```
INSTALLATION:
1. chmod +x install.sh
2. ./install.sh
3. That's it!

USAGE:
- Press Super+S to start/stop recording
- Press Super+L to toggle language
- Or use desktop menu

TROUBLESHOOTING:
- If typing doesn't work: run ./install.sh again
- If microphone doesn't work: check system settings
- For help: check README.md or GitHub issues
```

**Simplified, practical structure:**
```
stt-typer/
├── main.py                 # Entry point & orchestration
├── whisper_transcriber.py  # Whisper transcription logic
├── audio_recorder.py       # Audio recording
├── wayland_typer.py        # Text typing methods
├── config.py               # Settings & configuration
├── .env                    # Configuration file
├── toggle_stt.sh           # Start/stop script
├── toggle_stt_lang.sh      # Language toggle script
└── README.md               # Documentation
```

### **Core Components**

#### **1. Whisper Transcriber (whisper_transcriber.py)**

**Requirements:**
- Use `faster-whisper` library (optimized CTranslate2 implementation)
- Support model sizes: tiny, base, small (default), medium, large-v3
- Async model loading in background thread
- GPU auto-detection with CPU fallback
- Model caching (~2GB for small model, cached in `~/.cache/huggingface/`)
- Automatic model fallback (small → tiny) on OOM errors

**Key Functions:**
```python
class WhisperTranscriber:
    def __init__(self, model_size="small", device="auto", compute_type="int8"):
        """Initialize with configuration"""

    def load_model_async(self):
        """Load model in background thread, return Future"""

    def transcribe(self, audio_path, language=None, translate=False):
        """Transcribe audio file, return text result"""

    def is_loaded(self):
        """Check if model is loaded"""
```

#### **2. Audio Recorder (audio_recorder.py)**

**Requirements:**
- Record in background thread (non-blocking)
- WAV format: 16kHz, mono, 16-bit PCM
- Graceful signal handling (SIGINT, SIGTERM)
- Clean up temporary files after transcription

**Key Functions:**
```python
class AudioRecorder:
    def start_recording(self):
        """Start recording in background thread"""

    def stop_recording(self):
        """Stop recording, return path to WAV file"""

    def is_recording(self):
        """Check if currently recording"""
```

#### **3. Wayland Typer (wayland_typer.py)**

**Requirements:**
- Multiple typing methods with automatic fallback
- Support Unicode text (Bengali characters)
- Copy to clipboard as ultimate fallback

**Typing Priority:**
1. uinput (evdev) - Direct kernel input
2. wtype - Wayland-native typing
3. ydotool - Alternative Wayland input
4. Clipboard - Manual paste fallback

**Key Functions:**
```python
class WaylandTyper:
    def type_text(self, text):
        """Type text using best available method"""

    def _try_method(self, method, text):
        """Try specific typing method"""
```

#### **4. Configuration (config.py)**

**Requirements:**
- Load from .env file
- Provide sensible defaults
- Support Bengali/English mode toggle
- Configurable model selection

**Environment Variables:**
```bash
WHISPER_MODEL=small              # tiny/base/small/medium/large
WHISPER_DEVICE=auto              # auto/cpu/cuda
WHISPER_COMPUTE_TYPE=int8        # float16/int8/float32
BENGALI_MODE=0                   # 0=English, 1=Bengali
AUDIO_FILE=/tmp/stt_recording.wav
LOG_FILE=/tmp/stt_typer.log
TYPING_DELAY=0.01
```

#### **5. Main Application (main.py)**

**Requirements:**
- Orchestrate all components
- Async model loading during recording
- Proper signal handling
- Comprehensive error handling
- Logging to file

**Application Flow:**
```
1. Load configuration
2. Set up signal handlers (SIGINT, SIGTERM)
3. Start audio recording immediately
4. Start loading Whisper model in background
5. User speaks... then presses Ctrl+C
6. Wait for model to finish loading (if still loading)
7. Transcribe audio with automatic fallback
8. Type the transcribed text
9. Show success notification
10. Clean up resources
```

## Implementation Standards

### **Code Quality Requirements**

1. **Error Handling**
   - Try-except blocks for all I/O operations
   - Specific error types (OOM, audio format, transcription failed)
   - User-friendly error messages with solutions
   - Never crash silently - always log errors

2. **Logging**
   - Use Python logging module
   - Log to file (`/tmp/stt_typer.log`)
   - Log levels: INFO for normal operations, ERROR for failures
   - Include timestamps and context

3. **Thread Safety**
   - Proper locking for shared resources
   - Thread-safe audio recording
   - Thread-safe model loading
   - Clean thread shutdown

4. **Resource Management**
   - Explicit cleanup (file handles, threads, memory)
   - Proper exception handling in cleanup code
   - Unload model after transcription to free RAM
   - Remove temporary audio files

### **Performance Requirements**

1. **Async Operations**
   - Model loading must not block recording start
   - Recording must start immediately (<100ms delay)
   - Model loading progress indication

2. **Memory Efficiency**
   - Unload model after transcription
   - Clean up audio files after processing
   - Use appropriate data types (int8 vs float16)

3. **Optimization**
   - Use int8 quantization for CPU
   - Use float16 for GPU (CUDA)
   - Profile bottlenecks and optimize

### **Testing Requirements**

1. **Unit Tests**
   - Test each component independently
   - Mock external dependencies (audio, typing)
   - Test error conditions and edge cases

2. **Integration Tests**
   - Test full recording → transcription → typing flow
   - Test model fallback behavior
   - Test error recovery

3. **Manual Testing Checklist**
   - [ ] Application starts without errors
   - [ ] Recording starts immediately
   - [ ] Model loads successfully
   - [ ] Transcription produces correct text
   - [ ] Text types correctly
   - [ ] Bengali mode works
   - [ ] English mode works
   - [ ] Error handling works
   - [ ] Resources cleaned up properly

## User Experience Requirements

### **Visual Feedback**

**Notifications (using notify-send):**
- Start: "🎙️ Recording Started - Speak now..."
- Stop: "⏹️ Recording Stopped - Transcribing..."
- Done: "✅ Text Typed - [preview of text]"
- Error: "❌ Error - [error message with solution]"

### **Audio Feedback**

**System sounds (using canberra-gtk-play):**
- Start: "device-added" sound
- Stop: "device-removed" sound
- Done: "message-new-instant" sound
- Error: "dialog-error" sound

### **Script Behavior**

**toggle_stt.sh:**
- First run: Start app in background
- Second run: Stop app
- Show notifications for each action
- Log to `/tmp/stt_typer.log`

**toggle_stt_lang.sh:**
- Toggle BENGALI_MODE between 0 and 1
- Show notification of current mode
- Restart app if running

## Dependencies

```python
# Core dependencies
faster-whisper>=1.0.0     # Optimized Whisper implementation
ctranslate2>=4.0.0        # Fast inference engine
pyaudio>=0.2.11           # Audio recording
python-dotenv>=1.0.0      # Configuration management

# System dependencies (for users to install)
# - portaudio19-dev (for PyAudio)
# - libnotify-bin (for notifications)
# - libcanberra-gtk3-module (for sounds)
# - wtype (Wayland typing, optional)
# - ydotool (Wayland typing, optional)
# - python3-evdev (uinput typing, optional)
```

## Security & Privacy

1. **No API Keys** - Remove all API key logic
2. **No Telemetry** - No data collection or reporting
3. **No External Calls** - 100% local processing
4. **Model Source** - Use official HuggingFace models
5. **File Permissions** - Proper permissions for audio files and logs

## Configuration File (.env.example)

```bash
# Whisper Configuration
WHISPER_MODEL=small
WHISPER_DEVICE=auto
WHISPER_COMPUTE_TYPE=int8

# Language Configuration
BENGALI_MODE=0

# Audio Configuration
AUDIO_FILE=/tmp/stt_recording.wav
AUDIO_SAMPLE_RATE=16000
AUDIO_CHANNELS=1

# Logging
LOG_FILE=/tmp/stt_typer.log

# Typing
TYPING_DELAY=0.01

# Retry Configuration
MAX_RETRY_ATTEMPTS=3
ENABLE_MODEL_FALLBACK=1
```

## Performance Benchmarks

**Target performance on Intel i5-11300H (8 threads):**

| Model | 30s audio | RAM Usage | Accuracy |
|-------|----------|-----------|----------|
| tiny  | ~2s      | ~1GB      | Good     |
| small | ~4s      | ~2GB      | Great    |
| medium| ~8s      | ~5GB      | Excellent|

**Requirements:**
- Recording start: <100ms delay
- Model loading: Async (no user wait)
- Transcription: <10s for 60s audio (small model)

## Error Handling Scenarios

**1. Model Download Failed**
```
Error: "Failed to download Whisper model"
Solution: "Check internet connection. Model will be cached after first download (~2GB for small model)."
```

**2. Out of Memory**
```
Error: "System ran out of memory during transcription"
Solution: "Try: 1) Close other apps, 2) Use smaller model (WHISPER_MODEL=tiny), 3) Add more RAM"
Action: Automatically retry with tiny model
```

**3. Audio Recording Failed**
```
Error: "Failed to record audio"
Solution: "Check microphone permissions and connection"
Action: Log detailed error, notify user
```

**4. Typing Failed**
```
Error: "Failed to type text"
Solution: "Text copied to clipboard. Paste manually with Ctrl+V"
Action: Copy to clipboard, show notification
```

## Professional Standards

### **Code Style**
- Follow PEP 8 guidelines
- Use type hints where appropriate
- Docstrings for all classes and functions
- Maximum line length: 100 characters
- Use f-strings for string formatting

### **Documentation**
- Clear README with installation instructions
- Inline comments for complex logic
- Usage examples
- Troubleshooting section

### **Version Control**
- Meaningful commit messages
- Clean .gitignore (exclude .env, __pycache__, etc.)
- No API keys or sensitive data in repository

### **Testing**
- Test on both Wayland and X11
- Test with different microphone configurations
- Test with very long recordings (5+ minutes)
- Test error conditions (no mic, no disk space, etc.)

## Success Criteria

The implementation is successful when:

1. ✅ **Functionality**
   - Records audio from microphone
   - Transcribes accurately using Whisper
   - Types text correctly
   - Supports Bengali and English modes

2. ✅ **Performance**
   - Recording starts instantly
   - Model loads in background
   - Transcription completes in reasonable time
   - No memory leaks or resource issues

3. ✅ **Reliability**
   - Handles errors gracefully
   - Provides helpful error messages
   - Automatic fallback on OOM
   - Clean resource cleanup

4. ✅ **User Experience**
   - Clear feedback for all operations
   - Intuitive to use
   - Works offline after model download
   - Professional feel

5. ✅ **Code Quality**
   - Clean, readable code
   - Proper error handling
   - Well-documented
   - Follows best practices

## Important Notes

1. **Keep it Simple** - Don't over-engineer. Focus on practical, working solution.
2. **User-First** - Prioritize user experience over technical elegance.
3. **Test Thoroughly** - Test all features before considering it complete.
4. **Document Everything** - Clear documentation is essential for maintenance.
5. **Performance Matters** - Users want fast, responsive applications.

## Final Deliverable

### **Required Files:**

1. **install.sh** - Automatic installation script
   - Must handle everything automatically
   - Clear progress messages
   - Error handling with solutions
   - Works on Ubuntu/Debian/Fedora/Arch

2. **main.py** - Main application
   - Clean, simple code
   - Well-documented
   - Robust error handling

3. **toggle_stt.sh** - Easy start/stop script
   - Background operation
   - PID management
   - Notifications

4. **toggle_stt_lang.sh** - Language toggle
   - Simple operation
   - Clear feedback

5. **README.md** - User-friendly documentation
   - Simple installation instructions
   - Clear usage guide
   - Troubleshooting section
   - Screenshots/diagrams if possible

6. **.env.example** - Configuration template
   - Well-commented
   - Sensible defaults
   - All options explained

### **README.md Structure:**

```markdown
# STT Typer - Whisper Edition

🎙️ **Speech-to-text typing for Linux using local AI**

## Features
- ✅ Works offline - no internet needed
- ✅ Free - no API costs
- ✅ Private - all processing happens locally
- ✅ Fast - transcribes in seconds
- ✅ Multi-language - Bengali & English support

## Quick Start (3 steps)

### 1. Install
\`\`\`bash
chmod +x install.sh
./install.sh
\`\`\`

### 2. Use
- Press **Super+S** to start/stop recording
- Press **Super+L** to toggle language
- Or find "STT Typer" in your application menu

### 3. Done!
Your speech is automatically transcribed and typed.

## How It Works
1. Press shortcut to start recording
2. Speak into your microphone
3. Press shortcut again to stop
4. Your speech appears as text automatically

## System Requirements
- Linux (Wayland or X11)
- Microphone
- 2GB RAM minimum (4GB recommended)

## Troubleshooting
**Problem:** Typing doesn't work
**Solution:** Run `./install.sh` again

**Problem:** Microphone not working
**Solution:** Check system microphone settings

**Problem:** App is slow
**Solution:** First run downloads models (~2GB), then it's fast

## Advanced Usage
[Configuration options, custom shortcuts, etc.]

## Support
- GitHub Issues: [link]
- Documentation: [link]
```

The implementation must be **production-ready, well-tested, and provide an excellent user experience for non-technical users.**
