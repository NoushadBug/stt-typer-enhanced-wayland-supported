//! What the tray menu and the settings window can do.

use tauri::AppHandle;
use tauri_plugin_autostart::ManagerExt;

use stt_core::config::{Config, Language};

use crate::cli::{self, CliCommand};

pub fn toggle_recording() -> Result<(), String> {
    cli::run(CliCommand::Toggle)
}

pub fn copy_last_output() -> Result<(), String> {
    cli::run(CliCommand::Last)
}

pub fn retry_last() -> Result<(), String> {
    cli::run(CliCommand::Retry)
}

/// Switch to `target`. A live session keeps the language it started with,
/// so it is restarted in the other one — exactly what `stt-typer lang`
/// does, which is what the keyboard shortcut for language runs.
pub fn select_language(target: Language, running: bool) -> Result<(), String> {
    let mut config = load_config()?;
    if config.language == target {
        return Ok(());
    }
    if running {
        return cli::run(CliCommand::Lang);
    }
    config.language = target;
    save_config(&config)
}

pub fn set_auto_typing(enabled: bool) -> Result<(), String> {
    let mut config = load_config()?;
    if config.auto_type != enabled {
        config.auto_type = enabled;
        save_config(&config)?;
    }
    Ok(())
}

pub fn load_config() -> Result<Config, String> {
    Config::load_or_init().map_err(|error| format!("Could not read the config: {error}"))
}

pub fn save_config(config: &Config) -> Result<(), String> {
    config
        .save()
        .map_err(|error| format!("Could not save the config: {error}"))
}

pub fn start_at_login(app: &AppHandle) -> Result<bool, String> {
    app.autolaunch()
        .is_enabled()
        .map_err(|error| format!("Could not check the login setting: {error}"))
}

pub fn set_start_at_login(app: &AppHandle, enabled: bool) -> Result<(), String> {
    let autostart = app.autolaunch();
    let outcome = if enabled {
        autostart.enable()
    } else {
        autostart.disable()
    };
    outcome.map_err(|error| format!("Could not change the login setting: {error}"))
}

pub fn restart(app: &AppHandle) {
    log::info!("restarting the tray");
    match std::env::current_exe() {
        Ok(exe) => {
            // Wait briefly so `app.exit(0)` releases the single-instance lock
            // before the new process initializes `tauri-plugin-single-instance`.
            #[cfg(unix)]
            let spawned = std::process::Command::new("sh")
                .arg("-c")
                .arg("sleep 0.4 && exec \"$1\"")
                .arg("stt-typer-restart")
                .arg(&exe)
                .stdin(std::process::Stdio::null())
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .spawn();
            #[cfg(windows)]
            let spawned = std::process::Command::new("cmd")
                .args(["/C", "timeout /T 1 /NOBREAK > NUL && start \"\" \"", &exe.to_string_lossy(), "\""])
                .spawn();
            if let Err(error) = spawned {
                log::error!("could not schedule tray restart: {error}");
                return;
            }
            app.exit(0);
        }
        Err(error) => {
            log::error!("could not locate current executable for restart: {error}");
        }
    }
}

pub fn quit(app: &AppHandle) {
    log::info!("quit requested");
    app.exit(0);
}
