import os
import subprocess
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)

class WaylandTyper:
    def __init__(self, typing_delay=0.01):
        self.typing_delay = typing_delay

    def type_text(self, text: str) -> bool:
        if not text:
            return True

        # Sort methods by reliability/preference
        methods = [
            self._type_wtype,
            self._type_uinput,
            self._type_ydotool,
            self._copy_to_clipboard
        ]

        for method in methods:
            try:
                if method(text):
                    logger.info(f"Successfully used {method.__name__}")
                    return True
            except Exception as e:
                logger.debug(f"Method {method.__name__} failed: {e}")

        return False

    def _type_wtype(self, text: str) -> bool:
        if not self._command_exists("wtype"):
            return False
        try:
            subprocess.run(["wtype", text], check=True, capture_output=True)
            return True
        except subprocess.CalledProcessError:
            return False

    def _type_uinput(self, text: str) -> bool:
        try:
            from evdev import UInput, ecodes as e
            # This is a very basic mapping and might not work for all layouts
            # but it's a good fallback for alphanumeric text.
            # Professional implementation would use a more complete XKB-based mapping.
            with UInput() as ui:
                for char in text:
                    # Very simple mapping for common characters
                    if 'a' <= char <= 'z':
                        key = getattr(e, f"KEY_{char.upper()}")
                        ui.write(e.EV_KEY, key, 1)
                        ui.write(e.EV_KEY, key, 0)
                    elif 'A' <= char <= 'Z':
                        key = getattr(e, f"KEY_{char}")
                        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
                        ui.write(e.EV_KEY, key, 1)
                        ui.write(e.EV_KEY, key, 0)
                        ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
                    elif char == ' ':
                        ui.write(e.EV_KEY, e.KEY_SPACE, 1)
                        ui.write(e.EV_KEY, e.KEY_SPACE, 0)
                    # Add more if needed or use a library
                    ui.syn()
                    time.sleep(self.typing_delay)
                return True
        except Exception:
            return False

    def _type_ydotool(self, text: str) -> bool:
        if not self._command_exists("ydotool"):
            return False
        try:
            subprocess.run(["ydotool", "type", text], check=True, capture_output=True)
            return True
        except subprocess.CalledProcessError:
            return False

    def _copy_to_clipboard(self, text: str) -> bool:
        # Fallback: Copy to clipboard if typing fails
        success = False
        if self._command_exists("wl-copy"):
            try:
                subprocess.run(["wl-copy", text], check=True)
                success = True
            except subprocess.CalledProcessError:
                pass

        if not success and self._command_exists("xclip"):
            try:
                process = subprocess.Popen(['xclip', '-selection', 'clipboard'], stdin=subprocess.PIPE)
                process.communicate(input=text.encode('utf-8'))
                if process.returncode == 0:
                    success = True
            except Exception:
                pass

        if success:
            logger.info("Text copied to clipboard as fallback")
        return success

    def _command_exists(self, cmd: str) -> bool:
        try:
            subprocess.run(["which", cmd], capture_output=True, check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
