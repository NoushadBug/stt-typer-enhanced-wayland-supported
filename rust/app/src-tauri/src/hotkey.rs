//! Cross-platform global hotkey management for STT Typer Pro.
//!
//! Pressing the configured shortcut starts recording when idle and stops
//! recording when a session is already running (`stt-typer toggle`).
//!
//! Backend selection happens automatically based on the user's OS & session:
//! - **Linux (GNOME / Zorin / Ubuntu Wayland)**: registers a native GNOME custom
//!   keyboard shortcut via `gsettings` pointing to `stt-typer toggle`, so the
//!   shortcut works globally even inside Wayland-native apps.
//! - **Windows, macOS, and Linux X11**: uses `global-hotkey`
//!   (`GlobalHotKeyManager`) on the main thread, listening for presses in a
//!   background thread and invoking `actions::toggle_recording()` directly.
//!
//! `GlobalHotKeyManager` is not `Send` on every platform (e.g. macOS/GTK), so
//! it lives in a main-thread `thread_local!`. [`HotkeyState`] holds only plain
//! `Arc<Mutex<...>>` values safe to share across Tauri commands and threads.

use std::cell::RefCell;
use std::str::FromStr;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use global_hotkey::hotkey::HotKey;
use global_hotkey::{GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState};
use serde::Serialize;
use tauri::{AppHandle, Manager};

thread_local! {
    /// Per-main-thread handle to the OS `global-hotkey` backend and the
    /// currently registered hotkey (if any).
    static BACKEND: RefCell<Option<(GlobalHotKeyManager, Option<HotKey>)>> =
        const { RefCell::new(None) };
}

/// Active global-hotkey mechanism on the current platform/session.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum BackendKind {
    /// Native GNOME custom shortcut via `gsettings` (used on GNOME Wayland).
    #[cfg(target_os = "linux")]
    GnomeWayland,
    /// In-process OS hotkey hook via `global-hotkey` (Windows, macOS, Linux X11).
    GlobalHotkey,
}

impl BackendKind {
    fn as_str(self) -> &'static str {
        match self {
            #[cfg(target_os = "linux")]
            BackendKind::GnomeWayland => "gnome-wayland",
            BackendKind::GlobalHotkey => "global-hotkey",
        }
    }
}

/// Live status reported to the Settings UI.
#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyStatus {
    pub backend: &'static str,
    pub active: bool,
    pub hotkey: String,
    pub default_hotkey: &'static str,
    pub platform: &'static str,
    pub message: String,
}

/// Shared, thread-safe state tracked across the app and listener thread.
#[derive(Clone)]
pub struct HotkeyState {
    backend: BackendKind,
    active_id: Arc<Mutex<Option<u32>>>,
    active: Arc<Mutex<bool>>,
    current: Arc<Mutex<String>>,
    message: Arc<Mutex<String>>,
}

impl Default for HotkeyState {
    fn default() -> Self {
        let backend = detect_backend();
        Self {
            backend,
            active_id: Arc::new(Mutex::new(None)),
            active: Arc::new(Mutex::new(false)),
            current: Arc::new(Mutex::new(String::new())),
            message: Arc::new(Mutex::new(String::new())),
        }
    }
}

impl HotkeyState {
    fn set_status(&self, id: Option<u32>, active: bool, spec: String, message: String) {
        if let Ok(mut guard) = self.active_id.lock() {
            *guard = id;
        }
        if let Ok(mut guard) = self.active.lock() {
            *guard = active;
        }
        if let Ok(mut guard) = self.current.lock() {
            *guard = spec;
        }
        if let Ok(mut guard) = self.message.lock() {
            *guard = message;
        }
    }

    pub fn snapshot(&self) -> HotkeyStatus {
        let active = self.active.lock().map(|g| *g).unwrap_or(false);
        let hotkey = self.current.lock().map(|g| g.clone()).unwrap_or_default();
        let message = self.message.lock().map(|g| g.clone()).unwrap_or_default();
        let backend = if active || !message.is_empty() {
            self.backend.as_str()
        } else {
            self.backend.as_str()
        };
        HotkeyStatus {
            backend,
            active,
            hotkey,
            default_hotkey: stt_core::config::default_hotkey(),
            platform: platform_label(self.backend),
            message,
        }
    }
}

