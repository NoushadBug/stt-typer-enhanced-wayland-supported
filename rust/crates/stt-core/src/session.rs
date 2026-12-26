//! One record → transcribe → type session, plus the process control the
//! CLI needs (find/stop/spawn). Port of `main()` (main.py:1069),
//! `run_retry()` (main.py:1033) and the toggle-script semantics.
//!
//! Detached sessions are started the same way the Python tray launched
//! its scripts (`controller.py::_run_script`): fork → setsid → fd
//! redirect → exec of a **fixed** argv — no shell anywhere, and the
//! transcript never touches process creation.

use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use anyhow::{bail, Context, Result};

use crate::audio;
use crate::config::{Config, Language};
use crate::feedback::feedback;
use crate::gemini::{GeminiHttp, GeminiRotation};
use crate::groq::GroqProvider;
use crate::inject::{self, InjectOutcome};
use crate::kilo::KiloProvider;
use crate::level;
use crate::prompt::compose_prompt;
use crate::provider::{
    transcribe_with_chain_progress, ChainSuccess, TranscriptionProvider,
};
use crate::retry;
use crate::state::{self, StateFields};

pub const AUDIO_FILE: &str = "/tmp/stt_recording.wav";
pub const LOG_FILE: &str = "/tmp/stt_typer.log";
pub const PID_FILE: &str = "/tmp/stt_typer.pid";

fn report(state: &str, language: Language, auto_type: bool, detail: Option<&str>) {
    state::write_state(
        state,
        StateFields {
            language: Some(language.code()),
            auto_type: Some(auto_type),
            detail,
            pid: None,
        },
    );
}

/// Run one full session. `retry_mode` re-transcribes the kept failed
/// recording instead of recording anew (`main.py --retry`).
pub async fn run_session(cfg: Config, retry_mode: bool) -> Result<()> {
    if !cfg.groq.enabled && !cfg.kilo.enabled && cfg.gemini.keys.is_empty() {
        feedback("error", "No API key configured");
        report(
            state::STATE_ERROR,
            cfg.language,
            cfg.auto_type,
            Some("no api key"),
        );
        bail!("No API key configured. Run `stt-typer import` or add keys in Settings.");
    }

    if retry_mode {
        return run_retry(cfg).await;
    }

    let language = cfg.language;
    feedback(
        "start",
        if language.is_bengali() {
            "Bengali Mode - Speak in Bengali"
        } else {
            ""
        },
    );
    // The popup follows the level file from the moment the state says
    // "recording", so it is taken over first.
    let mut loudness = level::Feed::open();
    report(state::STATE_RECORDING, language, cfg.auto_type, None);

    if audio::ensure_mic_volume() {
        tokio::time::sleep(Duration::from_millis(200)).await;
    }

    // SIGINT/SIGTERM stop the recording — the session then transcribes and
    // finishes (exactly what the Python signal handler did).
    let stop = Arc::new(AtomicBool::new(false));
    install_stop_signal(&stop);

    let recording = {
        let stop = stop.clone();
        let input_device = cfg.input_device.clone();
        let result = tokio::task::spawn_blocking(move || {
            audio::record_until_device(input_device.as_deref(), &stop, |rms| {
                if let Some(feed) = loudness.as_mut() {
                    feed.push(rms);
                }
            })
        })
        .await
        .context("recording task panicked")?;
        match result {
            Ok(rec) => rec,
            Err(e) => {
                feedback("error", &format!("Recording failed: {e}"));
                report(
                    state::STATE_ERROR,
                    language,
                    cfg.auto_type,
                    Some("recording failed"),
                );
                let _ = std::fs::remove_file(AUDIO_FILE);
                return Err(e.context("recording failed"));
            }
        }
    };

    feedback("stop", "");
    audio::save_wav(Path::new(AUDIO_FILE), &recording)?;

    report(state::STATE_PROCESSING, language, cfg.auto_type, None);
    transcribe_and_finish(&cfg, language, false).await
}

/// Re-transcribe the kept failed recording (no new audio).
async fn run_retry(cfg: Config) -> Result<()> {
    let Some((wav, language)) = retry::load_pending_retry() else {
        feedback("error", "No failed recording to retry");
        bail!("Retry requested but no failed recording is saved");
    };
    std::fs::copy(&wav, AUDIO_FILE).context("copying the kept recording")?;
    let size = std::fs::metadata(AUDIO_FILE).map(|m| m.len()).unwrap_or(0);
    log::info!(
        "Retrying failed recording ({} KiB, {} mode)",
        size / 1024,
        language.label()
    );
    report(state::STATE_PROCESSING, language, cfg.auto_type, None);
    transcribe_and_finish(&cfg, language, true).await
}

