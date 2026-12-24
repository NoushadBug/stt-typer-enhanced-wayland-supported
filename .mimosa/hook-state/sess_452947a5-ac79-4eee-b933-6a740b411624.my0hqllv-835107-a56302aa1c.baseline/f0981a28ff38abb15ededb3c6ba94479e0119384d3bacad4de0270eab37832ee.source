"""Display-server, compositor and tray-host detection.

Why detection matters here: the tray's primary backend speaks the
``StatusNotifierItem`` D-Bus protocol, which is served by the *desktop
shell* (gnome-shell with the AppIndicator extension, KDE Plasma, waybar's
tray module, XFCE's status notifier plugin, ...) rather than by the display
server.  That makes it work identically on X11 and Wayland - but we still
detect the session type and compositor so we can:

  * log/diagnose the environment (--diagnose),
  * pick the legacy XEmbed fallback when an X11 session has no SNI host,
  * give an actionable hint when a Wayland session has no SNI host
    (e.g. "install the AppIndicator extension" on GNOME).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Compositor signatures: env var -> compositor name (checked first).
_WAYLAND_ENV_HINTS = {
    "HYPRLAND_INSTANCE_SIGNATURE": "Hyprland",
    "SWAYSOCK": "Sway",
    "WAYFIRE_SOCKET": "Wayfire",
    "LABWC_PID": "labwc",
    "RIVER_INSTANCE": "river",
}

# Process names used as a fallback compositor probe (one-time /proc scan).
_COMPOSITOR_PROCESSES = (
    "gnome-shell",
    "kwin_wayland",
    "kwin_x11",
    "sway",
    "Hyprland",
    "wayfire",
    "labwc",
    "river",
    "weston",
    "marco",
    "xfwm4",
)

_KNOWN_DESKTOPS = (
    "gnome",
    "kde",
    "plasma",
    "xfce",
    "mate",
    "cinnamon",
    "budgie",
    "lxqt",
    "lxde",
    "unity",
    "sway",
    "hyprland",
    "i3",
    "weston",
    "river",
    "labwc",
)


@dataclass
class DesktopInfo:
    """Snapshot of the graphical environment."""

    session_type: str = "unknown"        # "wayland" | "x11" | "unknown"
    desktop: str = "unknown"             # normalized DE id, e.g. "gnome"
    compositor: str = "unknown"          # e.g. "gnome-shell", "Hyprland"
    wayland_display: bool = field(default_factory=lambda: bool(os.environ.get("WAYLAND_DISPLAY")))
    x11_display: bool = field(default_factory=lambda: bool(os.environ.get("DISPLAY")))

    @property
    def is_wayland(self) -> bool:
        return self.session_type == "wayland"

    @property
    def is_x11(self) -> bool:
        return self.session_type == "x11"

    def summary(self) -> str:
        return (
            f"session={self.session_type} desktop={self.desktop} "
            f"compositor={self.compositor} "
            f"(wayland_display={self.wayland_display}, x11_display={self.x11_display})"
        )


def _detect_session_type() -> str:
    st = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if st in ("wayland", "x11"):
        return st
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "unknown"


def _detect_desktop() -> str:
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "") or os.environ.get("DESKTOP_SESSION", "")
    tokens = [t.strip().lower() for t in raw.replace(":", "-").split("-") if t.strip()]
    for token in tokens:
        if token in _KNOWN_DESKTOPS:
            return token
    return tokens[0] if tokens else "unknown"


def _detect_compositor(session_type: str, desktop: str) -> str:
    # Env-based hints are the most reliable and cheapest.
    for env_var, name in _WAYLAND_ENV_HINTS.items():
        if os.environ.get(env_var):
            return name
    if desktop == "gnome":
        return "gnome-shell"
    if desktop in ("kde", "plasma"):
        return "kwin_wayland" if session_type == "wayland" else "kwin_x11"
    # One-time /proc scan fallback (covers labwc, river, weston, ...).
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return desktop if desktop != "unknown" else "unknown"
    for pid in pids:
        try:
            with open(f"/proc/{pid}/comm", "r", encoding="utf-8") as f:
                comm = f.read().strip()
        except OSError:
            continue
        if comm in _COMPOSITOR_PROCESSES:
            return comm
    return desktop if desktop != "unknown" else "unknown"


def detect_environment() -> DesktopInfo:
    """Detect the current display server, desktop and compositor."""
    info = DesktopInfo()
    info.session_type = _detect_session_type()
    info.desktop = _detect_desktop()
    info.compositor = _detect_compositor(info.session_type, info.desktop)
    return info


def sni_host_hint(info: DesktopInfo) -> str:
    """A human-readable, actionable hint for sessions without an SNI host."""
    if info.desktop == "gnome":
        return (
            "GNOME needs the 'AppIndicator and KStatusNotifierItem Support' "
            "extension for tray icons. Install it from https://extensions.gnome.org/extension/615/"
        )
    if info.desktop in ("sway", "hyprland", "river", "labwc"):
        return "Add the 'tray' module to your waybar config to get a system tray."
    if info.desktop == "kde":
        return "KDE Plasma provides a system tray by default; check your panel settings."
    return "Your desktop environment has no StatusNotifier host running."
