# Whisper-based STT Typer Design Specification

**Date:** 2026-05-19
**Author:** Claude
**Status:** Approved

## Executive Summary

Replace cloud-based Gemini API transcription with local Whisper models for privacy, cost savings, and performance. Implementation uses faster-whisper library with async model loading, GPU auto-detection, and comprehensive error handling.

## Goals

1. **Privacy:** Complete offline operation, no data leaves the machine
2. **Cost:** Zero API costs
3. **Performance:** Fast transcription with async model loading
4. **Reliability:** Robust error handling with auto-retry fallback

## Architecture

### Component Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      STT Typer (Whisper)                     │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐     │
│  │  Audio      │    │  Model      │    │  Transcri-  │     │
│  │  Recorder   │───▶│  Loader     │───▶│  ber        │     │
│  │  (Thread)   │    │  (Thread)   │    │  (faster-   │     │
│  └─────────────┘    └─────────────┘    │   whisper)   │     │
│                                         └─────────────┘     │
│                                               │             │
│                                               ▼             │
│                                         ┌─────────────┐     │
│                                         │  Text       │     │
│                                         │  Processor  │     │
│                                         └─────────────┘     │
│                                               │             │
│                                               ▼             │
│                                         ┌─────────────┐     │
│                                         │  Wayland    │     │
│                                         │  Typer      │     │
│                                         └─────────────┘     │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

### Module Structure

```
stt-typer/
├── main.py                      # Entry point, orchestration
├── transcriber/
│   ├── __init__.py
│   ├── base.py                  # Abstract transcriber interface
│   ├── whisper_transcriber.py   # Whisper implementation
│   └── model_manager.py         # Model download, loading, caching
├── audio/
│   ├── __init__.py
│   └── recorder.py              # Async audio recording
├── output/
│   ├── __init__.py
│   ├── wayland_typer.py         # Wayland typing (uinput/wtype)
│   └── feedback.py              # User feedback (notifications)
├── config/
│   ├── __init__.py
│   └── settings.py              # Configuration management
└── utils/
    ├── __init__.py
    ├── errors.py                # Error types and handlers
    └── retry.py                 # Retry logic with fallback
```

## Components

### 1. Model Manager (transcriber/model_manager.py)

**Responsibilities:**
- Download Whisper models on first use
- Cache models locally (~2GB for small model)
- Async model loading in background thread
- GPU detection and device selection

**Interface:**
```python
class ModelManager:
    def load_model_async(model_size: str) -> Future
    def get_model() -> WhisperModel
    def is_loaded() -> bool
    def get_device_info() -> Dict[str, Any]
```

**Models:**
- Default: `small` (2GB, 244M params, ~32x real-time on CPU)
- Fallback: `tiny` (39M params, ~16x real-time)

### 2. Whisper Transcriber (transcriber/whisper_transcriber.py)

**Responsibilities:**
- Transcribe audio using loaded Whisper model
- Handle language detection and translation
- Support Bengali and English modes

**Interface:**
```python
class WhisperTranscriber:
    def transcribe(audio_path: str, language: str, translate: bool) -> str
    def detect_language(audio_path: str) -> str
```

**Language Modes:**
- **Bengali Mode:** Output in Bengali (বাংলা), translate other languages to Bengali
- **English Mode:** Output in English, translate all languages to English

### 3. Audio Recorder (audio/recorder.py)

**Responsibilities:**
- Async audio recording in background thread
- WAV file output (16kHz, mono, 16-bit)
- Signal handling for graceful shutdown

**Interface:**
```python
class AudioRecorder:
    def start_recording() -> None
    def stop_recording() -> str  # Returns path to audio file
    def is_recording() -> bool
```

### 4. Wayland Typer (output/wayland_typer.py)

**Responsibilities:**
- Type text using multiple fallback methods
- Support Unicode text (Bengali characters)
- Copy to clipboard for manual paste

**Fallback Chain:**
1. uinput (evdev) - Primary, works at kernel level
2. wtype - Wayland-native typing tool
3. ydotool - Alternative Wayland input
4. Clipboard - Manual paste fallback

### 5. Error Handler (utils/errors.py)

**Responsibilities:**
- Detailed error reporting with solutions
- Auto-retry with model fallback (small → tiny)
- Logging and user feedback

**Error Types:**
- `ModelNotFoundError` - Model needs download
- `TranscriptionError` - Transcription failed
- `OutOfMemoryError` - System OOM during transcription
- `AudioFormatError` - Invalid audio format

