import os
import sys
import time
import signal
import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from config import get_settings
from audio_recorder import AudioRecorder
from whisper_transcriber import WhisperTranscriber, ModelManager
from wayland_typer import WaylandTyper
from utils import provide_feedback, FeedbackType

# Setup logging
settings = get_settings()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(settings.log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("stt_typer")

class STTTyper:
    def __init__(self):
        self.settings = get_settings()
        self.recorder = AudioRecorder(
            sample_rate=self.settings.audio_sample_rate,
            channels=self.settings.audio_channels,
            audio_file=self.settings.audio_file
        )
        self.model_manager = ModelManager()
        self.transcriber = WhisperTranscriber(self.model_manager)
        self.typer = WaylandTyper(typing_delay=self.settings.typing_delay)

        self.running = True
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._model_loading_future = None

    def _setup_signal_handlers(self):
        def handle_signal(signum, frame):
            logger.info(f"Received signal {signum}, stopping recording...")
            self.running = False

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

    def run(self):
        try:
            self._setup_signal_handlers()
            self.recorder.cleanup_audio_file()

            # Start loading model in background
            logger.info(f"Loading Whisper model '{self.settings.whisper_model.value}' in background...")
            self._model_loading_future = self._executor.submit(
                self.model_manager.load_model,
                self.settings.whisper_model.value,
                device=self.settings.whisper_device
            )

            # Start recording
            logger.info("Starting audio recording...")
            self.recorder.start_recording()

            mode_msg = "Bengali Mode" if self.settings.bengali_mode else "English Mode"
            provide_feedback(FeedbackType.START, f"{mode_msg} - Speak now...")

            # Wait for user to stop (SIGINT/SIGTERM)
            while self.running and self.recorder.is_recording():
                time.sleep(0.1)

            # Stop recording
            logger.info("Stopping recording...")
            self.recorder.stop_recording()
            provide_feedback(FeedbackType.STOP, "Processing transcription...")

            # Ensure model is loaded
            if self._model_loading_future:
                logger.info("Waiting for model to finish loading...")
                self._model_loading_future.result(timeout=120)

            # Transcribe
            logger.info("Transcribing...")
            result = self.transcriber.transcribe_with_fallback(
                audio_path=self.settings.audio_file,
                language=self.settings.get_transcription_language(),
                translate=self.settings.should_translate()
            )

            if not result.text:
                logger.warning("No speech detected or transcription empty")
                provide_feedback(FeedbackType.ERROR, "No speech detected")
                return

            logger.info(f"Transcription: {result.text}")

            # Type
            if self.typer.type_text(result.text):
                provide_feedback(FeedbackType.DONE, result.text)
            else:
                provide_feedback(FeedbackType.ERROR, "Typing failed, text in clipboard")

        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)
            provide_feedback(FeedbackType.ERROR, str(e))
        finally:
            self._cleanup()

    def _cleanup(self):
        logger.info("Cleaning up...")
        if self.recorder.is_recording():
            self.recorder.stop_recording()
        self.recorder.cleanup_audio_file()
        self.model_manager.unload_model()
        self._executor.shutdown(wait=False)
        logger.info("Cleanup complete")

def check_dependencies():
    missing = []
    try:
        import whisper
    except ImportError:
        missing.append("openai-whisper")
    try:
        import pyaudio
    except ImportError:
        missing.append("pyaudio")

    if missing:
        logger.error(f"Missing Python dependencies: {', '.join(missing)}")
        return False
    return True

if __name__ == "__main__":
    if not check_dependencies():
        sys.exit(1)

    logger.info("Starting STT Typer (Official Whisper)")
    app = STTTyper()
    app.run()
