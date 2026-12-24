//! stt-typer command line — Rust rewrite of the Python dispatcher and
//! toggle scripts. Bind `stt-typer toggle` to a desktop shortcut, exactly
//! like `toggle_stt.sh` before it.

use std::path::Path;
use std::process::ExitCode;
use std::time::Duration;

use stt_core::config::{Config, Language};
use stt_core::inject;
use stt_core::{retry, session, state};

fn main() -> ExitCode {
    env_logger::Builder::from_env(env_logger::Env::default().default_filter_or("info")).init();
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        None | Some("-h" | "--help" | "help") => {
            usage();
            if args.is_empty() {
                ExitCode::from(2)
            } else {
                ExitCode::SUCCESS
            }
        }
        Some("toggle") => cmd_toggle(),
        Some("session") => cmd_session(&args[1..]),
        Some("retry") => cmd_retry(),
        Some("last") => cmd_last(),
        Some("lang") => cmd_lang(),
        Some("type") => cmd_type(),
        Some("doctor") => cmd_doctor(),
        Some("import") => cmd_import(args.get(1).map(String::as_str)),
        Some("--version" | "-V" | "version") => {
            println!("stt-typer {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        _ => {
            usage();
            ExitCode::from(2)
        }
    }
}

fn usage() {
    println!(
        "stt-typer — voice typing (Rust)

Usage: stt-typer <command>

Commands:
  toggle   Start/stop a recording session (bind this to a hotkey)
  retry    Re-run the transcription of the last failed recording
  last     Copy the last transcription to the clipboard
  lang     Toggle English ↔ Bengali
  type     Toggle auto-typing ↔ paste-only
  doctor   Show configuration + environment diagnostics
  import   Import settings from the legacy Python .env: import <path>
  session  (internal) run one session in-process; --retry supported"
    );
}

fn cmd_toggle() -> ExitCode {
    if session::session_running().is_some() {
        println!("STT Typer is running. Stopping gracefully (it will transcribe after)...");
        if session::stop_session(Duration::from_secs(60)) {
            println!("Stopped.");
        } else {
            println!("Session is still finishing (transcribing) - leaving it running.");
        }
        ExitCode::SUCCESS
    } else {
        match Config::load_or_init().and_then(|_| session::spawn_detached(false)) {
            Ok(pid) => {
                println!("Recording started (pid {pid}).");
                ExitCode::SUCCESS
            }
            Err(e) => {
                eprintln!("Error: {e}");
                ExitCode::FAILURE
            }
        }
    }
}

