"""stt_tray - system tray integration for STT Typer.

A lightweight, compositor-agnostic system tray icon for STT Typer built on
the freedesktop `StatusNotifierItem` (SNI / AppIndicator) D-Bus protocol.

Architecture (deliberately dependency-light, no Qt/GTK):

    main.py  --writes-->  state file  <--polls--  stt_tray daemon
                                                       |
                                          StatusNotifierItem over D-Bus
                                          (works identically on X11 & Wayland)

Modules:
    state      - shared state-file protocol (writer side used by main.py)
    platform   - display-server / compositor / tray-host detection
    icons      - Pillow-rendered status icons and spinner frames
    dbusmenu   - ``com.canonical.dbusmenu`` service for the context menu
    sni        - ``org.kde.StatusNotifierItem`` service (primary backend)
    pystray_backend - legacy XEmbed fallback for X11-only trays (optional)
    controller - state watcher, menu model and user actions
"""

__version__ = "0.1.0"
