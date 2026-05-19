"""Configuration management for STT Typer."""

import os
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from dotenv import load_dotenv

logger = logging.getLogger(__name__)


class ModelSize(str, Enum):
    """Whisper model sizes."""

    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    LARGE_V2 = "large-v2"
    LARGE_V3 = "large-v3"


class ComputeType(str, Enum):
    """Compute types for Whisper inference."""

    FLOAT16 = "float16"
    INT8 = "int8"
    INT16 = "int16"
    FLOAT32 = "float32"


@dataclass
class Settings:
    """Configuration settings for STT Typer."""

    # Whisper Configuration
    whisper_model: ModelSize = ModelSize.SMALL
    whisper_device: str = "auto"  # auto, cpu, cuda
    compute_type: ComputeType = ComputeType.INT8

    # Language Configuration
    bengali_mode: bool = False

    # Audio Configuration
    audio_sample_rate: int = 16000
    audio_channels: int = 1
    audio_format: int = 8  # paInt16

    # File Paths
    audio_file: str = "/tmp/stt_recording.wav"
    log_file: str = "/tmp/stt_typer.log"

    # Retry Configuration
    max_retry_attempts: int = 3
    enable_model_fallback: bool = True
    fallback_models: list = field(default_factory=lambda: ["small", "tiny"])

    # Typing Configuration
    typing_delay: float = 0.01  # Delay between characters

    @classmethod
    def from_env(cls, env_file: Optional[str] = None) -> "Settings":
        """Load settings from environment variables.

        Args:
            env_file: Path to .env file (default: .env in project root)

        Returns:
            Settings instance with values from environment
        """
        # Load .env file
        if env_file:
            load_dotenv(env_file)
        else:
            # Try to find .env in project root
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            env_path = os.path.join(project_root, ".env")
            if os.path.exists(env_path):
                load_dotenv(env_path)
            else:
                load_dotenv()  # Try default location

        # Parse settings from environment
        return cls(
            whisper_model=ModelSize(
                os.getenv("WHISPER_MODEL", "small")
            ),
            whisper_device=os.getenv("WHISPER_DEVICE", "auto"),
            compute_type=ComputeType(
                os.getenv("WHISPER_COMPUTE_TYPE", "int8")
            ),
            bengali_mode=os.getenv("BENGALI_MODE", "0") == "1",
            audio_sample_rate=int(os.getenv("AUDIO_SAMPLE_RATE", "16000")),
            audio_channels=int(os.getenv("AUDIO_CHANNELS", "1")),
            audio_file=os.getenv("AUDIO_FILE", "/tmp/stt_recording.wav"),
            log_file=os.getenv("LOG_FILE", "/tmp/stt_typer.log"),
            max_retry_attempts=int(os.getenv("MAX_RETRY_ATTEMPTS", "3")),
            enable_model_fallback=os.getenv("ENABLE_MODEL_FALLBACK", "1") == "1",
            typing_delay=float(os.getenv("TYPING_DELAY", "0.01")),
        )

    def get_transcription_language(self) -> Optional[str]:
        """Get target language for transcription.

        Returns:
            Language code or None for auto-detect
        """
        if self.bengali_mode:
            return "bn"  # Bengali
        return "en"  # English

    def should_translate(self) -> bool:
        """Check if translation should be performed.

        In Bengali mode, we keep Bengali text.
        In English mode, we translate everything to English.

        Returns:
            True if translation should be performed
        """
        return not self.bengali_mode


# Global settings instance
_settings: Optional[Settings] = None


def get_settings(reload: bool = False) -> Settings:
    """Get global settings instance.

    Args:
        reload: Force reload from environment

    Returns:
        Settings instance
    """
    global _settings

    if _settings is None or reload:
        _settings = Settings.from_env()
        logger.info(f"Loaded settings: model={_settings.whisper_model.value}, "
                   f"device={_settings.whisper_device}, "
                   f"bengali_mode={_settings.bengali_mode}")

    return _settings