fn detect_backend() -> BackendKind {
    #[cfg(target_os = "linux")]
    {
        if gnome::should_use_gnome_wayland() {
            return BackendKind::GnomeWayland;
        }
    }
    BackendKind::GlobalHotkey
}

fn platform_label(backend: BackendKind) -> &'static str {
    #[cfg(target_os = "windows")]
    {
        let _ = backend;
        "Windows"
    }
    #[cfg(target_os = "macos")]
    {
        let _ = backend;
        "macOS"
    }
    #[cfg(target_os = "linux")]
    {
        match backend {
            BackendKind::GnomeWayland => "Linux · GNOME Wayland",
            BackendKind::GlobalHotkey => "Linux · X11",
        }
    }
}

/// Validate and parse a hotkey string (e.g. `"Control+Shift+Space"`).
/// Returns `Ok(None)` for empty/whitespace strings (hotkey disabled).
pub fn parse_hotkey(spec: &str) -> Result<Option<HotKey>, String> {
    let trimmed = spec.trim();
    if trimmed.is_empty() {
        return Ok(None);
    }
    HotKey::from_str(trimmed).map(Some).map_err(|e| {
        format!(
            "Invalid hotkey '{trimmed}': {e}. Example format: '{}' or 'Alt+R'.",
            stt_core::config::default_hotkey()
        )
    })
}

/// Initialise the platform-appropriate global hotkey backend once, register
/// the configured hotkey (if any), and start the event listener when using
/// `global-hotkey`.
///
/// Backend errors are logged and surfaced via [`status`] rather than panicking.
pub fn init(app: &AppHandle) {
    let state = HotkeyState::default();
    app.manage(state.clone());

    log::info!(
        "initialising global hotkey backend: {} ({})",
        state.backend.as_str(),
        platform_label(state.backend)
    );

    if state.backend == BackendKind::GlobalHotkey {
        init_backend_on_current_thread();
        start_listener(state.clone());
    }

    if let Ok(config) = stt_core::config::Config::load_or_init() {
        let spec = config.hotkey.trim().to_string();
        if let Err(e) = apply_with_state(&state, &spec, false) {
            log::warn!("failed to register configured global hotkey '{spec}': {e}");
        }
    }
}

/// Current live status of the global hotkey for the Settings UI.
pub fn status(app: &AppHandle) -> HotkeyStatus {
    app.state::<HotkeyState>().snapshot()
}

/// Apply (register, replace, or clear) the global hotkey using the active
/// platform backend.
pub fn apply(app: &AppHandle, spec: &str) -> Result<(), String> {
    let trimmed = spec.trim().to_string();
    // Validate syntax up front on the calling thread.
    let _ = parse_hotkey(&trimmed)?;

    let state = app.state::<HotkeyState>().inner().clone();
    match state.backend {
        #[cfg(target_os = "linux")]
        BackendKind::GnomeWayland => apply_with_state(&state, &trimmed, true),
        BackendKind::GlobalHotkey => {
            let (tx, rx) = std::sync::mpsc::channel();
            let state_for_main = state.clone();
            let spec_for_main = trimmed.clone();
            app.run_on_main_thread(move || {
                let result = apply_global_hotkey_on_current_thread(&state_for_main, &spec_for_main);
                let _ = tx.send(result);
            })
            .map_err(|e| format!("could not schedule hotkey update on main thread: {e}"))?;

            rx.recv_timeout(Duration::from_secs(3))
                .unwrap_or_else(|_| Err("timed out updating global hotkey".into()))
        }
    }
}

