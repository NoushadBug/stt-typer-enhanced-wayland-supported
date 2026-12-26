//! Shared state-file protocol between the STT session and the tray.
//!
//! Ported from `stt_tray/state.py` — same file path, same JSON schema, same
//! merge semantics, so the existing Python tray daemon can display state
//! reported by a Rust session (and vice versa). The session writes
//! atomically and merges into the previous contents; readers poll by mtime.

use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

pub const STATE_IDLE: &str = "idle";
pub const STATE_RECORDING: &str = "recording";
pub const STATE_PROCESSING: &str = "processing";
pub const STATE_TYPING: &str = "typing";
pub const STATE_ERROR: &str = "error";

pub const VALID_STATES: [&str; 5] = [
    STATE_IDLE,
    STATE_RECORDING,
    STATE_PROCESSING,
    STATE_TYPING,
    STATE_ERROR,
];

/// Canonical session lifecycle state stored in `stt_typer_state.json`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum State {
    Idle,
    Recording,
    Processing,
    Typing,
    Error,
}

/// Typed snapshot of `stt_typer_state.json`, preserving unknown fields for
/// forward/backward compatibility with the Python tray/CLI.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct StateSnapshot {
    pub state: State,
    #[serde(default)]
    pub pid: Option<u32>,
    #[serde(default)]
    pub language: Option<String>,
    #[serde(default)]
    pub auto_type: Option<bool>,
    #[serde(default)]
    pub detail: Option<String>,
    #[serde(default)]
    pub updated: Option<f64>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

/// Optional fields merged into the state snapshot on write.
#[derive(Default)]
pub struct StateFields<'a> {
    pub language: Option<&'a str>,
    pub auto_type: Option<bool>,
    pub detail: Option<&'a str>,
    /// Explicit pid override (tools/tests); defaults to `std::process::id()`.
    pub pid: Option<u32>,
}

/// Where the session and the tray meet: the user's runtime directory, or
/// `/tmp` without one.
pub(crate) fn runtime_dir() -> PathBuf {
    std::env::var("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("/tmp"))
}

pub fn state_file_path() -> PathBuf {
    runtime_dir().join("stt_typer_state.json")
}

/// Atomically merge-update the state file. Never fails the caller: errors
/// are logged and `false` returned.
pub fn write_state(state: &str, fields: StateFields<'_>) -> bool {
    if !VALID_STATES.contains(&state) {
        log::warn!("write_state: unknown state {state:?} ignored");
        return false;
    }
    let mut data = read_state().unwrap_or_default();
    if let Some(lang) = fields.language {
        data.insert("language".into(), Value::String(lang.to_string()));
    }
    if let Some(auto) = fields.auto_type {
        data.insert("auto_type".into(), Value::Bool(auto));
    }
    if let Some(detail) = fields.detail {
        data.insert("detail".into(), Value::String(detail.to_string()));
    }
    data.insert("state".into(), Value::String(state.to_string()));
    data.insert(
        "pid".into(),
        Value::Number((fields.pid.unwrap_or_else(std::process::id) as u64).into()),
    );
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0);
    data.insert("updated".into(), serde_json::json!(now));

    let path = state_file_path();
    let result = (|| -> std::io::Result<()> {
        let tmp = path.with_extension("json.tmp");
        fs::write(&tmp, serde_json::to_string(&data).unwrap_or_default())?;
        fs::rename(&tmp, &path)
    })();
    if let Err(e) = result {
        log::debug!("could not write state file: {e}");
        return false;
    }
    true
}

/// Read the state file. `None` when missing, corrupt, or the state value is
/// not one of the canonical ones.
pub fn read_state() -> Option<Map<String, Value>> {
    let raw = fs::read_to_string(state_file_path()).ok()?;
    let data: Map<String, Value> = serde_json::from_str(&raw).ok()?;
    let state = data.get("state")?.as_str()?;
    if !VALID_STATES.contains(&state) {
        return None;
    }
    Some(data)
}

/// Read the state file as a strongly-typed [`StateSnapshot`]. `None` when
/// missing, corrupt, or the `state` field is not a canonical variant.
pub fn read_snapshot() -> Option<StateSnapshot> {
    let raw = fs::read_to_string(state_file_path()).ok()?;
    serde_json::from_str(&raw).ok()
}

