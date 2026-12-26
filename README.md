# STT Typer Pro

<p align="center">
  <img src="docs/images/app-icon.png" alt="STT Typer Pro app icon" width="120" />
</p>

<p align="center">
  <strong>Fast, lightweight voice dictation for Linux (Wayland &amp; X11), Windows, and macOS.</strong><br/>
  Press a hotkey, speak, and your words are transcribed (or translated from Bangla to English!) and automatically pasted or copied to your clipboard.
</p>

<p align="center">
  <img src="docs/images/recording-overlay.png" alt="STT Typer Pro floating recording overlay" width="520" />
  <br/>
  <sub>Floating recording overlay — live timer, active language toggle (<code>EN</code>/<code>BN</code>), quick settings gear, stop, and cancel buttons.</sub>
</p>

---

## Features

- **Cross-platform**: Works on Linux (Ubuntu, Debian, Zorin, Fedora, Arch), Windows, and macOS.
- **Multiple AI providers with automatic fallback**:
  - **Groq Whisper** (ultra-fast, supports **multiple API keys** with automatic rotation on errors)
  - **Kilo Gateway** (free models available)
  - **Google Gemini** (supports **multiple API keys** and model rotation)
- **Translation Mode (auto-on)**: Speak in **Bangla** (or any language) while English is selected, and Groq's `/audio/translations` endpoint (`whisper-large-v3`) outputs clean English text.
- **Always copies to clipboard**: Works reliably across Wayland (`wl-clipboard-rs` + `wl-copy`), X11 (`arboard` + `xclip`/`xsel`), macOS (`arboard` + `pbcopy`), and Windows (`arboard`).
- **System tray & Settings window**: Manage providers, API keys, language, microphone, custom instructions, and autostart in a clean desktop UI.

---

## Download & Install

Go to the **[Releases page](https://github.com/NoushadBug/stt-typer-pro/releases)** and download the file for your system:

| Operating System | File to Download | How to Install |
| --- | --- | --- |
| **Ubuntu / Debian / Zorin / Mint** | `*.deb` | `sudo apt install ./STT\ Typer\ Pro_*.deb` |
| **Fedora / RHEL / openSUSE** | `*.rpm` | `sudo dnf install ./STT\ Typer\ Pro-*.rpm` |
| **Arch Linux / Any Linux** | `*.AppImage` | `chmod +x "STT Typer Pro"*.AppImage && ./"STT Typer Pro"*.AppImage` |
| **Windows 10 / 11** | `*-setup.exe` or `*.msi` | Double-click and follow the installer |
| **macOS (Apple Silicon M1/M2/M3/M4)** | `*_aarch64.dmg` | Open `.dmg` and drag **STT Typer Pro** to Applications |
| **macOS (Intel)** | `*_x64.dmg` | Open `.dmg` and drag **STT Typer Pro** to Applications |

Each release also includes a standalone **`stt-typer-pro`** CLI binary (`stt-typer-pro-linux-x86_64`, `stt-typer-pro-windows-x86_64.exe`, `stt-typer-pro-macos-arm64`, `stt-typer-pro-macos-x86_64`). Put it on your `PATH` (for example `~/.local/bin/stt-typer` on Linux/macOS) to bind a global keyboard shortcut.

---

## Quick Setup

1. Launch **stt-typer** from your applications menu (it lives in the system tray).
2. Click the tray icon → **Settings**.
3. Open the **AI Provider** tab (**Google Gemini**, **Groq**, or **Kilo Gateway**):
   - Toggle **"Use … first"** to choose your primary provider.
   - Click **`+ Add Key`** to add one or more API keys (keys rotate automatically if one hits a limit or error).
   - For Groq, **Enable Translation Mode** is on by default so spoken Bangla converts to English when **English** is selected.
4. Click **Save Settings**.
5. Bind a global keyboard shortcut in your OS settings to:
   ```bash
   stt-typer toggle
   ```
   - Press once to start recording, press again to stop and transcribe.

<p align="center">
  <img src="docs/images/settings-window.jpg" alt="stt-typer settings window" width="760" />
  <br/>
  <sub>Settings window — choose your primary AI provider (Google Gemini, Groq, or Kilo Gateway), add/edit/remove multiple API keys for automatic rotation, switch dictation language, pick a microphone, toggle auto-type &amp; autostart, copy the global hotkey command, and add custom prompt instructions.</sub>
</p>

---

## CLI Commands

```bash
stt-typer toggle   # Start/stop recording
stt-typer retry    # Retry the last failed recording
stt-typer last     # Print the last transcribed text
stt-typer lang     # Switch between English and Bengali
stt-typer type     # Toggle auto-type on/off
stt-typer doctor   # Check audio, clipboard, and config setup
```

---

## Building from Source (Linux)

```bash
./build-release.sh
```

This builds the CLI (`stt-typer`), the Svelte UI, and the Tauri tray app (via Docker so no GTK/WebKit dev libraries are needed on the host), installs both to `~/.local/bin`, and restarts `stt-typer-tray`.

### Requirements
- Rust toolchain (`cargo`)
- Node.js 20+ (`npm`)
- Docker (for building the Linux tray app cleanly without installing GTK/WebKit dev packages)

---

## Configuration

Settings are stored at:
- **Linux / macOS**: `~/.config/stt-typer/config.toml`
- **Windows**: `%APPDATA%\stt-typer\config.toml`

Example Groq section with multiple API keys:
```toml
[groq]
enabled = true
api_keys = ["gsk_key_1", "gsk_key_2"]
model = "whisper-large-v3-turbo"
translation_mode = true
```

---

## License

MIT