fn apply_with_state(state: &HotkeyState, spec: &str, _strict: bool) -> Result<(), String> {
    match state.backend {
        #[cfg(target_os = "linux")]
        BackendKind::GnomeWayland => {
            let trimmed = spec.trim();
            if trimmed.is_empty() {
                if let Err(e) = gnome::remove_shortcut() {
                    log::warn!("could not remove GNOME Wayland shortcut: {e}");
                }
                state.set_status(
                    None,
                    false,
                    String::new(),
                    "Shortcut disabled. Enter a shortcut and click Save to enable.".into(),
                );
                return Ok(());
            }
            let accel = to_gnome_accel(trimmed)?;
            let cmd = gnome::toggle_command();
            match gnome::set_shortcut(&accel, &cmd) {
                Ok(()) => {
                    state.set_status(
                        None,
                        true,
                        trimmed.to_string(),
                        format!(
                            "Active via GNOME Wayland shortcut ({accel}). Press it anywhere to start/stop recording."
                        ),
                    );
                    log::info!("registered GNOME Wayland shortcut: {accel} -> {cmd}");
                    Ok(())
                }
                Err(e) => {
                    state.set_status(
                        None,
                        false,
                        trimmed.to_string(),
                        format!("Failed to register GNOME shortcut: {e}"),
                    );
                    Err(e)
                }
            }
        }
        BackendKind::GlobalHotkey => apply_global_hotkey_on_current_thread(state, spec),
    }
}

fn init_backend_on_current_thread() {
    BACKEND.with(|cell| {
        if cell.borrow().is_some() {
            return;
        }
        match GlobalHotKeyManager::new() {
            Ok(manager) => {
                *cell.borrow_mut() = Some((manager, None));
                log::info!("global hotkey backend initialised");
            }
            Err(e) => {
                log::warn!(
                    "global hotkey backend unavailable ({e}); \
                     use 'stt-typer toggle' via your desktop shortcut settings instead"
                );
            }
        }
    });
}

fn apply_global_hotkey_on_current_thread(state: &HotkeyState, spec: &str) -> Result<(), String> {
    init_backend_on_current_thread();

    let trimmed = spec.trim();
    let parsed = parse_hotkey(trimmed)?;

    BACKEND.with(|cell| {
        let mut guard = cell.borrow_mut();
        let Some((manager, current)) = guard.as_mut() else {
            state.set_status(
                None,
                false,
                trimmed.to_string(),
                "No OS hotkey backend available on this session. Bind 'stt-typer toggle' in your desktop settings."
                    .into(),
            );
            if parsed.is_some() {
                log::warn!(
                    "saved global hotkey '{}' but no OS hotkey backend is available on this session",
                    trimmed
                );
            }
            return Ok(());
        };

        // Unregister the previous hotkey first so updates never leak bindings.
        if let Some(prev) = current.take() {
            if let Err(e) = manager.unregister(prev) {
                log::warn!("failed to unregister previous hotkey: {e}");
            }
        }

        match parsed {
            None => {
                state.set_status(
                    None,
                    false,
                    String::new(),
                    "Shortcut disabled. Enter a shortcut and click Save to enable.".into(),
                );
                log::info!("global hotkey cleared");
                Ok(())
            }
            Some(hotkey) => {
                if let Err(e) = manager.register(hotkey) {
                    let msg = format!("could not register hotkey '{trimmed}': {e}");
                    state.set_status(None, false, trimmed.to_string(), msg.clone());
                    return Err(msg);
                }
                let id = hotkey.id();
                *current = Some(hotkey);
                state.set_status(
                    Some(id),
                    true,
                    trimmed.to_string(),
                    format!("Active on {}. Press '{trimmed}' anywhere to start/stop recording.", platform_label(state.backend)),
                );
                log::info!("registered global hotkey: {trimmed}");
                Ok(())
            }
        }
    })
}