## Data Flow

### Normal Operation Flow

```
1. User triggers recording (shortcut/script)
   │
2. Audio recording starts immediately
   │
3. Model loading starts in background (async)
   │
4. User speaks, then stops recording (Ctrl+C)
   │
5. Wait for model to finish loading (if still loading)
   │
6. Transcribe audio with Whisper
   │
7. Process/translate text if needed
   │
8. Type text using Wayland methods
   │
9. Show success notification
```

### Error Recovery Flow

```
Transcription fails with small model
   │
   ├─→ Load tiny model (fallback)
   │     │
   │     ├─→ Success → Continue
   │     └─→ Failure → Show detailed error
   │
   └─→ Show error with specific solution
```

## Configuration

### Environment Variables (.env.whisper)

```bash
# Whisper Configuration
WHISPER_MODEL=small              # Model size: tiny/base/small/medium/large
WHISPER_DEVICE=auto              # Device: auto/cpu/cuda
WHISPER_COMPUTE_TYPE=int8        # Compute type: float16/int8/int32

# Language Configuration
BENGALI_MODE=0                   # 0=English, 1=Bengali

# Audio Configuration
AUDIO_SAMPLE_RATE=16000          # Sample rate in Hz
AUDIO_CHANNELS=1                 # Mono audio
AUDIO_FORMAT=paInt16             # 16-bit PCM

# Retry Configuration
MAX_RETRY_ATTEMPTS=3             # Max transcription retries
ENABLE_MODEL_FALLBACK=1          # Enable small→tiny fallback
```

## Implementation Details

### Async Model Loading

Model loading happens in parallel with audio recording:

```python
# Start recording immediately
recorder.start()

# Load model in background
model_future = model_manager.load_model_async("small")

# User speaks...

# Stop recording
audio_path = recorder.stop()

# Wait for model (should be ready by now)
model = model_future.result()

# Transcribe
text = transcriber.transcribe(model, audio_path)
```

### GPU Auto-Detection

```python
def detect_device() -> str:
    """Auto-detect best available device."""
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
    except ImportError:
        pass

    # Check for other accelerators
    # ... (ROCm, OpenVINO, etc.)

    return "cpu"  # Default to CPU
```

### Error Recovery

```python
def transcribe_with_retry(audio_path: str) -> str:
    """Transcribe with automatic model fallback."""
    for model_size in ["small", "tiny"]:
        try:
            return transcriber.transcribe(audio_path, model_size)
        except OutOfMemoryError:
            continue  # Try smaller model
        except Exception as e:
            handle_error(e)
            break

    raise TranscriptionError("All models failed")
```

## Performance Optimization

### 1. Model Caching

Models downloaded once and cached locally in `~/.cache/huggingface/`

### 2. Memory Management

- Unload model after transcription (free ~2GB RAM)
- Lazy loading (only load when needed)
- Explicit memory cleanup

### 3. CPU Optimization

- Use `int8` quantization for faster inference
- Set appropriate thread count based on CPU cores
- Profile and optimize hot paths

## Testing Plan

### Unit Tests

- Model manager: download, loading, caching
- Audio recorder: recording format, signal handling
- Transcriber: transcription, translation, language detection
- Error handler: retry logic, fallback behavior

### Integration Tests

- End-to-end recording → transcription → typing
- Model fallback behavior
- Error recovery flows
- Bengali/English mode switching

### Manual Testing

- Record and transcribe test audio
- Verify typed output matches transcription
- Test error conditions (OOM, invalid audio, etc.)
- Performance benchmarking

## Security & Privacy

- **No external API calls** - 100% offline operation
- **No telemetry** - No data collection or reporting
- **Local processing** - All audio stays on the machine
- **Model source** - Models from official HuggingFace repository

## Migration Path

### From Gemini to Whisper

1. Install Whisper dependencies
2. Download Whisper model (~2GB, one-time)
3. Update configuration file
4. Run with Whisper transcriber
5. Remove Gemini API keys (no longer needed)

### Rollback

Keep Gemini code in `main.py.backup` for easy rollback if needed.

## Success Criteria

- ✅ Transcription accuracy comparable to Gemini
- ✅ Transcription time < 10 seconds for 30 seconds of audio
- ✅ No API costs
- ✅ Works offline after initial model download
- ✅ Handles Bengali and English correctly
- ✅ Graceful error handling with user-friendly messages
