//! What the tray shows: folds the shared state file and the config into the
//! one view that the icon, the menu and the settings window render from.
//! Ported from `TrayController.observe` in `stt_tray/controller.py`.

use std::time::{Duration, Instant};

use serde::Serialize;
use stt_core::config::{Config, Language};
use stt_core::state::{self, is_pid_alive, State, StateSnapshot};

pub const ERROR_LINGER: Duration = Duration::from_millis(2500);
pub const ANIM_INTERVAL: Duration = Duration::from_millis(100);
pub const POLL_INTERVAL: Duration = Duration::from_millis(300);
/// Without a state file, look for a session that has not reported yet at
/// most this often (it is a /proc scan).
const FALLBACK_SCAN_INTERVAL: Duration = Duration::from_secs(2);

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Phase {
    Idle,
    Recording,
    Transcribing,
    Typing,
    Error,
}

impl Phase {
    pub fn label(self) -> &'static str {
        match self {
            Phase::Idle => "Idle",
            Phase::Recording => "Recording",
            Phase::Transcribing => "Transcribing",
            Phase::Typing => "Typing",
            Phase::Error => "Error",
        }
    }

    /// Recording pulses, transcribing and typing spin.
    pub fn animates(self) -> bool {
        matches!(self, Phase::Recording | Phase::Transcribing | Phase::Typing)
    }
}

pub fn language_label(language: Language) -> &'static str {
    match language {
        Language::English => "English",
        Language::Bengali => "বাংলা (Bengali)",
    }
}

/// Everything the tray decides from. Equality here means "nothing visible
/// changed"; the animation frame is tracked separately.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct View {
    pub phase: Phase,
    pub language: Language,
    pub auto_type: bool,
    /// A live session owns the microphone and the state file.
    pub running: bool,
    /// A failed recording is kept on disk for `stt-typer retry`.
    pub retry_available: bool,
    /// Why the last session failed (error state only).
    pub detail: Option<String>,
}

impl View {
    /// A neutral view for the moment before anything has been observed.
    pub fn initial() -> Self {
        View {
            phase: Phase::Idle,
            language: Language::English,
            auto_type: true,
            running: false,
            retry_available: false,
            detail: None,
        }
    }

    pub fn tooltip(&self) -> String {
        let mode = if self.auto_type {
            "auto-type"
        } else {
            "paste-only"
        };
        format!(
            "{} ({}) - {}",
            self.phase.label(),
            language_label(self.language),
            mode
        )
    }
}

/// The view plus facts about this machine, as sent to the settings window.
#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Status {
    pub phase: Phase,
    pub state_label: String,
    pub language: Language,
    pub auto_type: bool,
    pub running: bool,
    pub retry_available: bool,
    pub detail: Option<String>,
    /// Whether the `stt-typer` CLI the tray starts sessions with was found.
    pub cli_found: bool,
}

impl Status {
    pub fn of(view: &View, cli_found: bool) -> Self {
        Status {
            phase: view.phase,
            state_label: view.phase.label().to_string(),
            language: view.language,
            auto_type: view.auto_type,
            running: view.running,
            retry_available: view.retry_available,
            detail: view.detail.clone(),
            cli_found,
        }
    }
}

/// State that outlives one observation: when the last error was seen, when
/// the session scan last ran, and how to look for an unreported session.
#[derive(Default)]
pub struct Observer {
    error_seen: Option<Instant>,
    fallback_scan: Option<(Instant, Option<u32>)>,
    find_session: Option<fn() -> Option<u32>>,
}

impl Observer {
    /// Look for a session that has not written the state file yet through
    /// `find_session` instead of scanning /proc.
    #[cfg(test)]
    pub fn with_session_finder(mut self, find_session: fn() -> Option<u32>) -> Self {
        self.find_session = Some(find_session);
        self
    }

    #[cfg(test)]
    pub fn observe(&mut self, config: &Config, retry_available: bool, now: Instant) -> View {
        let snapshot = state::read_snapshot();
        self.observe_snapshot(config, retry_available, snapshot.as_ref(), now)
    }