/// Transcribe AUDIO_FILE through the provider chain, deliver the text,
/// keep/clear the pending retry, and settle the final tray state.
async fn transcribe_and_finish(cfg: &Config, language: Language, retry_mode: bool) -> Result<()> {
    let prompt = compose_prompt(language, cfg.custom_instructions());
    let groq = cfg.groq.enabled.then(|| {
        GroqProvider::new(cfg.groq.clone())
            .with_language_and_instructions(
                Some(language.code()),
                cfg.custom_instructions(),
            )
            .with_source_language(if cfg.groq.translation_mode && language.is_bengali() {
                Some("bn")  // Use Bengali as source language for Groq translation
            } else {
                None
            })
    });
    let groq_ref: Option<&dyn TranscriptionProvider> = groq.as_ref().map(|g| g as _);
    let kilo = cfg
        .kilo
        .enabled
        .then(|| KiloProvider::new(cfg.kilo.clone()));
    let kilo_ref: Option<&dyn TranscriptionProvider> = kilo.as_ref().map(|k| k as _);
    let mut rotation = GeminiRotation::new(
        cfg.gemini.keys.clone(),
        cfg.gemini.models.clone(),
        cfg.gemini.last_used.clone(),
    );
    let backend = GeminiHttp::new();

    let on_progress = |msg: &str| {
        report(state::STATE_PROCESSING, language, cfg.auto_type, Some(msg));
    };
    let transcript = match transcribe_with_chain_progress(
        groq_ref,
        kilo_ref,
        &mut rotation,
        &backend,
        Path::new(AUDIO_FILE),
        &prompt,
        Some(&on_progress),
    )
    .await
    {
        Ok(ChainSuccess::Groq(text) | ChainSuccess::Kilo(text)) => Some(text),
        Ok(ChainSuccess::Gemini { text, model }) => {
            // Persist the rotation point for the next session.
            let mut updated = cfg.clone();
            updated.gemini.last_used = Some(model);
            if let Err(e) = updated.save() {
                log::warn!("could not persist last used model: {e}");
            }
            Some(text)
        }
        Err(failure) => {
            log::error!("transcription failed: {failure}");
            let detail = failure.attempts.last().cloned().unwrap_or_default();
            report(state::STATE_ERROR, language, cfg.auto_type, Some(&detail));
            feedback("error", &failure.to_string());
            None
        }
    };

    match transcript {
        Some(text) => {
            let clean = text.trim();
            retry::save_last_output(clean);
            report(state::STATE_TYPING, language, cfg.auto_type, None);
            match inject::type_text_with_paste(clean, cfg.auto_type, language.is_bengali()) {
                InjectOutcome::Typed => feedback("done", clean),
                InjectOutcome::Clipboarded(msg) => feedback("done", msg),
                InjectOutcome::Failed(msg) => {
                    feedback("done", msg);
                    feedback("error", "Failed to type text");
                }
            }
            retry::clear_pending_retry();
        }
        None => {
            // Keep the recording for a later retry (fresh sessions; a
            // failed retry keeps the already-kept recording).
            if !retry_mode {
                retry::save_pending_retry(Path::new(AUDIO_FILE), language);
            }
        }
    }

    let _ = std::fs::remove_file(AUDIO_FILE);
    report(
        if crate::feedback::last_event_was_error() {
            state::STATE_ERROR
        } else {
            state::STATE_IDLE
        },
        language,
        cfg.auto_type,
        None,
    );
    Ok(())
}

fn install_stop_signal(stop: &Arc<AtomicBool>) {
    let stop = stop.clone();
    let signals = signal_hook::iterator::Signals::new([
        signal_hook::consts::SIGTERM,
        signal_hook::consts::SIGINT,
    ]);
    match signals {
        Ok(mut signals) => {
            std::thread::spawn(move || {
                for _ in signals.forever() {
                    stop.store(true, Ordering::SeqCst);
                }
            });
        }
        Err(e) => log::warn!("cannot install signal handlers: {e}"),
    }
}

// ------------------------------------------------------------ process control

/// Is a session process running? Pidfile first (validated against /proc so
/// a recycled pid is never trusted), then a /proc scan fallback.
pub fn session_running() -> Option<u32> {
    if let Ok(raw) = std::fs::read_to_string(PID_FILE) {
        if let Ok(pid) = raw.trim().parse::<u32>() {
            if is_our_session(pid) {
                return Some(pid);
            }
        }
    }
    let _ = std::fs::remove_file(PID_FILE); // stale pidfile

    #[cfg(target_os = "linux")]
    {
        state::find_session_pid()
    }
    #[cfg(not(target_os = "linux"))]
    {
        state::read_state()
            .and_then(|d| {
                d.get("pid")
                    .and_then(serde_json::Value::as_u64)
                    .map(|p| p as u32)
            })
            .filter(|&p| state::is_pid_alive(Some(p)))
    }
}

