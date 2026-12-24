//! Where the tray keeps its log file. The tray normally runs without a
//! terminal, so errors go here.

use std::fs::{self, OpenOptions};
use std::path::PathBuf;

use env_logger::Env;

/// A bigger log is started over when the tray launches.
const MAX_LOG_BYTES: u64 = 2_000_000;

pub fn log_path() -> PathBuf {
    cache_dir().join("tray.log")
}

fn cache_dir() -> PathBuf {
    dirs::cache_dir()
        .unwrap_or_else(std::env::temp_dir)
        .join("stt-typer")
}

/// Start logging to the cache directory and return the log's path.
pub fn init() -> Result<PathBuf, String> {
    let dir = cache_dir();
    fs::create_dir_all(&dir).map_err(|error| format!("{}: {error}", dir.display()))?;
    let path = log_path();
    if fs::metadata(&path)
        .map(|meta| meta.len() > MAX_LOG_BYTES)
        .unwrap_or(false)
    {
        let _ = fs::remove_file(&path);
    }
    let file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .map_err(|error| format!("{}: {error}", path.display()))?;
    env_logger::Builder::from_env(Env::default().default_filter_or("info"))
        .target(env_logger::Target::Pipe(Box::new(file)))
        .format_timestamp_secs()
        .init();
    Ok(path)
}
