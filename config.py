import os
from dotenv import load_dotenv

load_dotenv()

# Whisper Configuration
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")

# Language Configuration
BENGALI_MODE = os.getenv("BENGALI_MODE", "0") == "1"

# Audio Configuration
AUDIO_FILE = os.getenv("AUDIO_FILE", "/tmp/stt_recording.wav")
AUDIO_SAMPLE_RATE = int(os.getenv("AUDIO_SAMPLE_RATE", "16000"))
AUDIO_CHANNELS = int(os.getenv("AUDIO_CHANNELS", "1"))

# Logging
LOG_FILE = os.getenv("LOG_FILE", "/tmp/stt_typer.log")

# Typing
TYPING_DELAY = float(os.getenv("TYPING_DELAY", "0.01"))

# Retry Configuration
MAX_RETRY_ATTEMPTS = int(os.getenv("MAX_RETRY_ATTEMPTS", "3"))
ENABLE_MODEL_FALLBACK = os.getenv("ENABLE_MODEL_FALLBACK", "1") == "1"