/// O(1) process-liveness check (signal 0). On non-unix systems — where
/// there is no portable probe — a recently-updated state file counts as
/// alive so short sessions are not mistaken for dead ones.
pub fn is_pid_alive(pid: Option<u32>) -> bool {
    let Some(pid) = pid else { return false };
    if pid == 0 {
        return false;
    }
    #[cfg(unix)]
    {
        // SAFETY: kill(2) with signal 0 only performs existence/permission
        // checks; it never delivers a signal.
        let rc = unsafe { libc::kill(pid as i32, 0) };
        if rc == 0 {
            return true;
        }
        // EPERM = process exists but is owned by someone else.
        std::io::Error::last_os_error().raw_os_error() == Some(1)
    }
    #[cfg(not(unix))]
    {
        read_state()
            .and_then(|d| d.get("updated").and_then(Value::as_f64))
            .map(|updated| {
                SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .map(|n| n.as_secs_f64())
                    .map(|now| now - updated < 30.0)
                    .unwrap_or(false)
            })
            .unwrap_or(false)
    }
}

/// Whether a process is one of our recording sessions, given the name of its
/// executable and its arguments (without the program path).
///
/// This has to be exact: it decides whether a pid may be sent SIGTERM. A
/// loose "the command line mentions stt-typer and session" test matched
/// shells and editors that merely had those words in their arguments.
pub fn is_session_process(executable: &str, args: &[&str]) -> bool {
    matches!(executable, "stt-typer" | "stt-cli") && args.first() == Some(&"session")
}

/// Whether `pid` is one of our recording sessions (Linux: read from
/// `/proc`, i.e. the executable the kernel says is running and the real
/// argument vector — nothing a process could put in its command line).
#[cfg(target_os = "linux")]
pub fn is_session_pid(pid: u32) -> bool {
    session_process_in(std::path::Path::new(&format!("/proc/{pid}"))).is_some()
}

/// Scan /proc for a running STT *Rust* session (used when the state file is
/// absent — e.g. the tray starts while a session is already live).
/// Returns the pid of the first process that [`is_session_process`] accepts.
#[cfg(target_os = "linux")]
pub fn find_session_pid() -> Option<u32> {
    let self_pid = std::process::id();
    for entry in fs::read_dir("/proc").ok()? {
        // A process that exits mid-scan makes its entry unreadable; skip it
        // rather than abandon the scan.
        let Ok(entry) = entry else {
            continue;
        };
        let name = entry.file_name();
        let Some(pid) = name.to_str().and_then(|s| s.parse::<u32>().ok()) else {
            continue;
        };
        if pid == self_pid {
            continue;
        }
        if session_process_in(&entry.path()).is_some() {
            return Some(pid);
        }
    }
    None
}

#[cfg(target_os = "linux")]
fn session_process_in(proc_dir: &std::path::Path) -> Option<()> {
    // The kernel's view of the running executable; " (deleted)" when the
    // binary was replaced on disk after the session started.
    let running = fs::read_link(proc_dir.join("exe"))
        .ok()
        .and_then(|exe| plain_file_name(&exe));
    // /proc/<pid>/cmdline is the argument vector, NUL separated.
    let raw = fs::read_to_string(proc_dir.join("cmdline")).ok()?;
    let argv: Vec<&str> = raw.split('\0').filter(|part| !part.is_empty()).collect();
    let program = argv.first()?;
    let executable = running.or_else(|| plain_file_name(std::path::Path::new(program)))?;
    is_session_process(&executable, &argv[1..]).then_some(())
}

#[cfg(target_os = "linux")]
fn plain_file_name(path: &std::path::Path) -> Option<String> {
    let name = path.file_name()?.to_str()?;
    Some(name.strip_suffix(" (deleted)").unwrap_or(name).to_string())
}

#[cfg(test)]
mod tests {
    use super::is_session_process;

    #[test]
    fn the_engine_started_with_the_session_subcommand_is_a_session() {
        assert!(is_session_process("stt-typer", &["session"]));
        assert!(is_session_process("stt-typer", &["session", "--retry"]));
        assert!(is_session_process("stt-cli", &["session"]));
    }

    #[test]
    fn anything_else_is_not_a_session() {
        // The tray app itself.
        assert!(!is_session_process("stt-typer-tray", &[]));
        assert!(!is_session_process("stt-typer-tray", &["--selftest"]));
        // Our other subcommands.
        assert!(!is_session_process("stt-typer", &["toggle"]));
        assert!(!is_session_process("stt-typer", &["doctor"]));
        // A shell or editor whose arguments merely mention both words — the
        // false positive a substring match used to accept.
        assert!(!is_session_process(
            "bash",
            &[
                "-c",
                "cd ~/stt-typer && cargo run --bin stt-typer -- session"
            ]
        ));
        assert!(!is_session_process(
            "vim",
            &["~/stt-typer session notes.md"]
        ));
        assert!(!is_session_process("python3", &["-m", "stt_tray"]));
        // An unrelated program that happens to be called session.
        assert!(!is_session_process("systemd", &["--user", "session"]));
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn the_test_process_is_not_a_session() {
        // This test binary is neither named stt-typer nor started with
        // `session`, so a strict check must reject it.
        assert!(!super::is_session_pid(std::process::id()));
    }
}
