//! `--selftest`: checks the tray end to end after a build, then exits.
//!
//! It runs the CLI actions and drives the settings page headlessly. Both
//! write to the config, and the first would start a real recording, so the
//! self-test refuses to run unless the config is redirected to a scratch
//! directory and the `stt-typer` on PATH is a stub.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::thread;
use std::time::Duration;

use stt_core::config::Language;
use tauri::AppHandle;

use crate::actions;
use crate::cli;

#[derive(Default)]
struct Report {
    cli: Option<Result<(), String>>,
    page: Option<Result<(), String>>,
}

static REPORT: OnceLock<Mutex<Report>> = OnceLock::new();
static MODE: AtomicBool = AtomicBool::new(false);
static FINISHED: AtomicBool = AtomicBool::new(false);

/// Give up if the settings page has not reported by then.
const PAGE_TIMEOUT: Duration = Duration::from_secs(45);

pub fn enabled() -> bool {
    MODE.load(Ordering::SeqCst)
}

pub fn enable() {
    MODE.store(true, Ordering::SeqCst);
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

/// Run the CLI half in the background; the page reports its own half
/// through `page_reported`. Exits once both are in.
pub fn start(app: AppHandle) {
    if let Some(reason) = refusal() {
        log::error!("selftest refused: {reason}");
        app.exit(2);
    }
    let cli_side = app.clone();
    thread::Builder::new()
        .name("selftest".into())
        .spawn(move || finish(cli_side, |report| report.cli = Some(check_cli())))
        .expect("spawn the selftest thread");

    let guard = app.clone();
    thread::Builder::new()
        .name("selftest-timeout".into())
        .spawn(move || {
            thread::sleep(PAGE_TIMEOUT);
            if !FINISHED.swap(true, Ordering::SeqCst) {
                log::error!(
                    "selftest: the settings page did not report within {} seconds",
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
    let (cli, page) = match (guard.cli.clone(), guard.page.clone()) {
        (Some(cli), Some(page)) => (cli, page),
        _ => return,
    };
    drop(guard);
    if FINISHED.swap(true, Ordering::SeqCst) {
        return;
    }
    let passed = cli.is_ok() && page.is_ok();
    log::info!("selftest cli: {}", describe(&cli));
    if let Err(error) = &page {
        log::error!("selftest page: {error}");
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
