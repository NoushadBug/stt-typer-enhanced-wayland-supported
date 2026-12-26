//! stt-typer tray: the system tray icon and menu, plus the settings window.
//!
//! The tray never records anything itself. It shows what a session
//! (`stt-typer session`) reports through the shared state file, and every
//! action simply runs the `stt-typer` CLI detached — so the hotkey, the
//! terminal and the tray all behave the same way.

mod actions;
mod cli;
mod commands;
mod hotkey;
mod icons;
mod logging;
mod model;
mod selftest;
mod settings;
mod tray;
mod ui;

use std::thread;

use tauri::{Manager, Listener};

use crate::tray::Shown;

/// Start the tray. `--settings` opens the settings window on launch;
/// `--selftest` runs the end-to-end self-test and exits (see `selftest.rs`).
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let open_settings = arguments.iter().any(|arg| arg == "--settings");
    let selftest = arguments.iter().any(|arg| arg == "--selftest");

    match logging::init() {
        Ok(path) => log::info!(
            "stt-typer tray {} starting (log: {})",
            env!("CARGO_PKG_VERSION"),
            path.display()
        ),
        Err(error) => eprintln!("stt-typer tray: no log file: {error}"),
    }

    if selftest {
        if let Some(reason) = selftest::refusal() {
            eprintln!("stt-typer tray: {reason}");
            std::process::exit(2);
        }
        selftest::enable();
    }

    tauri::Builder::default()
        // Keep this the first plugin. Launching the app again brings the
        // settings window forward instead of adding a second tray icon.
        .plugin(tauri_plugin_single_instance::init(
            |app, _arguments, _cwd| {
                if let Err(error) = ui::open(app) {
                    log::error!("could not open the settings window: {error}");
                }
            },
        ))
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            None::<Vec<&str>>,
        ))
        .manage(Shown::default())
        .setup(move |app| {
            // Register global hotkey for toggle
            let hotkey_manager = hotkey::register_toggle_hotkey(app.handle().clone());
            app.manage(hotkey_manager);

            let handle = app.handle().clone();
            let tray = tray::build(&handle)?;
            app.manage(tray);

            thread::Builder::new()
                .name("tray-watch".into())
                .spawn(move || tray::watch(handle))?;

            if selftest {
                ui::open_hidden(app.handle())?;
                selftest::start(app.handle().clone());
            } else if open_settings {
                ui::open(app.handle())?;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_settings,
            commands::save_settings,
            commands::get_hotkey,
            commands::set_hotkey,
            commands::get_app_info,
            commands::get_status,
            commands::toggle_recording,
            commands::retry_last,
            commands::copy_last_output,
            commands::set_language,
            commands::set_auto_typing,
            commands::restart_tray,
            commands::quit_tray,
            commands::open_settings,
            commands::hide_popup,
            commands::list_input_devices,
            commands::frontend_ready,
            commands::frontend_error,
            commands::selftest_report,
            commands::selftest_level,
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            let tray = tray::build(&handle)?;
            app.manage(tray);

            thread::Builder::new()
                .name("tray-watch".into())
                .spawn(move || tray::watch(handle))?;

            // Listen for hotkey presses
            app.listen("hotkey-pressed", |_event| {
                log::info!("Hotkey pressed - toggling recording");
                if let Err(e) = actions::toggle_recording() {
                    log::error!("Failed to toggle recording from hotkey: {}", e);
                }
            });

            if selftest {
                ui::open_hidden(app.handle())?;
                selftest::start(app.handle().clone());
            } else if open_settings {
                ui::open(app.handle())?;
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the stt-typer tray")
        .run(|_app, _event| {});
}
