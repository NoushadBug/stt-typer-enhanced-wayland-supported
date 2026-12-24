"""``org.kde.StatusNotifierItem`` service - the tray icon itself.

This is the primary tray backend.  The StatusNotifierItem (SNI) protocol is
D-Bus based and served by the desktop shell rather than the display server,
which is why it works identically on Wayland (GNOME with the AppIndicator
extension, KDE, waybar, ...) and X11 (KDE, XFCE, MATE with appindicator
support, ...).

Registration flow::

    connect session bus -> export SNI + DBusMenu objects
    -> request well-known name org.kde.StatusNotifierItem-<pid>-<n>
    -> call org.kde.StatusNotifierWatcher.RegisterStatusNotifierItem

The watcher's lifetime is tracked (NameOwnerChanged) so the item
re-registers itself after a shell restart - the tray survives GNOME's
Alt+F2 -> r session reloads.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Callable, Optional

from dbus_next import BusType, Message, MessageType, NameFlag
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, dbus_property, method, signal
from dbus_next import PropertyAccess, RequestNameReply

from .dbusmenu import DBusMenuService

logger = logging.getLogger(__name__)

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
SNI_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"

STATUS_ACTIVE = "Active"
STATUS_NEEDS_ATTENTION = "NeedsAttention"

_item_counter = 0


class StatusNotifierItem(ServiceInterface):
    """One tray icon with a menu, served over D-Bus."""

    def __init__(self, menu: DBusMenuService, on_activate: Callable[[], None],
                 on_secondary_activate: Callable[[], None]):
        super().__init__("org.kde.StatusNotifierItem")
        self._menu = menu
        self._on_activate = on_activate
        self._on_secondary = on_secondary_activate

        self._title = "STT Typer"
        self._status = STATUS_ACTIVE
        # Icon artwork served as ``a(iiay)`` - one struct per native size
        # so hosts pick a crisp match instead of downscaling.  dbus-next
        # wants STRUCT as list and BYTE arrays as bytes.
        self._pixmap: list = [[1, 1, b"\x00\x00\x00\x00"]]
        self._attention_pixmap: list = [[1, 1, b"\x00\x00\x00\x00"]]
        self._tooltip_title = "STT Typer"
        self._tooltip_description = "Idle"

    # ------------------------------------------------------------ updates

    def set_icon(self, pixmaps: list):
        """Set the main icon (list of ``(w, h, argb_bytes)``) and notify hosts."""
        self._pixmap = [list(p) for p in pixmaps]
        try:
            self.NewIcon()
        except Exception:
            logger.debug("NewIcon emission before bus export", exc_info=True)
        try:
            self.emit_properties_changed({"IconPixmap": self._pixmap})
        except Exception:
            logger.debug("PropertiesChanged emission before bus export", exc_info=True)

    def set_attention_icon(self, pixmaps: list):
        self._attention_pixmap = [list(p) for p in pixmaps]
        try:
            self.NewAttentionIcon()
            self.emit_properties_changed({"AttentionIconPixmap": self._attention_pixmap})
        except Exception:
            logger.debug("attention icon update before bus export", exc_info=True)

    def set_tooltip(self, description: str, title: str = "STT Typer"):
        self._tooltip_title = title
        self._tooltip_description = description
        try:
            self.NewToolTip()
            self.emit_properties_changed({"ToolTip": self.ToolTip})
        except Exception:
            logger.debug("tooltip update before bus export", exc_info=True)

    def set_status(self, status: str):
        if status == self._status:
            return
        self._status = status
        try:
            self.NewStatus(status)
            self.emit_properties_changed({"Status": status})
        except Exception:
            logger.debug("status update before bus export", exc_info=True)

    # ------------------------------------------------------------ methods

    @method()
    def Activate(self, x: "i", y: "i"):
        self._on_activate()

    @method()
    def SecondaryActivate(self, x: "i", y: "i"):
        self._on_secondary()

    @method()
    def Scroll(self, delta: "i", orientation: "s"):
        pass

    # --------------------------------------------------------- properties

    @dbus_property(access=PropertyAccess.READ)
    def Category(self) -> "s":
        return "ApplicationStatus"

    @dbus_property(access=PropertyAccess.READ)
    def Id(self) -> "s":
        return "stt-typer"

    @dbus_property(access=PropertyAccess.READ)
    def Title(self) -> "s":
        return self._title

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> "s":
        return self._status

    @dbus_property(access=PropertyAccess.READ)
    def WindowId(self) -> "i":
        return 0

    @dbus_property(access=PropertyAccess.READ)
    def IconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def IconPixmap(self) -> "a(iiay)":
        return self._pixmap

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def OverlayIconPixmap(self) -> "a(iiay)":
        return []

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconPixmap(self) -> "a(iiay)":
        return self._attention_pixmap

    @dbus_property(access=PropertyAccess.READ)
    def AttentionMovieName(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def IconThemePath(self) -> "s":
        return ""

    @dbus_property(access=PropertyAccess.READ)
    def IconAccessibleDesc(self) -> "s":
        return self._tooltip_description

    @dbus_property(access=PropertyAccess.READ)
    def AttentionIconAccessibleDesc(self) -> "s":
        return "error"

    @dbus_property(access=PropertyAccess.READ)
    def ToolTip(self) -> "(sa(iiay)ss)":
        return ["", self._pixmap, self._tooltip_title, self._tooltip_description]

    @dbus_property(access=PropertyAccess.READ)
    def Menu(self) -> "o":
        return MENU_PATH

    @dbus_property(access=PropertyAccess.READ)
    def ItemIsMenu(self) -> "b":
        return False

    # ------------------------------------------------------------ signals

    @signal()
    def NewTitle(self):
        pass

    @signal()
    def NewIcon(self):
        pass

    @signal()
    def NewOverlayIcon(self):
        pass

    @signal()
    def NewAttentionIcon(self):
        pass

    @signal()
    def NewToolTip(self):
        pass

    @signal()
    def NewStatus(self, status: "s") -> "s":
        return status


async def has_sni_host(bus: MessageBus) -> bool:
    """True when a StatusNotifierWatcher is registered on the session bus."""
    reply = await bus.call(
        Message(destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="NameHasOwner",
                signature="s",
                body=[WATCHER_NAME])
    )
    if reply is None or reply.error_name:
        return False
    return bool(reply.body[0])


async def connect_bus(retries: int = 10, delay: float = 1.0) -> Optional[MessageBus]:
    """Connect to the session bus, retrying while the desktop starts up."""
    for attempt in range(1, retries + 1):
        try:
            return await MessageBus(bus_type=BusType.SESSION).connect()
        except (FileNotFoundError, ConnectionError) as exc:
            if attempt == retries:
                logger.error("cannot connect to session bus: %s", exc)
                return None
            logger.debug("session bus not ready (attempt %d), retrying", attempt)
            await asyncio.sleep(delay)
    return None


def _instance_seed() -> int:
    """Instance counter seed, inherited across daemon refreshes.

    ``STT_TRAY_INSTANCE`` is bumped on every registration and survives the
    self-restart (``os.execv`` keeps the environment), so each incarnation
    of the tray registers under a *fresh* bus name.  Re-using the previous
    name after a restart races with the host tearing down the old entry -
    the watcher then silently drops the re-registration and the icon never
    returns to the panel.
    """
    try:
        return int(os.environ.get("STT_TRAY_INSTANCE", "0"))
    except ValueError:
        return 0


_item_counter = _instance_seed()


def _sni_name(counter: int) -> str:
    return f"org.kde.StatusNotifierItem-{os.getpid()}-{counter}"


async def register_item(bus: MessageBus, item: StatusNotifierItem) -> Optional[str]:
    """Export the item and register it with the StatusNotifierWatcher.

    Registration is verified against the watcher's
    ``RegisteredStatusNotifierItems`` list and retried under a fresh bus
    name, because hosts can silently swallow same-name re-registrations
    (e.g. right after our self-restart).  Returns the registered bus name,
    or ``None`` on failure.
    """
    global _item_counter
    bus.export(SNI_PATH, item)
    bus.export(MENU_PATH, item._menu)

    for attempt in range(1, 4):
        _item_counter += 1
        os.environ["STT_TRAY_INSTANCE"] = str(_item_counter)
        name = _sni_name(_item_counter)

        reply = await bus.request_name(name, NameFlag.REPLACE_EXISTING)
        if reply not in (RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER):
            logger.error("could not own SNI bus name %s: %s", name, reply)
            continue
        if not await _call_watcher_register(bus, name):
            continue
        if await _listed_by_watcher(bus, name):
            logger.info("registered tray icon as %s", name)
            return name

        logger.warning("watcher did not list %s (attempt %d/3), retrying "
                       "with a fresh name", name, attempt)
        await _release_name(bus, name)
        await asyncio.sleep(0.2)

    return None


async def _listed_by_watcher(bus: MessageBus, name: str) -> bool:
    """True when the watcher's registered-items list contains ``name``."""
    try:
        reply = await bus.call(
            Message(destination=WATCHER_NAME,
                    path="/StatusNotifierWatcher",
                    interface="org.freedesktop.DBus.Properties",
                    member="Get",
                    signature="ss",
                    body=["org.kde.StatusNotifierWatcher",
                          "RegisteredStatusNotifierItems"])
        )
        if reply is None or reply.error_name or not reply.body:
            return False
        variant = reply.body[0]
        items = variant.value if hasattr(variant, "value") else variant
        return name in items
    except Exception:
        logger.debug("could not read watcher item list", exc_info=True)
        return False


