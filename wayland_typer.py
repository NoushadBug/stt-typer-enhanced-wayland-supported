import logging
import subprocess
import time
import os
import config

logger = logging.getLogger(__name__)

class WaylandTyper:
    def type_text(self, text):
        """Type text using best available method."""
        if not text:
            return False

        logger.info(f"Attempting to type: {text[:50]}...")

        # Always copy to clipboard as ultimate fallback
        self._copy_to_clipboard(text)

        # Check if text contains non-ASCII characters
        is_non_ascii = any(ord(c) > 127 for c in text)

        # Typing Priority
        # 1. uinput (best for Wayland/X11, but requires permission)
        # 2. wtype (Wayland native)
        # 3. ydotool (Wayland alternative)
        # 4. Paste from clipboard

        if not is_non_ascii:
            if self._try_uinput(text):
                return True
            if self._try_wtype(text):
                return True
            if self._try_ydotool(text):
                return True

        # Fallback to paste if others failed or non-ASCII
        if self._try_paste():
            return True

        logger.error("All typing methods failed")
        return False

    def _copy_to_clipboard(self, text):
        try:
            # Try wl-copy (Wayland)
            subprocess.run(["wl-copy"], input=text.encode(), check=True, timeout=2)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            try:
                # Try xclip (X11)
                subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True, timeout=2)
                return True
            except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                logger.warning("Could not copy to clipboard")
        return False

    def _try_uinput(self, text):
        try:
            from evdev import UInput, ecodes as e

            # Simple ASCII mapping
            KEY_MAP = {
                'a': e.KEY_A, 'b': e.KEY_B, 'c': e.KEY_C, 'd': e.KEY_D, 'e': e.KEY_E,
                'f': e.KEY_F, 'g': e.KEY_G, 'h': e.KEY_H, 'i': e.KEY_I, 'j': e.KEY_J,
                'k': e.KEY_K, 'l': e.KEY_L, 'm': e.KEY_M, 'n': e.KEY_N, 'o': e.KEY_O,
                'p': e.KEY_P, 'q': e.KEY_Q, 'r': e.KEY_R, 's': e.KEY_S, 't': e.KEY_T,
                'u': e.KEY_U, 'v': e.KEY_V, 'w': e.KEY_W, 'x': e.KEY_X, 'y': e.KEY_Y,
                'z': e.KEY_Z, '0': e.KEY_0, '1': e.KEY_1, '2': e.KEY_2, '3': e.KEY_3,
                '4': e.KEY_4, '5': e.KEY_5, '6': e.KEY_6, '7': e.KEY_7, '8': e.KEY_8,
                '9': e.KEY_9, ' ': e.KEY_SPACE, '.': e.KEY_DOT, ',': e.KEY_COMMA,
                '-': e.KEY_MINUS, '=': e.KEY_EQUAL, '[': e.KEY_LEFTBRACE, ']': e.KEY_RIGHTBRACE,
                ';': e.KEY_SEMICOLON, "'": e.KEY_APOSTROPHE, '\\': e.KEY_BACKSLASH,
                '/': e.KEY_SLASH, '`': e.KEY_GRAVE, '\n': e.KEY_ENTER, '\t': e.KEY_TAB
            }

            SHIFT_KEY_MAP = {
                '!': e.KEY_1, '@': e.KEY_2, '#': e.KEY_3, '$': e.KEY_4, '%': e.KEY_5,
                '^': e.KEY_6, '&': e.KEY_7, '*': e.KEY_8, '(': e.KEY_9, ')': e.KEY_0,
                '_': e.KEY_MINUS, '+': e.KEY_EQUAL, '{': e.KEY_LEFTBRACE, '}': e.KEY_RIGHTBRACE,
                ':': e.KEY_SEMICOLON, '"': e.KEY_APOSTROPHE, '|': e.KEY_BACKSLASH,
                '?': e.KEY_SLASH, '~': e.KEY_GRAVE, '<': e.KEY_COMMA, '>': e.KEY_DOT
            }

            SHIFT_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()_+{}|:"<>?')

            ui = UInput()
            time.sleep(0.1) # Initialization delay

            for char in text:
                lower_char = char.lower()
                need_shift = char in SHIFT_CHARS or char.isupper()

                if char in SHIFT_KEY_MAP:
                    key = SHIFT_KEY_MAP[char]
                    need_shift = True
                else:
                    key = KEY_MAP.get(lower_char)

                if not key:
                    continue

                if need_shift:
                    ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 1)
                    ui.syn()

                ui.write(e.EV_KEY, key, 1)
                ui.syn()
                ui.write(e.EV_KEY, key, 0)
                ui.syn()

                if need_shift:
                    ui.write(e.EV_KEY, e.KEY_LEFTSHIFT, 0)
                    ui.syn()

                time.sleep(config.TYPING_DELAY)

            ui.close()
            return True
        except Exception as e:
            logger.debug(f"uinput failed: {e}")
            return False

    def _try_wtype(self, text):
        try:
            subprocess.run(["wtype", text], check=True, capture_output=True, timeout=5)
            return True
        except Exception as e:
            logger.debug(f"wtype failed: {e}")
            return False

    def _try_ydotool(self, text):
        try:
            subprocess.run(["ydotool", "type", text], check=True, capture_output=True, timeout=5)
            return True
        except Exception as e:
            logger.debug(f"ydotool failed: {e}")
            return False

    def _try_paste(self):
        # Attempt Ctrl+V paste
        try:
            # Wayland (wtype) - Explicitly press and release Ctrl
            subprocess.run(["wtype", "-M", "ctrl", "-P", "v", "-m", "ctrl"], check=True, capture_output=True, timeout=2)
            return True
        except:
            try:
                # X11 (xdotool)
                subprocess.run(["xdotool", "key", "ctrl+v"], check=True, capture_output=True, timeout=2)
                return True
            except:
                logger.warning("Paste command failed")
        return False
