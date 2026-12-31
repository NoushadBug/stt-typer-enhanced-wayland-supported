//! Commands the settings page and the popup call through `invoke`.

use serde::Deserialize;
use stt_core::config::Language;
use tauri::AppHandle;

use crate::actions;
use crate::hotkey;
use crate::model::Status;
use crate::selftest;
use crate::settings::Settings;
use crate::tray::shown;

#[tauri::command]
pub fn get_settings(app: AppHandle) -> Result<Settings, String> {
    let config = actions::load_config()?;
    let start_at_login = actions::start_at_login(&app)?;
    Ok(Settings::from_config(&config, start_at_login))
}

/// Get the current hotkey setting.
#[tauri::command]
pub fn get_hotkey(_app: AppHandle) -> Result<String, String> {
    let config = actions::load_config()?;
    Ok(config.hotkey)
}

/// Get live platform global-hotkey status for the Settings UI.
#[tauri::command]
pub fn get_hotkey_status(app: AppHandle) -> hotkey::HotkeyStatus {
    hotkey::status(&app)
}

/// Set a new global hotkey to toggle recording.
#[tauri::command]
pub fn set_hotkey(app: AppHandle, hotkey: String) -> Result<(), String> {
    let trimmed = hotkey.trim().to_string();
    hotkey::apply(&app, &trimmed)?;

    let mut config = actions::load_config()?;
    config.hotkey = trimmed.clone();
    actions::save_config(&config)?;

    log::info!("Hotkey updated to: {trimmed}");
    Ok(())
}

/// Validate and save the form, then apply the login setting and global hotkey.
#[tauri::command]
pub fn save_settings(app: AppHandle, settings: Settings) -> Result<(), String> {
    let settings = settings.normalised()?;
    hotkey::apply(&app, &settings.hotkey)?;
    let mut config = actions::load_config()?;
    settings.apply(&mut config);
    actions::save_config(&config)?;
    actions::set_start_at_login(&app, settings.start_at_login)?;
    log::info!("settings saved");
    Ok(())
}

/// Facts the page shows but does not edit.
#[derive(serde::Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AppInfo {
    pub version: &'static str,
    pub config_path: String,
    pub log_path: String,
    pub max_instructions_chars: usize,
}

#[derive(serde::Serialize)]
#[serde(rename_all = "camelCase")]
pub struct TranscriptionResult {
    pub text: String,
}

#[tauri::command]
pub fn show_transcription_result(app: AppHandle, result: TranscriptionResult) -> Result<(), String> {
    use crate::ui;

    // Open the popup window and pass the result
    let _ = ui::open_popup(&app);
    app.emit("transcription-result", result).map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn get_app_info() -> AppInfo {
    AppInfo {
        version: env!("CARGO_PKG_VERSION"),
        config_path: stt_core::config::Config::path().display().to_string(),
        log_path: crate::logging::log_path().display().to_string(),
        max_instructions_chars: crate::settings::MAX_INSTRUCTIONS_CHARS,
    }
}

#[tauri::command]
pub fn get_status(app: AppHandle) -> Status {
    shown(&app)
        .unwrap_or_else(|| Status::of(&crate::model::View::initial(), crate::cli::is_available()))
}

#[tauri::command]
pub fn toggle_recording() -> Result<(), String> {
    actions::toggle_recording()
}

#[tauri::command]
pub fn retry_last(app: AppHandle) -> Result<(), String> {
    if shown(&app).map(|status| status.running).unwrap_or(false) {
        Err("A recording is already in progress.".into())
    } else {
        actions::retry_last()
    }
}

#[tauri::command]
pub fn copy_last_output() -> Result<(), String> {
    actions::copy_last_output()
}

#[tauri::command]
pub fn set_language(app: AppHandle, language: Language) -> Result<(), String> {
    let running = shown(&app).map(|status| status.running).unwrap_or(false);
    actions::select_language(language, running)
}

#[tauri::command]
pub fn set_auto_typing(enabled: bool) -> Result<(), String> {
    actions::set_auto_typing(enabled)
}

#[tauri::command]
pub fn restart_tray(app: AppHandle) {
    actions::restart(&app);
}

#[tauri::command]
pub fn quit_tray(app: AppHandle) {
    actions::quit(&app);
}

#[tauri::command]
pub fn open_settings(app: AppHandle) -> Result<(), String> {
    crate::ui::open(&app).map_err(|error| error.to_string())
}

#[tauri::command]
pub fn hide_popup(app: AppHandle) {
    crate::ui::hide_popup(&app);
}

#[tauri::command]
pub fn list_input_devices() -> Vec<String> {
    stt_core::audio::list_input_devices()
}

/// A page that talks to the tray.
#[derive(Debug, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Page {
    Settings,
    Popup,
}

impl Page {
    pub fn name(&self) -> &'static str {
        match self {
            Page::Settings => "settings",
            Page::Popup => "popup",
        }
    }
}

/// The page announces itself; the reply tells it whether to run its
/// self-test (only under `--selftest`).
#[tauri::command]
pub fn frontend_ready(page: Page) -> bool {
    log::info!("{} page loaded", page.name());
    selftest::page_loaded(&page);
    selftest::enabled()
}

#[tauri::command]
pub fn frontend_error(message: String) {
    log::error!("settings page: {message}");
}

#[tauri::command]
pub fn selftest_report(app: AppHandle, ok: bool, message: String) {
    selftest::page_reported(app, ok, message);
}

/// `--selftest`: the popup reports the level it would draw.
#[tauri::command]
pub fn selftest_level(seen: f64) {
    selftest::level_reported(seen);
}
