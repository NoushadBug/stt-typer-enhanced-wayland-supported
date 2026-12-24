//! Running the `stt-typer` CLI. The tray owns no dictation logic of its
//! own: every action is the same command the hotkey runs, started detached.

use std::process::{Command, Stdio};

/// The only program the tray ever starts. It is looked up on PATH, exactly
/// as when the command is typed in a terminal.
pub const PROGRAM: &str = "stt-typer";

pub const NOT_FOUND: &str = "The stt-typer command-line tool is not on the tray's PATH. \
                            Install it to ~/.local/bin or /usr/local/bin.";

/// The CLI commands the tray can run — a closed set. Each is spelled out
/// literally in [`command`]; nothing from outside this module can become a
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

/// `stt-typer <subcommand>` with quiet standard streams. No shell is
/// involved: the fixed program name and one fixed subcommand.
fn build(command: CliCommand) -> Command {
    let mut process = Command::new("stt-typer");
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

/// Whether `stt-typer` is on PATH, i.e. whether actions can work.
pub fn is_available() -> bool {
    resolved_dir().is_some()
}

/// The directory PATH will start the CLI from.
pub fn resolved_dir() -> Option<std::path::PathBuf> {
    std::env::var_os("PATH")
        .and_then(|path| std::env::split_paths(&path).find(|dir| dir.join(PROGRAM).is_file()))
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
        assert_eq!(PROGRAM, "stt-typer");
    }

    #[test]
    fn availability_follows_path() {
        // The only test that reads PATH: point it at a private directory.
        let dir = tempfile::tempdir().expect("scratch dir");
        let original = std::env::var_os("PATH");
        std::env::set_var("PATH", dir.path());
        assert!(!is_available());
        let stub = dir.path().join(PROGRAM);
        std::fs::write(&stub, "#!/bin/sh\nexit 0\n").expect("stub");
        assert!(is_available());
        match original {
            Some(path) => std::env::set_var("PATH", path),
            None => std::env::remove_var("PATH"),
        }
    }
}
