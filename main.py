"""STT Typer - Whisper-based speech-to-text typing for Linux.

A Python application that captures speech from your microphone and
automatically types the transcribed text using local Whisper models.

Privacy-focused: No API calls, all processing happens locally.
"""

import logging
import os
import signal
import sys
import time
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Import our modular components
from whisper_transcriber import ModelManager, WhisperTranscriber
from audio_recorder import AudioRecorder
from wayland_typer import WaylandTyper, FeedbackType, provide_feedback
from config import get_settings
from utils import STTTyperError, TranscriptionError, OutOfMemoryError


class STTTyper:
    """Main STT Typer application orchestrator."""

    def __init__(self):
        """Initialize STT Typer application."""
        self.settings = get_settings()
        self.model_manager = ModelManager()
        self.transcriber = WhisperTranscriber(self.model_manager)
        self.recorder = AudioRecorder(
            sample_rate=self.settings.audio_sample_rate,
            channels=self.settings.audio_channels,
            audio_file=self.settings.audio_file
        )
        self.typer = WaylandTyper(typing_delay=self.settings.typing_delay)
        self._model_loading_future = None
        self._executor: Optional[ThreadPoolExecutor] = None
        self.running = True
        self._recorded_successfully = False

    def run(self) -> None:
        """Run the STT Typer application."""
        audio_path = None
        result = None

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
                provide_feedback(FeedbackType.START, "English Mode - Speak in any language")

            # Load model in background while recording
            logger.info("Loading Whisper model in background...")
            self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt_typer")
            self._model_loading_future = self._executor.submit(
                self.model_manager.load_model,
                self.settings.whisper_model.value,
                device=self.settings.whisper_device,
                compute_type=self.settings.compute_type.value
            )

            # Wait for user to stop recording (Ctrl+C or SIGTERM will trigger signal handler)
            logger.info("Recording... Send SIGINT/SIGTERM to stop and transcribe")

            # Wait for recording to complete
            while self.running and self.recorder.is_recording():
                time.sleep(0.1)

            if not self.running and self.recorder.is_recording():
                self.recorder.stop_recording()

            # Recording stopped
            logger.info("Recording stopped")
            provide_feedback(FeedbackType.STOP)

            # Get audio file path
            audio_path = self.settings.audio_file
            if not os.path.exists(audio_path):
                logger.error(f"Audio file not found: {audio_path}")
                provide_feedback(FeedbackType.ERROR, "Recording failed: Audio file not found")
                return

            # Mark that we have a valid recording
            self._recorded_successfully = True

            # Wait for model to finish loading
            logger.info("Waiting for model to finish loading...")
            self._model_loading_future.result(timeout=60)
            logger.info("Model loaded successfully")

        except KeyboardInterrupt:
            if self._recorded_successfully:
                logger.info("Interrupt received after recording, waiting for model...")
                # Wait for model to finish loading - retry on interrupt
                while True:
                    try:
                        self._model_loading_future.result(timeout=60)
                        logger.info("Model loaded successfully")
                        break
                    except KeyboardInterrupt:
                        # Continue waiting - user wants transcription
                        logger.info("Still waiting for model...")
                        continue
                    except Exception as e:
                        logger.error(f"Model loading failed: {e}")
                        provide_feedback(FeedbackType.ERROR, f"Model loading failed: {e}")
                        return
            else:
                logger.info("Interrupted by user before recording completed")
                return
        except Exception as e:
            logger.error(f"Unexpected error during recording: {e}", exc_info=True)
            provide_feedback(FeedbackType.ERROR, str(e))
            return

        # Transcription happens outside the try/except so it won't be skipped
        if audio_path and os.path.exists(audio_path):
            try:
                # Transcribe audio with automatic fallback
                logger.info("Transcribing audio...")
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

                # Type the transcribed text
                if not result.text:
                    logger.warning("No text transcribed")
                    provide_feedback(FeedbackType.ERROR, "No speech detected")
                    return

                logger.info("Typing transcribed text...")
                if self.typer.type_text(result.text):
                    logger.info("Text typed successfully")
                    provide_feedback(FeedbackType.DONE, result.text)
                else:
                    logger.warning("Typing failed, but text is available in clipboard")
                    provide_feedback(FeedbackType.DONE, "Text in clipboard (typing failed)")

            except Exception as e:
                logger.error(f"Transcription failed: {e}")
                provide_feedback(FeedbackType.ERROR, f"Transcription failed: {e}")
            finally:
                self._cleanup()
        else:
            self._cleanup()

    def _setup_signal_handlers(self) -> None:
        """Set up signal handlers for graceful shutdown."""
        def signal_handler(signum, frame):
            """Handle shutdown signals gracefully."""
            logger.info(f"Received signal {signum}, stopping...")
            self.running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

    def _cleanup(self) -> None:
        """Clean up resources."""
        logger.info("Cleaning up...")
        if self.recorder.is_recording():
            self.recorder.stop_recording()
        self.recorder.cleanup_audio_file()
        if self._executor:
            self._executor.shutdown(wait=False)
        self.model_manager.unload_model()
        logger.info("Cleanup complete")


def check_dependencies() -> bool:
    """Check if required dependencies are installed."""
    missing = []
    try:
        import faster_whisper
    except ImportError:
        missing.append("faster-whisper")
    try:
        import pyaudio
    except ImportError:
        missing.append("pyaudio")

    for cmd in ["notify-send", "canberra-gtk-play"]:
        try:
            subprocess.run(["which", cmd], capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning(f"System utility not found: {cmd}")

    if missing:
        logger.error(f"Missing required packages: {', '.join(missing)}")
        return False
    return True


def main():
    """Main entry point for STT Typer."""
    if not check_dependencies():
        sys.exit(1)

    settings = get_settings()
    logger.info("=" * 60)
    logger.info("STT Typer - Whisper Edition")
    logger.info("=" * 60)
    logger.info(f"Model: {settings.whisper_model.value}")
    logger.info(f"Device: {settings.whisper_device}")
    logger.info(f"Bengali Mode: {settings.bengali_mode}")
    logger.info(f"Compute Type: {settings.compute_type.value}")
    logger.info("=" * 60)

    app = STTTyper()
    app.run()


if __name__ == "__main__":
    main()
