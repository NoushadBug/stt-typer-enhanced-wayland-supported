"""Entry point for the STT Typer tray daemon.

Usage::

    uv run --extra tray python -m stt_tray [--diagnose] [--verbose]

Backend selection strategy (compositor-aware):

1. **StatusNotifierItem over D-Bus (primary)** - used whenever a
   StatusNotifierWatcher host is registered (GNOME with the AppIndicator
   extension, KDE Plasma, XFCE, waybar, ...).  Works identically on X11
   and Wayland because the tray is served by the desktop shell, not by
   the display server.
2. **pystray/XEmbed (fallback)** - only for X11 sessions with *no* SNI
   host (stalonetray/trayer/tint2 setups); needs the optional
   ``tray-x11`` extras.
3. **Headless** - no tray available; prints an actionable hint and exits
   (the STT hotkeys and notifications keep working without the tray).
"""

from __future__ import annotations

import argparse
import asyncio
import faulthandler
import logging
import signal
import subprocess
import sys

from . import __version__, sni
from .controller import TrayController, run_watch_loop
from .dbusmenu import DBusMenuService
from .icons import IconSet
from .platform import DesktopInfo, detect_environment, sni_host_hint

# Dump all thread stacks on SIGUSR1; invaluable when a long-lived daemon
# ever hangs (kill -USR1 <pid> prints stacks to stderr).
faulthandler.enable(all_threads=True)
faulthandler.register(signal.SIGUSR1, all_threads=True)

logger = logging.getLogger("stt_tray")

TRAY_APP_NAME = "org.stttyper.Tray"  # single-instance guard


def notify_hint(message: str):
    """Best-effort desktop notification for startup problems."""
    try:
        subprocess.Popen(
            ["notify-send", "-i", "audio-input-microphone", "-t", "5000",
             "STT Typer Tray", message],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


async def probe_sni_host() -> bool:
    """Quick one-shot probe: is a StatusNotifierWatcher on the session bus?"""
    bus = await sni.connect_bus(retries=3)
    if bus is None:
        return False
    try:
        return await sni.has_sni_host(bus)
    finally:
        bus.disconnect()


async def run_sni_backend() -> int:
    """Run the primary StatusNotifierItem backend. Returns an exit code."""
    from dbus_next import NameFlag, RequestNameReply

    icons = IconSet()
    env = detect_environment()
    logger.info("environment: %s", env.summary())

    bus = await sni.connect_bus()
    if bus is None:
        print("error: cannot connect to the D-Bus session bus", file=sys.stderr)
        return 1

    # Single-instance guard: refuse to run a second tray.
    reply = await bus.request_name(TRAY_APP_NAME, NameFlag.DO_NOT_QUEUE)
    if reply != RequestNameReply.PRIMARY_OWNER:
        print("STT Typer tray is already running.", file=sys.stderr)
        bus.disconnect()
        return 0

    stop_event = asyncio.Event()

    def request_stop():
        if not stop_event.is_set():
            stop_event.set()

    menu = DBusMenuService()
    controller = TrayController(icons, env=env, quit_cb=request_stop)

    item = sni.StatusNotifierItem(
        menu,
        on_activate=controller.action_toggle_run,
        on_secondary_activate=lambda: controller.action_set_language(
            "bn" if controller.snapshot.language == "en" else "en"),
    )
    item.set_attention_icon(controller.attention_pixmap())

    def view_change(snap):
        item.set_icon(controller.pixmap_for(snap))
        item.set_tooltip(controller.tooltip_for(snap))
        item.set_status(
            sni.STATUS_NEEDS_ATTENTION if snap.state == "error" else sni.STATUS_ACTIVE
        )

    controller.on_view_change = view_change
    controller.on_menu_change = lambda: menu.update_menu(controller.build_menu())
    menu.on_about_to_show = controller.refresh_menu

    registered_name = await sni.register_item(bus, item)
    if not registered_name:
        bus.disconnect()
        return 1
    sni.watch_watcher_restart(bus, registered_name)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            pass

    # Push the initial view + menu before serving.
    controller.observe()
    controller.on_menu_change()
    controller.tick()

    await run_watch_loop(controller, stop_event)

    logger.info("shutting down")
    try:
        bus.disconnect()
    except Exception:
        pass
    return 0


def run_pystray_fallback(env: DesktopInfo) -> int:
    """X11-only XEmbed fallback via pystray (optional dependency)."""
    from . import pystray_backend

    if not pystray_backend.available():
        print(
            "hint: install the optional X11 fallback with "
            "`uv sync --extra tray --extra tray-x11`",
            file=sys.stderr,
        )
        return 1

    logger.info("falling back to the pystray/XEmbed backend")
    icons = IconSet()
    controller = TrayController(icons, env=env)
    pystray_backend.run(controller, on_quit=lambda: logger.info("tray stopped"))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="stt-tray", description="System tray icon for STT Typer"
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--diagnose", action="store_true",
                        help="print environment detection and exit")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    env = detect_environment()
    if args.diagnose:
        has_host = asyncio.run(probe_sni_host())
        print(f"stt_tray {__version__}")
        print(f"environment: {env.summary()}")
        print(f"status notifier host detected: {has_host}")
        print("primary backend: StatusNotifierItem over D-Bus (X11 and Wayland)")
        if env.is_x11:
            from . import pystray_backend
            print(f"x11 fallback available: {pystray_backend.available()}")
        if not has_host:
            print(f"hint: {sni_host_hint(env)}")
        return 0

    if asyncio.run(probe_sni_host()):
        try:
            return asyncio.run(run_sni_backend())
        except KeyboardInterrupt:
            return 0

    # No SNI host on this session.
    hint = sni_host_hint(env)
    logger.warning("no StatusNotifierWatcher on the bus")
    print(f"warning: no system-tray host detected.\n{hint}", file=sys.stderr)
    if env.is_x11:
        return run_pystray_fallback(env)
    notify_hint(hint)
    return 1


if __name__ == "__main__":
    sys.exit(main())
