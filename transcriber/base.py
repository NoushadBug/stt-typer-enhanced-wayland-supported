"""Base transcriber interface and result types."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class TranscriptionResult:
    """Result of a transcription operation."""

    def __init__(
        self,
        text: str,
        language: Optional[str] = None,
        confidence: float = 0.0,
        duration: float = 0.0,
    ):
        self.text = text
        self.language = language
        self.confidence = confidence
        self.duration = duration

    def __repr__(self) -> str:
        return (
            f"TranscriptionResult(text='{self.text[:50]}...', "
            f"language={self.language}, confidence={self.confidence:.2f})"
        )


class BaseTranscriber(ABC):
    """Abstract base class for audio transcribers."""

    @abstractmethod
    def transcribe(
        self,
        audio_path: str,
        language: Optional[str] = None,
        translate: bool = False,
        **kwargs,
    ) -> TranscriptionResult:
        """Transcribe audio file.

        Args:
            audio_path: Path to audio file
            language: Source language code (None for auto-detect)
            translate: Whether to translate to English
            **kwargs: Additional transcriber-specific options

        Returns:
            TranscriptionResult with transcribed text

        Raises:
            TranscriptionError: If transcription fails
        """
        pass

    @abstractmethod
    def detect_language(self, audio_path: str) -> str:
        """Detect language in audio file.

        Args:
            audio_path: Path to audio file

        Returns:
            Language code (e.g., 'en', 'bn')

        Raises:
            TranscriptionError: If detection fails
        """
        pass

    @abstractmethod
    def is_loaded(self) -> bool:
        """Check if transcriber model is loaded.

        Returns:
            True if model is loaded and ready
        """
        pass
