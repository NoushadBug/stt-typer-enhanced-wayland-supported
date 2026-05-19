"""Error types and retry logic for STT Typer."""

import logging
from functools import wraps
from typing import Callable, TypeVar, Optional

logger = logging.getLogger(__name__)


class STTTyperError(Exception):
    """Base exception for STT Typer errors."""

    def __init__(self, message: str, solution: Optional[str] = None):
        self.message = message
        self.solution = solution
        super().__init__(self.message)

    def __str__(self) -> str:
        if self.solution:
            return f"{self.message}\n💡 Solution: {self.solution}"
        return self.message


class ModelNotFoundError(STTTyperError):
    """Raised when Whisper model is not found."""

    def __init__(self, model_size: str):
        super().__init__(
            f"Whisper model '{model_size}' not found",
            f"Model will be downloaded automatically on first use. "
            f"This requires ~2GB of disk space and internet connection."
        )


class TranscriptionError(STTTyperError):
    """Raised when transcription fails."""

    def __init__(self, message: str, solution: Optional[str] = None):
        super().__init__(message, solution)


class OutOfMemoryError(STTTyperError):
    """Raised when system runs out of memory during transcription."""

    def __init__(self):
        super().__init__(
            "System ran out of memory during transcription",
            "Try: 1) Close other applications, 2) Use smaller model (tiny), "
            "3) Add more RAM, 4) Enable swap space"
        )


class AudioFormatError(STTTyperError):
    """Raised when audio format is invalid or unsupported."""

    def __init__(self, details: str):
        super().__init__(
            f"Invalid audio format: {details}",
            "Ensure audio is: 16kHz sample rate, mono channel, 16-bit PCM WAV format"
        )


T = TypeVar("T")


def retry_with_fallback(
    fallback_values: list,
    exceptions: tuple = (Exception,),
    max_attempts: int = 3,
):
    """Decorator for retry logic with fallback values.

    Args:
        fallback_values: List of values to try sequentially
        exceptions: Exception types to catch and retry
        max_attempts: Maximum retry attempts per value

    Example:
        @retry_with_fallback(fallback_values=["small", "tiny"])
        def transcribe(model_size: str) -> str:
            return whisper.transcribe(model_size)
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_error = None

            for fallback_value in fallback_values:
                # Update the parameter with fallback value
                if len(args) > 0:
                    # Assume first arg is the parameter to replace
                    args = (fallback_value,) + args[1:]
                else:
                    kwargs[list(kwargs.keys())[0]] = fallback_value

                for attempt in range(max_attempts):
                    try:
                        logger.info(
                            f"Attempting {func.__name__} with {fallback_value} "
                            f"(attempt {attempt + 1}/{max_attempts})"
                        )
                        return func(*args, **kwargs)

                    except exceptions as e:
                        last_error = e
                        logger.warning(
                            f"Attempt {attempt + 1} failed: {e}. "
                            f"Retrying with {fallback_value}..."
                        )

                        # Check if this is an OOM error - skip to next fallback immediately
                        if isinstance(e, (OutOfMemoryError, MemoryError)):
                            logger.warning(
                                f"OutOfMemoryError detected, skipping to next fallback"
                            )
                            break

            # All attempts failed
            logger.error(f"All retry attempts failed for {func.__name__}")
            raise last_error or Exception("All retry attempts failed")

        return wrapper

    return decorator