fn start_listener(state: HotkeyState) {
    let spawned = thread::Builder::new()
        .name("hotkey-listen".into())
        .spawn(move || {
            let receiver = GlobalHotKeyEvent::receiver();
            log::info!("global hotkey listener started");
            loop {
                match receiver.recv_timeout(Duration::from_millis(200)) {
                    Ok(event) => {
                        if event.state() != HotKeyState::Pressed {
                            continue;
                        }
                        let active = state.active_id.lock().ok().and_then(|g| *g);
                        if active == Some(event.id()) {
                            log::info!("global hotkey pressed — toggling recording");
                            if let Err(e) = crate::actions::toggle_recording() {
                                log::error!("failed to toggle recording from hotkey: {e}");
                            }
                        }
                    }
                    Err(err) if err.is_timeout() => continue,
                    Err(_) => {
                        log::info!("global hotkey event channel closed");
                        break;
                    }
                }
            }
        });

    if let Err(e) = spawned {
        log::error!("could not start global hotkey listener thread: {e}");
    }
}

/// Convert a portable hotkey spec (e.g. `"Control+Shift+Space"`) into a GNOME
/// `gsettings` accelerator string (e.g. `"<Ctrl><Shift>space"`).
#[cfg(any(target_os = "linux", test))]
pub fn to_gnome_accel(spec: &str) -> Result<String, String> {
    let trimmed = spec.trim();
    if trimmed.is_empty() {
        return Err("Hotkey cannot be empty.".into());
    }
    let parts: Vec<&str> = trimmed.split('+').map(str::trim).filter(|p| !p.is_empty()).collect();
    if parts.is_empty() {
        return Err("Hotkey cannot be empty.".into());
    }

    let mut mods = String::new();
    let mut key: Option<String> = None;

    for part in parts {
        match part.to_ascii_lowercase().as_str() {
            "control" | "ctrl" => mods.push_str("<Ctrl>"),
            "shift" => mods.push_str("<Shift>"),
            "alt" | "option" => mods.push_str("<Alt>"),
            "super" | "meta" | "command" | "cmd" | "win" | "commandorcontrol" | "cmdorctrl" => {
                mods.push_str("<Super>")
            }
            "space" => key = Some("space".into()),
            "enter" | "return" => key = Some("Return".into()),
            "escape" | "esc" => key = Some("Escape".into()),
            "tab" => key = Some("Tab".into()),
            "backspace" => key = Some("BackSpace".into()),
            "delete" => key = Some("Delete".into()),
            "arrowup" | "up" => key = Some("Up".into()),
            "arrowdown" | "down" => key = Some("Down".into()),
            "arrowleft" | "left" => key = Some("Left".into()),
            "arrowright" | "right" => key = Some("Right".into()),
            "backquote" | "grave" => key = Some("grave".into()),
            other if other.starts_with("key") && other.len() == 4 => {
                key = Some(other[3..].to_string());
            }
            other if other.starts_with("digit") && other.len() == 6 => {
                key = Some(other[5..].to_string());
            }
            other if other.starts_with('f') && other[1..].parse::<u8>().is_ok() => {
                key = Some(format!("F{}", &other[1..]));
            }
            other if other.len() == 1 => {
                key = Some(other.to_ascii_lowercase());
            }
            other => {
                key = Some(other.to_string());
            }
        }
    }

    let key = key.ok_or_else(|| format!("Hotkey '{trimmed}' must include a non-modifier key."))?;
    Ok(format!("{mods}{key}"))
}

#[cfg(target_os = "linux")]
mod gnome {
    use std::process::Command;

    const SCHEMA: &str = "org.gnome.settings-daemon.plugins.media-keys";
    const CUSTOM_SCHEMA: &str = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding";
    const SLOT_PATH: &str =
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/stt-typer-pro-toggle/";
    const SLOT_NAME: &str = "STT Typer Pro Toggle";

    pub fn should_use_gnome_wayland() -> bool {
        let is_wayland = std::env::var("XDG_SESSION_TYPE")
            .map(|v| v.eq_ignore_ascii_case("wayland"))
            .unwrap_or(false)
            || std::env::var_os("WAYLAND_DISPLAY").is_some();
        if !is_wayland {
            return false;
        }
        let is_gnome = std::env::var("XDG_CURRENT_DESKTOP")
            .map(|v| v.to_ascii_lowercase().contains("gnome"))
            .unwrap_or(false);
        if !is_gnome {
            return false;
        }
        Command::new("gsettings")
            .args(["get", SCHEMA, "custom-keybindings"])
            .output()
            .map(|o| o.status.success())
            .unwrap_or(false)
    }

