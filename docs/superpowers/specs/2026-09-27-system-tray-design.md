# System Tray for STT Typer — Design

- **Date:** 2026-09-27
- **Branch:** `feature/system-tray`
- **Status:** Implemented

## Problem

Until now the only way to know the STT state was `notify-send` pop-ups:
transient, easy to miss, and no way to control STT with the mouse. We want a
taskbar/system-tray icon that continuously shows whether STT is recording,
processing (with a loading animation), stopped, or failed; which language
mode is active (English / Bengali); and a right-click menu that can start
and stop STT.

## Constraints

- Must work well on Linux across compositors — detect X11 vs Wayland and
  adapt.
- Must be **fast, efficient and lightweight** — a long-lived daemon, so:
  no Qt/GTK, minimal per-tick cost, no subprocess polling.
- Must not break or couple to the existing hotkey flow; STT works exactly
  as before if the tray is absent.

## Key decision: StatusNotifierItem over D-Bus as the primary backend

System trays on Linux are fragmented, but every modern desktop implements
the freedesktop **StatusNotifierItem (SNI)** D-Bus protocol with
**DBusMenu** for menus — GNOME (AppIndicator extension), KDE Plasma, XFCE,
MATE, LXQt, waybar (Sway/Hyprland). Because SNI is served by the desktop
shell over D-Bus and not by the display server, **one implementation works
identically on Wayland and X11**. That satisfies the compositor requirement
without writing per-compositor UI code.

Libraries considered:

| Option | Verdict |
|---|---|
| PyQt/PySide `QSystemTrayIcon` | hundreds of MB of Qt — rejected (lightweight requirement) |
| PyGObject + Ayatana AppIndicator | needs system `gir` packages + PyGObject in the venv (not pip-installable) — rejected |
| `pystray` | solid, but its Linux backends need python-xlib (X11/XEmbed only) or PyGObject — rejected |
| `ksni` | perfect fit on paper, but **not on PyPI** (404) — rejected |
| **`dbus-next` + hand-rolled SNI/DBusMenu services** | pure Python, pip-installable, ~2 small protocol classes — **chosen** |

(A pystray XEmbed fallback for legacy X11-only trays existed briefly during
development and was removed again: untestable here, extra surface area, and
every desktop that matters already serves SNI.)

The SNI + DBusMenu surface we implement is small and stable:
`Category/Id/Title/Status/IconName/IconPixmap/AttentionIconPixmap/ToolTip/Menu/ItemIsMenu`
properties, `Activate/SecondaryActivate/Scroll` methods, `NewIcon/NewStatus/...`
signals, `PropertiesChanged` alongside them (GNOME's extension listens to
both); DBusMenu `GetLayout/GetGroupProperties/Event/AboutToShow(Group)` with
`LayoutUpdated`. dbus-next specifics learned along the way: STRUCT values
must be Python **lists**, `ay` must be **bytes**, signal signatures come
from the **return annotation**, and multi-arg returns must be lists.

## Architecture

```
main.py ──writes──▶ state file ──polled──▶ stt_tray daemon ──D-Bus──▶ tray host
                      (atomic JSON)          (SNI + DBusMenu)
                              ▲                                   │
                              └── menu actions shell out to ──────┘
                                  toggle_stt.sh / toggle_stt_lang.sh /
                                  toggle_auto_type.sh / get-last-output.sh
```

### Why a state file (not D-Bus from main.py)?

`main.py` is short-lived (record → transcribe → exit) and must never depend
on the tray. A tiny atomic JSON file (`$XDG_RUNTIME_DIR/stt_typer_state.json`,
falling back to `/tmp` like the existing runtime files) gives:

- zero-cost integration (`write_state()` merged into the lifecycle at 4 call
  sites, failure-proof `try/except`),
- O(1) liveness for the tray: the file carries the STT pid, so the daemon
  checks `os.kill(pid, 0)` instead of forking `pgrep`,
- stale-state safety: a recording state whose pid died (SIGKILL) is shown
  as idle,
- a /proc scan fallback (≤ every 2 s, only when no state file exists) that
  detects STT processes started before the tray.

### Efficiency profile

- Watch loop: one `stat()` per 300 ms tick, 100 ms only while the
  processing spinner animates; icons are pre-rendered once at startup
  (30 cached ARGB pixmaps, ~2 KiB per D-Bus push).
- Menu rebuilds happen only on open (`AboutToShow` → refresh → `GetLayout`).
- Action subprocesses are `Popen` fire-and-forget, reaped on ticks — no
  zombie accumulation, no asyncio dependency in the controller.
- Single-instance guard via a D-Bus name (`org.stttyper.Tray`,
  `DO_NOT_QUEUE`), so autostart + manual launch cannot double up.

### States & visuals (48×48 Pillow-rendered)

| State | Icon | SNI Status |
|---|---|---|
| idle | gray mic + EN/বা badge | Active |
| recording | red mic + badge | Active |
| processing | dim mic + 12-frame spinner arc + badge (100 ms/frame) | Active |
| error | dim mic + red "!" chip | NeedsAttention (lingers ~2.5 s) |

The language badge is baked into the pixmap (not the SNI `OverlayIcon`)
because overlay support varies between hosts; the mic glyph + spinner are
drawn with Pillow primitives, and the Bengali "বা" uses Noto Sans Bengali
with a Latin "BN" fallback when the font is missing.

### Platform detection (`stt_tray/platform.py`)

`XDG_SESSION_TYPE` → `WAYLAND_DISPLAY`/`DISPLAY` fallbacks; desktop from
`XDG_CURRENT_DESKTOP` tokens (handles `zorin:GNOME`); compositor via env
hints (`HYPRLAND_INSTANCE_SIGNATURE`, `SWAYSOCK`, ...) then a one-time
`/proc` comm scan. Backend selection: SNI host present (probed on the bus)
→ SNI backend; otherwise print an actionable hint (`--diagnose`,
notify-send) and exit cleanly — the STT hotkeys keep working either way.

The daemon also watches `NameOwnerChanged` for the watcher and re-registers
after shell restarts, and exposes `kill -USR1` stack dumps via
`faulthandler` for diagnosability.

## Testing

- `tests/test_stt_tray.py` — 25 stdlib-unittest cases (state protocol
  round-trip/merge/corruption, ARGB channel order, spinner uniqueness,
  platform matrix, controller state machine incl. stale-pid and error
  linger, menu model).
- Live protocol tests against GNOME Shell's real watcher: registration,
  `GetAll`/property queries, `GetLayout` tree with radio/check items and
  Bengali labels, `AboutToShow`, `Event` dispatch (which really launched
  STT via the toggle script), watcher re-registration, single-instance
  guard, and full state transitions observed over D-Bus (idle → recording
  (bn) → processing (animated pixmaps verified to change) → error
  (NeedsAttention) → idle).
- Footprint on this machine (GNOME/Zorin Wayland): the daemon idles at
  ~0% CPU with the 300 ms tick.

## Future work (non-goals for this iteration)

- Recording waveform/level indicator in the icon.
- Settings dialog (currently the menu mirrors the existing scripts).
- macOS tray (project is Linux-focused; macOS uses the paste-only flow).
