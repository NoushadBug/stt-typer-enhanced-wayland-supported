import logging
import os
import signal
import sys
import time
import subprocess
import config
from audio_recorder import AudioRecorder
from whisper_transcriber import WhisperTranscriber
from wayland_typer import WaylandTyper

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def check_and_set_mic_volume():
    """Check microphone volume and set to 100% if too low or muted."""
    try:
        # Get default source
        result = subprocess.run(
            ["pactl", "get-default-source"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0:
            logger.warning("Could not get default audio source")
            return False

        default_source = result.stdout.strip()

        # Get volume info for the default source
        result = subprocess.run(
            ["pactl", "list", "sources"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0:
            logger.warning("Could not list audio sources")
            return False

        # Parse the output to find our source's volume
        in_target_source = False
        volume_percent = 0
        is_muted = False

        for line in result.stdout.splitlines():
            if line.strip().startswith("Name:"):
                if default_source in line:
                    in_target_source = True
                else:
                    in_target_source = False

            if in_target_source:
                if "Mute:" in line:
                    is_muted = "yes" in line.lower()
                if "Volume:" in line and "front-left:" in line:
                    # Extract volume percentage (format: "front-left: 65536 / 100% / 0.00 dB")
                    parts = line.split("/")
                    if len(parts) >= 2:
                        vol_str = parts[1].strip()
                        # Extract number before %
                        volume_percent = int("".join(filter(str.isdigit, vol_str.split()[0])))
                    break

        # Unmute if muted
        if is_muted:
            subprocess.run(
                ["pactl", "set-source-mute", default_source, "0"],
                capture_output=True,
                timeout=2,
            )
            logger.info("Microphone was muted - unmuted")

        # Set volume to 100% if below 90%
        if volume_percent < 90 or is_muted:
            subprocess.run(
                ["pactl", "set-source-volume", default_source, "65536"],
                capture_output=True,
                timeout=2,
            )
            logger.info(f"Microphone volume set to 100% (was {volume_percent}%)")
            return True

        logger.debug(f"Microphone volume OK at {volume_percent}%")
        return False  # No change needed

    except FileNotFoundError:
        logger.warning("pactl not found - cannot check microphone volume")
        return False
    except subprocess.TimeoutExpired:
        logger.warning("Timeout checking microphone volume")
        return False
    except Exception as e:
        logger.warning(f"Error checking microphone volume: {e}")
        return False

class STTTyperApp:
    def __init__(self):
        self.recorder = AudioRecorder()
        self.transcriber = WhisperTranscriber()
        self.typer = WaylandTyper()
        self.running = True

    def signal_handler(self, signum, frame):
        """Handle stop signals."""
        logger.info(f"Received signal {signum}, stopping...")
        self.running = False

    def provide_feedback(self, event, message=""):
        """Provide visual and audio feedback."""
        notifications = {
            "start": ("🎙️ Recording Started", "Speak now...", "audio-input-microphone", "device-added"),
            "stop": ("⏹️ Recording Stopped", "Transcribing...", "audio-x-generic", "device-removed"),
            "done": ("✅ Text Typed", message[:100] if message else "Done!", "dialog-ok", "message-new-instant"),
            "error": ("❌ Error", message or "Something went wrong", "dialog-error", "dialog-error"),
        }

        title, body, icon, sound = notifications.get(
            event, ("STT Typer", message, "dialog-information", "bell")
        )

        # Visual notification
        try:
            subprocess.Popen(["notify-send", "-i", icon, "-t", "1000", title, body])
        except FileNotFoundError:
            pass

        # Audio feedback
        try:
            subprocess.Popen(["canberra-gtk-play", "-i", sound])
        except FileNotFoundError:
            pass

    def run(self):
        # Set up signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)

        try:
            # Check mic volume
            check_and_set_mic_volume()

            # 1. Start model loading in background
            loading_future = self.transcriber.load_model_async()

            # 2. Start recording immediately
            self.recorder.start_recording()

            mode_text = "Bengali Mode" if config.BENGALI_MODE else "English Mode"
            self.provide_feedback("start", f"{mode_text} - Speak now...")
            logger.info(f"App started in {mode_text}")

            # 3. Wait for stop signal
            while self.running:
                time.sleep(0.1)

            # 4. Stop recording
            audio_path = self.recorder.stop_recording()
            self.provide_feedback("stop")

            if not audio_path or not os.path.exists(audio_path):
                logger.error("No audio recorded or file missing")
                return

            # 5. Wait for model to finish loading if needed
            if not self.transcriber.is_loaded():
                logger.info("Waiting for Whisper model to finish loading...")
                loading_future.result()

            # 6. Transcribe
            logger.info("Starting transcription...")
            if config.BENGALI_MODE:
                text = self.transcriber.transcribe(audio_path, language="bn")
            else:
                text = self.transcriber.transcribe(audio_path, language=None, translate=True)

            if text:
                # 7. Type text
                if self.typer.type_text(text):
                    self.provide_feedback("done", text)
                else:
                    self.provide_feedback("error", "Failed to type text. Copied to clipboard.")
            else:
                self.provide_feedback("error", "No speech detected")

        except Exception as e:
            logger.exception(f"An error occurred: {e}")
            self.provide_feedback("error", str(e))
        finally:
            # Cleanup
            if os.path.exists(config.AUDIO_FILE):
                os.remove(config.AUDIO_FILE)
            logger.info("App finished and cleaned up")

def main():
    app = STTTyperApp()
    app.run()

if __name__ == "__main__":
    main()
