import logging
import subprocess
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
        FeedbackType.STOP: "⏹️ Processing",
        FeedbackType.DONE: "✅ Finished",
        FeedbackType.ERROR: "❌ Error"
    }

    # Notification
    title = titles.get(feedback_type, "STT Typer")
    msg = message if message else "Processing..."
    if feedback_type == FeedbackType.DONE and len(msg) > 50:
        msg = msg[:47] + "..."

    try:
        subprocess.run(["notify-send", "-t", "3000", "-h", "string:transient:1", title, msg], check=False)
    except Exception as e:
        logger.warning(f"Failed to send notification: {e}")

    # Sound
    sound = sounds.get(feedback_type)
    if sound:
        try:
            subprocess.run(["canberra-gtk-play", "-i", sound], check=False)
        except Exception as e:
            logger.warning(f"Failed to play sound: {e}")