    pub fn observe_snapshot(
        &mut self,
        config: &Config,
        retry_available: bool,
        snapshot: Option<&StateSnapshot>,
        now: Instant,
    ) -> View {
        let mut view = View {
            phase: Phase::Idle,
            language: config.language,
            auto_type: config.auto_type,
            running: false,
            retry_available,
            detail: None,
        };

        match snapshot {
            Some(data) => {
                let phase = match data.state {
                    State::Recording => Some(Phase::Recording),
                    State::Processing => Some(Phase::Transcribing),
                    State::Typing => Some(Phase::Typing),
                    State::Error => Some(Phase::Error),
                    State::Idle => None,
                };
                if let Some(phase) = phase {
                    // A recording left behind by a killed session is stale:
                    // active states only count while their owner is alive.
                    // An error stays: its session exits right after reporting.
                    if phase == Phase::Error || is_pid_alive(data.pid) {
                        view.phase = phase;
                        view.running = phase.animates();
                        if let Some(language) = data
                            .language
                            .as_deref()
                            .and_then(language_from_code)
                        {
                            view.language = language;
                        }
                        if matches!(phase, Phase::Error | Phase::Transcribing) {
                            view.detail = data
                                .detail
                                .as_deref()
                                .filter(|d| !d.is_empty())
                                .map(str::to_string);
                        }
                    }
                }
            }
            None => {
                // No state file: a session started a moment ago may not have
                // reported yet. Look for one, but not on every tick.
                let due = self
                    .fallback_scan
                    .map(|(at, _)| now.duration_since(at) >= FALLBACK_SCAN_INTERVAL)
                    .unwrap_or(true);
                if due {
                    let find = self.find_session.unwrap_or(scan_for_session);
                    self.fallback_scan = Some((now, find()));
                }
                let found = self
                    .fallback_scan
                    .and_then(|(_, pid)| pid)
                    .filter(|pid| is_pid_alive(Some(*pid)));
                if found.is_some() {
                    // Phase unknown until the session reports.
                    view.phase = Phase::Recording;
                    view.running = true;
                }
            }
        }

        if view.phase == Phase::Error {
            self.error_seen = Some(now);
        } else if let Some(seen) = self.error_seen {
            // Keep the error icon up briefly after the session is gone.
            if now.duration_since(seen) < ERROR_LINGER {
                view.phase = Phase::Error;
            } else {
                self.error_seen = None;
            }
        }
        view
    }
}

fn language_from_code(code: &str) -> Option<Language> {
    match code {
        "en" => Some(Language::English),
        "bn" => Some(Language::Bengali),
        _ => None,
    }
}

#[cfg(target_os = "linux")]
fn scan_for_session() -> Option<u32> {
    state::find_session_pid()
}

