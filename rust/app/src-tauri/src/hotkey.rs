//! Global hotkey management for STT Typer toggle functionality.

use tauri::{AppHandle, Emitter};
use global_hotkey::{GlobalHotKeyManager, GlobalHotKeyEvent, hotkey::{HotKey, Modifiers}};
use std::sync::Arc;
use std::sync::Mutex;
use std::thread;

/// Hotkey state manager.
pub struct HotkeyManager {
    app: AppHandle,
    global_hotkey_manager: Arc<Mutex<GlobalHotKeyManager>>,
    current_hotkey_id: Arc<Mutex<Option<HotKey>>>,
}

impl HotkeyManager {
    pub fn new(app: AppHandle) -> Self {
        Self {
            app,
            global_hotkey_manager: Arc::new(Mutex::new(GlobalHotKeyManager::new().unwrap())),
            current_hotkey_id: Arc::new(Mutex::new(None)),
        }
    }

    /// Register a new global hotkey.
    pub fn register(&self, hotkey_str: &str) -> Result<(), String> {
        if hotkey_str.trim().is_empty() {
            self.unregister();
            return Ok(());
        }

        // Parse the hotkey string directly into a HotKey
        let hotkey = HotKey::try_from(hotkey_str)
            .map_err(|e| format!("Invalid hotkey: {}. Format should be like 'Control+Shift+Space'", e))?;

        // Register the hotkey
        self.global_hotkey_manager
            .lock()
            .unwrap()
            .register(hotkey)
            .map_err(|e| format!("Failed to register hotkey: {}", e))?;

        // Store the hotkey
        *self.current_hotkey_id.lock().unwrap() = Some(hotkey);

        log::info!("Registered hotkey: {}", hotkey_str);

        Ok(())
    }

    /// Unregister the current hotkey.
    pub fn unregister(&self) {
        if let Some(hotkey) = self.current_hotkey_id.lock().unwrap().take() {
            let _ = self.global_hotkey_manager.lock().unwrap().unregister(hotkey);
            log::info!("Unregistered hotkey");
        }
    }

    /// Check if a hotkey is currently registered.
    pub fn is_registered(&self) -> bool {
        self.current_hotkey_id.lock().unwrap().is_some()
    }
}

impl Drop for HotkeyManager {
    fn drop(&mut self) {
        self.unregister();
    }
}

/// Start listening for global hotkey events in a separate thread.
pub fn start_hotkey_listener(app: AppHandle) {
    let manager = Arc::new(Mutex::new(GlobalHotKeyManager::new().unwrap()));
    let hotkey_id = Arc::new(Mutex::new(None));
    let hotkey_id_clone = Arc::clone(&hotkey_id);
    let app_clone = app.clone();

    thread::spawn(move || {
        log::info!("Hotkey listener thread started");

        loop {
            // Check if there's a registered hotkey
            let hotkey = hotkey_id_clone.lock().unwrap().clone();
            if hotkey.is_none() {
                thread::sleep(std::time::Duration::from_millis(100));
                continue;
            }

            // Try to receive hotkey events
            if let Ok(event) = GlobalHotKeyEvent::receiver().try_recv() {
                // Check if this is our hotkey and it's pressed
                let current_id = *hotkey_id_clone.lock().unwrap();
                if event.state() == global_hotkey::HotKeyState::Pressed && current_id == Some(event.id())
                {
                    log::info!("Hotkey pressed - toggling recording");
                    if let Err(e) = app_clone.emit("hotkey-pressed", ()) {
                        log::error!("Failed to emit hotkey-pressed event: {}", e);
                    }
                }
            }

            thread::sleep(std::time::Duration::from_millis(50));
        }
    });
}

/// Register a global hotkey that toggles recording.
/// This is called when the hotkey is pressed.
pub fn register_toggle_hotkey(app: AppHandle) -> HotkeyManager {
    let manager = HotkeyManager::new(app.clone());

    // Load hotkey from config
    if let Ok(config) = stt_core::config::Config::load_or_init() {
        if !config.hotkey.is_empty() {
            if let Err(e) = manager.register(&config.hotkey) {
                log::warn!("Failed to register hotkey from config: {}", e);
            }
        }
    }

    // Start listening for hotkey events
    start_hotkey_listener(app);

    manager
}