fn cmd_session(extra: &[String]) -> ExitCode {
    let retry_mode = extra.iter().any(|a| a == "--retry");
    let cfg = match Config::load_or_init() {
        Ok(cfg) => cfg,
        Err(e) => {
            eprintln!("Error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let rt = match tokio::runtime::Runtime::new() {
        Ok(rt) => rt,
        Err(e) => {
            eprintln!("Error: {e}");
            return ExitCode::FAILURE;
        }
    };
    match rt.block_on(session::run_session(cfg, retry_mode)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("Error: {e}");
            ExitCode::FAILURE
        }
    }
}

fn cmd_retry() -> ExitCode {
    if session::session_running().is_some() {
        println!("STT Typer is already running - retry cancelled.");
        return ExitCode::FAILURE;
    }
    if retry::load_pending_retry().is_none() {
        println!("No failed recording to retry.");
        return ExitCode::FAILURE;
    }
    match session::spawn_detached(true) {
        Ok(pid) => {
            println!("Retry started (pid {pid}).");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("Error: {e}");
            ExitCode::FAILURE
        }
    }
}

fn cmd_last() -> ExitCode {
    let path = retry::last_output_path();
    let text = std::fs::read_to_string(&path).unwrap_or_default();
    if text.trim().is_empty() {
        eprintln!(
            "Error: No previous transcription found ({})",
            path.display()
        );
        return ExitCode::FAILURE;
    }
    if inject::copy_to_clipboard(&text) {
        println!("✓ Copied last transcription to clipboard.");
        ExitCode::SUCCESS
    } else {
        eprintln!("Error: no clipboard available.");
        ExitCode::FAILURE
    }
}

fn cmd_lang() -> ExitCode {
    let mut cfg = match Config::load_or_init() {
        Ok(cfg) => cfg,
        Err(e) => {
            eprintln!("Error: {e}");
            return ExitCode::FAILURE;
        }
    };
    let was_running = session::session_running().is_some();
    if was_running {
        let _ = session::stop_session(Duration::from_secs(60));
        std::thread::sleep(Duration::from_millis(300));
    }
    cfg.language = match cfg.language {
        Language::English => Language::Bengali,
        Language::Bengali => Language::English,
    };
    if let Err(e) = cfg.save() {
        eprintln!("Error: {e}");
        return ExitCode::FAILURE;
    }
    println!("Language: {}.", cfg.language.label());
    notify("STT Typer", &format!("Language: {}", cfg.language.label()));
    if was_running {
        match session::spawn_detached(false) {
            Ok(pid) => println!(
                "Session restarted in {} mode (pid {pid}).",
                cfg.language.label()
            ),
            Err(e) => eprintln!("Error restarting session: {e}"),
        }
    }
    ExitCode::SUCCESS
}

fn cmd_type() -> ExitCode {
    let mut cfg = match Config::load_or_init() {
        Ok(cfg) => cfg,
        Err(e) => {
            eprintln!("Error: {e}");
            return ExitCode::FAILURE;
        }
    };
    cfg.auto_type = !cfg.auto_type;
    if let Err(e) = cfg.save() {
        eprintln!("Error: {e}");
        return ExitCode::FAILURE;
    }
    let mode = if cfg.auto_type {
        "auto-typing enabled"
    } else {
        "paste-only (typing disabled)"
    };
    println!("Auto-typing toggled to: {mode}.");
    notify("STT Typer", &format!("Auto-typing: {mode}"));
    ExitCode::SUCCESS
}

fn cmd_doctor() -> ExitCode {
    println!("stt-typer {} — diagnostics", env!("CARGO_PKG_VERSION"));

    let cfg = Config::load_or_init();
    match &cfg {
        Ok(cfg) => {
            println!("config: {}", Config::path().display());
            println!(
                "  language: {}, auto-typing: {}",
                cfg.language.label(),
                if cfg.auto_type { "on" } else { "paste-only" }
            );
            println!(
                "  gemini: {} key(s), {} model(s), last used: {}",
                cfg.gemini.keys.len(),
                cfg.gemini.models.len(),
                cfg.gemini.last_used.as_deref().unwrap_or("(none)")
            );
            println!(
                "  kilo: {} (key: {})",
                if cfg.kilo.enabled {
                    "enabled"
                } else {
                    "disabled"
                },
                if cfg.kilo.api_key.as_deref().unwrap_or("").is_empty() {
                    "keyless"
                } else {
                    "present"
                }
            );
            println!(
                "  custom instructions: {}",
                if cfg.custom_instructions().is_some() {
                    "set"
                } else {
                    "(none)"
                }
            );
        }
        Err(e) => println!("config: ERROR — {e}"),
    }

    match stt_core::audio::probe_mic() {
        Some(name) => println!("microphone: {name}"),
        None => println!("microphone: NOT FOUND"),
    }

    #[cfg(target_os = "linux")]
    {
        let uinput = std::fs::OpenOptions::new()
            .write(true)
            .open("/dev/uinput")
            .is_ok();
        println!(
            "uinput (/dev/uinput): {}",
            if uinput {
                "writable"
            } else {
                "NOT writable — run: sudo chmod 666 /dev/uinput"
            }
        );
        let wayland = std::env::var("WAYLAND_DISPLAY").is_ok();
        println!(
            "display: {}",
            if wayland { "Wayland" } else { "X11 (or none)" }
        );
    }

    match state::read_state() {
        Some(data) => println!(
            "state file: {} (state={}, pid={:?})",
            state::state_file_path().display(),
            data.get("state").and_then(|v| v.as_str()).unwrap_or("?"),
            data.get("pid").and_then(|v| v.as_u64()),
        ),
        None => println!("state file: none"),
    }
    println!(
        "pending retry: {}",
        if retry::load_pending_retry().is_some() {
            "kept (retry available)"
        } else {
            "none"
        }
    );
    match std::fs::read_to_string(retry::last_output_path()) {
        Ok(text) => println!("last output: {} chars", text.trim().len()),
        Err(_) => println!("last output: none"),
    }
    ExitCode::SUCCESS
}

fn cmd_import(path_arg: Option<&str>) -> ExitCode {
    let Some(path) = path_arg else {
        eprintln!("Usage: stt-typer import <path-to-.env>");
        return ExitCode::FAILURE;
    };
    let mut cfg = match Config::load_or_init() {
        Ok(cfg) => cfg,
        Err(e) => {
            eprintln!("Error: {e}");
            return ExitCode::FAILURE;
        }
    };
    match cfg.import_env(Path::new(path)) {
        Ok(n) => {
            if let Err(e) = cfg.save() {
                eprintln!("Error saving config: {e}");
                return ExitCode::FAILURE;
            }
            println!("Imported {n} setting(s) from {path}");
            println!("Config: {}", Config::path().display());
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("Error importing {path}: {e}");
            ExitCode::FAILURE
        }
    }
}

fn notify(summary: &str, body: &str) {
    use notify_rust::Notification;
    use notify_rust::Timeout;
    let _ = Notification::new()
        .summary(summary)
        .body(body)
        .icon("audio-input-microphone")
        .timeout(Timeout::Milliseconds(2000))
        .show();
}
