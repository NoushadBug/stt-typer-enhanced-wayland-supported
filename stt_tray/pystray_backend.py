"""Legacy XEmbed fallback backend (X11-only, optional).

Used only when the session is X11 *and* no StatusNotifierWatcher is
available - i.e. old-school trays like stalonetray, trayer or tint2.  The
SNI backend remains the primary on every modern desktop (Wayland or X11);
this adapter exists so the tray also covers niche X11-only setups.

Requires the optional ``tray-x11`` extras::

    uv sync --extra tray --extra tray-x11
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

from .controller import TrayController

logger = logging.getLogger(__name__)


def available() -> bool:
    try:
        import pystray  # noqa: F401
        return True
    except ImportError:
        return False


def _convert(controller: TrayController):
    """Convert controller menu items into a pystray.Menu tree."""
    import pystray

    def one(item):
        if item.get("type") == "separator":
            return pystray.Menu.SEPARATOR
        label = item.get("label", "")
        enabled = item.get("enabled", True)
        if item.get("toggle-type"):
            checked = bool(item.get("toggle-state"))
            label = ("● " if checked else "○ ") + label
        action = item.get("on_activate")
        children = item.get("children")
        if children:
            return pystray.MenuItem(label, None,
                                    enabled=enabled,
                                    submenu=pystray.Menu(*[_convert(c) for c in children]))
        return pystray.MenuItem(label, action if action else lambda: None, enabled=enabled)

    items = [one(item) for item in controller.build_menu()]
    return pystray.Menu(*items)


def run(controller: TrayController, on_quit) -> None:
    """Run the tray icon on pystray's X11 backend (blocking call).

    A watcher thread drives :meth:`TrayController.tick` and pushes icon
    updates; pystray itself runs its event loop in this thread.
    """
    import pystray

    snap = controller.observe()
    icon = pystray.Icon(
        "stt-typer",
        icon=controller.icons.idle[snap.language],
        title=controller.tooltip_for(snap),
        menu=_convert(controller),
    )

    def view_change(snap):
        icon.title = controller.tooltip_for(snap)
        if snap.state == "recording":
            icon.icon = controller.icons.recording[snap.language]
        elif snap.state == "processing":
            icon.icon = controller.icons.processing[snap.language][controller._frame]
        elif snap.state == "error":
            icon.icon = controller.icons.error[snap.language]
        else:
            icon.icon = controller.icons.idle[snap.language]
        icon.menu = _convert(controller)  # refresh labels/toggles

    controller.on_view_change = view_change

    def watcher():
        while not icon.EXITED:
            try:
                delay = controller.tick()
            except Exception:
                logger.exception("watch tick failed")
                delay = 0.3
            time.sleep(delay)

    def quit_action():
        icon.stop()
        on_quit()

    # Replace the Quit action so it stops pystray as well.
    controller.action_quit = quit_action

    thread = threading.Thread(target=watcher, name="stt-tray-watch", daemon=True)
    thread.start()
    icon.run()
