"""Shared state-file protocol between the STT main process and the tray.

The main process (``main.py``) is short-lived: it starts, records until the
user stops it, transcribes, types, and exits.  The tray daemon is long-lived.
They communicate through one tiny JSON file that the main process writes
atomically and the tray polls by mtime - no sockets, no D-Bus on the STT
side, zero coupling.  If this file is missing or corrupt the tray simply
shows the idle state, and STT itself never depends on it.

File format::

    {
      "state": "recording",       # idle|recording|processing|typing|error
      "language": "bn",           # "en" | "bn"
      "auto_type": true,
      "pid": 12345,               # pid of the running main.py
      "detail": "gemini-3.7-flash",
      "updated": 1760000000.123
    }

Every key except "state" and "updated" is optional; the writer merges into
the previous contents so partial updates keep the rest of the snapshot.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Canonical state values (ordered roughly by lifecycle).
STATE_IDLE = "idle"
STATE_RECORDING = "recording"      # microphone capture in progress
STATE_PROCESSING = "processing"    # audio uploaded, awaiting transcription
STATE_TYPING = "typing"            # transcription done, text being typed
STATE_ERROR = "error"              # last action failed (transient)

VALID_STATES = {STATE_IDLE, STATE_RECORDING, STATE_PROCESSING, STATE_TYPING, STATE_ERROR}

LANG_ENGLISH = "en"
LANG_BENGALI = "bn"

# /tmp is used as fallback to stay consistent with the other runtime files
# (/tmp/stt_typer.pid); XDG_RUNTIME_DIR is preferred when available because
# it is a per-user tmpfs that is cleaned up on logout.
_FALLBACK_DIR = "/tmp"


def state_file_path() -> str:
    """Return the path of the shared state file."""
    base = os.environ.get("XDG_RUNTIME_DIR") or _FALLBACK_DIR
    return os.path.join(base, "stt_typer_state.json")


def write_state(state: str, **fields: Any) -> bool:
    """Atomically merge-update the state file. Never raises.

    ``fields`` may contain ``language``, ``auto_type`` and ``detail``; they
    override the previous snapshot's values.  The reporting process's pid
    is always stamped (explicit ``pid`` in ``fields`` wins, used by tools
    and tests) so the tray can check liveness - a leftover pid from an
    earlier session must never mark a live one as stale.
    """
    if state not in VALID_STATES:
        logger.warning("write_state: unknown state %r ignored", state)
        return False

    data = read_state() or {}
    data.update(fields)
    data["state"] = state
    data["pid"] = fields.get("pid", os.getpid())
    data["updated"] = time.time()

    path = state_file_path()
    try:
        fd, tmp = tempfile.mkstemp(
            dir=os.path.dirname(path) or ".", prefix=".stt_typer_state-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp, path)  # atomic on the same filesystem
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return True
    except Exception as exc:  # never break the caller (main.py)
        logger.debug("could not write state file: %s", exc)
        return False


def read_state() -> Optional[Dict[str, Any]]:
    """Read the state file. Returns None if missing or unreadable."""
    try:
        with open(state_file_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("state") in VALID_STATES:
            return data
    except (OSError, ValueError):
        pass
    return None


def is_pid_alive(pid: Optional[int]) -> bool:
    """O(1) liveness check without forking a process."""
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)  # signal 0 = permission/existence check only
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists but owned by someone else
    except OSError:
        return False
    return True


def find_stt_pid() -> Optional[int]:
    """Fallback: scan /proc for a running main.py of this project.

    Only used when the state file is unavailable (e.g. tray started while a
    pre-tray STT process is already running). Pure-Python /proc walk, no
    subprocess spawning.
    """
    self_pid = os.getpid()
    marker = "stt-typer"
    try:
        entries = os.listdir("/proc")
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid == self_pid:
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmdline = f.read().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if marker in cmdline and cmdline.rstrip().endswith("main.py"):
            return pid
    return None
