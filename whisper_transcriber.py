import logging
from faster_whisper import WhisperModel
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

@dataclass
class TranscriptionResult:
    text: str
    language: str
    confidence: float

class ModelManager:
    def __init__(self):
        self.model = None
        self.current_model_size = None

    def load_model(self, model_size, device="auto", compute_type="int8"):
        if self.model and self.current_model_size == model_size:
            return self.model

        logger.info(f"Loading Whisper model: {model_size} ({device}, {compute_type})")
        self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        self.current_model_size = model_size
        return self.model

    def unload_model(self):
        self.model = None
        # torch.cuda.empty_cache() removed to avoid torch dependency if not needed
        logger.info("Model unloaded")

class WhisperTranscriber:
    def __init__(self, model_manager: ModelManager):
        self.model_manager = model_manager

    def transcribe_with_fallback(self, audio_path, language=None, translate=False):
        try:
            return self._do_transcribe(audio_path, self.model_manager.current_model_size, language, translate)
        except Exception as e:
            if "out of memory" in str(e).lower() and self.model_manager.current_model_size != "tiny":
                logger.warning("OOM detected, falling back to tiny model")
                self.model_manager.load_model("tiny")
                return self._do_transcribe(audio_path, "tiny", language, translate)
            raise

    def _do_transcribe(self, audio_path, model_size, language, translate):
        model = self.model_manager.model
        if not model:
            raise RuntimeError("Model not loaded")

        task = "translate" if translate else "transcribe"

        segments, info = model.transcribe(
            audio_path,
            language=language,
            task=task,
            beam_size=5
        )

        text = "".join(segment.text for segment in segments).strip()
        return TranscriptionResult(
            text=text,
            language=info.language,
            confidence=info.language_probability
        )
