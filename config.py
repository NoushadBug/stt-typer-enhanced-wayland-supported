import os
from dataclasses import dataclass
from enum import Enum
from dotenv import load_dotenv

load_dotenv()

class WhisperModelSize(Enum):
    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"

@dataclass
class Settings:
    whisper_model: WhisperModelSize = WhisperModelSize(os.getenv("WHISPER_MODEL", "small"))
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")

    bengali_mode: bool = os.getenv("BENGALI_MODE", "0") == "1"

    audio_sample_rate: int = int(os.getenv("AUDIO_SAMPLE_RATE", "16000"))
    audio_channels: int = int(os.getenv("AUDIO_CHANNELS", "1"))
    audio_file: str = os.getenv("AUDIO_FILE", "/tmp/stt_recording.wav")

    log_file: str = os.getenv("LOG_FILE", "/tmp/stt_typer.log")
    typing_delay: float = float(os.getenv("TYPING_DELAY", "0.01"))

    max_retry_attempts: int = int(os.getenv("MAX_RETRY_ATTEMPTS", "3"))
    enable_model_fallback: bool = os.getenv("ENABLE_MODEL_FALLBACK", "1") == "1"

    def get_transcription_language(self):
        return "bn" if self.bengali_mode else None

    def should_translate(self):
        # Official whisper 'translate' task translates to English.
        return not self.bengali_mode

def get_settings():
    return Settings()
