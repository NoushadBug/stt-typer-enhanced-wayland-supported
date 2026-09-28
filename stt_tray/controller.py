"""TrayController - watches STT state and drives the tray icon + menu.

Efficiency notes (this is the long-lived process, so it is built to idle
cheaply):

* the shared state file is checked with a single ``stat()`` per tick; the
  tick runs at 300 ms normally and 100 ms only while the processing
  spinner animates,
* process liveness is an O(1) ``os.kill(pid, 0)`` against the pid the STT
  process reported - no ``pgrep`` subprocesses,
* a /proc scan fallback runs at most every 2 s and only when no state file
  exists (covers STT processes started before the tray),
* menu actions reuse the existing, battle-tested shell scripts
  (``toggle_stt.sh`` etc.) so the tray, hotkeys and CLI always behave
  identically.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional

from . import state as st
from .icons import IconSet, pixmap_set

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENGALI_FLAG_FILE = "/tmp/stt_typer_bengali.flag"

TOGGLE_SCRIPT = os.path.join(PROJECT_ROOT, "toggle_stt.sh")
TOGGLE_LANG_SCRIPT = os.path.join(PROJECT_ROOT, "toggle_stt_lang.sh")
TOGGLE_TYPE_SCRIPT = os.path.join(PROJECT_ROOT, "toggle_auto_type.sh")
LAST_OUTPUT_SCRIPT = os.path.join(PROJECT_ROOT, "get-last-output.sh")
RESTART_SCRIPT = os.path.join(PROJECT_ROOT, "restart_service.sh")
RETRY_SCRIPT = os.path.join(PROJECT_ROOT, "retry_transcription.sh")

# Written by main.py when a transcription fails (audio + language kept for
# a later retry); the Retry menu item exists exactly while this file does.
# Keep in sync with main.py (PENDING_RETRY_WAV).
_CACHE_DIR = os.path.expanduser(os.environ.get("XDG_CACHE_HOME", "~/.cache"))
PENDING_RETRY_WAV = os.path.join(_CACHE_DIR, "stt-typer", "pending-retry.wav")

POLL_INTERVAL = 0.3          # seconds, normal watch cadence
ANIM_INTERVAL = 0.1          # seconds, spinner frame cadence
FALLBACK_SCAN_INTERVAL = 2.0
ERROR_LINGER = 2.5           # seconds the error icon stays after failure

_STATE_LABELS = {
    st.STATE_IDLE: "Idle",
    st.STATE_RECORDING: "Recording",
    st.STATE_PROCESSING: "Transcribing",
    st.STATE_TYPING: "Typing",
    st.STATE_ERROR: "Error",
}

_LANG_LABELS = {"en": "English", "bn": "বাংলা (Bengali)"}
_LANG_KEYS = ("en", "bn")


class Snapshot:
    """One coherent observation of everything the tray displays."""

    __slots__ = ("state", "language", "auto_type", "running", "retry_available")

    def __init__(self, state: str = st.STATE_IDLE, language: str = "en",
                 auto_type: bool = True, running: bool = False,
                 retry_available: bool = False):
        self.state = state
        self.language = language
        self.auto_type = auto_type
        self.running = running
        self.retry_available = retry_available


def _read_flag_language() -> str:
    return "bn" if os.path.exists(BENGALI_FLAG_FILE) else "en"


class _EnvAutoTypeCache:
    """AUTO_TYPE_ENABLED from the project .env, cached by file mtime.

    The controller ticks a few times per second, so the file is re-read
    only when it actually changes (toggle_auto_type.sh rewrites it).
    """

    def __init__(self):
        self._mtime: float = -1.0
        self._value: bool = True  # project default

    def get(self) -> bool:
        path = os.path.join(PROJECT_ROOT, ".env")
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            self._mtime, self._value = -1.0, True
            return True
        if mtime != self._mtime:
            self._mtime = mtime
            self._value = self._parse(path)
        return self._value

    @staticmethod
    def _parse(path: str) -> bool:
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("#") or "=" not in line:
                        continue
                    key, _, value = line.partition("=")
                    if key.strip() == "AUTO_TYPE_ENABLED":
                        return value.strip().strip('"') != "0"
        except OSError:
            pass
        return True


class TrayController:
    """State watcher, menu model and user actions for the tray."""

    def __init__(self, icons: IconSet,
                 quit_cb: Optional[Callable[[], None]] = None,
                 restart_cb: Optional[Callable[[], None]] = None):
        self.icons = icons
        self.quit_cb = quit_cb
        self.restart_cb = restart_cb

        self.snapshot = Snapshot()
        self._frame = 0
        self._last_error_seen = 0.0
        self._last_fallback_scan = 0.0
        self._fallback_pid: Optional[int] = None
        self._last_sig: Optional[tuple] = None
        self._auto_type = _EnvAutoTypeCache()

        # Set by the backend; called with (snapshot) whenever the icon
        # should change (state transition or animation frame advance).
        self.on_view_change: Optional[Callable[[Snapshot], None]] = None
        self.on_menu_change: Optional[Callable[[], None]] = None

    # ------------------------------------------------------------ observe

    def observe(self) -> Snapshot:
        """Build the current Snapshot (cheap; called every tick)."""
        snap_data = st.read_state()
        snap = Snapshot(
            language=_read_flag_language(),
            auto_type=self._auto_type.get(),
            retry_available=os.path.exists(PENDING_RETRY_WAV),
        )

        active = False
        if snap_data:
            snap_state = snap_data.get("state", st.STATE_IDLE)
            pid = snap_data.get("pid")
            alive = st.is_pid_alive(pid)
            if snap_state in (st.STATE_RECORDING, st.STATE_PROCESSING, st.STATE_TYPING):
                if alive:
                    snap.state = snap_state
                    snap.running = True
                    active = True
                    if snap_data.get("language") in _LANG_KEYS:
                        snap.language = snap_data["language"]
                # else: stale file (SIGKILL'd process) - fall through to idle
            elif snap_state == st.STATE_ERROR:
                snap.state = st.STATE_ERROR
                if snap_data.get("language") in _LANG_KEYS:
                    snap.language = snap_data["language"]
            # An idle/error file with a still-alive pid (a session that
            # just finished) is not "running" - only active states are.

        if not active and not snap_data:
            # No state file at all: maybe a pre-tray STT process runs.
            now = time.monotonic()
            if now - self._last_fallback_scan >= FALLBACK_SCAN_INTERVAL:
                self._last_fallback_scan = now
                self._fallback_pid = st.find_stt_pid()
            if self._fallback_pid and st.is_pid_alive(self._fallback_pid):
                snap.running = True
                snap.state = st.STATE_RECORDING  # phase unknown; best guess

        # Keep the error icon visible briefly even though main.py exits
        # right after reporting the failure.
        if snap.state == st.STATE_ERROR:
            self._last_error_seen = time.monotonic()
        elif (self._last_error_seen
              and time.monotonic() - self._last_error_seen < ERROR_LINGER):
            snap.state = st.STATE_ERROR

        self.snapshot = snap
        return snap

    # ------------------------------------------------------------ refresh

    def tick(self) -> float:
        """One watch step; returns the delay until the next tick."""
        snap = self.observe()

        sig = self._signature(snap)
        changed = sig != self._last_sig
        if changed:
            logger.info("state change: %s (language=%s, running=%s)",
                        snap.state, snap.language, snap.running)

        animate = snap.state in (st.STATE_RECORDING, st.STATE_PROCESSING)
        icon_changed = changed
        if animate:
            frames = self._frames_for(snap)
            self._frame = (self._frame + 1) % len(frames)
            icon_changed = True

        if icon_changed and self.on_view_change:
            self.on_view_change(snap)
        if changed and self.on_menu_change is not None:
            # Keep an open menu's labels fresh (Start/Stop, Language, Auto
            # Typing); update_menu itself stays silent when nothing changed.
            try:
                self.on_menu_change()
            except Exception:
                logger.exception("menu refresh failed")
        if icon_changed:
            self._last_sig = sig

        return ANIM_INTERVAL if animate else POLL_INTERVAL

    @staticmethod
    def _signature(snap: Optional[Snapshot]):
        """Everything the icon and the menu labels depend on."""
        if snap is None:
            return None
        return (snap.state, snap.language, snap.auto_type, snap.retry_available)

    def refresh_menu(self) -> bool:
        """Rebuild the menu model; True when something visible changed.

        Invoked from the DBusMenu AboutToShow hook - the return value is
        the protocol's "needsUpdate", so unchanged models cause neither a
        host-side refetch nor a LayoutUpdated signal (which would close an
        open submenu).
        """
        self.observe()
        if self.on_menu_change is not None:
            return bool(self.on_menu_change())
        return False

    # -------------------------------------------------------------- icon

    def _frames_for(self, snap: Snapshot):
        """Animated artwork list for the snapshot's state."""
        if snap.state == st.STATE_RECORDING:
            return self.icons.recording[snap.language]
        return self.icons.processing[snap.language]

    def pixmap_for(self, snap: Snapshot):
        """The SNI ``a(iiay)`` pixmap list (all native sizes) for ``snap``."""
        icons = self.icons
        if snap.state == st.STATE_RECORDING:
            art = icons.recording[snap.language][self._frame % len(icons.recording[snap.language])]
        elif snap.state == st.STATE_PROCESSING:
            art = icons.processing[snap.language][self._frame]
        elif snap.state == st.STATE_ERROR:
            art = icons.error[snap.language]
        else:
            art = icons.idle[snap.language]
        return pixmap_set(art)

    def attention_pixmap(self):
        return pixmap_set(self.icons.error["en"])

    def tooltip_for(self, snap: Snapshot) -> str:
        label = _STATE_LABELS.get(snap.state, snap.state)
        lang = _LANG_LABELS.get(snap.language, snap.language)
        typing_mode = "auto-type" if snap.auto_type else "paste-only"
        return f"{label} ({lang}) - {typing_mode}"

    # -------------------------------------------------------------- menu

    def build_menu(self) -> List[Dict[str, Any]]:
        """Build the DBusMenu item list reflecting the current snapshot.

        Flat, toggle-style items: each control shows its current value in
        its label ("Language - Bangla", "Auto Typing - On") and flips it on
        click - no submenus, so every host renders it identically.
        """
        snap = self.snapshot
        lang_word = "Bangla" if snap.language == "bn" else "EN"
        items: List[Dict[str, Any]] = [
            {
                "id": 1,
                "label": "Stop Recording" if snap.running else "Start Recording",
                "on_activate": self.action_toggle_run,
            },
            {
                "id": 2,
                "label": f"Language - {lang_word}",
                "on_activate": self.action_toggle_language,
            },
            {
                "id": 3,
                "label": f"Auto Typing - {'On' if snap.auto_type else 'Off'}",
                "on_activate": self.action_toggle_auto_type,
            },
            {"id": 4, "type": "separator"},
            {
                "id": 5,
                "label": "Copy Last Output",
                "on_activate": self.action_copy_last_output,
            },
        ]
        if snap.retry_available:
            items.append(
                {
                    "id": 6,
                    "label": "Retry last transcription",
                    # Never race a live session (it owns mic + state file).
                    "enabled": not snap.running,
                    "on_activate": self.action_retry_transcription,
                }
            )
        items.extend(
            [
                {
                    "id": 7,
                    "label": "Restart Service",
                    "on_activate": self.action_restart_service,
                },
                {
                    "id": 8,
                    "label": "Quit Tray",
                    "on_activate": self.action_quit,
                },
            ]
        )
        return items

    # ------------------------------------------------------------ actions

    def _run_script(self, script: str, *args: str) -> bool:
        """Run a toggle script detached via a double fork.

        The grandchild is reparented to init, so the tray never carries
        child processes - important because menu actions trigger a daemon
        refresh (self re-exec): a plain ``Popen`` child would survive the
        exec as an unreapable zombie.
        """
        if not os.path.exists(script):
            logger.warning("script not found: %s", script)
            return False
        try:
            pid = os.fork()
        except OSError:
            logger.exception("fork failed for %s", script)
            return False
        if pid == 0:
            # intermediate child: fork again, then exit
            try:
                if os.fork() == 0:
                    # grandchild: new session, quiet fds, exec the script
                    os.setsid()
                    devnull = os.open(os.devnull, os.O_RDWR)
                    for fd in (0, 1, 2):
                        os.dup2(devnull, fd)
                    if devnull > 2:
                        os.close(devnull)
                    os.execvp("bash", ["bash", script, *args])
                os._exit(0)
            except BaseException:
                os._exit(1)
        try:
            os.waitpid(pid, 0)  # reap the intermediate child immediately
        except ChildProcessError:
            pass
        return True

    def _after_action(self):
        """Refresh after a control click.

        The daemon re-execs itself (``restart_cb``) so the tray icon and
        menu are rebuilt from scratch right after every toggle - a visible
        refresh.  Without a restart callback (tests, embedders) fall back
        to re-observing and re-serving the menu in place.
        """
        if self.restart_cb is not None:
            try:
                self.restart_cb()
                return
            except Exception:
                logger.exception("restart callback failed")
        self.observe()
        self.refresh_menu()

    def action_toggle_run(self):
        logger.info("menu: toggle run (was running=%s)", self.snapshot.running)
        self._run_script(TOGGLE_SCRIPT)
        self._after_action()

    def action_toggle_language(self):
        """Flip between English and Bengali (the Language menu item)."""
        new_lang = "bn" if self.snapshot.language == "en" else "en"
        logger.info("menu: toggle language -> %s (running=%s)",
                    new_lang, self.snapshot.running)
        if self.snapshot.running:
            # Restart the session in the other language, exactly like the
            # keyboard shortcut does (toggle_stt_lang.sh flips + restarts).
            self._run_script(TOGGLE_LANG_SCRIPT)
        else:
            try:
                if new_lang == "bn":
                    open(BENGALI_FLAG_FILE, "w").close()
                else:
                    os.unlink(BENGALI_FLAG_FILE)
            except OSError:
                logger.exception("could not update language flag file")
        self._after_action()

    def action_toggle_auto_type(self):
        logger.info("menu: toggle auto-type")
        self._run_script(TOGGLE_TYPE_SCRIPT)
        self._after_action()

    def action_copy_last_output(self):
        logger.info("menu: copy last output")
        self._run_script(LAST_OUTPUT_SCRIPT)

    def action_retry_transcription(self):
        """The Retry item: re-run the kept failed recording through STT.

        ``retry_transcription.sh`` (run detached) starts ``main.py --retry``,
        which re-transcribes the audio saved when the previous session
        failed - no new recording - and types/pastes the text as usual.
        """
        if self.snapshot.running:
            logger.info("menu: retry ignored - a session is already active")
            return
        logger.info("menu: retry last transcription")
        self._run_script(RETRY_SCRIPT)
        self._after_action()

    def action_restart_service(self):
        """The Restart Service item: full restart of the whole stack.

        ``restart_service.sh`` (run detached) stops any running STT session
        - graceful, then hard kill if it is hung - clears the stale pid and
        state files, and starts a fresh session in the current language.
        The tray daemon then re-execs itself so the icon, menu and
        statuses are rebuilt from the freshly started service.
        """
        logger.info("menu: restart service requested")
        self._run_script(RESTART_SCRIPT)
        self._after_action()

    def action_quit(self):
        logger.info("menu: quit requested")
        cb = self.quit_cb
        if cb is not None:
            try:
                cb()
            except Exception:
                logger.exception("quit callback failed")


async def run_watch_loop(controller: TrayController, stop_event: asyncio.Event):
    """Drive :meth:`TrayController.tick` until ``stop_event`` is set."""
    while not stop_event.is_set():
        try:
            delay = controller.tick()
        except Exception:
            logger.exception("watch tick failed")
            delay = POLL_INTERVAL
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass
