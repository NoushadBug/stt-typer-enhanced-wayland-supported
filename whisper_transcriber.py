import logging
import threading
from concurrent.futures import Future
from faster_whisper import WhisperModel
import config

logger = logging.getLogger(__name__)

class WhisperTranscriber:
    def __init__(self, model_size=config.WHISPER_MODEL, device=config.WHISPER_DEVICE, compute_type=config.WHISPER_COMPUTE_TYPE):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model = None
        self._load_lock = threading.Lock()
        self._loading_future = None

    def load_model(self):
        """Synchronously load the model."""
        with self._load_lock:
            if self.model is not None:
                return self.model

            logger.info(f"Loading Whisper model: {self.model_size} ({self.device}, {self.compute_type})")
            try:
                self.model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
                logger.info("Whisper model loaded successfully")
                return self.model
            except Exception as e:
                logger.error(f"Failed to load Whisper model: {e}")
                raise

    def load_model_async(self) -> Future:
        """Load model in a background thread."""
        from concurrent.futures import ThreadPoolExecutor

        with self._load_lock:
            if self.model is not None:
                f = Future()
                f.set_result(self.model)
                return f

            if self._loading_future and not self._loading_future.done():
                return self._loading_future

            executor = ThreadPoolExecutor(max_workers=1)
            self._loading_future = executor.submit(self.load_model)
            return self._loading_future

    def is_loaded(self):
        """Check if model is loaded."""
        return self.model is not None

    def transcribe(self, audio_path, language=None, translate=False):
        """Transcribe audio file, return text result."""
        if not self.is_loaded():
            if self._loading_future:
                logger.info("Waiting for model to finish loading...")
                self.model = self._loading_future.result()
            else:
                self.load_model()

        try:
            logger.info(f"Transcribing audio: {audio_path} (lang={language}, translate={translate})")
            segments, info = self.model.transcribe(audio_path, beam_size=5, language=language, task="translate" if translate else "transcribe")

            text = "".join([segment.text for segment in segments])
            logger.info(f"Transcription complete: {text[:50]}...")
            return text.strip()
        except Exception as e:
            logger.error(f"Transcription failed: {e}")

            # Automatic fallback to tiny model on OOM or other errors if enabled
            if config.ENABLE_MODEL_FALLBACK and self.model_size != "tiny":
                logger.warning("Attempting fallback to 'tiny' model...")
                self.model_size = "tiny"
                self.model = None # Force reload
                self.load_model()
                return self.transcribe(audio_path, language=language, translate=translate)

            raise
