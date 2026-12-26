//! `--selftest`: checks the tray end to end after a build, then exits.
//!
//! It runs the CLI actions and drives the settings page and the popup
//! headlessly. Both write to the config, and the first would start a real
//! recording, so the self-test refuses to run unless the config is
//! redirected to a scratch directory and the `stt-typer` on PATH is a stub.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Emitter};

use stt_core::config::Language;

use crate::actions;
use crate::cli;
use crate::commands::Page;
use crate::tray::LEVEL_EVENT;
use crate::ui;

#[derive(Default)]
struct Report {
    cli: Option<Result<(), String>>,
    page: Option<Result<(), String>>,
    popup: Option<Result<(), String>>,
}

static REPORT: OnceLock<Mutex<Report>> = OnceLock::new();
static MODE: AtomicBool = AtomicBool::new(false);
static FINISHED: AtomicBool = AtomicBool::new(false);
/// The popup page, once loaded, and the level it reports back.
static POPUP_READY: AtomicBool = AtomicBool::new(false);
static POPUP_LEVEL: Mutex<Option<f64>> = Mutex::new(None);

/// Give up if a page has not reported by then.
const PAGE_TIMEOUT: Duration = Duration::from_secs(45);
/// The level sent to the popup page, which must come back as the same
/// brightness once the beam's own curve has had it.
const PROBE: f32 = 0.5;

pub fn enabled() -> bool {
    MODE.load(Ordering::SeqCst)
}

pub fn enable() {
    MODE.store(true, Ordering::SeqCst);
}

/// A page has loaded: the popup half waits for this before it sends anything.
pub fn page_loaded(page: &Page) {
    if matches!(page, Page::Popup) {
        POPUP_READY.store(true, Ordering::SeqCst);
    }
}

pub fn level_reported(seen: f64) {
    *POPUP_LEVEL
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner()) = Some(seen);
}

/// Directories a real `stt-typer` is installed to.
fn real_locations() -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            dirs.push(dir.to_path_buf());
        }
    }
    if let Some(home) = dirs::home_dir() {
        dirs.push(home.join(".local/bin"));
    }
    dirs.push(PathBuf::from("/usr/local/bin"));
    dirs.push(PathBuf::from("/usr/bin"));
    dirs
}

fn same_dir(a: &PathBuf, b: &PathBuf) -> bool {
    match (a.canonicalize(), b.canonicalize()) {
        (Ok(a), Ok(b)) => a == b,
        _ => a == b,
    }
}

/// Why the self-test must not run on this machine as set up, if so.
pub fn refusal() -> Option<String> {
    if std::env::var_os("XDG_CONFIG_HOME").is_none() {
        return Some(
            "--selftest saves test settings: set XDG_CONFIG_HOME to a scratch directory.".into(),
        );
    }
    let resolved = cli::resolved_dir()?;
    if real_locations().iter().any(|dir| same_dir(dir, &resolved)) {
        return Some(format!(
            "--selftest would start real recordings through {}: put a stub first on PATH.",
            resolved.join(cli::PROGRAM).display()
        ));
    }
    None
}

/// Run the CLI and the popup halves in the background; the settings page
/// reports its own half through `page_reported`. Exits once all are in.
pub fn start(app: AppHandle) {
    if let Some(reason) = refusal() {
        log::error!("selftest refused: {reason}");
        app.exit(2);
    }
    let cli_side = app.clone();
    thread::Builder::new()
        .name("selftest".into())
        .spawn(move || {
            let result = check_cli();
            finish(cli_side, |report| report.cli = Some(result));
        })
        .expect("spawn the selftest thread");

    let popup_side = app.clone();
    thread::Builder::new()
        .name("selftest-popup".into())
        .spawn(move || {
            let result = check_popup(&popup_side);
            finish(popup_side, |report| report.popup = Some(result));
        })
        .expect("spawn the selftest popup thread");

    let guard = app.clone();
    thread::Builder::new()
        .name("selftest-timeout".into())
        .spawn(move || {
            thread::sleep(PAGE_TIMEOUT);
            if !FINISHED.swap(true, Ordering::SeqCst) {
                log::error!(
                    "selftest: the pages did not report within {} seconds",
                    PAGE_TIMEOUT.as_secs()
                );
                guard.exit(2);
            }
        })
        .expect("spawn the selftest timeout thread");
}

