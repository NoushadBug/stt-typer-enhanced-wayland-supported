"""Whisper transcriber implementation using faster-whisper."""

import logging
import os
from typing import Optional, List

from faster_whisper import WhisperModel

from transcriber.base import BaseTranscriber, TranscriptionResult
from transcriber.model_manager import ModelManager
from utils.errors import TranscriptionError, OutOfMemoryError
from config.settings import get_settings

logger = logging.getLogger(__name__)


class WhisperTranscriber(BaseTranscriber):
    """Transcriber implementation using faster-whisper.

    Features:
    - Fast transcription with CTranslate2
    - Multi-language support
    - Translation capabilities
    - Memory-efficient processing
    """

    # Language code mapping
    LANGUAGE_CODES = {
        "en": "english",
        "bn": "bengali",
        "es": "spanish",
        "fr": "french",
        "de": "german",
        "it": "italian",
        "pt": "portuguese",
        "ru": "russian",
        "ja": "japanese",
        "ko": "korean",
        "zh": "chinese",
    }

    def __init__(self, model_manager: Optional[ModelManager] = None):
        """Initialize Whisper transcriber.

        Args:
            model_manager: ModelManager instance (creates new if None)
        """
        self.model_manager = model_manager or ModelManager()
        self.settings = get_settings()

    def transcribe(
        self,
        audio_path: str,
        language: Optional[str] = None,
        translate: bool = False,
        **kwargs,
    ) -> TranscriptionResult:
        """Transcribe audio file using Whisper.

        Args:
            audio_path: Path to audio file (WAV format, 16kHz, mono)
            language: Source language code (None for auto-detect)
            translate: Whether to translate to English
            **kwargs: Additional options (beam_size, best_of, etc.)

        Returns:
            TranscriptionResult with transcribed text

        Raises:
            TranscriptionError: If transcription fails
            OutOfMemoryError: If system runs out of memory
        """
        if not os.path.exists(audio_path):
            raise TranscriptionError(
                f"Audio file not found: {audio_path}",
                "Ensure the audio file exists and is accessible"
            )

        # Get the model
        model = self.model_manager.get_model()
        if model is None:
            raise TranscriptionError(
                "Model not loaded",
                "Please wait for model to finish loading"
            )

        logger.info(
            f"Transcribing {audio_path} "
            f"(language={language}, translate={translate})"
        )

        try:
            # Configure transcription options
            options = {
                "beam_size": 5,
                "best_of": 5,
                "patience": 1,
                "length_penalty": 1,
                "temperature": 0.0,
            }
            options.update(kwargs)

            # Perform transcription
            segments_iter, info = model.transcribe(
                audio_path,
                language=language,
                task="translate" if translate else "transcribe",
                **options,
            )

            # Collect all segments
            segments = list(segments_iter)

            # Combine text from all segments
            text = " ".join(segment.text.strip() for segment in segments)

            # Get detected language
            detected_language = info.language if language is None else language
            language_probability = info.language_probability

            # Calculate duration
            duration = segments[-1].end if segments else 0.0

            result = TranscriptionResult(
                text=text.strip(),
                language=detected_language,
                confidence=language_probability,
                duration=duration,
            )

            logger.info(
                f"Transcription complete: "
                f"language={detected_language} "
                f"(prob={language_probability:.2f}), "
                f"duration={duration:.2f}s, "
                f"text_length={len(result.text)}"
            )

            return result

        except MemoryError as e:
            logger.error(f"Out of memory during transcription: {e}")
            raise OutOfMemoryError()

        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            raise TranscriptionError(
                f"Transcription failed: {e}",
                "Try: 1) Check audio format, 2) Use smaller model, 3) Check system logs"
            )

    def detect_language(self, audio_path: str) -> str:
        """Detect language in audio file.

        Args:
            audio_path: Path to audio file

        Returns:
            Language code (e.g., 'en', 'bn')

        Raises:
            TranscriptionError: If detection fails
        """
        if not os.path.exists(audio_path):
            raise TranscriptionError(
                f"Audio file not found: {audio_path}"
            )

        model = self.model_manager.get_model()
        if model is None:
            raise TranscriptionError("Model not loaded")

        try:
            # Load audio and detect language
            segments, info = model.transcribe(
                audio_path,
                language=None,
                beam_size=1,
                best_of=1,
            )

            # Consume the generator to trigger detection
            list(segments)

            detected_language = info.language
            logger.info(
                f"Detected language: {detected_language} "
                f"(probability: {info.language_probability:.2f})"
            )

            return detected_language

        except Exception as e:
            logger.error(f"Language detection failed: {e}")
            raise TranscriptionError(
                f"Language detection failed: {e}"
            )

    def is_loaded(self) -> bool:
        """Check if Whisper model is loaded.

        Returns:
            True if model is loaded and ready
        """
        return self.model_manager.is_loaded()

    def transcribe_with_fallback(
        self,
        audio_path: str,
        language: Optional[str] = None,
        translate: bool = False,
    ) -> TranscriptionResult:
        """Transcribe with automatic model fallback.

        Tries primary model (small), falls back to tiny if OOM occurs.

        Args:
            audio_path: Path to audio file
            language: Source language code
            translate: Whether to translate to English

        Returns:
            TranscriptionResult with transcribed text

        Raises:
            TranscriptionError: If all models fail
        """
        settings = get_settings()

        if not settings.enable_model_fallback:
            return self.transcribe(audio_path, language, translate)

        # Try each model in fallback list
        for model_size in settings.fallback_models:
            try:
                # Load model if not already loaded
                if (self.model_manager.get_model_info() is None or
                    self.model_manager.get_model_info().model_size != model_size):

                    logger.info(f"Loading model '{model_size}' for transcription")
                    self.model_manager.load_model(model_size)

                # Transcribe with current model
                result = self.transcribe(audio_path, language, translate)
                logger.info(f"Transcription successful with model '{model_size}'")
                return result

            except OutOfMemoryError:
                logger.warning(
                    f"Model '{model_size}' caused OOM, trying smaller model"
                )
                # Unload to free memory
                self.model_manager.unload_model()
                continue

            except TranscriptionError as e:
                logger.error(f"Transcription failed with model '{model_size}': {e}")
                # Don't fallback on non-OOM errors
                raise

        # All models failed
        raise TranscriptionError(
            "All models failed during transcription",
            "Try: 1) Close other applications, 2) Use smaller model, 3) Add more RAM"
        )
