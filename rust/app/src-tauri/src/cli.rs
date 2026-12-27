//! Running the `stt-typer` CLI. The tray owns no dictation logic of its
//! own: every action is the same command the hotkey runs, started detached.

use std::path::PathBuf;
use std::process::{Command, Stdio};

/// The CLI binary name on the current platform.
#[cfg(target_os = "windows")]
pub const PROGRAM: &str = "stt-typer.exe";
#[cfg(not(target_os = "windows"))]
pub const PROGRAM: &str = "stt-typer";

pub const NOT_FOUND: &str = "The stt-typer command-line tool could not be found next to the app or on PATH.";

/// The CLI commands the tray can run — a closed set. Each is spelled out
/// literally in [`build`]; nothing from outside this module can become a
/// command-line argument.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CliCommand {
    /// Start a recording, or stop a running one (it transcribes after).
    Toggle,
    /// Copy the last transcription to the clipboard.
    Last,
    /// Re-run the kept failed recording through transcription.
    Retry,
    /// Switch English ↔ Bengali (restarts a running session in the new one).
    Lang,
}

impl CliCommand {
    pub fn name(self) -> &'static str {
        match self {
            CliCommand::Toggle => "toggle",
            CliCommand::Last => "last",
            CliCommand::Retry => "retry",
            CliCommand::Lang => "lang",
        }
    }
}

/// Resolve the `stt-typer` executable path:
/// 1. Check next to the running tray binary (bundled sidecar on Windows/macOS/Linux).
/// 2. Fall back to searching `PATH`.
pub fn resolved_path() -> Option<PathBuf> {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let sibling = dir.join(PROGRAM);
            if sibling.is_file() {
                return Some(sibling);
            }
        }
    }
    find_in_path(std::env::var_os("PATH"))
}

fn find_in_path(path_var: Option<std::ffi::OsString>) -> Option<PathBuf> {
    path_var.and_then(|path| {
        std::env::split_paths(&path)
            .map(|dir| dir.join(PROGRAM))
            .find(|candidate| candidate.is_file())
    })
}

/// `stt-typer <subcommand>` with quiet standard streams. No shell is
/// involved: the resolved executable path and one fixed subcommand.
fn build(command: CliCommand) -> Command {
    let exe = resolved_path().unwrap_or_else(|| PathBuf::from(PROGRAM));
    let mut process = Command::new(exe);
    match command {
        CliCommand::Toggle => {
            process.arg("toggle");
        }
        CliCommand::Last => {
            process.arg("last");
        }
        CliCommand::Retry => {
            process.arg("retry");
        }
        CliCommand::Lang => {
            process.arg("lang");
        }
    }
    process
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    process
}

/// Whether `stt-typer` is available (bundled beside the app or on PATH).
pub fn is_available() -> bool {
    resolved_path().is_some()
}

/// The directory containing the resolved `stt-typer` binary.
pub fn resolved_dir() -> Option<PathBuf> {
    resolved_path().and_then(|path| path.parent().map(PathBuf::from))
}

/// Start a CLI command detached; returns once it is running. The child is
/// waited for on a helper thread so the tray never collects zombies.
pub fn run(command: CliCommand) -> Result<(), String> {
    if !is_available() {
        return Err(NOT_FOUND.to_string());
    }
    log::info!("running {} {}", PROGRAM, command.name());
    let mut child = build(command)
        .spawn()
        .map_err(|e| format!("could not start {PROGRAM}: {e}"))?;
    std::thread::Builder::new()
        .name("cli-wait".into())
        .spawn(move || {
            let _ = child.wait();
        })
        .map_err(|e| format!("could not wait for {PROGRAM}: {e}"))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_command_is_exactly_one_plain_subcommand() {
        for command in [
            CliCommand::Toggle,
            CliCommand::Last,
            CliCommand::Retry,
            CliCommand::Lang,
        ] {
            let name = command.name();
            assert!(
                !name.is_empty() && !name.contains(' ') && !name.starts_with('-'),
                "{name:?}"
            );
        }
        #[cfg(target_os = "windows")]
        assert_eq!(PROGRAM, "stt-typer.exe");
        #[cfg(not(target_os = "windows"))]
        assert_eq!(PROGRAM, "stt-typer");
    }

    #[test]
    fn availability_follows_path() {
        let dir = tempfile::tempdir().expect("scratch dir");
        assert!(find_in_path(Some(dir.path().as_os_str().to_os_string())).is_none());
        let stub = dir.path().join(PROGRAM);
        std::fs::write(&stub, "#!/bin/sh\nexit 0\n").expect("stub");
        assert_eq!(
            find_in_path(Some(dir.path().as_os_str().to_os_string())),
            Some(stub)
        );
    }
}