/// Verify a pid actually belongs to one of our session processes (never
/// trust a recycled pid before sending signals). Linux reads the process's
/// real executable and argument vector; see `state::is_session_process`.
fn is_our_session(pid: u32) -> bool {
    #[cfg(target_os = "linux")]
    {
        state::is_session_pid(pid)
    }
    #[cfg(not(target_os = "linux"))]
    {
        // TODO(windows): real process identity check; state-file liveness
        // (recency-guarded) is the interim approximation.
        state::is_pid_alive(Some(pid))
    }
}

/// Gracefully stop a running session: SIGTERM (it will finish transcribing
/// and typing), wait for exit up to `grace`. Returns false when nothing
/// stopped in time — the session is left alive, never killed here.
pub fn stop_session(grace: Duration) -> bool {
    let Some(pid) = session_running() else {
        return false;
    };
    #[cfg(unix)]
    // SAFETY: sending SIGTERM to a pid verified by `is_our_session`.
    unsafe {
        libc::kill(pid as libc::pid_t, libc::SIGTERM);
    }
    #[cfg(not(unix))]
    {
        let _ = pid; // TODO(windows): terminate via the tray app
    }
    let deadline = Instant::now() + grace;
    while Instant::now() < deadline {
        if !is_our_session(pid) {
            let _ = std::fs::remove_file(PID_FILE);
            return true;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    false
}

/// Start a session detached, logging to /tmp/stt_typer.log (append), and
/// record its pid in the pidfile — the toggle_stt.sh nohup equivalent.
///
/// Same launch pattern as the Python tray (`controller.py::_run_script`):
/// fork → setsid → redirect fds → exec with a **fixed** argv; no shell, no
/// dynamic strings beyond our own binary path. The short-lived CLI parent
/// exits right after, so the session is reparented and never a zombie.
#[cfg(unix)]
pub fn spawn_detached(retry_mode: bool) -> Result<u32> {
    use std::ffi::CString;
    use std::os::fd::AsRawFd;

    // Everything that allocates happens before the fork.
    let exe = std::env::current_exe().context("locating the stt-typer binary")?;
    let exe_str = exe.to_str().context("binary path is not valid UTF-8")?;
    let exe_c = CString::new(exe_str).context("binary path contains a NUL")?;
    let session_arg = CString::new("session").unwrap();
    let retry_arg = CString::new("--retry").unwrap();
    let mut argv_owned: Vec<CString> = vec![exe_c.clone(), session_arg];
    if retry_mode {
        argv_owned.push(retry_arg);
    }
    // execv wants a NULL-terminated raw array.
    let mut argv: Vec<*const libc::c_char> = argv_owned.iter().map(|a| a.as_ptr()).collect();
    argv.push(std::ptr::null());

    let log = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(LOG_FILE)
        .with_context(|| format!("opening {LOG_FILE}"))?;
    let log_fd = log.as_raw_fd();
    let devnull = std::fs::File::open("/dev/null").context("opening /dev/null")?;
    let null_fd = devnull.as_raw_fd();

    // SAFETY: single fork; the child immediately performs raw syscalls
    // (setsid/dup2/execv) and never touches the allocator or locks.
    let pid = unsafe { libc::fork() };
    if pid < 0 {
        bail!("fork failed: {}", std::io::Error::last_os_error());
    }
    if pid == 0 {
        // Child: detach from the terminal and wire up fds, then exec.
        // SAFETY: raw syscalls with valid fds inherited from the parent.
        unsafe {
            libc::setsid();
            libc::dup2(null_fd, 0);
            libc::dup2(log_fd, 1);
            libc::dup2(log_fd, 2);
            libc::execv(exe_c.as_ptr(), argv.as_mut_ptr());
            // execv only returns on failure — bail out without running
            // any parent-state destructors in this half-initialized child.
            libc::_exit(1);
        }
    }
    let pid = pid as u32;
    std::fs::write(PID_FILE, pid.to_string())?;
    Ok(pid)
}

#[cfg(not(unix))]
pub fn spawn_detached(_retry_mode: bool) -> Result<u32> {
    // Detached sessions on Windows are launched by the tray app (Tauri
    // shell plugin) — the CLI relay arrives with it.
    bail!("detached sessions are not supported from the CLI on this platform yet");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn runtime_file_paths_match_python() {
        assert_eq!(AUDIO_FILE, "/tmp/stt_recording.wav");
        assert_eq!(LOG_FILE, "/tmp/stt_typer.log");
        assert_eq!(PID_FILE, "/tmp/stt_typer.pid");
    }
}
