//! Cache files shared with the Python version (`~/.cache/stt-typer/`):
//! the last successful transcript and the recording kept for retry when a
//! transcription fails. Same paths, same JSON metadata — pending retries
//! saved by the Python version work with the Rust one and vice versa.

use std::path::PathBuf;

use crate::config::Language;

pub fn cache_dir() -> PathBuf {
    std::env::var("XDG_CACHE_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|_| dirs::home_dir().unwrap_or_default().join(".cache"))
        .join("stt-typer")
}

pub fn last_output_path() -> PathBuf {
    cache_dir().join("last-output.txt")
}

pub fn pending_retry_wav_path() -> PathBuf {
    cache_dir().join("pending-retry.wav")
}

pub fn pending_retry_meta_path() -> PathBuf {
    cache_dir().join("pending-retry.json")
}

pub fn save_last_output(text: &str) {
    let path = last_output_path();
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    if let Err(e) = std::fs::write(&path, text) {
        log::warn!("could not save last output: {e}");
    }
}

/// Keep `wav` (and the language it was recorded in) for a later retry.
/// Port of `save_pending_retry()` (main.py:485).
pub fn save_pending_retry(wav: &std::path::Path, language: Language) -> bool {
    let wav_path = pending_retry_wav_path();
    if let Some(dir) = wav_path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let copy = || -> std::io::Result<()> {
        std::fs::copy(wav, &wav_path)?;
        std::fs::write(
            pending_retry_meta_path(),
            serde_json::json!({ "language": language.code() }).to_string(),
        )
    };
    match copy() {
        Ok(()) => {
            log::info!("Failed recording kept for retry: {}", wav_path.display());
            true
        }
        Err(e) => {
            log::warn!("Could not keep failed recording for retry: {e}");
            false
        }
    }
}

/// Drop the kept recording (after a successful transcription).
pub fn clear_pending_retry() {
    for path in [pending_retry_wav_path(), pending_retry_meta_path()] {
        match std::fs::remove_file(&path) {
            Ok(()) => {}
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => log::warn!("could not remove {}: {e}", path.display()),
        }
    }
}

/// Load the kept recording: the wav path plus the language it was made in.
/// `None` when nothing is kept.
pub fn load_pending_retry() -> Option<(PathBuf, Language)> {
    let wav = pending_retry_wav_path();
    if !wav.exists() {
        return None;
    }
    let language = std::fs::read_to_string(pending_retry_meta_path())
        .ok()
        .and_then(|raw| serde_json::from_str::<serde_json::Value>(&raw).ok())
        .and_then(|v| {
            v["language"].as_str().map(|code| {
                if code == "bn" {
                    Language::Bengali
                } else {
                    Language::English
                }
            })
        })
        .unwrap_or(Language::English);
    Some((wav, language))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Tests in a binary share one process, so the cache location (an
    /// environment variable) does too: hold this for as long as it points at
    /// a scratch directory, so two tests never read each other's.
    static CACHE_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

    /// Point the cache at the temp dir until the returned guard is dropped.
    fn isolate(tmp: &tempfile::TempDir) -> std::sync::MutexGuard<'static, ()> {
        let lock = CACHE_LOCK
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        std::env::set_var("XDG_CACHE_HOME", tmp.path());
        lock
    }

    #[test]
    fn pending_retry_roundtrip() {
        let tmp = tempfile::tempdir().unwrap();
        let _cache = isolate(&tmp);
        let src = tmp.path().join("rec.wav");
        std::fs::write(&src, b"RIFF fake wav bytes").unwrap();

        assert!(load_pending_retry().is_none());
        assert!(save_pending_retry(&src, Language::Bengali));
        let (wav, lang) = load_pending_retry().unwrap();
        assert_eq!(wav, pending_retry_wav_path());
        assert_eq!(lang, Language::Bengali);
        assert!(std::fs::read(&wav).unwrap() == b"RIFF fake wav bytes");

        clear_pending_retry();
        assert!(load_pending_retry().is_none());
    }

    #[test]
    fn last_output_written_and_read() {
        let tmp = tempfile::tempdir().unwrap();
        let _cache = isolate(&tmp);
        save_last_output("hello world");
        assert_eq!(
            std::fs::read_to_string(last_output_path()).unwrap(),
            "hello world"
        );
    }
}
