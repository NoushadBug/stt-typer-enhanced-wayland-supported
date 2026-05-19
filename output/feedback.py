"""User feedback via notifications and sounds."""

import logging
import subprocess
from enum import Enum
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


class FeedbackType(str, Enum):
    """Types of user feedback."""

    START = "start"
    STOP = "stop"
    DONE = "done"
    ERROR = "error"


# Feedback configuration
FEEDBACK_CONFIG = {
    FeedbackType.START: {
        "title": "stt: 🎙️ Recording Started",
        "body": "Speak now...",
        "icon": "audio-input-microphone",
        "sound": "device-added",
    },
    FeedbackType.STOP: {
        "title": "stt: ⏹️ Recording Stopped",
        "body": "Transcribing...",
        "icon": "audio-x-generic",
        "sound": "device-removed",
    },
    FeedbackType.DONE: {
        "title": "stt: ✅ Text Typed",
        "body": None,  # Set dynamically
        "icon": "dialog-ok",
        "sound": "message-new-instant",
    },
    FeedbackType.ERROR: {
        "title": "stt: ❌ Error",
        "body": None,  # Set dynamically
        "icon": "dialog-error",
        "sound": "dialog-error",
    },
}


def provide_feedback(
    feedback_type: FeedbackType,
    message: Optional[str] = None,
) -> None:
    """Provide visual and audio feedback to user.

    Args:
        feedback_type: Type of feedback to provide
        message: Optional custom message for notification body
    """
    config = FEEDBACK_CONFIG.get(feedback_type, FEEDBACK_CONFIG[FeedbackType.DONE])

    # Get title, body, icon, sound
    title = config["title"]
    body = message or config["body"] or ""
    icon = config["icon"]
    sound = config["sound"]

    # Truncate message for notification
    if body and len(body) > 100:
        body = body[:100] + "..."

    # Show visual notification
    _show_notification(title, body, icon)

    # Play audio feedback
    _play_sound(sound)

    logger.debug(f"Feedback: {feedback_type.value} - {title}")


def _show_notification(title: str, body: str, icon: str) -> None:
    """Show desktop notification using notify-send.

    Args:
        title: Notification title
        body: Notification body text
        icon: Icon name or path
    """
    try:
        subprocess.Popen(
            [
                "notify-send",
                "-i", icon,
                "-t", "500",  # 500ms timeout
                "-h", "string:transient:1",  # Don't persist
                title,
                body,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        logger.debug("notify-send not found, skipping visual notification")
    except Exception as e:
        logger.warning(f"Failed to show notification: {e}")


def _play_sound(sound: str) -> None:
    """Play system sound using canberra-gtk-play.

    Args:
        sound: Sound event name
    """
    try:
        subprocess.Popen(
            ["canberra-gtk-play", "-i", sound],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        logger.debug("canberra-gtk-play not found, skipping sound")
    except Exception as e:
        logger.warning(f"Failed to play sound: {e}")


def format_error_message(error: Exception) -> str:
    """Format error message for user display.

    Args:
        error: Exception to format

    Returns:
        Formatted error message
    """
    # Get error message
    error_msg = str(error)

    # Truncate if too long
    if len(error_msg) > 150:
        error_msg = error_msg[:150] + "..."

    return error_msg