async def _release_name(bus: MessageBus, name: str) -> None:
    try:
        await bus.call(
            Message(destination="org.freedesktop.DBus",
                    path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus",
                    member="ReleaseName",
                    signature="s",
                    body=[name])
        )
    except Exception:
        logger.debug("ReleaseName failed for %s", name, exc_info=True)


async def _call_watcher_register(bus: MessageBus, our_name: str) -> bool:
    try:
        reply = await bus.call(
            Message(destination=WATCHER_NAME,
                    path="/StatusNotifierWatcher",
                    interface=WATCHER_NAME,
                    member="RegisterStatusNotifierItem",
                    signature="s",
                    body=[our_name])
        )
        if reply is not None and reply.error_name:
            logger.warning("watcher rejected registration: %s", reply.error_name)
            return False
        return True
    except Exception as exc:
        logger.warning("could not register with watcher: %s", exc)
        return False


async def watch_watcher_restart(bus: MessageBus, item: StatusNotifierItem,
                                our_name: str):
    """Re-register the item whenever the watcher comes back (shell restarts).

    Needs an explicit D-Bus match rule: without AddMatch the bus never
    delivers NameOwnerChanged to us.
    """
    def on_message(msg: Message):
        if (msg.message_type == MessageType.SIGNAL
                and msg.interface == "org.freedesktop.DBus"
                and msg.member == "NameOwnerChanged"
                and msg.body and msg.body[0] == WATCHER_NAME
                and msg.body[2] and msg.body[2] != msg.body[1]):
            logger.info("watcher reappeared, re-registering %s", our_name)

            async def reregister():
                # The watcher is brand new, so re-registering the existing
                # name is safe; fall back to a fresh registration if the
                # host still will not list us.
                if await _call_watcher_register(bus, our_name) and \
                        await _listed_by_watcher(bus, our_name):
                    return
                await register_item(bus, item)
            asyncio.get_running_loop().create_task(reregister())

    try:
        await bus.call(
            Message(destination="org.freedesktop.DBus",
                    path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus",
                    member="AddMatch",
                    signature="s",
                    body=["type='signal',sender='org.freedesktop.DBus',"
                          "interface='org.freedesktop.DBus',"
                          "member='NameOwnerChanged',"
                          f"arg0='{WATCHER_NAME}'"])
        )
    except Exception:
        logger.debug("AddMatch failed", exc_info=True)
        return
    bus.add_message_handler(on_message)
