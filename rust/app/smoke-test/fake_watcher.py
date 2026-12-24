"""A stand-in for the desktop's StatusNotifierWatcher, on a private session bus.

Indicator libraries (libappindicator) only register an item once a watcher
exists; the desktop's real one is owned by gnome-shell. This one answers the
same interface so a tray under test registers with it, and prints what did.

    DBUS_SESSION_BUS_ADDRESS=unix:path=... python3 fake_watcher.py
"""
import asyncio

from dbus_next.aio import MessageBus
from dbus_next.service import PropertyAccess, ServiceInterface, dbus_property, method, signal


class Watcher(ServiceInterface):
    def __init__(self):
        super().__init__("org.kde.StatusNotifierWatcher")
        self.items = []

    @method()
    def RegisterStatusNotifierItem(self, service: "s"):
        if service not in self.items:
            self.items.append(service)
        self.StatusNotifierItemRegistered(service)
        print(f"registered item: {service}", flush=True)

    @method()
    def RegisterStatusNotifierHost(self, service: "s"):
        pass

    @dbus_property(access=PropertyAccess.READ)
    def RegisteredStatusNotifierItems(self) -> "as":
        return self.items

    @dbus_property(access=PropertyAccess.READ)
    def IsStatusNotifierHostRegistered(self) -> "b":
        return True

    @dbus_property(access=PropertyAccess.READ)
    def ProtocolVersion(self) -> "i":
        return 0

    @signal()
    def StatusNotifierItemRegistered(self, service: "s") -> "s":
        return service


async def main():
    bus = await MessageBus().connect()
    bus.export("/StatusNotifierWatcher", Watcher())
    await bus.request_name("org.kde.StatusNotifierWatcher")
    # GTK asks the desktop portal at startup. Owning this name (without the
    # real portal's objects) makes its probe fail fast instead of waiting
    # out the 25 s activation timeout that a private bus would otherwise hit.
    await bus.request_name("org.freedesktop.portal.Desktop")
    print("fake watcher ready", flush=True)
    await asyncio.Event().wait()


asyncio.run(main())
