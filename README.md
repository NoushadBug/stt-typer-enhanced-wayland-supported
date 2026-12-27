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

Go to the **[Releases page](https://github.com/NoushadBug/stt-typer-pro/releases/latest)** and pick your operating system below:

### Linux

#### Ubuntu / Debian / Zorin / Linux Mint (`.deb`)
1. Download **`STT.Typer.Pro_0.2.3_amd64.deb`**.
2. Install it:
   ```bash
   sudo apt install ./STT.Typer.Pro_0.2.3_amd64.deb
   ```
3. Launch **STT Typer Pro** from your applications menu.

#### Fedora / RHEL / openSUSE (`.rpm`)
1. Download **`STT.Typer.Pro-0.2.3-1.x86_64.rpm`**.
2. Install it:
   ```bash
   sudo dnf install ./STT.Typer.Pro-0.2.3-1.x86_64.rpm
   ```
3. Launch **STT Typer Pro** from your applications menu.

#### Arch Linux / Manjaro / Any Linux (`.AppImage`)
1. Download **`STT.Typer.Pro_0.2.3_amd64.AppImage`**.
2. Make it executable and run it:
   ```bash
   chmod +x STT.Typer.Pro_0.2.3_amd64.AppImage
   ./STT.Typer.Pro_0.2.3_amd64.AppImage
   ```

#### Linux CLI (for global hotkey)
Download **`stt-typer-pro-linux-x86_64`**, install it to your `PATH`, and bind `stt-typer toggle` in your desktop environment's keyboard shortcuts:
```bash
install -Dm755 stt-typer-pro-linux-x86_64 ~/.local/bin/stt-typer
```

---

### Windows (10 / 11)

1. Download either:
   - **`STT.Typer.Pro_0.2.3_x64-setup.exe`** (recommended NSIS installer), or
   - **`STT.Typer.Pro_0.2.3_x64_en-US.msi`** (MSI installer).
2. Double-click the downloaded file and follow the installer steps.
   - *If Windows SmartScreen appears*: click **More info** → **Run anyway** (the installer is unsigned).
3. Launch **STT Typer Pro** from the Start Menu (it appears in the system tray).
   - The NSIS installer (`x64-setup.exe`) **automatically bundles `stt-typer.exe` and adds the install folder to your user `PATH` environment variable** — no manual PATH setup needed.
4. *(Optional standalone CLI)* Download **`stt-typer-pro-windows-x86_64.exe`** only if you want the CLI without installing the desktop app.

---

### macOS (Apple Silicon & Intel)

1. Download the right `.dmg` for your Mac:
   - **Apple Silicon (M1 / M2 / M3 / M4)**: **`STT.Typer.Pro_0.2.3_aarch64.dmg`**
   - **Intel Mac**: **`STT.Typer.Pro_0.2.3_x64.dmg`**
2. Open the `.dmg` file and drag **STT Typer Pro** into your **Applications** folder.
3. Launch **STT Typer Pro** from Applications.
   - *If macOS says the app cannot be verified*: right-click the app in Applications → **Open** → **Open** (or run `xattr -cr "/Applications/STT Typer Pro.app"`).
4. Grant permissions when prompted in **System Settings → Privacy & Security**:
   - **Microphone** (to record your voice)
   - **Accessibility** (if using auto-type / paste)
5. *(Optional CLI)* Download **`stt-typer-pro-macos-arm64`** (Apple Silicon) or **`stt-typer-pro-macos-x86_64`** (Intel):
   ```bash
   chmod +x stt-typer-pro-macos-*
   sudo mv stt-typer-pro-macos-* /usr/local/bin/stt-typer
   ```

---

## Quick Setup

1. Launch **stt-typer** from your applications menu (it lives in the system tray).
2. Click the tray icon → **Settings**.
3. Open the **AI Provider** tab (**Google Gemini**, **Groq**, or **Kilo Gateway**):
   - Toggle **"Use … first"** to choose your primary provider.
   - Click **`+ Add Key`** to add one or more API keys (keys rotate automatically if one hits a limit or error).
   - For Groq, **Enable Translation Mode** is on by default so spoken Bangla converts to English when **English** is selected.
4. Click **Save Settings**.
5. (Optional) Set a custom global keyboard shortcut:
   - In the **Settings** window, find the **Global Hotkey** card.
   - Click **Record** and press your shortcut (or type it directly, e.g. `Control+Shift+Space`, `Alt+R`, `F9`).
   - Click **Save** to apply — press it once to start recording, press it again to stop. Works on Windows, macOS, and Linux (X11).
   - On Linux Wayland, bind the `stt-typer toggle` CLI command in **Settings → Keyboard → Custom Shortcuts**.

<p align="center">
  <img src="docs/images/settings-window.jpg" alt="stt-typer settings window" width="760" />
  <br/>
  <sub>Settings window — choose your primary AI provider (Google Gemini, Groq, or Kilo Gateway), add/edit/remove multiple API keys for automatic rotation, switch dictation language, pick a microphone, toggle auto-type &amp; autostart, set a custom global hotkey, and add custom prompt instructions.</sub>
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
