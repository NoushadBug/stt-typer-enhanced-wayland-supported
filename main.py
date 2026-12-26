import argparse
import array
import json
import logging
import math
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import wave
from typing import List, Optional
import pyaudio
import threading
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# Parse CLI arguments
parser = argparse.ArgumentParser(description="STT Typer - Speech to Text with Auto-typing")
parser.add_argument(
    "--no-type",
    action="store_true",
    help="Disable automatic typing (paste-only mode)",
)
parser.add_argument(
    "--paste-only",
    action="store_true",
    help="Alias for --no-type (paste-only mode)",
)
parser.add_argument(
    "--type",
    action="store_true",
    help="Enable automatic typing",
)
parser.add_argument(
    "--retry",
    action="store_true",
    help="Re-transcribe the last failed recording instead of recording anew",
)
args = parser.parse_args()

# Configure logger before any class that uses it
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Optional system-tray integration: report lifecycle state to the tray
# daemon (stt_tray). Imported lazily-failing so a missing/broken tray
# module never affects transcription.
try:
    from stt_tray.state import (
        write_state as _tray_write_state,
        STATE_RECORDING,
        STATE_PROCESSING,
        STATE_ERROR,
        STATE_IDLE,
    )

    _TRAY_INTEGRATION = True
except Exception:  # pragma: no cover - tray extras not installed
    _TRAY_INTEGRATION = False

# Set to True by feedback("error") so the final state report keeps the
# tray's error/attention icon visible after this process exits.
_last_event_was_error = False


def report_state(state, **fields):
    """Publish lifecycle state for the tray daemon (never raises)."""
    if not _TRAY_INTEGRATION:
        return
    try:
        _tray_write_state(
            state,
            language="bn" if BENGALI_MODE else "en",
            auto_type=AUTO_TYPE_ENABLED,
            **fields,
        )
    except Exception:
        pass


class ModelManager:
    """Manages Gemini models with rotation for STT transcription."""

    # Models that support audio input, ordered by preference
    # Gemini 3.x series (Stable) - latest capabilities
    # Gemini 3 preview & 2.5 series (Stable) - fallbacks
    MODELS = [
        "gemini-3.8-flash",
        "gemini-3.5-flash",
        "gemini-3.7-flash",  # Stable, newest and most capable Flash
        "gemini-3.6-flash",  # Stable, balanced speed/multimodal
        "gemini-3-flash-preview",  # Preview, latest gen
        "gemini-3.5-flash-lite",  # Stable, fastest and cheapest of 3.5
        "gemini-3.1-flash-lite",  # Stable, frontier-class at low cost
    ]

    # Path to .env file for storing last used model
    ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

    def __init__(self):
        self.models: List[str] = []
        self.failed_models: set = set()
        self.current_model: Optional[str] = None
        self._load_models()

    def _load_models(self):
        """Load models from environment or use defaults."""
        # Support custom model list via GEMINI_MODELS env var (comma-separated)
        custom_models = os.getenv("GEMINI_MODELS", "")
        if custom_models:
            for model in custom_models.split(","):
                model = model.strip()
                if model:
                    self.models.append(model)
        else:
            # Use default models
            self.models = self.MODELS.copy()

        # Load last used model from environment (if set)
        last_model = os.getenv("LAST_USED_MODEL", "")
        if last_model and last_model in self.models:
            self.current_model = last_model

        logger.info(f"Loaded {len(self.models)} model(s): {', '.join(self.models)}")
        if self.current_model:
            logger.info(f"Resuming from last used model: {self.current_model}")

    def get_next_model(self) -> Optional[str]:
        """Get the next model in rotation that hasn't failed recently."""
        if not self.models:
            return None

        # Filter out recently failed models
        available_models = [m for m in self.models if m not in self.failed_models]

        if not available_models:
            # All models failed, reset and try again
            logger.warning("All models failed recently, resetting failed status")
            self.failed_models.clear()
            available_models = self.models

        # Sequential rotation - get next model after current, or first if none
        if self.current_model is None or self.current_model not in available_models:
            self.current_model = available_models[0]
        else:
            try:
                current_index = available_models.index(self.current_model)
                next_index = (current_index + 1) % len(available_models)
                self.current_model = available_models[next_index]
            except ValueError:
                self.current_model = available_models[0]

        # Save the current model to .env file
        self._save_last_model(self.current_model)

        return self.current_model

    def _save_last_model(self, model: str):
        """Save the last used model to .env file."""
        try:
            # Read existing .env file
            env_lines = []
            if os.path.exists(self.ENV_FILE):
                with open(self.ENV_FILE, "r") as f:
                    env_lines = f.readlines()

            # Update or add LAST_USED_MODEL
            updated = False
            for i, line in enumerate(env_lines):
                if line.startswith("LAST_USED_MODEL="):
                    env_lines[i] = f"LAST_USED_MODEL={model}\n"
                    updated = True
                    break

            if not updated:
                env_lines.append(
                    f"\n# Last used model (auto-updated)\nLAST_USED_MODEL={model}\n"
                )

            # Write back to .env file
            with open(self.ENV_FILE, "w") as f:
                f.writelines(env_lines)

        except Exception as e:
            logger.warning(f"Could not save last used model to .env: {e}")

    def mark_failed(self, model: str):
        """Mark a model as failed."""
        if model in self.models:
            self.failed_models.add(model)
            logger.warning(
                f"Marked model '{model}' as failed ({len(self.failed_models)}/{len(self.models)} failed)"
            )

    def mark_success(self, model: str):
        """Mark a model as successful (remove from failed set)."""
        self.failed_models.discard(model)

    def get_remaining_count(self) -> int:
        """Get count of available (non-failed) models."""
        return len([m for m in self.models if m not in self.failed_models])


