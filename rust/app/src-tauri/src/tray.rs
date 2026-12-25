//! The tray icon, its menu and the watcher that keeps both in step with the
//! session's state file.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::Instant;

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIcon, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, Wry};

use stt_core::config::{Config, Language};
use stt_core::retry;

use crate::actions;
use crate::cli;
use crate::icons;
use crate::model::{Observer, Status, View, ANIM_INTERVAL, POLL_INTERVAL};
use crate::ui;

pub struct MenuItems {
    toggle: MenuItem<Wry>,
    language_en: CheckMenuItem<Wry>,
    language_bn: CheckMenuItem<Wry>,
    auto_type: CheckMenuItem<Wry>,
    retry: MenuItem<Wry>,
}

pub struct Tray {
    icon: TrayIcon<Wry>,
    menu: MenuItems,
}

/// The status currently shown, for the settings window to read.
#[derive(Default)]
pub struct Shown(Mutex<Option<Status>>);

pub fn shown(app: &AppHandle) -> Option<Status> {
    app.try_state::<Shown>()
        .and_then(|shown| shown.0.lock().ok().and_then(|status| status.clone()))
}

fn remember(app: &AppHandle, status: &Status) {
    if let Some(state) = app.try_state::<Shown>() {
        if let Ok(mut guard) = state.0.lock() {
            *guard = Some(status.clone());
        }
    }
}

pub fn build(app: &AppHandle) -> tauri::Result<Tray> {
    let toggle = MenuItem::with_id(app, "toggle", "Start recording", true, None::<&str>)?;
    let language_en =
        CheckMenuItem::with_id(app, "language-en", "English", true, false, None::<&str>)?;
    let language_bn = CheckMenuItem::with_id(
        app,
        "language-bn",
        "বাংলা (Bengali)",
        true,
        false,
        None::<&str>,
    )?;
    let auto_type =
        CheckMenuItem::with_id(app, "auto-type", "Auto typing", true, false, None::<&str>)?;
    let copy_last = MenuItem::with_id(app, "copy-last", "Copy last output", true, None::<&str>)?;
    let retry = MenuItem::with_id(
        app,
        "retry",
        "Retry last transcription",
        false,
        None::<&str>,
    )?;
    let settings = MenuItem::with_id(app, "settings", "Settings…", true, None::<&str>)?;
    let restart = MenuItem::with_id(app, "restart", "Restart tray", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &toggle,
            &PredefinedMenuItem::separator(app)?,
            &language_en,
            &language_bn,
            &auto_type,
            &PredefinedMenuItem::separator(app)?,
            &copy_last,
            &retry,
            &PredefinedMenuItem::separator(app)?,
            &settings,
            &restart,
            &quit,
        ],
    )?;
    let icon = TrayIconBuilder::with_id("main")
        .icon(icons::frame(&View::initial(), 0).clone())
        .tooltip("stt-typer")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| dispatch(app, event.id().as_ref()))
        .on_tray_icon_event(|tray, event| {
            // As in the Python tray: a left click starts or stops a
            // recording, a middle click switches the language.
            let action = match event {
                TrayIconEvent::Click {
                    button: MouseButton::Left,
                    button_state: MouseButtonState::Up,
                    ..
                } => Some("toggle"),
                TrayIconEvent::Click {
                    button: MouseButton::Middle,
                    button_state: MouseButtonState::Up,
                    ..
                } => Some("language-next"),
                _ => None,
            };
            if let Some(action) = action {
                dispatch(tray.app_handle(), action);
            }
        })
        .build(app)?;
    Ok(Tray {
        icon,
        menu: MenuItems {
            toggle,
            language_en,
            language_bn,
            auto_type,
            retry,
        },
    })
}

fn dispatch(app: &AppHandle, action: &str) {
    let status = shown(app);
    let running = status.as_ref().map(|s| s.running).unwrap_or(false);
    log::info!("action: {action} (running={running})");
    let outcome = match action {
        "toggle" => actions::toggle_recording(),
        "language-en" => actions::select_language(Language::English, running),
        "language-bn" => actions::select_language(Language::Bengali, running),
        "language-next" => {
            let next = match status.as_ref().map(|s| s.language) {
                Some(Language::Bengali) => Language::English,
                _ => Language::Bengali,
            };
            actions::select_language(next, running)
        }
        "auto-type" => {
            actions::set_auto_typing(!status.as_ref().map(|s| s.auto_type).unwrap_or(true))
        }
        "copy-last" => actions::copy_last_output(),
        // Never race a live session: it owns the microphone and the state file.
        "retry" if running => Ok(()),
        "retry" => actions::retry_last(),
        "settings" => {
            if let Err(error) = ui::open(app) {
                log::error!("could not open the settings window: {error}");
            }
            return;
        }
        "restart" => actions::restart(app),
        "quit" => return actions::quit(app),
        _ => Ok(()),
    };
    if let Err(error) = outcome {
        log::error!("{action} failed: {error}");
    }
}

