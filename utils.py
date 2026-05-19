class STTTyperError(Exception):
    """Base exception for STT Typer."""
    pass

class TranscriptionError(STTTyperError):
    """Raised when transcription fails."""
    pass

class OutOfMemoryError(STTTyperError):
    """Raised when system runs out of memory."""
    pass
