# stt-typer (Rust)

Voice dictation: press a hotkey, speak, and the transcription is typed into
the focused window (or copied to the clipboard). This is the Rust rewrite of
the Python `stt-typer` that lives at the repository root; the Python version
is untouched and keeps working alongside it.

```
rust/
├── crates/
│   ├── stt-core/      engine: config, audio, prompt, providers, typing, state
│   └── stt-cli/       `stt-typer` command line: toggle | retry | last | lang | type | doctor | import
├── app/
│   ├── src-tauri/     `stt-typer-tray`: system tray + menu, settings window (Tauri v2)
│   ├── ui/            the settings page (plain HTML/CSS/JS, no build step)
│   ├── build-in-docker.sh   build the tray without system packages
│   ├── Dockerfile
│   └── smoke-test/    isolated end-to-end test of the tray
├── gen-icons.py       renders the icon PNGs from stt_tray/icons.py
├── install-local.sh   user-local install (no sudo)
└── install-linux-deps.sh   system packages, only for building the tray natively
```

## Using it

**Tray.** Start `stt-typer-tray` (or "stt-typer" in the app grid). The icon
shows the state: grey mic with an **E** / **ব** for idle, a pulsing red plate
while recording, a blue ring while transcribing, a red **!** for about 2.5 s
after a failure. Left click starts or stops a recording.

Menu: Start/Stop recording · English · বাংলা (Bengali) · Auto typing ·
Copy last output · Retry last transcription (only while a failed recording is
kept) · Settings… · Restart tray · Quit.

**Settings window** (Settings…, or `stt-typer-tray --settings`):

- *Custom instructions* — appended to every transcription request, ahead of
  the built-in rules, for both languages. Empty means default behaviour.
- *Providers* — Kilo free models first (optional key), Gemini keys and the
  model order as fallback.
- *General* — language, type into the focused window vs copy to the
  clipboard only, start the tray at login.

**Command line.**

```
stt-typer toggle   # start a recording; press again to stop (it transcribes after)
stt-typer retry    # re-run the transcription of a recording that failed
stt-typer last     # copy the last transcription to the clipboard
stt-typer lang     # English ↔ Bengali
stt-typer type     # auto-typing ↔ paste-only
stt-typer doctor   # configuration and environment check
```

**Hotkey.** On Wayland, apps cannot register global shortcuts: add a custom
shortcut in *Settings → Keyboard → Custom Shortcuts* that runs
`stt-typer toggle`.

**Configuration.** `~/.config/stt-typer/config.toml`. On first run it is
created and, if the Python `.env` exists (`./.env` or `~/stt-typer/.env`),
the API keys, language, typing mode and last model are imported from it.
Log file: `~/.cache/stt-typer/tray.log`.

## Installing

Release binaries are expected at `rust/target/release/stt-typer` and
`rust/app/src-tauri/target/release/stt-typer-tray`.

```sh
rust/install-local.sh     # ~/.local/bin + a launcher in ~/.local/share/applications + icons
```

Nothing is installed system-wide and no sudo is needed.

## Building

```sh
cd rust && cargo build --release          # engine + CLI
rust/app/build-in-docker.sh               # tray (Docker; no system packages needed)
python3 rust/gen-icons.py                 # only after changing the icon design (needs Pillow)
```

The tray needs GTK 3 and WebKitGTK development packages. On Ubuntu 24.04 the
Docker route is the simplest; to build natively instead, run
`rust/install-linux-deps.sh` (uses sudo) and then
`cargo build --release` in `rust/app/src-tauri`.

## Testing

```sh
cd rust && cargo test                     # engine + CLI
rust/app/build-in-docker.sh test          # tray (unit tests)
rust/app/build-in-docker.sh clippy --all-targets -- -D warnings
rust/app/build-in-docker.sh fmt --check
rust/app/smoke-test/run.sh                # tray end to end, isolated
```

The smoke test runs the real tray binary against a scratch home and config,
a private D-Bus session with a stand-in tray host, and a stub `stt-typer`
first on PATH — so it never records, touches the clipboard or reaches your
settings. It checks the settings page and that a recording's level reaches
the popup (both through the real webview), the exact icon shown in every
state, the menu labels and ticks, when *Retry* is offered,
that the menu's clicks reach the CLI or the config, and that a second launch
adds no second tray item. It needs
`gdbus`, `busctl`, `dbus-daemon`, Python with Pillow and a Python with the
`dbus-next` package (the repo's `.venv` has it; override with `VENV_PY=`).

`stt-typer-tray --selftest` runs the built-in headless half of this. It
refuses to start unless `XDG_CONFIG_HOME` points at a scratch directory and
the `stt-typer` on PATH is not a real install — it saves test settings and
runs CLI actions.

## Status and limits

- Tested on Linux (Ubuntu 24.04 / Zorin, Wayland, GNOME). macOS and Windows
  are not wired up or tested yet, and there are no installer packages yet.
- The Linux tray library does not show hover text (tooltips); the language
  and typing mode are in the menu instead.
- Custom instructions are sent as you write them (up to 4000 characters).
