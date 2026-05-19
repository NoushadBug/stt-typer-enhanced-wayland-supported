"""Model download, caching, and loading for Whisper."""

import os
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Optional, Dict, Any
from dataclasses import dataclass

from ctranslate2 import get_cuda_device_count
from faster_whisper import WhisperModel
from .base import BaseTranscriber

logger = logging.getLogger(__name__)


@dataclass
class ModelInfo:
    """Information about a loaded model."""

    model_size: str
    device: str
    compute_type: str
    loaded: bool = False
    loading: bool = False


class ModelManager:
    """Manages Whisper model loading and caching.

    Features:
    - Async model loading in background thread
    - GPU detection and device selection
    - Model caching (no re-downloading)
    - Thread-safe operations
    """

    # Model download URLs (faster-whisper uses HuggingFace)
    MODEL_SIZES = {
        "tiny": "~39M params, ~1GB RAM",
        "base": "~74M params, ~1.5GB RAM",
        "small": "~244M params, ~2GB RAM",
        "medium": "~769M params, ~5GB RAM",
        "large": "~1550M params, ~10GB RAM",
        "large-v2": "~1550M params, ~10GB RAM",
        "large-v3": "~1550M params, ~10GB RAM",
    }

    def __init__(self):
        self._model: Optional[WhisperModel] = None
        self._model_info: Optional[ModelInfo] = None
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="model_loader")

    def detect_device(self) -> str:
        """Detect the best available device for inference.

        Returns:
            Device type: 'cuda', 'cpu', or 'auto'
        """
        # Check for CUDA
        try:
            cuda_count = get_cuda_device_count()
            if cuda_count > 0:
                logger.info(f"Detected {cuda_count} CUDA device(s)")
                return "cuda"
        except Exception as e:
            logger.debug(f"CUDA detection failed: {e}")

        logger.info("Using CPU for inference")
        return "cpu"

    def get_compute_type(self, device: str) -> str:
        """Get optimal compute type for device.

        Args:
            device: Device type ('cuda' or 'cpu')

        Returns:
            Compute type string
        """
        if device == "cuda":
            return "float16"  # Best for GPU
        return "int8"  # Best for CPU

    def load_model_async(
        self,
        model_size: str = "small",
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
    ) -> Future:
        """Load Whisper model asynchronously.

        Args:
            model_size: Model size (tiny/base/small/medium/large)
            device: Device type (None for auto-detect)
            compute_type: Compute type (None for auto-detect)

        Returns:
            Future that resolves to the loaded model
        """
        def _load():
            return self.load_model(model_size, device, compute_type)

        return self._executor.submit(_load)

    def load_model(
        self,
        model_size: str = "small",
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
    ) -> WhisperModel:
        """Load Whisper model synchronously.

        Args:
            model_size: Model size (tiny/base/small/medium/large)
            device: Device type (None for auto-detect)
            compute_type: Compute type (None for auto-detect)

        Returns:
            Loaded WhisperModel instance
        """
        with self._lock:
            # Return cached model if already loaded with same config
            if self._model is not None and self._model_info:
                if (self._model_info.model_size == model_size and
                    self._model_info.device == (device or self.detect_device())):
                    logger.info(f"Using cached model: {model_size}")
                    return self._model

            # Auto-detect device if not specified
            if device is None or device == "auto":
                device = self.detect_device()

            # Auto-detect compute type if not specified
            if compute_type is None:
                compute_type = self.get_compute_type(device)

            logger.info(
                f"Loading Whisper model '{model_size}' on {device} "
                f"(compute_type={compute_type})"
            )
            logger.info(f"Model info: {self.MODEL_SIZES.get(model_size, 'Unknown')}")

            try:
                # Load the model
                model = WhisperModel(
                    model_size,
                    device=device,
                    compute_type=compute_type,
                    download_root=os.path.expanduser("~/.cache/huggingface"),
                )

                # Cache the model
                self._model = model
                self._model_info = ModelInfo(
                    model_size=model_size,
                    device=device,
                    compute_type=compute_type,
                    loaded=True
                )

                logger.info(f"Model '{model_size}' loaded successfully")
                return model

            except Exception as e:
                logger.error(f"Failed to load model '{model_size}': {e}")
                raise

    def get_model(self) -> Optional[WhisperModel]:
        """Get the currently loaded model.

        Returns:
            WhisperModel instance or None if not loaded
        """
        with self._lock:
            return self._model

    def is_loaded(self) -> bool:
        """Check if a model is currently loaded.

        Returns:
            True if model is loaded
        """
        with self._lock:
            return self._model is not None

    def get_model_info(self) -> Optional[ModelInfo]:
        """Get information about the currently loaded model.

        Returns:
            ModelInfo instance or None if not loaded
        """
        with self._lock:
            return self._model_info

    def get_device_info(self) -> Dict[str, Any]:
        """Get information about available devices.

        Returns:
            Dictionary with device information
        """
        device = self.detect_device()
        info = {
            "device": device,
            "compute_type": self.get_compute_type(device),
        }

        if device == "cuda":
            try:
                info["cuda_devices"] = get_cuda_device_count()
            except Exception:
                info["cuda_devices"] = 0

        return info

    def unload_model(self):
        """Unload the current model to free memory."""
        with self._lock:
            if self._model is not None:
                logger.info("Unloading model to free memory")
                self._model = None
                self._model_info = None

    def __del__(self):
        """Cleanup on deletion."""
        self.unload_model()
        self._executor.shutdown(wait=False)
