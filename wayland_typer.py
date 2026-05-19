import os
import subprocess
import logging
import time
from enum import Enum

logger = logging.getLogger(__name__)

class FeedbackType(Enum):
    START = "start"
    STOP = "stop"
    DONE = "done"
    ERROR = "error"

def provide_feedback(feedback_type: FeedbackType, message: str = ""):
    sounds = {
        FeedbackType.START: "device-added",
        FeedbackType.STOP: "device-removed",
        FeedbackType.DONE: "message-new-instant",
        FeedbackType.ERROR: "dialog-error"
    }

    titles = {
        FeedbackType.START: "🎙️ Recording Started",
        FeedbackType.STOP: "⏹️ Recording Stopped",
        FeedbackType.DONE: "✅ Text Typed",
        FeedbackType.ERROR: "❌ Error"
    }

    # Notification
    title = titles.get(feedback_type, "STT Typer")
    msg = message if message else "Processing..."
    if feedback_type == FeedbackType.DONE and len(msg) > 50:
        msg = msg[:47] + "..."

    try:
        subprocess.run(["notify-send", "-t", "2000", "-h", "string:transient:1", title, msg], check=False)
    except Exception as e:
        logger.warning(f"Failed to send notification: {e}")

    # Sound
    sound = sounds.get(feedback_type)
    if sound:
        try:
            subprocess.run(["canberra-gtk-play", "-i", sound], check=False)
        except Exception as e:
            logger.warning(f"Failed to play sound: {e}")

class WaylandTyper:
    def __init__(self, typing_delay=0.01):
        self.typing_delay = typing_delay

    def type_text(self, text):
        if not text:
            return True

        methods = [
            self._type_uinput,
            self._type_wtype,
            self._type_ydotool,
            self._copy_to_clipboard
        ]

        for method in methods:
            try:
                if method(text):
                    logger.info(f"Typed text using {method.__name__}")
                    return True
            except Exception as e:
                logger.warning(f"Method {method.__name__} failed: {e}")

        return False

    def _type_uinput(self, text):
        try:
            from evdev import UInput, ecodes as e
            with UInput() as ui:
                # Basic mapping for characters to keycodes
                # This is a simplified version; a full mapping would be more robust
                capscodes = {
                    'A': e.KEY_A, 'B': e.KEY_B, 'C': e.KEY_C, 'D': e.KEY_D, 'E': e.KEY_E, 'F': e.KEY_F,
                    'G': e.KEY_G, 'H': e.KEY_H, 'I': e.KEY_I, 'J': e.KEY_J, 'K': e.KEY_K, 'L': e.KEY_L,
                    'M': e.KEY_M, 'N': e.KEY_N, 'O': e.KEY_O, 'P': e.KEY_P, 'Q': e.KEY_Q, 'R': e.KEY_R,
                    'S': e.KEY_S, 'T': e.KEY_T, 'U': e.KEY_U, 'V': e.KEY_V, 'W': e.KEY_W, 'X': e.KEY_X,
                    'Y': e.KEY_Y, 'Z': e.KEY_Z
                }
                lowercodes = {
                    'a': e.KEY_A, 'b': e.KEY_B, 'c': e.KEY_C, 'd': e.KEY_D, 'e': e.KEY_E, 'f': e.KEY_F,
                    'g': e.KEY_G, 'h': e.KEY_H, 'i': e.KEY_I, 'j': e.KEY_J, 'k': e.KEY_K, 'l': e.KEY_L,
                    'm': e.KEY_M, 'n': e.KEY_N, 'o': e.KEY_O, 'p': e.KEY_P, 'q': e.KEY_Q, 'r': e.KEY_R,
                    's': e.KEY_S, 't': e.KEY_T, 'u': e.KEY_U, 'v': e.KEY_V, 'w': e.KEY_W, 'x': e.KEY_X,
                    'y': e.KEY_Y, 'z': e.KEY_Z, ' ': e.KEY_SPACE, '.': e.KEY_DOT, ',': e.KEY_COMMA
                }

                for char in text:
                    if char in lowercodes:
                        ui.write(e.EV_KEY, lowercodes[char], 1)
                        ui.write(e.EV_KEY, lowercodes[char], 0)
                    elif char in capscodes:
                        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
                        ui.write(e.EV_KEY, capscodes[char], 1)
                        ui.write(e.EV_KEY, capscodes[char], 0)
                        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
                    ui.syn()
                    time.sleep(self.typing_delay)
                return True
        except Exception:
            return False

    def _type_wtype(self, text):
        try:
            subprocess.run(["wtype", text], check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def _type_ydotool(self, text):
        try:
            subprocess.run(["ydotool", "type", text], check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def _copy_to_clipboard(self, text):
        success = False
        # Try wl-copy (Wayland native)
        try:
            subprocess.run(['wl-copy', text], check=True)
            success = True
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        # Try xclip (X11)
        try:
            process = subprocess.Popen(['xclip', '-selection', 'clipboard'], stdin=subprocess.PIPE)
            process.communicate(input=text.encode('utf-8'))
            if process.returncode == 0:
                success = True
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        return success
