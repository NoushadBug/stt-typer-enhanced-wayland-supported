import logging
import whisper
import torch
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

@dataclass
class TranscriptionResult:
    text: str
    language: str
    confidence: Optional[float] = None

class ModelManager:
    def __init__(self):
        self.model = None
        self.current_model_size = None
        self.device = None

    def load_model(self, model_size, device="cpu"):
        if self.model and self.current_model_size == model_size and self.device == device:
            return self.model

        logger.info(f"Loading official Whisper model: {model_size} on {device}")
        self.model = whisper.load_model(model_size, device=device)
        self.current_model_size = model_size
        self.device = device
        return self.model

    def unload_model(self):
        self.model = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        logger.info("Model unloaded")

class WhisperTranscriber:
    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager

    def transcribe_with_fallback(self, audio_path, language=None, translate=False):
        try:
            return self._do_transcribe(audio_path, language, translate)
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            if "out of memory" in str(e).lower() and self.model_manager.current_model_size != "tiny":
                logger.warning("OOM detected, falling back to tiny model")
                self.model_manager.load_model("tiny", device=self.model_manager.device)
                return self._do_transcribe(audio_path, language, translate)
            raise

    def _do_transcribe(self, audio_path, language, translate):
        model = self.model_manager.model
        if not model:
            raise RuntimeError("Model not loaded")

        task = "translate" if translate else "transcribe"

        logger.info(f"Starting transcription task='{task}', language='{language}'")

        # official whisper.transcribe
        result = model.transcribe(
            audio_path,
            language=language,
            task=task,
            fp16=(self.model_manager.device == "cuda")
        )

        text = result.get("text", "").strip()
        detected_language = result.get("language", "unknown")

        # Confidence isn't directly returned in the same way as faster-whisper info
        # but we can get average logprob from segments if needed.

        return TranscriptionResult(
            text=text,
            language=detected_language
        )
