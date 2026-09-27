"""Entry point for the STT Typer tray daemon.

Usage::

    uv run --extra tray python -m stt_tray [--diagnose] [--verbose]

The tray speaks the freedesktop ``StatusNotifierItem`` (SNI/AppIndicator)
D-Bus protocol, which is served by the desktop shell rather than the
display server - so the same code works identically on Wayland (GNOME with
the AppIndicator extension, KDE, waybar, ...) and X11 (KDE, XFCE, MATE
with appindicator support, ...).  When no StatusNotifierWatcher is
available the daemon prints an actionable hint and exits; the STT hotkeys
and notifications keep working either way.
"""

from __future__ import annotations

import argparse
import asyncio
import faulthandler
import logging
import os
import signal
import subprocess
import sys
import time

from . import __version__, sni
from .controller import TrayController, run_watch_loop
from .dbusmenu import DBusMenuService
from .icons import IconSet
from .platform import detect_environment, sni_host_hint

# Dump all thread stacks on SIGUSR1; invaluable when a long-lived daemon
# ever hangs (kill -USR1 <pid> prints stacks to stderr).
faulthandler.enable(all_threads=True)
faulthandler.register(signal.SIGUSR1, all_threads=True)

logger = logging.getLogger("stt_tray")

TRAY_APP_NAME = "org.stttyper.Tray"  # single-instance guard

#: How long to wait for the session tray host at login (gnome-shell and
#: its extensions start after autostart apps; login can be slow).
STARTUP_WAIT_SECONDS = 90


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


async def _refresh_daemon(bus, on_exec_failure) -> None:
    """Restart the tray daemon in place via ``os.execv``.

    Called after menu actions so the icon and menu are rebuilt from
    scratch - a visible refresh.  The single-instance name is released
    and awaited first so the fresh instance can re-claim it immediately.
    """
    from dbus_next import Message

    logger.info("refresh: restarting tray daemon")
    try:
        await bus.call(
            Message(destination="org.freedesktop.DBus",
                    path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus",
                    member="ReleaseName",
                    signature="s",
                    body=[TRAY_APP_NAME])
        )
    except Exception:
        logger.debug("ReleaseName failed", exc_info=True)
    try:
        bus.disconnect()
    except Exception:
        pass
    await asyncio.sleep(0.1)  # let the bus flush before the image is replaced
    try:
        os.execv(sys.executable, [sys.executable, "-m", "stt_tray", *sys.argv[1:]])
    except Exception:
        logger.exception("execv failed - shutting down instead")
        on_exec_failure()


async def run_sni_backend() -> int:
    """Run the tray icon. Returns a process exit code."""
    from dbus_next import NameFlag, RequestNameReply

    env = detect_environment()
    logger.info("environment: %s", env.summary())

    bus = await sni.connect_bus()
    if bus is None:
        print("error: cannot connect to the D-Bus session bus", file=sys.stderr)
        return 1

    # Single-instance guard: refuse to run a second tray.  Retried briefly
    # because a self-refresh (execv) releases the name asynchronously.
    primary = False
    for _ in range(8):
        reply = await bus.request_name(TRAY_APP_NAME, NameFlag.DO_NOT_QUEUE)
        if reply == RequestNameReply.PRIMARY_OWNER:
            primary = True
            break
        await asyncio.sleep(0.4)
    if not primary:
        print("STT Typer tray is already running.", file=sys.stderr)
        bus.disconnect()
        return 0

    stop_event = asyncio.Event()
    restarting = asyncio.Event()

    def request_stop():
        if not stop_event.is_set():
            stop_event.set()

    def request_restart():
        """Refresh the tray: quit and start again (self re-exec)."""
        if restarting.is_set():
            return
        restarting.set()
        asyncio.get_running_loop().create_task(_refresh_daemon(bus, request_stop))

    menu = DBusMenuService()
    controller = TrayController(IconSet(), quit_cb=request_stop,
                                restart_cb=request_restart)

    item = sni.StatusNotifierItem(
        menu,
        on_activate=controller.action_toggle_run,
        on_secondary_activate=controller.action_toggle_language,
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
    await sni.watch_watcher_restart(bus, item, registered_name)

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
        print("backend: StatusNotifierItem over D-Bus (works on X11 and Wayland)")
        if not has_host:
            print(f"hint: {sni_host_hint(env)}")
        return 0

    # At login, autostart launches us *before* gnome-shell has started
    # its StatusNotifierWatcher - probing once and exiting (as older
    # versions did) left the tray dead for the whole session, because the
    # desktop never relaunches autostart apps.  Wait patiently instead.
    deadline = time.monotonic() + STARTUP_WAIT_SECONDS
    while True:
        try:
            has_host = asyncio.run(probe_sni_host())
        except Exception:
            has_host = False
        if has_host:
            break
        if time.monotonic() >= deadline:
            hint = sni_host_hint(env)
            logger.warning("no StatusNotifierWatcher on the bus after %ds",
                           STARTUP_WAIT_SECONDS)
            print(f"warning: no system-tray host detected.\n{hint}", file=sys.stderr)
            notify_hint(hint)
            return 1
        logger.info("waiting for the session tray host (desktop still starting)...")
        time.sleep(2)

    try:
        return asyncio.run(run_sni_backend())
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
