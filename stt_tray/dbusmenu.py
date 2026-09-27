"""``com.canonical.dbusmenu`` service - the context menu of the tray icon.

Implements the DBusMenu protocol that StatusNotifierItem hosts (GNOME's
AppIndicator extension, KDE Plasma, waybar, XFCE's plugin, ...) consume to
render the right-click menu.  The menu is a small declarative model that the
controller rebuilds whenever state changes; hosts re-fetch it through
``GetLayout`` after ``AboutToShow``/``LayoutUpdated``.

Menu model item (a plain dict, keys are DBusMenu property names)::

    {"id": 1, "label": "Stop Recording", "enabled": True,
     "toggle-type": "radio", "toggle-state": 1,
     "children": [...], "on_activate": callable}

Only the subset of DBusMenu properties that tray hosts actually render is
emitted (label, enabled, visible, type, toggle-type, toggle-state,
children-display) - everything else would be dead weight on the wire.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from dbus_next.service import ServiceInterface, dbus_property, method, signal
from dbus_next import PropertyAccess, Variant

logger = logging.getLogger(__name__)

# Menu property names requested by hosts in GetLayout/GetGroupProperties.
_LAYOUT_PROPS = ("type", "label", "enabled", "visible", "toggle-type",
                 "toggle-state", "children-display", "icon-name")


class DBusMenuService(ServiceInterface):
    """Serves a list of menu items over ``com.canonical.dbusmenu``."""

    def __init__(self):
        super().__init__("com.canonical.dbusmenu")
        self._items: List[Dict[str, Any]] = []
        self._revision: int = 1

    # ------------------------------------------------------------------ API

    def update_menu(self, items: List[Dict[str, Any]]):
        """Replace the menu model and notify hosts."""
        self._items = items
        self._revision += 1
        self.LayoutUpdated(self._revision, 0)

    def item_ids(self) -> List[int]:
        return [item["id"] for item in self._items]

    # ------------------------------------------------------------- helpers

    def _find(self, item_id: int) -> Optional[Dict[str, Any]]:
        for item in self._items:
            if item["id"] == item_id:
                return item
        return None

    def _item_props(self, item: Dict[str, Any]) -> Dict[str, Variant]:
        """DBusMenu property dict for one item (children omitted)."""
        props: Dict[str, Variant] = {}

        def put(name: str, signature: str, value: Any):
            props[name] = Variant(signature, value)

        put("type", "s", item.get("type", "standard"))
        if item.get("label") is not None:
            put("label", "s", item["label"])
        put("enabled", "b", item.get("enabled", True))
        put("visible", "b", item.get("visible", True))
        if item.get("toggle-type"):
            put("toggle-type", "s", item["toggle-type"])
            put("toggle-state", "i", int(bool(item.get("toggle-state", 0))))
        if item.get("children") is not None:
            put("children-display", "s", "submenu")
        if item.get("icon-name"):
            put("icon-name", "s", item["icon-name"])
        return props

    def _layout_node(self, item: Dict[str, Any], depth: int,
                     property_names: Optional[List[str]]) -> Any:
        """Recursively build the ``(ia{sv}av)`` layout list for one item."""
        props = self._item_props(item)
        if property_names:
            props = {k: v for k, v in props.items() if k in property_names}

        children: List[Variant] = []
        want_children = depth != 0  # depth 0 means "this level only"
        if want_children:
            for child in item.get("children") or []:
                children.append(
                    Variant("(ia{sv}av)", self._layout_node(child, depth - 1 if depth > 0 else 0,
                                                            property_names))
                )
        # dbus-next requires STRUCT values to be Python lists, not tuples.
        return [item["id"], props, children]

    # ------------------------------------------------------------ methods

    @method()
    def GetLayout(self, parentId: "i", recursionDepth: "i",
                  propertyNames: "as") -> "u(ia{sv}av)":
        if parentId != 0:
            parent = self._find(parentId)
            if parent is None:
                return [self._revision, [0, {}, []]]
            return [self._revision, self._layout_node(parent, recursionDepth, propertyNames)]
        # Root node (id 0) wraps the top-level items as its children.
        root_children: List[Variant] = []
        for item in self._items:
            root_children.append(
                Variant("(ia{sv}av)",
                        self._layout_node(item, recursionDepth, propertyNames))
            )
        return [self._revision,
                [0, {"children-display": Variant("s", "submenu")}, root_children]]

    @method()
    def GetGroupProperties(self, ids: "ai", propertyNames: "as") -> "a(ia{sv})":
        out = []
        for item_id in ids:
            item = self._find(item_id)
            if item is None:
                continue
            props = self._item_props(item)
            if propertyNames:
                props = {k: v for k, v in props.items() if k in propertyNames}
            out.append([item_id, props])  # struct as list for dbus-next
        return out

    @method()
    def GetProperty(self, id: "i", name: "s") -> "v":
        item = self._find(id)
        if item is None:
            return Variant("i", 0)
        props = self._item_props(item)
        if name in props:
            return props[name]
        return Variant("i", 0)

    @method()
    def Event(self, id: "i", eventId: "s", data: "v", timestamp: "u"):
        if eventId != "clicked":
            return
        item = self._find(id)
        handler: Optional[Callable[[], None]] = (item or {}).get("on_activate")
        if handler is None:
            return
        try:
            handler()
        except Exception:
            logger.exception("menu action for item %s failed", id)

    @method()
    def EventGroup(self, events: "a(isvu)") -> "ai":
        for item_id, event_id, data, ts in events:
            self.Event(item_id, event_id, data, ts)
        return []  # empty = every event was handled

    @method()
    def AboutToShow(self, id: "i") -> "b":
        # Returning True tells the host the layout may have changed and it
        # should call GetLayout again - our controller refreshes the model
        # in the AboutToShow hook, so menus always show current state.
        hook = getattr(self, "on_about_to_show", None)
        if hook is not None:
            try:
                hook()
            except Exception:
                logger.exception("AboutToShow hook failed")
        return True

    @method()
    def AboutToShowGroup(self, ids: "ai") -> "(aiai)":
        # (ids needing update via GetLayout, ids that need no update)
        return [[i for i in ids], []]

    # ----------------------------------------------------------- signals

    @signal()
    def LayoutUpdated(self, revision: "u", parentId: "i") -> "ui":
        return [revision, parentId]

    # --------------------------------------------------------- properties

    @dbus_property(access=PropertyAccess.READ)
    def Version(self) -> "u":
        return 2
