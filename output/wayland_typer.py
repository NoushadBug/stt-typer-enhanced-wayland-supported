"""Wayland text typing with multiple fallback methods."""

import logging
import subprocess
import time
from enum import Enum
from typing import Optional, Set, Dict

logger = logging.getLogger(__name__)


class TypingMethod(str, Enum):
    """Available typing methods."""

    UINPUT = "uinput"
    WTYPE = "wtype"
    YDOTOOL = "ydotool"
    CLIPBOARD = "clipboard"
    NONE = "none"


class WaylandTyper:
    """Type text on Wayland using multiple fallback methods.

    Priority order:
    1. uinput (evdev) - Direct kernel input
    2. wtype - Wayland-native typing
    3. ydotool - Alternative Wayland input
    4. Clipboard - Manual paste fallback
    """

    def __init__(self, typing_delay: float = 0.01):
        """Initialize Wayland typer.

        Args:
            typing_delay: Delay between characters (seconds)
        """
        self.typing_delay = typing_delay
        self._key_map = self._build_key_map()
        self._shift_key_map = self._build_shift_key_map()
        self._shift_chars = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()_+{}|:"<>?')

    def type_text(self, text: str, preferred_method: Optional[TypingMethod] = None) -> bool:
        """Type text using available methods with fallbacks.

        Args:
            text: Text to type
            preferred_method: Preferred typing method (None for auto-detect)

        Returns:
            True if typing succeeded, False otherwise
        """
        if not text:
            logger.debug("No text to type")
            return True

        logger.info(f"Typing {len(text)} characters using Wayland methods")

        # Check for non-ASCII characters (like Bengali)
        is_non_ascii = any(ord(c) > 127 for c in text)

        # For non-ASCII, use clipboard-based typing directly
        if is_non_ascii:
            logger.info("Non-ASCII text detected, using clipboard paste")
            return self._type_via_clipboard_paste(text)

        # Try methods in priority order
        methods = self._get_method_priority(preferred_method)

        for method in methods:
            try:
                if self._try_method(method, text):
                    logger.info(f"Text typed successfully using {method.value}")
                    return True
            except Exception as e:
                logger.warning(f"{method.value} failed: {e}")
                continue

        logger.error("All typing methods failed")
        return False

    def _get_method_priority(self, preferred: Optional[TypingMethod]) -> list[TypingMethod]:
        """Get list of methods to try in priority order.

        Args:
            preferred: Preferred method (None for default priority)

        Returns:
            List of typing methods to try
        """
        if preferred:
            return [preferred] + [m for m in TypingMethod if m != preferred and m != TypingMethod.NONE]

        return [
            TypingMethod.UINPUT,
            TypingMethod.WTYPE,
            TypingMethod.YDOTOOL,
            TypingMethod.CLIPBOARD,
        ]

    def _try_method(self, method: TypingMethod, text: str) -> bool:
        """Try typing using specific method.

        Args:
            method: Typing method to use
            text: Text to type

        Returns:
            True if successful

        Raises:
            Exception: If method fails
        """
        if method == TypingMethod.UINPUT:
            return self._type_via_uinput(text)
        elif method == TypingMethod.WTYPE:
            return self._type_via_wtype(text)
        elif method == TypingMethod.YDOTOOL:
            return self._type_via_ydotool(text)
        elif method == TypingMethod.CLIPBOARD:
            return self._type_via_clipboard_paste(text)
        else:
            raise ValueError(f"Unknown method: {method}")

    def _type_via_uinput(self, text: str) -> bool:
        """Type text using evdev/uinput (works on Wayland).

        Args:
            text: Text to type

        Returns:
            True if successful
        """
        try:
            from evdev import UInput, ecodes as e

            ui = UInput()
            time.sleep(0.1)  # Give time for uinput to initialize

            typed_count = 0
            skipped_count = 0

            for char in text:
                lower_char = char.lower()
                need_shift = char in self._shift_chars

                # Check shift characters first
                if char in self._shift_key_map:
                    key = self._shift_key_map[char]
                    need_shift = True
                else:
                    key = self._key_map.get(lower_char)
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
                time.sleep(self.typing_delay)

            ui.close()

            if skipped_count > 0:
                logger.warning(
                    f"Skipped {skipped_count} unsupported characters, "
                    f"typed {typed_count}"
                )

            return True

        except ImportError:
            raise Exception("evdev not installed")
        except PermissionError:
            raise Exception("Permission denied for /dev/uinput")
        except Exception as e:
            raise Exception(f"uinput error: {e}")

    def _type_via_wtype(self, text: str) -> bool:
        """Type text using wtype (Wayland typing tool).

        Args:
            text: Text to type

        Returns:
            True if successful
        """
        try:
            result = subprocess.run(
                ["wtype", text],
                capture_output=True,
                timeout=5,
            )

            if result.returncode == 0:
                return True
            else:
                raise Exception(f"wtype failed with code {result.returncode}")

        except FileNotFoundError:
            raise Exception("wtype not found")
        except subprocess.TimeoutExpired:
            raise Exception("wtype timeout")
        except Exception as e:
            raise Exception(f"wtype error: {e}")

    def _type_via_ydotool(self, text: str) -> bool:
        """Type text using ydotool (Wayland input tool).

        Args:
            text: Text to type

        Returns:
            True if successful
        """
        try:
            result = subprocess.run(
                ["ydotool", "type", text],
                capture_output=True,
                timeout=5,
            )

            if result.returncode == 0:
                return True
            else:
                raise Exception(f"ydotool failed with code {result.returncode}")

        except FileNotFoundError:
            raise Exception("ydotool not found")
        except subprocess.TimeoutExpired:
            raise Exception("ydotool timeout")
        except Exception as e:
            raise Exception(f"ydotool error: {e}")

    def _type_via_clipboard_paste(self, text: str) -> bool:
        """Type text by copying to clipboard and pasting.

        Args:
            text: Text to type

        Returns:
            True if successful
        """
        # Copy to clipboard
        try:
            subprocess.run(
                ["wl-copy"],
                input=text.encode(),
                check=True,
                timeout=2,
            )
        except FileNotFoundError:
            logger.warning("wl-copy not found")
        except Exception as e:
            logger.warning(f"Failed to copy to clipboard: {e}")

        # Try to paste using wtype
        try:
            subprocess.run(
                ["wtype", "-M", "ctrl", "-P", "v", "-m", "ctrl"],
                timeout=2,
            )
            return True
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning(f"wtype paste failed: {e}")

        # Try to paste using ydotool
        try:
            subprocess.run(
                ["ydotool", "key", "29:1", "47:1", "29:0", "47:0"],
                timeout=2,
            )
            return True
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning(f"ydotool paste failed: {e}")

        # Clipboard has the text, but auto-paste failed
        logger.info("Text copied to clipboard (paste manually)")
        return False

    def _build_key_map(self) -> Dict[str, int]:
        """Build key mapping for common characters.

        Returns:
            Dictionary mapping characters to key codes
        """
        try:
            from evdev import ecodes as e

            return {
                # Letters
                "a": e.KEY_A, "b": e.KEY_B, "c": e.KEY_C, "d": e.KEY_D,
                "e": e.KEY_E, "f": e.KEY_F, "g": e.KEY_G, "h": e.KEY_H,
                "i": e.KEY_I, "j": e.KEY_J, "k": e.KEY_K, "l": e.KEY_L,
                "m": e.KEY_M, "n": e.KEY_N, "o": e.KEY_O, "p": e.KEY_P,
                "q": e.KEY_Q, "r": e.KEY_R, "s": e.KEY_S, "t": e.KEY_T,
                "u": e.KEY_U, "v": e.KEY_V, "w": e.KEY_W, "x": e.KEY_X,
                "y": e.KEY_Y, "z": e.KEY_Z,
                # Numbers
                "0": e.KEY_0, "1": e.KEY_1, "2": e.KEY_2, "3": e.KEY_3,
                "4": e.KEY_4, "5": e.KEY_5, "6": e.KEY_6, "7": e.KEY_7,
                "8": e.KEY_8, "9": e.KEY_9,
                # Basic punctuation
                " ": e.KEY_SPACE, ".": e.KEY_DOT, ",": e.KEY_COMMA,
                "-": e.KEY_MINUS, "=": e.KEY_EQUAL, "[": e.KEY_LEFTBRACE,
                "]": e.KEY_RIGHTBRACE, ";": e.KEY_SEMICOLON,
                "'": e.KEY_APOSTROPHE, "\\": e.KEY_BACKSLASH,
                "/": e.KEY_SLASH, "`": e.KEY_GRAVE,
            }
        except ImportError:
            logger.warning("evdev not available, key mapping disabled")
            return {}

    def _build_shift_key_map(self) -> Dict[str, int]:
        """Build key mapping for shift characters.

        Returns:
            Dictionary mapping shift characters to base key codes
        """
        try:
            from evdev import ecodes as e

            return {
                "!": e.KEY_1, "@": e.KEY_2, "#": e.KEY_3, "$": e.KEY_4,
                "%": e.KEY_5, "^": e.KEY_6, "&": e.KEY_7, "*": e.KEY_8,
                "(": e.KEY_9, ")": e.KEY_0, "_": e.KEY_MINUS, "+": e.KEY_EQUAL,
                "{": e.KEY_LEFTBRACE, "}": e.KEY_RIGHTBRACE, ":": e.KEY_SEMICOLON,
                '"': e.KEY_APOSTROPHE, "|": e.KEY_BACKSLASH, "?": e.KEY_SLASH,
                "~": e.KEY_GRAVE, "<": e.KEY_COMMA, ">": e.KEY_DOT,
            }
        except ImportError:
            logger.warning("evdev not available, shift key mapping disabled")
            return {}
