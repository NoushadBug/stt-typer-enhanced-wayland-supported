import wave
import pyaudio
import threading
import os
import logging

logger = logging.getLogger(__name__)

class AudioRecorder:
    def __init__(self, sample_rate=16000, channels=1, audio_file="/tmp/stt_recording.wav"):
        self.sample_rate = sample_rate
        self.channels = channels
        self.audio_file = audio_file
        self.format = pyaudio.paInt16
        self.chunk = 1024
        self.audio = pyaudio.PyAudio()
        self.stream = None
        self.frames = []
        self.is_recording_flag = False
        self.thread = None

    def start_recording(self):
        if self.is_recording_flag:
            return

        self.is_recording_flag = True
        self.frames = []
        self.stream = self.audio.open(
            format=self.format,
            channels=self.channels,
            rate=self.sample_rate,
            input=True,
            frames_per_buffer=self.chunk
        )
        self.thread = threading.Thread(target=self._record_loop)
        self.thread.start()
        logger.info("Recording started in background thread")

    def _record_loop(self):
        while self.is_recording_flag:
            data = self.stream.read(self.chunk, exception_on_overflow=False)
            self.frames.append(data)

    def stop_recording(self):
        if not self.is_recording_flag:
            return self.audio_file

        self.is_recording_flag = False
        if self.thread:
            self.thread.join()

        if self.stream:
            self.stream.stop_stream()
            self.stream.close()

        # Save to WAV
        with wave.open(self.audio_file, 'wb') as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(self.audio.get_sample_size(self.format))
            wf.setframerate(self.sample_rate)
            wf.writeframes(b''.join(self.frames))

        logger.info(f"Recording stopped and saved to {self.audio_file}")
        return self.audio_file

    def is_recording(self):
        return self.is_recording_flag

    def cleanup_audio_file(self):
        if os.path.exists(self.audio_file):
            os.remove(self.audio_file)
            logger.info(f"Cleaned up audio file: {self.audio_file}")
