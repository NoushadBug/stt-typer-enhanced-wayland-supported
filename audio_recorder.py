import logging
import threading
import wave
import pyaudio
import config

logger = logging.getLogger(__name__)

class AudioRecorder:
    def __init__(self):
        self.format = pyaudio.paInt16
        self.channels = config.AUDIO_CHANNELS
        self.rate = config.AUDIO_SAMPLE_RATE
        self.chunk = 1024
        self.audio = pyaudio.PyAudio()
        self.stream = None
        self.frames = []
        self._recording = False
        self._thread = None

    def start_recording(self):
        """Start recording in a background thread."""
        if self._recording:
            return

        self._recording = True
        self.frames = []

        try:
            self.stream = self.audio.open(
                format=self.format,
                channels=self.channels,
                rate=self.rate,
                input=True,
                frames_per_buffer=self.chunk
            )

            self._thread = threading.Thread(target=self._record_loop)
            self._thread.start()
            logger.info("Audio recording started")
        except Exception as e:
            logger.error(f"Failed to start recording: {e}")
            self._recording = False
            raise

    def _record_loop(self):
        try:
            while self._recording:
                data = self.stream.read(self.chunk, exception_on_overflow=False)
                self.frames.append(data)
        except Exception as e:
            logger.error(f"Error during recording loop: {e}")
            self._recording = False

    def stop_recording(self):
        """Stop recording and return the path to the WAV file."""
        if not self._recording:
            return None

        self._recording = False
        if self._thread:
            self._thread.join()

        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
            self.stream = None

        logger.info("Audio recording stopped")

        return self._save_wav()

    def _save_wav(self):
        try:
            with wave.open(config.AUDIO_FILE, "wb") as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(self.audio.get_sample_size(self.format))
                wf.setframerate(self.rate)
                wf.writeframes(b"".join(self.frames))

            logger.info(f"Audio saved to {config.AUDIO_FILE}")
            return config.AUDIO_FILE
        except Exception as e:
            logger.error(f"Failed to save WAV file: {e}")
            return None

    def is_recording(self):
        """Check if currently recording."""
        return self._recording

    def __del__(self):
        self.audio.terminate()