fn check_cli() -> Result<(), String> {
    if !cli::is_available() {
        return Err(cli::NOT_FOUND.into());
    }
    actions::toggle_recording()?;
    actions::copy_last_output()?;
    actions::retry_last()?;

    // Settings changes made without a session go straight to the config.
    let config = actions::load_config()?;
    actions::select_language(Language::Bengali, false)?;
    actions::select_language(Language::English, false)?;
    let switched = actions::load_config()?.language;
    actions::select_language(config.language, false)?;
    if switched != Language::English {
        return Err(format!(
            "switching language did not reach the config (it reads {})",
            switched.code()
        ));
    }
    actions::set_auto_typing(!config.auto_type)?;
    let flipped = actions::load_config()?.auto_type != config.auto_type;
    actions::set_auto_typing(config.auto_type)?;
    if !flipped {
        return Err("switching auto-typing did not reach the config".into());
    }
    Ok(())
}

/// The popup half: the page must take a level the tray sends it and report
/// it back out as what the beam would draw.
fn check_popup(app: &AppHandle) -> Result<(), String> {
    // Windows are built on the event loop's thread.
    let build = app.clone();
    app.run_on_main_thread(move || {
        if let Err(error) = ui::open_popup_hidden(&build) {
            log::error!("selftest: could not open the popup page: {error}");
        }
    })
    .map_err(|error| format!("could not queue the popup page: {error}"))?;
    wait_for("the popup page to load", || {
        POPUP_READY.load(Ordering::SeqCst)
    })?;

    // Sent the way the watcher sends it while a session records.
    app.emit_to(ui::POPUP_WINDOW, LEVEL_EVENT, PROBE)
        .map_err(|error| format!("could not send the level: {error}"))?;
    wait_for("the popup page to report the level", || {
        POPUP_LEVEL
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .is_some()
    })?;
    let seen = POPUP_LEVEL
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner())
        .take()
        .unwrap_or_default();

    // The page reports what goes into the beam, and voice-glow curves that by
    // (1 - e^(-3x)) / (1 - e^-3). Applied here, that gives back the level
    // sent — unless the page's own curve stopped undoing it.
    let drawn = (1.0 - (-3.0 * seen).exp()) / (1.0 - (-3.0f64).exp());
    if (drawn - f64::from(PROBE)).abs() > 0.005 {
        return Err(format!(
            "the popup would draw a level of {drawn:.3} for a level of {PROBE}"
        ));
    }
    log::info!("selftest popup: a level of {PROBE} reaches the beam undistorted");
    Ok(())
}

/// Poll `done` until it holds, for up to [`PAGE_TIMEOUT`]; `what` names the
/// step that did not happen in time.
fn wait_for(what: &str, mut done: impl FnMut() -> bool) -> Result<(), String> {
    let deadline = Instant::now() + PAGE_TIMEOUT;
    while !done() {
        if Instant::now() >= deadline {
            return Err(format!("timed out waiting for {what}"));
        }
        thread::sleep(Duration::from_millis(50));
    }
    Ok(())
}

pub fn page_reported(app: AppHandle, ok: bool, message: String) {
    finish(app, |report| {
        report.page = Some(if ok {
            log::info!("selftest page: {message}");
            Ok(())
        } else {
            Err(message)
        })
    });
}

fn finish(app: AppHandle, record: impl FnOnce(&mut Report)) {
    let report = REPORT.get_or_init(|| Mutex::new(Report::default()));
    let mut guard = report
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    record(&mut guard);
    let (cli, page, popup) = match (guard.cli.clone(), guard.page.clone(), guard.popup.clone()) {
        (Some(cli), Some(page), Some(popup)) => (cli, page, popup),
        _ => return,
    };
    drop(guard);
    if FINISHED.swap(true, Ordering::SeqCst) {
        return;
    }
    let passed = cli.is_ok() && page.is_ok() && popup.is_ok();
    log::info!("selftest cli: {}", describe(&cli));
    if let Err(error) = &page {
        log::error!("selftest page: {error}");
    }
    if let Err(error) = &popup {
        log::error!("selftest popup: {error}");
    }
    log::info!("SELFTEST {}", if passed { "PASS" } else { "FAIL" });
    app.exit(if passed { 0 } else { 1 });
}

fn describe(result: &Result<(), String>) -> String {
    match result {
        Ok(()) => "ok".to_string(),
        Err(error) => format!("FAILED: {error}"),
    }
}