class APIKeyManager:
    """Manages multiple API keys with rotation and retry logic."""

    def __init__(self):
        self.api_keys: List[str] = []
        self.failed_keys: set = set()
        self.current_key: Optional[str] = None
        self._load_api_keys()

    def _load_api_keys(self):
        """Load API keys from environment variables."""
        # Support multiple keys: GOOGLE_API_KEY, GOOGLE_API_KEY_2, GOOGLE_API_KEY_3, etc.
        primary_key = os.getenv("GOOGLE_API_KEY")
        if primary_key:
            self.api_keys.append(primary_key)

        # Load additional keys
        index = 2
        while True:
            key = os.getenv(f"GOOGLE_API_KEY_{index}")
            if not key:
                break
            if key not in self.api_keys:
                self.api_keys.append(key)
            index += 1

        # Also support comma-separated list in GOOGLE_API_KEYS (plural)
        keys_list = os.getenv("GOOGLE_API_KEYS", "")
        if keys_list:
            for key in keys_list.split(","):
                key = key.strip()
                if key and key not in self.api_keys:
                    self.api_keys.append(key)

        logger.info(f"Loaded {len(self.api_keys)} API key(s)")

    def get_key(self) -> Optional[str]:
        """Get a random API key that hasn't failed recently."""
        if not self.api_keys:
            return None

        # Filter out recently failed keys
        available_keys = [k for k in self.api_keys if k not in self.failed_keys]

        if not available_keys:
            # All keys failed, reset and try again
            logger.warning("All API keys failed recently, resetting failed status")
            self.failed_keys.clear()
            available_keys = self.api_keys

        # Random selection for load balancing
        self.current_key = random.choice(available_keys)
        return self.current_key

    def mark_failed(self, key: str):
        """Mark a key as failed."""
        if key in self.api_keys:
            self.failed_keys.add(key)
            logger.warning(
                f"Marked API key as failed ({len(self.failed_keys)}/{len(self.api_keys)} failed)"
            )

    def mark_success(self, key: str):
        """Mark a key as successful (remove from failed set)."""
        self.failed_keys.discard(key)

    def get_remaining_count(self) -> int:
        """Get count of available (non-failed) keys."""
        return len([k for k in self.api_keys if k not in self.failed_keys])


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


