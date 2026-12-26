//! Transcription provider abstraction and the fallback chain.
//!
//! The chain tries the Kilo Gateway first (`kilo-auto/free`, best-effort),
//! then the Gemini key×model rotation — the reverse-engineered port of
//! `transcribe_audio()` (main.py:879) with the provider boundary made
//! explicit so tests can mock it.

use std::path::Path;
use std::sync::OnceLock;

use crate::gemini::{GeminiBackend, GeminiRotation};
use async_trait::async_trait;

/// Shared HTTP client reused across providers so TLS state and connection
/// pools are not rebuilt per transcription request.
pub fn shared_http_client() -> reqwest::Client {
    static CLIENT: OnceLock<reqwest::Client> = OnceLock::new();
    CLIENT
        .get_or_init(|| {
            reqwest::Client::builder()
                .user_agent("stt-typer-rs")
                .pool_max_idle_per_host(4)
                .build()
                .expect("reqwest client")
        })
        .clone()
}

/// Why one transcription attempt failed. The variants drive rotation:
/// what gets marked failed and whether the chain continues.
#[derive(Debug, thiserror::Error, PartialEq, Eq, Clone)]
pub enum TranscribeError {
    /// Key rejected (invalid/expired). Mark only the key.
    #[error("authentication rejected")]
    Auth,
    /// 429 / quota / forbidden — transient. Mark key and model.
    #[error("rate limited")]
    RateLimited,
    /// Model is retired (404) — lesson from the Python `LAST_USED_MODEL`
    /// 404 deadlock: rotate to the next model, never abort. Mark model only.
    #[error("model not found (retired?)")]
    ModelNotFound,
    /// Model cannot handle this request (e.g. no audio input modality).
    /// Mark model only — the key and request shape are fine.
    #[error("model cannot handle this request")]
    Capability,
    /// 5xx / overloaded / network. Mark key and model.
    #[error("transient server error")]
    Server,
    /// Everything else — do not retry this provider.
    #[error("{0}")]
    Fatal(String),
}

/// Classify an HTTP error response, porting the marker lists from
/// `transcribe_audio()` (main.py:970) and `is_model_capability_error()`
/// (main.py:864).
pub fn classify(status: u16, body: &str) -> TranscribeError {
    let lower = body.to_lowercase();
    let snippet = if body.len() > 120 { &body[..120] } else { body };
    match status {
        401 => return TranscribeError::Auth,
        403 | 429 => return TranscribeError::RateLimited,
        404 => return TranscribeError::ModelNotFound,
        500..=599 => return TranscribeError::Server,
        _ => {}
    }
    if [
        "modality",
        "not enabled for this model",
        "not supported for this model",
    ]
    .iter()
    .any(|m| lower.contains(m))
    {
        return TranscribeError::Capability;
    }
    if [
        "rate limit",
        "quota",
        "overloaded",
        "timeout",
        "resource_exhausted",
    ]
    .iter()
    .any(|m| lower.contains(m))
    {
        return TranscribeError::Server;
    }
    if lower.contains("api key") && (lower.contains("invalid") || lower.contains("not valid")) {
        return TranscribeError::Auth;
    }
    TranscribeError::Fatal(snippet.to_string())
}

/// Anything that can turn a WAV into text.
#[async_trait]
pub trait TranscriptionProvider: Send + Sync {
    fn name(&self) -> &'static str;
    async fn transcribe(&self, wav: &Path, prompt: &str) -> Result<String, TranscribeError>;
}

/// What succeeded, so the session knows which model to persist.
#[derive(Debug)]
pub enum ChainSuccess {
    Groq(String),
    Kilo(String),
    Gemini { text: String, model: String },
}

/// Chain exhausted: everything failed. `attempts` is the log for the tray
/// detail field and /tmp/stt_typer.log.
#[derive(Debug)]
pub struct ChainFailure {
    pub message: String,
    pub attempts: Vec<String>,
}

impl std::fmt::Display for ChainFailure {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{} ({})", self.message, self.attempts.join("; "))
    }
}

/// Run the full transcription chain over `wav`.
///
/// Kilo (when given) is tried once — it is a free best-effort tier, so any
/// error simply moves the chain on. Gemini then rotates keys×models like
/// `transcribe_audio()`: retryable errors fail both, capability/404 errors
/// fail only the model, auth fails only the key; failed sets reset when
/// exhausted, allowing up to two full rotations.
pub async fn transcribe_with_chain(
    groq: Option<&dyn TranscriptionProvider>,
    kilo: Option<&dyn TranscriptionProvider>,
    gemini: &mut GeminiRotation,
    gemini_backend: &dyn GeminiBackend,
    wav: &Path,
    prompt: &str,
) -> Result<ChainSuccess, ChainFailure> {
    transcribe_with_chain_progress(groq, kilo, gemini, gemini_backend, wav, prompt, None).await
}