#[cfg(not(target_os = "linux"))]
fn scan_for_session() -> Option<u32> {
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use stt_core::state::StateFields;

    static NO_SESSION: fn() -> Option<u32> = || None;

    /// Points the state file at a private directory for one test and keeps
    /// the tests using it one at a time (they share the process).
    struct Scratch {
        _dir: tempfile::TempDir,
        _lock: std::sync::MutexGuard<'static, ()>,
    }

    static SCRATCH_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

    fn scratch() -> Scratch {
        let lock = SCRATCH_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let dir = tempfile::tempdir().expect("scratch dir");
        std::env::set_var("XDG_RUNTIME_DIR", dir.path());
        Scratch {
            _dir: dir,
            _lock: lock,
        }
    }

    fn write(state: &str, fields: StateFields<'_>) {
        assert!(stt_core::state::write_state(state, fields));
    }

    fn no_state_file() {
        let _ = std::fs::remove_file(stt_core::state::state_file_path());
    }

    fn live_pid() -> Option<u32> {
        Some(std::process::id())
    }

    #[test]
    fn with_no_session_the_view_follows_the_config() {
        let _scratch = scratch();
        no_state_file();
        let cfg = Config {
            language: Language::Bengali,
            auto_type: true,
            ..Config::default()
        };
        let view = Observer::default().with_session_finder(NO_SESSION).observe(
            &cfg,
            false,
            Instant::now(),
        );
        assert_eq!(view.phase, Phase::Idle);
        assert!(!view.running);
        assert_eq!(view.language, Language::Bengali);
        assert!(view.auto_type);
    }

    #[test]
    fn a_live_session_drives_the_view() {
        let _scratch = scratch();
        write(
            state::STATE_RECORDING,
            StateFields {
                language: Some("bn"),
                auto_type: Some(true),
                pid: live_pid(),
                ..Default::default()
            },
        );
        let view = Observer::default().observe(&Config::default(), false, Instant::now());
        assert_eq!(view.phase, Phase::Recording);
        assert!(view.running);
        assert_eq!(view.language, Language::Bengali);
        assert!(view.auto_type);
        assert!(view.phase.animates());
    }

    #[test]
    fn a_stale_recording_file_is_ignored() {
        let _scratch = scratch();
        // Far above every usable pid, so `kill(pid, 0)` always says "no such
        // process" (pid u32::MAX would mean "every process" instead).
        write(
            state::STATE_RECORDING,
            StateFields {
                language: Some("bn"),
                pid: Some(2_000_000_000),
                ..Default::default()
            },
        );
        let view = Observer::default().observe(&Config::default(), false, Instant::now());
        assert_eq!(view.phase, Phase::Idle);
        assert!(!view.running);
        assert_eq!(view.language, Language::English);
    }

    #[test]
    fn transcribing_and_typing_are_live_animated_states() {
        let _scratch = scratch();
        for (reported, expected) in [
            (state::STATE_PROCESSING, Phase::Transcribing),
            (state::STATE_TYPING, Phase::Typing),
        ] {
            write(
                reported,
                StateFields {
                    pid: live_pid(),
                    ..Default::default()
                },
            );
            let view = Observer::default().observe(&Config::default(), false, Instant::now());
            assert_eq!(view.phase, expected);
            assert!(view.running && view.phase.animates());
        }
    }

    #[test]
    fn an_error_lingers_then_clears() {
        let _scratch = scratch();
        let now = Instant::now();
        write(
            state::STATE_ERROR,
            StateFields {
                language: Some("bn"),
                detail: Some("all keys exhausted"),
                ..Default::default()
            },
        );
        let mut observer = Observer::default();
        let view = observer.observe(&Config::default(), true, now);
        assert_eq!(view.phase, Phase::Error);
        assert!(!view.running);
        assert_eq!(view.language, Language::Bengali);
        assert_eq!(view.detail.as_deref(), Some("all keys exhausted"));
        assert!(view.retry_available);

        // The session is gone and the file says idle, but the icon stays up…
        write(state::STATE_IDLE, StateFields::default());
        let soon = now + ERROR_LINGER - Duration::from_millis(500);
        assert_eq!(
            observer.observe(&Config::default(), false, soon).phase,
            Phase::Error
        );
        // …until the linger runs out.
        let later = now + ERROR_LINGER + Duration::from_millis(500);
        let view = observer.observe(&Config::default(), false, later);
        assert_eq!(view.phase, Phase::Idle);
        assert_eq!(view.detail, None);
    }

    #[test]
    fn a_session_that_has_not_reported_is_still_shown_as_recording() {
        let _scratch = scratch();
        no_state_file();
        let mut observer = Observer::default().with_session_finder(live_pid);
        let view = observer.observe(&Config::default(), false, Instant::now());
        assert_eq!(view.phase, Phase::Recording);
        assert!(view.running);
    }

    #[test]
    fn tooltip_matches_the_python_tray() {
        let mut view = View {
            phase: Phase::Transcribing,
            language: Language::Bengali,
            auto_type: false,
            running: true,
            retry_available: false,
            detail: None,
        };
        assert_eq!(view.tooltip(), "Transcribing (বাংলা (Bengali)) - paste-only");
        view.phase = Phase::Idle;
        view.language = Language::English;
        view.auto_type = true;
        assert_eq!(view.tooltip(), "Idle (English) - auto-type");
    }
}
