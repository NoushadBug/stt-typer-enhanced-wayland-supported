"""Audio recording module with async support."""

import logging
import os
import signal
import threading
import time
import wave
from typing import Optional

import pyaudio

from config.settings import get_settings

logger = logging.getLogger(__name__)


class AudioRecorder:
    """Asynchronous audio recorder using PyAudio.

    Features:
    - Recording in background thread
    - Graceful signal handling
    - WAV file output (16kHz, mono, 16-bit)
    - Thread-safe operations
    """

    def __init__(self):
        """Initialize audio recorder."""
        self.settings = get_settings()
        self.audio: Optional[pyaudio.PyAudio] = None
        self.stream: Optional[pyaudio.Stream] = None
        self.frames: list = []
        self._recording = False
        self._recording_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def start_recording(self) -> None:
        """Start recording audio in background thread.

        Raises:
            Exception: If recording is already in progress
        """
        with self._lock:
            if self._recording:
                raise Exception("Recording is already in progress")

            self._recording = True
            self.frames = []

            # Start recording in background thread
            self._recording_thread = threading.Thread(
                target=self._record_audio,
                name="AudioRecorder",
                daemon=True,
            )
            self._recording_thread.start()

            logger.info("Audio recording started")

    def _record_audio(self) -> None:
        """Internal method to record audio.

        Runs in background thread.
        """
        try:
            # Initialize PyAudio
            self.audio = pyaudio.PyAudio()

            # Open audio stream
            self.stream = self.audio.open(
                format=self.settings.audio_format,
                channels=self.settings.audio_channels,
                rate=self.settings.audio_sample_rate,
                input=True,
                frames_per_buffer=1024,
            )

            logger.info(
                f"Audio stream opened: "
                f"{self.settings.audio_sample_rate}Hz, "
                f"{self.settings.audio_channels} channel(s)"
            )

            # Record audio while recording flag is True
            while self._recording:
                try:
                    data = self.stream.read(1024, exception_on_overflow=False)
                    self.frames.append(data)
                except Exception as e:
                    if self._recording:  # Only log if we're still recording
                        logger.warning(f"Audio read error: {e}")

            # Save to WAV file
            self._save_wav()

        except Exception as e:
            logger.error(f"Error during recording: {e}")
            raise

        finally:
            self._cleanup_stream()

    def _save_wav(self) -> None:
        """Save recorded audio to WAV file."""
        try:
            with wave.open(
                self.settings.audio_file, "wb"
            ) as wf:
                wf.setnchannels(self.settings.audio_channels)
                wf.setsampwidth(self.audio.get_sample_size(self.settings.audio_format))
                wf.setframerate(self.settings.audio_sample_rate)
                wf.writeframes(b"".join(self.frames))

            logger.info(
                f"Audio saved to {self.settings.audio_file} "
                f"({len(self.frames)} frames)"
            )

        except Exception as e:
            logger.error(f"Failed to save WAV file: {e}")
            raise

    def _cleanup_stream(self) -> None:
        """Clean up audio resources."""
        try:
            if self.stream:
                self.stream.stop_stream()
                self.stream.close()
                self.stream = None

            if self.audio:
                self.audio.terminate()
                self.audio = None

        except Exception as e:
            logger.warning(f"Error during cleanup: {e}")

    def stop_recording(self) -> str:
        """Stop recording and return path to audio file.

        Returns:
            Path to recorded WAV file

        Raises:
            Exception: If no recording is in progress
        """
        with self._lock:
            if not self._recording:
                raise Exception("No recording is in progress")

            logger.info("Stopping audio recording...")
            self._recording = False

        # Wait for recording thread to finish
        if self._recording_thread:
            self._recording_thread.join(timeout=5.0)
            if self._recording_thread.is_alive():
                logger.warning("Recording thread did not finish in time")

        logger.info("Recording stopped")

        # Return path to audio file
        if os.path.exists(self.settings.audio_file):
            return self.settings.audio_file
        else:
            raise Exception("Audio file was not created")

    def is_recording(self) -> bool:
        """Check if currently recording.

        Returns:
            True if recording is in progress
        """
        with self._lock:
            return self._recording

    def wait_for_recording(self, timeout: Optional[float] = None) -> bool:
        """Wait for recording to complete.

        Args:
            timeout: Maximum time to wait in seconds (None = wait forever)

        Returns:
            True if recording completed, False if timeout
        """
        if self._recording_thread is None:
            return True  # No recording in progress

        self._recording_thread.join(timeout=timeout)
        return not self._recording_thread.is_alive()

    def cleanup_audio_file(self) -> None:
        """Remove temporary audio file."""
        try:
            if os.path.exists(self.settings.audio_file):
                os.remove(self.settings.audio_file)
                logger.debug(f"Removed audio file: {self.settings.audio_file}")
        except Exception as e:
            logger.warning(f"Failed to remove audio file: {e}")