pub type ProgressCallback<'a> = &'a (dyn Fn(&str) + Send + Sync);

pub async fn transcribe_with_chain_progress(
    groq: Option<&dyn TranscriptionProvider>,
    kilo: Option<&dyn TranscriptionProvider>,
    gemini: &mut GeminiRotation,
    gemini_backend: &dyn GeminiBackend,
    wav: &Path,
    prompt: &str,
    on_progress: Option<ProgressCallback<'_>>,
) -> Result<ChainSuccess, ChainFailure> {
    let mut attempts: Vec<String> = Vec::new();
    let emit = |msg: &str| {
        if let Some(cb) = on_progress {
            cb(msg);
        }
    };

    if let Some(groq) = groq {
        log::info!("chain: trying {} first", groq.name());
        emit("Trying Groq Whisper…");
        match groq.transcribe(wav, prompt).await {
            Ok(text) if !text.trim().is_empty() => {
                log::info!("chain: {} transcribed", groq.name());
                return Ok(ChainSuccess::Groq(text));
            }
            Ok(_) => attempts.push("groq: empty response".into()),
            Err(e) => {
                attempts.push(format!("groq: {e}"));
                emit(&format!("Groq: {e}, switching…"));
            }
        }
        log::info!("chain: {} failed, continuing chain", groq.name());
    }

    if let Some(kilo) = kilo {
        log::info!("chain: trying {}", kilo.name());
        emit("Trying Kilo Code…");
        match kilo.transcribe(wav, prompt).await {
            Ok(text) if !text.trim().is_empty() => {
                log::info!("chain: {} transcribed", kilo.name());
                return Ok(ChainSuccess::Kilo(text));
            }
            Ok(_) => attempts.push("kilo: empty response".into()),
            Err(e) => {
                attempts.push(format!("kilo: {e}"));
                emit("Kilo failed, switching to Gemini…");
            }
        }
        log::info!("chain: {} failed, falling back to Gemini", kilo.name());
    }

    let keys: Vec<String> = gemini.keys().to_vec();
    let models: Vec<String> = gemini.models().to_vec();
    let mut bad_keys = std::collections::HashSet::<String>::new();
    let mut attempt_count = 0usize;

    for model in &models {
        let mut model_invalid = false;
        for (key_idx, key) in keys.iter().enumerate() {
            if bad_keys.contains(key) {
                continue;
            }
            attempt_count += 1;
            log::info!(
                "chain: attempt {attempt_count} with model '{model}' (key {}/{})",
                key_idx + 1,
                keys.len()
            );
            emit(&format!(
                "Trying {model} (key {}/{})…",
                key_idx + 1,
                keys.len()
            ));
            match gemini_backend.call(key, model, wav, prompt).await {
                Ok(text) if !text.trim().is_empty() => {
                    gemini.mark_success(key, model);
                    return Ok(ChainSuccess::Gemini {
                        text,
                        model: model.clone(),
                    });
                }
                Ok(_) => {
                    attempts.push(format!("{model}: no transcription received"));
                    return Err(ChainFailure {
                        message: "No transcription received".into(),
                        attempts,
                    });
                }
                Err(e) => {
                    log::warn!("chain: {model} (key {}) failed: {e}", key_idx + 1);
                    attempts.push(format!("{model}: {e}"));
                    match e {
                        TranscribeError::RateLimited | TranscribeError::Server => {
                            let has_more_keys = keys
                                .iter()
                                .skip(key_idx + 1)
                                .any(|k| !bad_keys.contains(k));
                            if has_more_keys {
                                emit(&format!(
                                    "Rate limited on {model}, trying key {}/{}…",
                                    key_idx + 2,
                                    keys.len()
                                ));
                            } else {
                                emit(&format!(
                                    "All keys exhausted for {model}, switching model…"
                                ));
                            }
                            tokio::time::sleep(std::time::Duration::from_millis(150)).await;
                        }
                        TranscribeError::ModelNotFound | TranscribeError::Capability => {
                            emit(&format!("Switching from {model}…"));
                            gemini.mark_model_failed(model);
                            model_invalid = true;
                            break;
                        }
                        TranscribeError::Auth => {
                            emit(&format!(
                                "Key {} rejected, switching key…",
                                key_idx + 1
                            ));
                            bad_keys.insert(key.clone());
                            gemini.mark_key_failed(key);
                        }
                        TranscribeError::Fatal(m) => {
                            return Err(ChainFailure {
                                message: format!("API error: {m}"),
                                attempts,
                            });
                        }
                    }
                }
            }
        }
        if !model_invalid && bad_keys.len() >= keys.len() {
            break;
        }
    }

    let remaining_keys = keys.len().saturating_sub(bad_keys.len());
    Err(ChainFailure {
        message: format!(
            "transcription failed after {attempt_count} attempt(s); remaining: {remaining_keys} key(s), {} model(s)",
            gemini.remaining_models()
        ),
        attempts,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gemini::GeminiRotation;
    use async_trait::async_trait;
    use std::path::PathBuf;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::sync::Mutex;

    #[test]
    fn auth_errors() {
        assert_eq!(classify(401, "bad"), TranscribeError::Auth);
        assert_eq!(
            classify(400, "API key not valid. Please pass a valid API key."),
            TranscribeError::Auth
        );
    }

    #[test]
    fn rate_limit_errors() {
        assert_eq!(classify(429, "quota"), TranscribeError::RateLimited);
        assert_eq!(classify(403, "forbidden"), TranscribeError::RateLimited);
        assert_eq!(
            classify(400, "RESOURCE_EXHAUSTED quota exceeded"),
            TranscribeError::Server
        );
    }

    #[test]
    fn retired_model_404_rotates_instead_of_aborting() {
        // The gemini-2.5-pro lesson: 404 = rotate, not abort.
        assert_eq!(
            classify(404, "model not found"),
            TranscribeError::ModelNotFound
        );
    }

    #[test]
    fn capability_errors_mark_model_only() {
        for body in [
            "Input modality is not enabled for this model",
            "audio modality not supported",
        ] {
            assert_eq!(classify(400, body), TranscribeError::Capability);
        }
    }

    #[test]
    fn server_errors() {
        assert_eq!(classify(500, "internal"), TranscribeError::Server);
        assert_eq!(classify(503, "overloaded"), TranscribeError::Server);
        assert_eq!(classify(529, "overloaded"), TranscribeError::Server);
    }

    #[test]
    fn unknown_errors_are_fatal() {
        assert_eq!(
            classify(400, "request body is malformed"),
            TranscribeError::Fatal("request body is malformed".into())
        );
    }

    // ---------------------------------------------------- chain (mocked)

    struct MockKilo {
        result: Option<Result<String, TranscribeError>>,
        calls: AtomicUsize,
    }

    #[async_trait]
    impl TranscriptionProvider for MockKilo {
        fn name(&self) -> &'static str {
            "mock-kilo"
        }
        async fn transcribe(&self, _wav: &Path, _prompt: &str) -> Result<String, TranscribeError> {
            self.calls.fetch_add(1, Ordering::SeqCst);
            match &self.result {
                Some(Ok(text)) => Ok(text.clone()),
                Some(Err(e)) => Err(e.clone()),
                None => Err(TranscribeError::Fatal("mock not configured".into())),
            }
        }
    }

    /// GeminiBackend mock: pops scripted outcomes; the default result is
    /// success so queues only need the failing prefix.
    struct MockGemini {
        queue: Mutex<Vec<TranscribeError>>,
        calls: AtomicUsize,
    }

    #[async_trait]
    impl crate::gemini::GeminiBackend for MockGemini {
        async fn call(
            &self,
            _key: &str,
            _model: &str,
            _wav: &Path,
            _prompt: &str,
        ) -> Result<String, TranscribeError> {
            self.calls.fetch_add(1, Ordering::SeqCst);
            let mut queue = self.queue.lock().unwrap();
            if let Some(err) = queue.pop() {
                return Err(err);
            }
            Ok(format!("gemini-text-{}", self.calls.load(Ordering::SeqCst)))
        }
    }

    fn dummy_wav() -> PathBuf {
        PathBuf::from("/tmp/does-not-matter-mocks-never-read-it.wav")
    }

    fn rotation() -> GeminiRotation {
        GeminiRotation::new(
            vec!["k1".into(), "k2".into()],
            vec!["m1".into(), "m2".into()],
            None,
        )
    }

    #[tokio::test]
    async fn kilo_success_skips_gemini_entirely() {
        let kilo = MockKilo {
            result: Some(Ok("kilo transcription".into())),
            calls: AtomicUsize::new(0),
        };
        let gemini = MockGemini {
            queue: Mutex::new(vec![]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, Some(&kilo), &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        assert!(matches!(out, ChainSuccess::Kilo(ref t) if t == "kilo transcription"));
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 0);
    }

    #[tokio::test]
    async fn groq_success_skips_kilo_and_gemini() {
        let groq = MockKilo {
            result: Some(Ok("groq transcription".into())),
            calls: AtomicUsize::new(0),
        };
        let kilo = MockKilo {
            result: Some(Ok("kilo transcription".into())),
            calls: AtomicUsize::new(0),
        };
        let gemini = MockGemini {
            queue: Mutex::new(vec![]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(
            Some(&groq),
            Some(&kilo),
            &mut rot,
            &gemini,
            &dummy_wav(),
            "prompt",
        )
        .await
        .unwrap();
        assert!(matches!(out, ChainSuccess::Groq(ref t) if t == "groq transcription"));
        assert_eq!(kilo.calls.load(Ordering::SeqCst), 0);
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 0);
    }

    #[tokio::test]
    async fn kilo_failure_falls_back_to_gemini() {
        let kilo = MockKilo {
            result: Some(Err(TranscribeError::Auth)), // keyless 401 — expected
            calls: AtomicUsize::new(0),
        };
        let gemini = MockGemini {
            queue: Mutex::new(vec![]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, Some(&kilo), &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        match out {
            ChainSuccess::Gemini { text, model } => {
                assert!(text.starts_with("gemini-text"));
                assert_eq!(model, "m1");
            }
            other => panic!("expected Gemini success, got {other:?}"),
        }
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 1);
    }

    #[tokio::test]
    async fn no_kilo_goes_straight_to_gemini() {
        let gemini = MockGemini {
            queue: Mutex::new(vec![]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, None, &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        assert!(matches!(out, ChainSuccess::Gemini { .. }));
    }

    #[tokio::test]
    async fn capability_error_rotates_model_not_key() {
        // m1 rejects audio (capability), m2 works.
        let gemini = MockGemini {
            queue: Mutex::new(vec![TranscribeError::Capability]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, None, &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        match out {
            ChainSuccess::Gemini { model, .. } => assert_eq!(model, "m2"),
            other => panic!("expected Gemini success, got {other:?}"),
        }
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 2);
        // The key survived — capability failures never mark keys.
        assert_eq!(rot.remaining_keys(), 2);
    }

    #[tokio::test]
    async fn retired_model_404_rotates_to_next_model() {
        let gemini = MockGemini {
            queue: Mutex::new(vec![TranscribeError::ModelNotFound]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, None, &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        match out {
            ChainSuccess::Gemini { model, .. } => assert_eq!(model, "m2"),
            other => panic!("expected Gemini success, got {other:?}"),
        }
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 2);
    }

    #[tokio::test]
    async fn rate_limit_tries_all_keys_for_same_model_before_next_model() {
        struct RecordingMock {
            seen: Mutex<Vec<(String, String)>>,
            fail_count: usize,
        }
        #[async_trait]
        impl GeminiBackend for RecordingMock {
            async fn call(
                &self,
                key: &str,
                model: &str,
                _wav: &Path,
                _prompt: &str,
            ) -> Result<String, TranscribeError> {
                let mut seen = self.seen.lock().unwrap();
                seen.push((key.to_string(), model.to_string()));
                if seen.len() <= self.fail_count {
                    Err(TranscribeError::RateLimited)
                } else {
                    Ok("ok".into())
                }
            }
        }

        let mock = RecordingMock {
            seen: Mutex::new(Vec::new()),
            fail_count: 2,
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, None, &mut rot, &mock, &dummy_wav(), "prompt")
            .await
            .unwrap();
        assert!(matches!(out, ChainSuccess::Gemini { model, .. } if model == "m2"));
        let seen = mock.seen.lock().unwrap();
        assert_eq!(
            *seen,
            vec![
                ("k1".into(), "m1".into()),
                ("k2".into(), "m1".into()),
                ("k1".into(), "m2".into()),
            ]
        );
    }

    #[tokio::test]
    async fn exhausted_chain_reports_failure_with_attempt_log() {
        // 2 keys × 2 models = 4 attempts (all keys for m1, then all keys for m2).
        let gemini = MockGemini {
            queue: Mutex::new(std::iter::repeat_n(TranscribeError::RateLimited, 16).collect()),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let failure = transcribe_with_chain(None, None, &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap_err();
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 4);
        assert_eq!(failure.attempts.len(), 4);
        assert!(failure.message.contains("failed after 4"));
    }

    #[tokio::test]
    async fn auth_failure_rotates_key() {
        // First key is dead (auth), second works.
        let gemini = MockGemini {
            queue: Mutex::new(vec![TranscribeError::Auth]),
            calls: AtomicUsize::new(0),
        };
        let mut rot = rotation();
        let out = transcribe_with_chain(None, None, &mut rot, &gemini, &dummy_wav(), "prompt")
            .await
            .unwrap();
        assert!(matches!(out, ChainSuccess::Gemini { .. }));
        assert_eq!(gemini.calls.load(Ordering::SeqCst), 2);
        // Exactly one key was marked failed; the model survived.
        assert_eq!(rot.remaining_keys(), 1);
        assert_eq!(rot.remaining_models(), 2);
    }
}
