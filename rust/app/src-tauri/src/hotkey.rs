//! Global hotkey management for STT Typer Pro toggle functionality.
//!
//! Pressing the configured shortcut starts recording when idle and stops
//! recording when a session is already running (via `stt-typer toggle`).
//!
//! `GlobalHotKeyManager` is not `Send` on every platform (e.g. macOS/Linux GTK),
//! so it lives in a main-thread `thread_local!`. The shared [`HotkeyState`]
//! only holds the active hotkey id and string, making it safe to store in Tauri
//! managed state and share with the event-listener thread on Windows, macOS,
//! and Linux alike.

use std::cell::RefCell;
use std::str::FromStr;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use global_hotkey::hotkey::HotKey;
use global_hotkey::{GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState};
use tauri::{AppHandle, Manager};

thread_local! {
    /// Per-main-thread handle to the OS hotkey backend and the currently
    /// registered hotkey (if any).
    static BACKEND: RefCell<Option<(GlobalHotKeyManager, Option<HotKey>)>> =
        const { RefCell::new(None) };
}

/// Shared, thread-safe state tracked across the app and listener thread.
#[derive(Clone, Default)]
pub struct HotkeyState {
    active_id: Arc<Mutex<Option<u32>>>,
    current: Arc<Mutex<String>>,
}

impl HotkeyState {
    /// Currently configured hotkey specification (empty when disabled).
    #[allow(dead_code)]
    pub fn current(&self) -> String {
        self.current.lock().map(|s| s.clone()).unwrap_or_default()
    }

    fn set_active(&self, id: Option<u32>, spec: String) {
        if let Ok(mut guard) = self.active_id.lock() {
            *guard = id;
        }
        if let Ok(mut guard) = self.current.lock() {
            *guard = spec;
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
            "Invalid hotkey '{trimmed}': {e}. Example format: 'Control+Shift+Space' or 'Alt+R'."
        )
    })
}

/// Initialise the main-thread `GlobalHotKeyManager` once, register the
/// configured hotkey (if any), and start the background event listener thread.
///
/// Errors from the OS hotkey backend (for example on headless environments or
/// pure Wayland sessions without X11) are logged rather than aborting startup.
pub fn init(app: &AppHandle) {
    let state = HotkeyState::default();
    app.manage(state.clone());

    init_backend_on_current_thread();

    if let Ok(config) = stt_core::config::Config::load_or_init() {
        let spec = config.hotkey.trim().to_string();
        if !spec.is_empty() {
            if let Err(e) = apply_on_current_thread(&state, &spec) {
                log::warn!("failed to register configured global hotkey '{spec}': {e}");
            }
        }
    }

    start_listener(state);
}

/// Apply (register, replace, or clear) the global hotkey on the main thread.
///
/// Invalid syntax returns an `Err` immediately before touching the current
/// registration. OS registration errors are also returned when the backend is
/// available; if the OS has no global-hotkey backend (e.g. Wayland), the spec
/// is cleared from active listening and a warning is logged so saving config
/// still succeeds.
pub fn apply(app: &AppHandle, spec: &str) -> Result<(), String> {
    let trimmed = spec.trim().to_string();
    // Validate syntax up front on the calling thread.
    let _ = parse_hotkey(&trimmed)?;

    let state = app.state::<HotkeyState>().inner().clone();
    let (tx, rx) = std::sync::mpsc::channel();
    let spec_for_main = trimmed.clone();

    app.run_on_main_thread(move || {
        let result = apply_on_current_thread(&state, &spec_for_main);
        let _ = tx.send(result);
    })
    .map_err(|e| format!("could not schedule hotkey update on main thread: {e}"))?;

    rx.recv_timeout(Duration::from_secs(3))
        .unwrap_or_else(|_| Err("timed out updating global hotkey".into()))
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

fn apply_on_current_thread(state: &HotkeyState, spec: &str) -> Result<(), String> {
    init_backend_on_current_thread();

    let parsed = parse_hotkey(spec)?;

    BACKEND.with(|cell| {
        let mut guard = cell.borrow_mut();
        let Some((manager, current)) = guard.as_mut() else {
            state.set_active(None, spec.trim().to_string());
            if parsed.is_some() {
                log::warn!(
                    "saved global hotkey '{}' but no OS hotkey backend is available on this session",
                    spec.trim()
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
                state.set_active(None, String::new());
                log::info!("global hotkey cleared");
                Ok(())
            }
            Some(hotkey) => {
                manager
                    .register(hotkey)
                    .map_err(|e| format!("could not register hotkey '{}': {e}", spec.trim()))?;
                let id = hotkey.id();
                *current = Some(hotkey);
                state.set_active(Some(id), spec.trim().to_string());
                log::info!("registered global hotkey: {}", spec.trim());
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
    }

    #[test]
    fn invalid_hotkey_is_rejected() {
        assert!(parse_hotkey("NotAValidKeyCombo!!!").is_err());
    }
}