def feedback(event: str, message: str = ""):
    """Provide audio and visual feedback to the user.

    Args:
        event: One of 'start', 'stop', 'done', 'error'
        message: Error detail, surfaced via the tray error state
    """
    global _last_event_was_error
    if event == "error":
        _last_event_was_error = True
        report_state(STATE_ERROR, detail=message[:80] if message else "")
    # Desktop notifications only for outcomes: errors and final success.
    # 'start'/'stop' are transient status cues and stay sound-only.
    notifications = {
        "done": (
            "stt: ✅ Text Typed",
            message[:100] if message else "Done!",
            "dialog-ok",
        ),
        "error": (
            "stt: ❌ Error",
            message or "Something went wrong",
            "dialog-error",
        ),
    }
    sounds = {
        "start": "device-added",
        "stop": "device-removed",
        "done": "message-new-instant",
        "error": "dialog-error",
    }

    entry = notifications.get(event)
    if entry:
        title, body, icon = entry
        # Visual notification via notify-send (auto-dismiss quickly, don't persist)
        try:
            subprocess.Popen(
                [
                    "notify-send",
                    "-i",
                    icon,
                    "-t",
                    "500",
                    "-h",
                    "string:transient:1",
                    title,
                    body,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            pass  # notify-send not installed, skip silently

    # Audio feedback via canberra-gtk-play (uses system sound theme)
    sound = sounds.get(event, "bell")
    try:
        subprocess.Popen(
            ["canberra-gtk-play", "-i", sound],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        pass  # canberra-gtk-play not installed, skip silently


# Initialize managers
model_manager = ModelManager()
api_key_manager = APIKeyManager()

# Audio recording parameters
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000
AUDIO_FILE = "/tmp/stt_recording.wav"
# Above this size the audio is sent via the Files API instead of inline
# (inline requests must stay well under the 20 MB request limit).
INLINE_AUDIO_LIMIT = 15 * 1024 * 1024

# A recording whose transcription failed is kept here (plus a small json
# noting its language) so "Retry last transcription" can re-run it later -
# rate limits and API outages are usually transient.
CACHE_DIR = os.path.join(
    os.path.expanduser(os.environ.get("XDG_CACHE_HOME", "~/.cache")), "stt-typer"
)
PENDING_RETRY_WAV = os.path.join(CACHE_DIR, "pending-retry.wav")
PENDING_RETRY_META = os.path.join(CACHE_DIR, "pending-retry.json")

# Bengali mode flag
BENGALI_MODE = os.getenv("BENGALI_MODE", "0") == "1"

# Auto typing enabled flag (can be overridden by CLI arg or env var)
# CLI args take precedence over env var
if args.type:
    AUTO_TYPE_ENABLED = True
elif args.no_type or args.paste_only:
    AUTO_TYPE_ENABLED = False
else:
    AUTO_TYPE_ENABLED = os.getenv("AUTO_TYPE_ENABLED", "1") == "1"

# Global variables for recording control
recording = False
record_thread = None


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    global recording
    recording = False
    feedback("stop")


def cleanup_audio_file():
    """Remove temporary audio file"""
    try:
        if os.path.exists(AUDIO_FILE):
            os.remove(AUDIO_FILE)
    except Exception as e:
        logger.error(f"Error cleaning up audio file: {e}")


def save_pending_retry():
    """Keep the just-recorded audio (and its language) for a later retry."""
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        shutil.copyfile(AUDIO_FILE, PENDING_RETRY_WAV)
        with open(PENDING_RETRY_META, "w", encoding="utf-8") as f:
            json.dump({"language": "bn" if BENGALI_MODE else "en"}, f)
        logger.info(f"Failed recording kept for retry: {PENDING_RETRY_WAV}")
    except Exception as e:
        logger.warning(f"Could not keep failed recording for retry: {e}")


def clear_pending_retry():
    """Drop the kept failed recording (after a successful transcription)."""
    for path in (PENDING_RETRY_WAV, PENDING_RETRY_META):
        try:
            os.remove(path)
        except OSError:
            pass


# --- Live loudness for the tray's recording popup ---------------------------
# The tray's popup follows a level file next to the tray's state file: one
# short line this process rewrites while its loudness changes, and removes
# when the recording ends. The Rust engine publishes the same file and
# measures the same way (rust/crates/stt-core/src/level.rs), so the popup
# follows a session from either engine.
LEVEL_FILE = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "stt_typer_level"
)
# The noise floor starts here (dBFS, RMS): above the noise of most rooms, so
# a recording never opens on room noise, and low enough for speech to clear
# it at once. It is learned as the recording goes, and never leaves these
# bounds: however long near-silence goes on it stops at the minimum, and
# nothing louder than the maximum is learned as "the room".
LEVEL_FLOOR_START_DB = -40.0
LEVEL_FLOOR_MIN_DB = -70.0
LEVEL_FLOOR_MAX_DB = -40.0
# How fast the floor may move, dB per second. Down quickly (a quiet moment is
# proof) and up slowly, so that speech is not mistaken for the room.
LEVEL_FLOOR_DOWN_DB_PER_S = 80.0
LEVEL_FLOOR_UP_DB_PER_S = 8.0
# Sound within this of the floor is the room, not the speaker; the level
# reads 1 this far above that.
LEVEL_GATE_MARGIN_DB = 7.0
LEVEL_RANGE_DB = 24.0


def _chunk_rms(data: bytes) -> float:
    """RMS of a chunk of 16-bit samples, 0..1 (full scale)."""
    samples = array.array("h")
    samples.frombytes(data[: len(data) // 2 * 2])
    if not samples:
        return 0.0
    # Exact integer dot product, in C.
    return math.sqrt(math.sumprod(samples, samples) / len(samples)) / 32768.0


class LevelFeed:
    """Publishes how loud the recording is above the room (0..1) for the tray.

    Owns the level file for as long as the recording runs. Nothing here may
    ever fail the recording: any problem just ends the level.
    """

    def __init__(self):
        self._floor_db = LEVEL_FLOOR_START_DB
        self._written = None
        self._file = None
        try:
            # Truncated first: the popup must not open on the last loud moment
            # of the recording before.
            self._file = open(LEVEL_FILE, "w")
            self._publish(0.0)
        except OSError as e:
            logger.warning(f"Could not open the level file: {e}")
            self.close()

    def push(self, data: bytes, elapsed: float):
        """Note one chunk of 16-bit samples, read `elapsed` seconds after the last."""
        if self._file is None:
            return
        try:
            rms = _chunk_rms(data)
            if not (rms > 0.0 and math.isfinite(rms)):
                # No signal at all. It shows nothing, and says nothing about
                # the room: it is not learned from.
                level = 0.0
            else:
                db = 20.0 * math.log10(rms)
                if db < self._floor_db:
                    drift = -LEVEL_FLOOR_DOWN_DB_PER_S * elapsed
                else:
                    drift = LEVEL_FLOOR_UP_DB_PER_S * elapsed
                self._floor_db = min(
                    LEVEL_FLOOR_MAX_DB, max(LEVEL_FLOOR_MIN_DB, self._floor_db + drift)
                )
                level = min(
                    1.0,
                    max(0.0, (db - self._floor_db - LEVEL_GATE_MARGIN_DB) / LEVEL_RANGE_DB),
                )
            self._publish(level)
        except Exception as e:  # never at the cost of the recording
            logger.warning(f"Could not publish the level: {e}")
            self.close()

    def _publish(self, level: float):
        thousandths = round(level * 1000)
        if self._written == thousandths:
            return
        # A line of fixed width, rewritten in place.
        self._file.seek(0)
        self._file.write(f"{level:.3f}\n")
        self._file.flush()
        self._written = thousandths

    def close(self):
        """The recording is over: the file goes with it."""
        f, self._file = self._file, None
        if f is None:
            return
        try:
            f.close()
            os.remove(LEVEL_FILE)
        except OSError:
            pass


def record_audio(level: LevelFeed):
    """Record audio continuously until stopped"""
    global recording

    audio = pyaudio.PyAudio()

    try:
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=1024,
        )

        frames = []
        last_level_at = time.monotonic()

        while recording:
            data = stream.read(1024)
            frames.append(data)
            # How loud that chunk was, for the tray's popup.
            now = time.monotonic()
            level.push(data, now - last_level_at)
            last_level_at = now

        # Save recorded audio to file
        with wave.open(AUDIO_FILE, "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(audio.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b"".join(frames))

    except Exception as e:
        logger.error(f"Error during recording: {e}")
    finally:
        level.close()
        if "stream" in locals():
            stream.stop_stream()
            stream.close()
        audio.terminate()


def type_text_uinput(text):
    """Type text using evdev/uinput (works on Wayland)"""
    try:
        from evdev import UInput, ecodes as e

        # Comprehensive key mapping for all common characters
        KEY_MAP = {
            # Letters
            "a": e.KEY_A,
            "b": e.KEY_B,
            "c": e.KEY_C,
            "d": e.KEY_D,
            "e": e.KEY_E,
            "f": e.KEY_F,
            "g": e.KEY_G,
            "h": e.KEY_H,
            "i": e.KEY_I,
            "j": e.KEY_J,
            "k": e.KEY_K,
            "l": e.KEY_L,
            "m": e.KEY_M,
            "n": e.KEY_N,
            "o": e.KEY_O,
            "p": e.KEY_P,
            "q": e.KEY_Q,
            "r": e.KEY_R,
            "s": e.KEY_S,
            "t": e.KEY_T,
            "u": e.KEY_U,
            "v": e.KEY_V,
            "w": e.KEY_W,
            "x": e.KEY_X,
            "y": e.KEY_Y,
            "z": e.KEY_Z,
            # Numbers
            "0": e.KEY_0,
            "1": e.KEY_1,
            "2": e.KEY_2,
            "3": e.KEY_3,
            "4": e.KEY_4,
            "5": e.KEY_5,
            "6": e.KEY_6,
            "7": e.KEY_7,
            "8": e.KEY_8,
            "9": e.KEY_9,
            # Basic punctuation (no shift)
            " ": e.KEY_SPACE,
            ".": e.KEY_DOT,
            ",": e.KEY_COMMA,
            "-": e.KEY_MINUS,
            "=": e.KEY_EQUAL,
            "[": e.KEY_LEFTBRACE,
            "]": e.KEY_RIGHTBRACE,
            ";": e.KEY_SEMICOLON,
            "'": e.KEY_APOSTROPHE,
            "\\": e.KEY_BACKSLASH,
            "/": e.KEY_SLASH,
            "`": e.KEY_GRAVE,
        }

        # Characters that require shift key (base key mapping)
        SHIFT_KEY_MAP = {
            "!": e.KEY_1,
            "@": e.KEY_2,
            "#": e.KEY_3,
            "$": e.KEY_4,
            "%": e.KEY_5,
            "^": e.KEY_6,
            "&": e.KEY_7,
            "*": e.KEY_8,
            "(": e.KEY_9,
            ")": e.KEY_0,
            "_": e.KEY_MINUS,
            "+": e.KEY_EQUAL,
            "{": e.KEY_LEFTBRACE,
            "}": e.KEY_RIGHTBRACE,
            ":": e.KEY_SEMICOLON,
            '"': e.KEY_APOSTROPHE,
            "|": e.KEY_BACKSLASH,
            "?": e.KEY_SLASH,
            "~": e.KEY_GRAVE,
            "<": e.KEY_COMMA,
            ">": e.KEY_DOT,
        }

        SHIFT_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()_+{}|:"<>?')

        ui = UInput()
        time.sleep(0.1)  # Give time for uinput to initialize

        typed_count = 0
        skipped_count = 0

        for char in text:
            lower_char = char.lower()
            need_shift = char in SHIFT_CHARS

            # Check shift characters first
            if char in SHIFT_KEY_MAP:
                key = SHIFT_KEY_MAP[char]
                need_shift = True
            else:
                key = KEY_MAP.get(lower_char)
                if not key:
                    skipped_count += 1
                    logger.debug(f"Skipped character: {char!r} (ord: {ord(char)})")
                    continue

            # Press shift if needed
            if need_shift:
                ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
                ui.syn()

            # Press and release the key
            ui.write(e.EV_KEY, key, 1)  # Key down
            ui.syn()
            ui.write(e.EV_KEY, key, 0)  # Key up
            ui.syn()

            # Release shift if it was pressed
            if need_shift:
                ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
                ui.syn()

            typed_count += 1
            time.sleep(0.01)  # Small delay between characters

        ui.close()

        if skipped_count > 0:
            logger.warning(
                f"Skipped {skipped_count} unsupported characters, typed {typed_count}"
            )

        return True

    except ImportError:
        logger.error(
            "evdev not installed. Install with: pip install evdev --break-system-packages"
        )
        return False
    except PermissionError:
        logger.error(
            "Permission denied for /dev/uinput. Run: sudo chmod 666 /dev/uinput"
        )
        return False
    except Exception as e:
        logger.error(f"uinput error: {e}")
        return False


def type_text_wayland(text):
    """Type text using Wayland-compatible methods with fallbacks"""

    # Always copy to clipboard for easy paste
    try:
        subprocess.run(["wl-copy"], input=text.encode(), check=True, timeout=2)
    except (
        FileNotFoundError,
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
    ):
        logger.warning("Could not copy to clipboard")

    # If auto-typing is disabled, just copy to clipboard and notify
    if not AUTO_TYPE_ENABLED:
        logger.info("Auto-typing disabled - text copied to clipboard")
        feedback("done", "Text in clipboard (paste-only mode)")
        return True

    # Check if text contains non-ASCII characters (like Bengali)
    is_non_ascii = any(ord(c) > 127 for c in text)

    # For non-ASCII (Bengali), use clipboard-based typing directly
    if is_non_ascii:
        logger.info("Non-ASCII text detected, using clipboard paste")
        try:
            subprocess.run(["wtype", "-M", "ctrl", "-P", "v", "-m", "ctrl"], timeout=2)
            return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        try:
            subprocess.run(
                ["ydotool", "key", "29:1", "47:1", "29:0", "47:0"], timeout=2
            )
            return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        feedback("done", "Text in clipboard (paste failed)")
        return False

    # Method 1: Try uinput (most reliable for Wayland) for ASCII text
    if type_text_uinput(text):
        return True

    # Method 2: Try wtype
    try:
        result = subprocess.run(["wtype", text], capture_output=True, timeout=5)
        if result.returncode == 0:
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Method 3: Try ydotool
    try:
        result = subprocess.run(
            ["ydotool", "type", text], capture_output=True, timeout=5
        )
        if result.returncode == 0:
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Method 4: Try wl-clipboard + paste
    try:
        subprocess.run(["wtype", "-M", "ctrl", "-P", "v", "-m", "ctrl"], timeout=2)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # If all methods fail, clipboard already has the text
    logger.error(
        "No typing method worked. Please ensure /dev/uinput has permissions: sudo chmod 666 /dev/uinput"
    )
    feedback("done", "Text in clipboard (typing failed)")
    return False


def build_enhanced_prompt(bengali_mode: bool = False) -> str:
    """Build enhanced transcription prompt with formatting rules.

    Args:
        bengali_mode: If True, format for Bengali output; otherwise English

    Returns:
        Enhanced prompt string with formatting instructions
    """
    # Formatting rules that apply to both modes
    formatting_rules = """
FORMATTING RULES - Apply these to ALL transcriptions:

1. PUNCTUATION & CAPITALIZATION:
   - Add appropriate periods, commas, question marks at sentence endings
   - Capitalize the first letter of sentences and proper nouns
   - Use quotation marks for spoken quotes

2. GRAMMAR:
   - Fix common grammatical errors (subject-verb agreement, tense consistency)
   - Ensure proper sentence structure
   - Remove excessive filler words but keep natural speech patterns

3. LISTS:
   - When the speaker lists multiple items, format as a numbered list
   - ABSOLUTELY REQUIRED: Each numbered item MUST be on a SEPARATE LINE with actual line breaks (\n)
   - WRONG: "1. Item 2. Item 3. Item"
   - CORRECT: "1. Item\n2. Item\n3. Item"
   - Example: "I need to do three things check email write code and test"
     becomes EXACTLY: "I need to do three things:
     1. Check email
     2. Write code
     3. Test it"
   - Each list item starts on a new line, never on the same line as the number or previous item

4. VERBAL CORRECTIONS:
   - CRITICAL: Handle self-corrections by REMOVING the incorrect part and keeping ONLY the final corrected version
   - Remove phrases like: "no sorry", "wait actually", "I mean", "no no", "actually", "correction"
   - Example: "Call John, no sorry, call Jane" becomes ONLY "Call Jane."
   - Example: "I made coffee. No, actually, I made tea" becomes ONLY "I made tea."
   - Example: "It will cost ten dollars. Wait, actually, it will cost fifteen" becomes ONLY "It will cost fifteen dollars."
   - When you hear correction phrases, DELETE everything before them and keep only what comes after

5. PROGRAMMING TERMINOLOGY:
   - Properly capitalize technical terms: API, JSON, HTTP, REST, SQL, XML, etc.
   - Recognize and format code-related terms correctly
   - Keep variable/function names as spoken (with proper capitalization)

Apply these rules intelligently to produce clean, professional output.
"""

    if bengali_mode:
        language_instruction = """
LANGUAGE: Bengali (বাংলা)

Generate a transcript of the speech following the formatting rules above.
Output ONLY in grammatically correct Bengali.
If you hear any language other than Bengali, translate it to Bengali.
Do not include any explanatory text, notes, or labels - only the transcript itself.
"""
    else:
        language_instruction = """
LANGUAGE: English

Generate a transcript of the speech following the formatting rules above.
Output ONLY in grammatically correct English.
If you hear any language other than English, translate it to English.
Do not include any explanatory text, notes, or labels - only the transcript itself.
"""

    return formatting_rules + "\n" + language_instruction


def _audio_content(client):
    """Build the audio part for generate_content, inline when possible.

    Inline bytes skip the Files API upload entirely - multiple HTTP round
    trips plus server-side file activation, by far the slowest part of
    the pipeline for dictation-length clips.  Oversized recordings fall
    back to the Files API.
    """
    try:
        size = os.path.getsize(AUDIO_FILE)
        if size <= INLINE_AUDIO_LIMIT:
            logger.info(f"Sending audio inline ({size // 1024} KiB) - skipping upload")
            with open(AUDIO_FILE, "rb") as f:
                return types.Part.from_bytes(data=f.read(), mime_type="audio/wav")
    except OSError:
        pass
    logger.info("Audio too large for inline transport, using Files API upload")
    return client.files.upload(file=AUDIO_FILE)


def is_model_capability_error(error_str: str) -> bool:
    """True when the API rejected the request because *this model* cannot
    handle audio input (e.g. a TTS-only model in the rotation).

    Such a failure says nothing about the API key or the request shape -
    the next model in the rotation may transcribe fine.
    """
    markers = (
        "modality",
        "not enabled for this model",
        "not supported for this model",
    )
    return any(marker in error_str for marker in markers)


def transcribe_audio():
    """Send audio file to Google Gemini for transcription with API key + model rotation.

    Returns True when a transcript was produced (even if typing afterwards
    fell back to the clipboard - the text exists, no retry is needed), and
    False when no text could be obtained.
    """
    if not os.path.exists(AUDIO_FILE):
        return False

    # Calculate max retries based on available keys and models
    total_combinations = (
        api_key_manager.get_remaining_count() * model_manager.get_remaining_count()
    )

    if total_combinations == 0:
        feedback(
            "error",
            "All API keys and/or models failed. Please check your configuration.",
        )
        logger.error(
            "All API keys and/or models have failed. Cannot proceed with transcription."
        )
        return False

    last_error = None
    attempt_count = 0
    max_attempts = total_combinations * 2  # Allow multiple full rotations

    while attempt_count < max_attempts:
        current_key = api_key_manager.get_key()
        current_model = model_manager.get_next_model()

        if not current_key or not current_model:
            logger.error("No API key or model available")
            feedback("error", "No API key or model configured")
            return False

        attempt_count += 1
        logger.info(
            f"Attempt {attempt_count}/{max_attempts}: Using model '{current_model}'"
        )

        try:
            client = genai.Client(api_key=current_key)

            # Set prompt based on mode with enhanced formatting
            prompt = build_enhanced_prompt(BENGALI_MODE)
            mode_str = "Bengali" if BENGALI_MODE else "English"
            logger.info(f"{mode_str} mode with enhanced formatting enabled")

            response = client.models.generate_content(
                model=current_model,
                contents=[
                    prompt,
                    _audio_content(client),
                ],
            )

            # Mark the key and model as successful
            api_key_manager.mark_success(current_key)
            model_manager.mark_success(current_model)

            if response.text:
                # Strip any trailing whitespace/newlines that might cause Enter to be pressed
                clean_text = response.text.strip()

                # Save to cache file for later retrieval
                cache_file = os.path.join(CACHE_DIR, "last-output.txt")
                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                with open(cache_file, "w", encoding="utf-8") as f:
                    f.write(clean_text)

                logger.info(
                    f"Transcription successful with '{current_model}', text length: {len(clean_text)} characters"
                )

                # Use Wayland-compatible typing
                if type_text_wayland(clean_text):
                    feedback("done", clean_text)
                else:
                    feedback("error", "Failed to type text")
                return True

            feedback("error", "No transcription received")
            return False

        except Exception as e:
            last_error = e
            error_str = str(e).lower()

            # Check for rate limit or server errors (403, 429, 5xx, 502, 529, etc.)
            is_retryable = any(
                code in error_str
                for code in [
                    "403",
                    "429",
                    "500",
                    "502",
                    "503",
                    "504",
                    "529",
                    "599",
                    "rate limit",
                    "quota",
                    "overloaded",
                    "timeout",
                ]
            )

            if is_retryable:
                # Mark both key and model as failed
                api_key_manager.mark_failed(current_key)
                model_manager.mark_failed(current_model)

                remaining_keys = api_key_manager.get_remaining_count()
                remaining_models = model_manager.get_remaining_count()

                logger.warning(
                    f"API error (retryable): {e}. Remaining: {remaining_keys} keys, {remaining_models} models"
                )

                if remaining_keys > 0 and remaining_models > 0:
                    time.sleep(0.3)  # Brief pause before retrying
                    continue
                else:
                    feedback(
                        "error", "All API keys and/or models failed or rate limited"
                    )
                    break
            else:
                # A model that cannot handle audio input (e.g. TTS-only)
                # will fail every time it comes up - drop it from the
                # rotation and let the remaining models run. The key and
                # the request are fine, so only the model is marked.
                if is_model_capability_error(error_str):
                    model_manager.mark_failed(current_model)
                    logger.error(f"Model cannot handle this request, skipping it: {e}")
                    if model_manager.get_remaining_count() > 0:
                        continue

                # Non-retryable error (auth, invalid request, etc.)
                logger.error(f"Non-retryable API error: {e}")
                feedback("error", f"API Error: {str(e)[:100]}")
                return False

    # All retries exhausted
    logger.error(
        f"Transcription failed after {attempt_count} attempts. Last error: {last_error}"
    )
    feedback("error", f"Failed after {attempt_count} attempts")
    return False


def run_retry():
    """Re-transcribe the recording kept from a failed session (--retry)."""
    global BENGALI_MODE

    if not os.path.exists(PENDING_RETRY_WAV):
        feedback("error", "No failed recording to retry")
        logger.error("Retry requested but no failed recording is saved")
        return

    # Restore the language the recording was made in, so the retry
    # transcribes it exactly like the original session would have.
    language = None
    try:
        with open(PENDING_RETRY_META, "r", encoding="utf-8") as f:
            language = json.load(f).get("language")
    except (OSError, ValueError, AttributeError):
        pass
    BENGALI_MODE = (language or ("bn" if BENGALI_MODE else "en")) == "bn"

    shutil.copyfile(PENDING_RETRY_WAV, AUDIO_FILE)
    mode_str = "Bengali" if BENGALI_MODE else "English"
    logger.info(
        f"Retrying failed recording ({os.path.getsize(AUDIO_FILE) // 1024} KiB, {mode_str} mode)"
    )
    report_state(STATE_PROCESSING)

    if transcribe_audio():
        clear_pending_retry()
        logger.info("Retry succeeded - kept recording cleared")
    else:
        logger.warning("Retry failed - recording kept for another retry")

    cleanup_audio_file()
    report_state(STATE_ERROR if _last_event_was_error else STATE_IDLE)


def main():
    global recording, record_thread

    # Set up signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Check if at least one API key is configured
    if api_key_manager.get_remaining_count() == 0:
        logger.error("No API key configured. Please set GOOGLE_API_KEY in .env file")
        feedback("error", "No API key configured")
        sys.exit(1)

    if args.retry:
        run_retry()
        return

    # Clean up any existing audio file
    cleanup_audio_file()

    # Check and set microphone volume to 100% if needed
    mic_volume_changed = check_and_set_mic_volume()
    if mic_volume_changed:
        time.sleep(0.2)  # Brief pause for volume change to take effect

    # Start recording. The popup follows the level file from the moment the
    # state says "recording", so it is taken over first.
    recording = True
    level = LevelFeed()
    record_thread = threading.Thread(target=record_audio, args=(level,))
    record_thread.start()
    if BENGALI_MODE:
        feedback("start", "Bengali Mode - Speak in Bengali")
    else:
        feedback("start")
    report_state(STATE_RECORDING)

    # Wait for user to stop recording (Ctrl+C will set recording to False)
    record_thread.join()

    # Transcribe the recorded audio
    report_state(STATE_PROCESSING)
    transcribed = False
    if os.path.exists(AUDIO_FILE):
        transcribed = transcribe_audio()

    # Keep a failed recording for the tray's "Retry last transcription"
    # item; a success clears any recording kept by an older failure.
    if transcribed:
        clear_pending_retry()
    elif os.path.exists(AUDIO_FILE):
        save_pending_retry()

    cleanup_audio_file()

    # Final state for the tray: keep the error icon visible after failures
    # (until the next session); otherwise return to idle.
    report_state(STATE_ERROR if _last_event_was_error else STATE_IDLE)


if __name__ == "__main__":
    main()
