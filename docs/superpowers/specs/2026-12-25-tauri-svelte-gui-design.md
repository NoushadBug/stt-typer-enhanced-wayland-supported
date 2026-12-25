# stt-typer Tauri v2 + Svelte 5 Desktop GUI Design

## Intent
Replace the placeholder HTML/JS settings page in `rust/app/` with a modular, type-safe Svelte 5 + TypeScript desktop GUI compiled into static assets and embedded directly into the `stt-typer-tray` Tauri v2 binary, matching the dark two-column layout from the design reference.

## Architecture
- **Desktop Host**: `rust/app/src-tauri` (Tauri v2, WebKitGTK on Linux) builds the frontend via `beforeBuildCommand` (`npm --prefix ../ui run build`) and embeds `../ui/dist` via `frontendDist`.
- **IPC Bridge**: `withGlobalTauri: true` exposes `window.__TAURI__.core.invoke` and `window.__TAURI__.event.listen`. No web server is shipped or required at runtime.
- **Frontend Modules** (`rust/app/ui/src/`):
  - `lib/types.ts`: Strict TypeScript interfaces mirroring `commands.rs`, `settings.rs`, and `model.rs` (`Settings`, `Status`, `AppInfo`, `Phase`, `Language`).
  - `lib/form.ts`: Pure, side-effect-free state helpers (`settingsToDraft`, `draftToSettings`, `isDraftDirty`, `countChars`, `validateDraft`) for deterministic unit testing.
  - `lib/tauri.ts`: Typed Tauri IPC wrapper, global error forwarding (`frontend_error`), and `--selftest` runner (`runSelfTest`).
  - `lib/components/`:
    - `ToggleSwitch.svelte`: Reusable accessible switch control.
    - `Header.svelte`: App icon, title, live status pill (`Idle` / `Recording` / `Transcribing` / `Typing` / `Error`), `Start`/`Stop`, `Copy`, and `Retry` actions.
    - `ProviderCard.svelte`: Segmented `Google Gemini` | `Kilo Gateway` tabs, preserving multi-key Gemini list (show/hide/add/remove), ordered Gemini models, and Kilo Gateway enable/key/model fields.
    - `InstructionsCard.svelte`: Custom instructions textarea, live character counter (`used / maxInstructionsChars`), and quick-fill example chips.
    - `GeneralCard.svelte`: `Dictation Language` (`EN English` | `ব Bengali`), `Auto-type on finish`, and `Autostart on login`. (Post-transcription popup toggle is deferred to a future design.)
    - `HotkeyCard.svelte`: Wayland/X11 global shortcut guidance (`stt-typer toggle`) with one-click copy.
    - `Footer.svelte`: Config path display, unsaved/save status indicator, `Quit`, and `Save Settings`.

## Constraints & Non-Goals
- **No popup screen**: Deferred per user request.
- **No `xdg-desktop-portal` shortcut registration**: Not yet in `stt-core`; `HotkeyCard` displays the Wayland `stt-typer toggle` command.
- **`--selftest` compatibility**: Must preserve `frontend_ready` and `selftest_report` round-trip verification.
