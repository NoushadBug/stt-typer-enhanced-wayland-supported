import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

class WhisperModelSize(Enum):
    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large-v3"

class ComputeType(Enum):
    FLOAT16 = "float16"
    INT8 = "int8"
    FLOAT32 = "float32"

@dataclass
class Settings:
    whisper_model: WhisperModelSize = WhisperModelSize(os.getenv("WHISPER_MODEL", "small"))
    whisper_device: str = os.getenv("WHISPER_DEVICE", "auto")
    compute_type: ComputeType = ComputeType(os.getenv("WHISPER_COMPUTE_TYPE", "int8"))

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
        # In English mode, we translate everything to English.
        # In Bengali mode, we output in Bengali (if we use translate=True with target=bn,
        # but faster-whisper translate is always to English).
        # Prompt says: Bengali mode: Output in Bengali, translate other languages to Bengali.
        # English mode: Translate everything to English.

        # NOTE: Whisper's native 'translate' task translates to English.
        # To get Bengali from other languages, we might need a different approach or
        # just rely on Whisper's transcription if the source is Bengali.
        # If BENGALI_MODE=1, we probably want task="transcribe" with language="bn".
        # If BENGALI_MODE=0, we want task="translate" (to English).
        return not self.bengali_mode

def get_settings():
    return Settings()