/// Follow the state file and keep the icon, the tooltip, the menu and the
/// settings window in step. Runs until the app exits.
pub fn watch(app: AppHandle) {
    let mut observer = Observer::default();
    // Kept when the config becomes unreadable, so the tray keeps showing
    // the last language and typing mode it saw.
    let mut config = Config::default();
    let mut config_error: Option<String> = None;
    let mut shown_now: Option<View> = None;
    let mut tick = 0usize;
    loop {
        match actions::load_config() {
            Ok(loaded) => {
                config = loaded;
                if config_error.take().is_some() {
                    log::info!("config is readable again");
                }
            }
            Err(error) => {
                if config_error.as_deref() != Some(error.as_str()) {
                    log::warn!("keeping the last good config: {error}");
                    config_error = Some(error);
                }
            }
        }
        let retry_available = retry::load_pending_retry().is_some();
        let view = observer.observe(&config, retry_available, Instant::now());

        let changed = shown_now.as_ref() != Some(&view);

        if changed {
            log::info!(
                "state: {} (language={}, running={}, retry available={})",
                view.phase.label(),
                view.language.code(),
                view.running,
                view.retry_available
            );
            let status = Status::of(&view, cli::is_available());
            remember(&app, &status);
            if let Err(error) = app.emit("status-changed", status) {
                log::debug!("could not notify the settings window: {error}");
            }
            let updated = view.clone();
            on_main(&app, move |app| {
                update_menu(app, &updated);
                if updated.phase == crate::model::Phase::Idle {
                    ui::hide_popup(app);
                } else if let Err(error) = ui::open_popup(app) {
                    log::error!("could not open the recording popup: {error}");
                }
            });
        }

        // The icon changes whenever the view does — including to a static
        // state such as error or idle — and on every frame while animating.
        let animate = view.phase.animates();
        if changed || animate {
            let framed = view.clone();
            let frame = tick;
            on_main(&app, move |app| update_icon(app, &framed, frame));
        }
        if animate {
            tick = tick.wrapping_add(1);
        }

        shown_now = Some(view);
        thread::sleep(if animate {
            ANIM_INTERVAL
        } else {
            POLL_INTERVAL
        });
    }
}

/// Tray and menu updates go through the event loop's thread, whichever
/// thread the watcher is on.
fn on_main(app: &AppHandle, update: impl FnOnce(&AppHandle) + Send + 'static) {
    let queued = app.clone();
    if let Err(error) = app.run_on_main_thread(move || update(&queued)) {
        log::error!("could not queue a tray update: {error}");
    }
}

fn update_menu(app: &AppHandle, view: &View) {
    let Some(tray) = app.try_state::<Tray>() else {
        return;
    };
    let outcomes = [
        tray.menu.toggle.set_text(if view.running {
            "Stop recording"
        } else {
            "Start recording"
        }),
        tray.menu
            .language_en
            .set_checked(view.language == Language::English),
        tray.menu
            .language_bn
            .set_checked(view.language == Language::Bengali),
        tray.menu.auto_type.set_checked(view.auto_type),
        tray.menu
            .retry
            .set_enabled(view.retry_available && !view.running),
        tray.icon.set_tooltip(Some(view.tooltip())),
    ];
    if let Some(error) = outcomes.iter().find_map(|outcome| outcome.as_ref().err()) {
        log::error!("could not update the tray menu: {error}");
    }
}

static ICON_ERROR_LOGGED: AtomicBool = AtomicBool::new(false);

fn update_icon(app: &AppHandle, view: &View, tick: usize) {
    let Some(tray) = app.try_state::<Tray>() else {
        return;
    };
    // This runs ten times a second while animating: log a failure once.
    if let Err(error) = tray.icon.set_icon(Some(icons::frame(view, tick).clone())) {
        if !ICON_ERROR_LOGGED.swap(true, Ordering::SeqCst) {
            log::error!("could not update the tray icon: {error}");
        }
    }
}
