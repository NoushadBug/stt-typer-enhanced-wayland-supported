"""STT Typer - Whisper-based speech-to-text typing for Wayland.

A Python application that captures speech from your microphone and
automatically types the transcribed text using local Whisper models.

Privacy-focused: No API calls, all processing happens locally.
"""

import logging
import os
import signal
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Import our modular components
from transcriber import ModelManager, WhisperTranscriber
from audio import AudioRecorder
from output import WaylandTyper, FeedbackType, provide_feedback
from config import get_settings
from utils import STTTyperError, TranscriptionError, OutOfMemoryError


class STTTyper:
    """Main STT Typer application orchestrator.

    Features:
    - Async model loading during recording
    - Automatic model fallback (small → tiny)
    - Comprehensive error handling
    - Bengali and English language support
    """

    def __init__(self):
        """Initialize STT Typer application."""
        self.settings = get_settings()
        self.model_manager = ModelManager()
        self.transcriber = WhisperTranscriber(self.model_manager)
        self.recorder = AudioRecorder()
        self.typer = WaylandTyper(typing_delay=self.settings.typing_delay)
        self._model_loading_future: Optional["ThreadPoolExecutor"] = None
        self._executor: Optional[ThreadPoolExecutor] = None

    def run(self) -> None:
        """Run the STT Typer application.

        Workflow:
        1. Start recording immediately
        2. Load Whisper model in background
        3. Wait for user to stop recording
        4. Transcribe audio
        5. Type the result
        """
        try:
            # Set up signal handlers
            self._setup_signal_handlers()

            # Clean up any existing audio file
            self.recorder.cleanup_audio_file()

            # Start recording immediately
            logger.info("Starting audio recording...")
            self.recorder.start_recording()

            # Show start notification
            if self.settings.bengali_mode:
                provide_feedback(FeedbackType.START, "Bengali Mode - Speak in Bengali")
            else:
                provide_feedback(FeedbackType.START)

            # Load model in background while recording
            logger.info("Loading Whisper model in background...")
            self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt_typer")
            self._model_loading_future = self._executor.submit(
                self.model_manager.load_model,
                self.settings.whisper_model.value,
            )

            # Wait for user to stop recording (Ctrl+C will trigger signal handler)
            logger.info("Recording... Press Ctrl+C to stop and transcribe")

            # Wait for recording to complete
            while self.recorder.is_recording():
                time.sleep(0.1)

            # Recording stopped
            logger.info("Recording stopped")
            provide_feedback(FeedbackType.STOP)

            # Get audio file path
            try:
                audio_path = self.recorder.stop_recording()
                logger.info(f"Audio saved to: {audio_path}")
            except Exception as e:
                logger.error(f"Failed to get audio file: {e}")
                provide_feedback(FeedbackType.ERROR, f"Recording failed: {e}")
                return

            # Wait for model to finish loading
            logger.info("Waiting for model to finish loading...")
            try:
                self._model_loading_future.result(timeout=30)
                logger.info("Model loaded successfully")
            except Exception as e:
                logger.error(f"Model loading failed: {e}")
                provide_feedback(
                    FeedbackType.ERROR,
                    f"Model loading failed: {e}"
                )
                return

            # Transcribe audio with automatic fallback
            logger.info("Transcribing audio...")
            try:
                result = self.transcriber.transcribe_with_fallback(
                    audio_path=audio_path,
                    language=self.settings.get_transcription_language(),
                    translate=self.settings.should_translate(),
                )

                logger.info(
                    f"Transcription complete: "
                    f"language={result.language}, "
                    f"confidence={result.confidence:.2f}, "
                    f"text_length={len(result.text)}"
                )

            except (TranscriptionError, OutOfMemoryError) as e:
                logger.error(f"Transcription failed: {e}")
                provide_feedback(
                    FeedbackType.ERROR,
                    f"Transcription failed: {e}"
                )
                return

            # Type the transcribed text
            logger.info("Typing transcribed text...")
            if self.typer.type_text(result.text):
                logger.info("Text typed successfully")
                provide_feedback(FeedbackType.DONE, result.text)
            else:
                logger.warning("Typing failed, but text is available")
                provide_feedback(
                    FeedbackType.DONE,
                    "Text in clipboard (typing failed)"
                )

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
            provide_feedback(FeedbackType.STOP)

        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            provide_feedback(FeedbackType.ERROR, str(e))

        finally:
            self._cleanup()

    def _setup_signal_handlers(self) -> None:
        """Set up signal handlers for graceful shutdown."""
        def signal_handler(signum, frame):
            """Handle shutdown signals gracefully."""
            logger.info(f"Received signal {signum}, stopping...")

            # Stop recording if in progress
            if self.recorder.is_recording():
                logger.info("Stopping recording...")
                # The signal will trigger stop_recording() in run()
                # but we need to set a flag or handle it differently

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

    def _cleanup(self) -> None:
        """Clean up resources."""
        logger.info("Cleaning up...")

        # Stop recording if still active
        if self.recorder.is_recording():
            try:
                self.recorder.stop_recording()
            except Exception as e:
                logger.warning(f"Error stopping recording: {e}")

        # Clean up audio file
        self.recorder.cleanup_audio_file()

        # Shutdown executor
        if self._executor:
            self._executor.shutdown(wait=False)

        # Unload model to free memory
        self.model_manager.unload_model()

        logger.info("Cleanup complete")


def check_dependencies() -> bool:
    """Check if required dependencies are installed.

    Returns:
        True if all dependencies are available
    """
    missing = []

    # Check for Python packages
    try:
        import faster_whisper
    except ImportError:
        missing.append("faster-whisper")

    try:
        import pyaudio
    except ImportError:
        missing.append("pyaudio")

    # Check for system utilities
    for cmd in ["notify-send", "canberra-gtk-play"]:
        try:
            subprocess.run(
                ["which", cmd],
                capture_output=True,
                check=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning(f"System utility not found: {cmd}")

    if missing:
        logger.error(f"Missing required packages: {', '.join(missing)}")
        logger.error("Install with: uv sync")
        return False

    return True


def main():
    """Main entry point for STT Typer."""
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)

    # Load settings
    settings = get_settings()

    logger.info("=" * 60)
    logger.info("STT Typer - Whisper Edition")
    logger.info("=" * 60)
    logger.info(f"Model: {settings.whisper_model.value}")
    logger.info(f"Device: {settings.whisper_device}")
    logger.info(f"Bengali Mode: {settings.bengali_mode}")
    logger.info(f"Compute Type: {settings.compute_type.value}")
    logger.info("=" * 60)

    # Run the application
    app = STTTyper()
    app.run()


if __name__ == "__main__":
    main()