    pub fn toggle_command() -> String {
        let exe = crate::cli::resolved_dir()
            .map(|dir| dir.join(crate::cli::PROGRAM).display().to_string())
            .unwrap_or_else(|| crate::cli::PROGRAM.to_string());
        if exe.contains(' ') {
            format!("\"{exe}\" toggle")
        } else {
            format!("{exe} toggle")
        }
    }

    fn read_slots() -> Result<Vec<String>, String> {
        let out = Command::new("gsettings")
            .args(["get", SCHEMA, "custom-keybindings"])
            .output()
            .map_err(|e| format!("failed to run gsettings: {e}"))?;
        if !out.status.success() {
            return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
        }
        let text = String::from_utf8_lossy(&out.stdout);
        let slots = text
            .split('\'')
            .enumerate()
            .filter_map(|(i, s)| if i % 2 == 1 { Some(s.to_string()) } else { None })
            .collect();
        Ok(slots)
    }

    fn write_slots(slots: &[String]) -> Result<(), String> {
        let list = if slots.is_empty() {
            "@as []".to_string()
        } else {
            let quoted: Vec<String> = slots.iter().map(|s| format!("'{s}'")).collect();
            format!("[{}]", quoted.join(", "))
        };
        gsettings_set(SCHEMA, "custom-keybindings", &list)
    }

    fn gsettings_set(schema: &str, key: &str, value: &str) -> Result<(), String> {
        let out = Command::new("gsettings")
            .args(["set", schema, key, value])
            .output()
            .map_err(|e| format!("failed to run gsettings: {e}"))?;
        if !out.status.success() {
            return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
        }
        Ok(())
    }

    pub fn set_shortcut(accel: &str, command: &str) -> Result<(), String> {
        let mut slots = read_slots()?;
        if !slots.iter().any(|s| s == SLOT_PATH) {
            slots.push(SLOT_PATH.to_string());
            write_slots(&slots)?;
        }
        let entry_schema = format!("{CUSTOM_SCHEMA}:{SLOT_PATH}");
        gsettings_set(&entry_schema, "name", SLOT_NAME)?;
        gsettings_set(&entry_schema, "command", command)?;
        gsettings_set(&entry_schema, "binding", accel)?;
        Ok(())
    }

    pub fn remove_shortcut() -> Result<(), String> {
        let mut slots = read_slots()?;
        let before = slots.len();
        slots.retain(|s| s != SLOT_PATH);
        if slots.len() != before {
            write_slots(&slots)?;
        }
        let entry_schema = format!("{CUSTOM_SCHEMA}:{SLOT_PATH}");
        let _ = gsettings_set(&entry_schema, "binding", "");
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_hotkey_disables_binding() {
        assert!(parse_hotkey("").unwrap().is_none());
        assert!(parse_hotkey("   ").unwrap().is_none());
    }

    #[test]
    fn valid_hotkey_parses() {
        assert!(parse_hotkey("Control+Shift+Space").unwrap().is_some());
        assert!(parse_hotkey("Alt+R").unwrap().is_some());
        assert!(parse_hotkey(stt_core::config::default_hotkey())
            .unwrap()
            .is_some());
    }

    #[test]
    fn invalid_hotkey_is_rejected() {
        assert!(parse_hotkey("NotAValidKeyCombo!!!").is_err());
    }

    #[test]
    fn gnome_accel_conversion() {
        assert_eq!(
            to_gnome_accel("Control+Shift+Space").unwrap(),
            "<Ctrl><Shift>space"
        );
        assert_eq!(to_gnome_accel("Super+H").unwrap(), "<Super>h");
        assert_eq!(to_gnome_accel("Alt+KeyR").unwrap(), "<Alt>r");
        assert_eq!(to_gnome_accel("F9").unwrap(), "F9");
        assert!(to_gnome_accel("Control").is_err());
    }
}
