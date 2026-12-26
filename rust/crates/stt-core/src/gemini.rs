//! Gemini REST transcription + the key×model rotation state machine.
//!
//! There is no official Rust SDK for the Gemini API, so this talks to
//! `v1beta` REST directly — mirroring the Python behavior: audio is sent
//! inline (base64, < 15 MB) to keep latency low; larger recordings go via
//! the Files API (port of `_audio_content`, main.py:844).
//!
//! The rotation itself is a pure, mockable state machine (port of
//! `APIKeyManager` + `ModelManager`, main.py:85-277) so the chain runner
//! can be unit-tested without network access.

use std::collections::HashSet;
use std::path::Path;

use crate::provider::TranscribeError;
use async_trait::async_trait;
use base64::Engine;
use rand::seq::SliceRandom;
use serde_json::{json, Value};

/// Above this size (bytes) the audio goes via the Files API — inline
/// requests must stay well under the 20 MB request limit.
pub const INLINE_AUDIO_LIMIT: usize = 15 * 1024 * 1024;

const API_ROOT: &str = "https://generativelanguage.googleapis.com/v1beta";
const UPLOAD_ROOT: &str = "https://generativelanguage.googleapis.com/upload/v1beta";

/// Sequential model × random key rotation. Pure state; no I/O.
pub struct GeminiRotation {
    keys: Vec<String>,
    failed_keys: HashSet<String>,
    models: Vec<String>,
    failed_models: HashSet<String>,
    current_model: Option<String>,
}

impl GeminiRotation {
    pub fn new(keys: Vec<String>, models: Vec<String>, last_used: Option<String>) -> Self {
        let current_model = last_used.filter(|m| models.iter().any(|x| x == m));
        GeminiRotation {
            keys,
            failed_keys: HashSet::new(),
            models,
            failed_models: HashSet::new(),
            current_model,
        }
    }

    pub fn keys(&self) -> &[String] {
        &self.keys
    }

    pub fn models(&self) -> &[String] {
        &self.models
    }

    pub fn remaining_keys(&self) -> usize {
        self.keys
            .iter()
            .filter(|k| !self.failed_keys.contains(*k))
            .count()
    }

    pub fn remaining_models(&self) -> usize {
        self.models
            .iter()
            .filter(|m| !self.failed_models.contains(*m))
            .count()
    }

    pub fn total_combinations(&self) -> usize {
        self.remaining_keys() * self.remaining_models()
    }

    pub fn current_model(&self) -> Option<&str> {
        self.current_model.as_deref()
    }

    /// Next (key, model) pair — random key for load balancing, sequential
    /// model rotation resuming at `last_used`. Port of `get_next_model()`
    /// (main.py:132) + `APIKeyManager::get_key()` (main.py:244).
    pub fn next_attempt(&mut self) -> Option<(String, String)> {
        if self.keys.is_empty() || self.models.is_empty() {
            return None;
        }
        if self.remaining_keys() == 0 {
            log::warn!("All API keys failed recently, resetting failed status");
            self.failed_keys.clear();
        }
        if self.remaining_models() == 0 {
            log::warn!("All models failed recently, resetting failed status");
            self.failed_models.clear();
        }

        let available_models: Vec<&String> = self
            .models
            .iter()
            .filter(|m| !self.failed_models.contains(*m))
            .collect();
        let model = match &self.current_model {
            Some(current) if available_models.iter().any(|m| m.as_str() == current) => {
                let idx = available_models
                    .iter()
                    .position(|m| m.as_str() == current)
                    .unwrap();
                available_models[(idx + 1) % available_models.len()].clone()
            }
            _ => available_models[0].clone(),
        };
        self.current_model = Some(model.clone());

        let available_keys: Vec<&String> = self
            .keys
            .iter()
            .filter(|k| !self.failed_keys.contains(*k))
            .collect();
        // Key choice is plain load balancing (like Python's random.choice),
        // not cryptographic material — no secrets derive from it.
        let key = available_keys
            .choose(&mut rand::thread_rng())
            .expect("available_keys non-empty — reset above guarantees one")
            .to_string();

        Some((key.clone(), model))
    }

    pub fn mark_success(&mut self, key: &str, model: &str) {
        self.failed_keys.remove(key);
        self.failed_models.remove(model);
    }

    /// Rate-limited / server error: both sides of the pair are suspect.
    pub fn mark_key_and_model_failed(&mut self, key: &str, model: &str) {
        self.failed_keys.insert(key.to_string());
        self.failed_models.insert(model.to_string());
    }

    /// Capability / retired model: the key is fine.
    pub fn mark_model_failed(&mut self, model: &str) {
        self.failed_models.insert(model.to_string());
    }

    /// Bad key: the model is fine.
    pub fn mark_key_failed(&mut self, key: &str) {
        self.failed_keys.insert(key.to_string());
    }
}

/// One Gemini `generateContent` call — mockable boundary used by the chain.
#[async_trait]
pub trait GeminiBackend: Send + Sync {
    async fn call(
        &self,
        key: &str,
        model: &str,
        wav: &Path,
        prompt: &str,
    ) -> Result<String, TranscribeError>;
}

/// Production backend: real HTTP against the Gemini REST API.
pub struct GeminiHttp {
    pub client: reqwest::Client,
}

impl GeminiHttp {
    pub fn new() -> Self {
        GeminiHttp {
            client: reqwest::Client::builder()
                .user_agent("stt-typer-rs")
                .build()
                .expect("reqwest client"),
        }
    }
}

impl Default for GeminiHttp {
    fn default() -> Self {
        Self::new()
    }
}

fn network_err(e: reqwest::Error) -> TranscribeError {
    if e.is_timeout() {
        TranscribeError::Server
    } else {
        TranscribeError::Fatal(format!("network error: {e}"))
    }
}

#[async_trait]
impl GeminiBackend for GeminiHttp {
    async fn call(
        &self,
        key: &str,
        model: &str,
        wav: &Path,
        prompt: &str,
    ) -> Result<String, TranscribeError> {
        let bytes = std::fs::read(wav)
            .map_err(|e| TranscribeError::Fatal(format!("cannot read audio file: {e}")))?;

        let audio_part = if bytes.len() <= INLINE_AUDIO_LIMIT {
            log::info!(
                "Sending audio inline ({} KiB) - skipping upload",
                bytes.len() / 1024
            );
            json!({
                "inline_data": {
                    "mime_type": "audio/wav",
                    "data": base64::engine::general_purpose::STANDARD.encode(&bytes),
                }
            })
        } else {
            log::info!("Audio too large for inline transport, using Files API upload");
            let uri = upload_file(&self.client, key, &bytes).await?;
            json!({
                "file_data": {
                    "mime_type": "audio/wav",
                    "file_uri": uri,
                }
            })
        };

        let body = json!({
            "contents": [
                { "parts": [ { "text": prompt } ] },
                { "parts": [ audio_part ] },
            ]
        });
        let url = format!("{API_ROOT}/models/{model}:generateContent");
        let response = self
            .client
            .post(&url)
            .header("x-goog-api-key", key)
            .json(&body)
            .send()
            .await
            .map_err(network_err)?;

        let status = response.status().as_u16();
        let text = response
            .text()
            .await
            .map_err(|e| TranscribeError::Fatal(format!("reading response: {e}")))?;
        if status != 200 {
            return Err(crate::provider::classify(status, &text));
        }
        let value: Value = serde_json::from_str(&text)
            .map_err(|e| TranscribeError::Fatal(format!("invalid JSON response: {e}")))?;
        extract_text(&value)
    }
}

/// Files API resumable upload (only used for recordings > 15 MB):
/// `start` → fetch the session URL → `upload, finalize` in one request.
async fn upload_file(
    client: &reqwest::Client,
    key: &str,
    bytes: &[u8],
) -> Result<String, TranscribeError> {
    let start = client
        .post(format!("{UPLOAD_ROOT}/files"))
        .header("x-goog-api-key", key)
        .header("X-Goog-Upload-Protocol", "resumable")
        .header("X-Goog-Upload-Command", "start")
        .header(
            "X-Goog-Upload-Header-Content-Length",
            bytes.len().to_string(),
        )
        .header("X-Goog-Upload-Header-Content-Type", "audio/wav")
        .json(&json!({ "file": { "display_name": "stt-typer-recording" } }))
        .send()
        .await
        .map_err(network_err)?;
    let status = start.status().as_u16();
    if status != 200 {
        let body = start.text().await.unwrap_or_default();
        return Err(crate::provider::classify(status, &body));
    }
    let upload_url = start
        .headers()
        .get("X-Goog-Upload-URL")
        .and_then(|v| v.to_str().ok())
        .ok_or_else(|| TranscribeError::Fatal("no upload URL in Files API response".into()))?
        .to_string();

    let upload = client
        .post(&upload_url)
        .header("x-goog-api-key", key)
        .header("X-Goog-Upload-Command", "upload, finalize")
        .header("X-Goog-Upload-Offset", "0")
        .header("Content-Length", bytes.len().to_string())
        .header("Content-Type", "audio/wav")
        .body(bytes.to_vec())
        .send()
        .await
        .map_err(network_err)?;
    let status = upload.status().as_u16();
    let body = upload.text().await.unwrap_or_default();
    if status != 200 {
        return Err(crate::provider::classify(status, &body));
    }
    let value: Value = serde_json::from_str(&body)
        .map_err(|e| TranscribeError::Fatal(format!("invalid upload response: {e}")))?;
    value["file"]["uri"]
        .as_str()
        .map(str::to_string)
        .ok_or_else(|| TranscribeError::Fatal("no file URI in upload response".into()))
}

/// Pull the transcript out of a `generateContent` response.
pub fn extract_text(value: &Value) -> Result<String, TranscribeError> {
    if let Some(blocked) = value["promptFeedback"]["blockReason"].as_str() {
        return Err(TranscribeError::Fatal(format!("blocked: {blocked}")));
    }
    let Some(parts) = value["candidates"][0]["content"]["parts"].as_array() else {
        return Err(TranscribeError::Fatal("no transcription received".into()));
    };
    let text: String = parts
        .iter()
        .filter_map(|p| p["text"].as_str())
        .collect::<Vec<_>>()
        .join("");
    if text.trim().is_empty() {
        return Err(TranscribeError::Fatal("no transcription received".into()));
    }
    Ok(text)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rotation() -> GeminiRotation {
        GeminiRotation::new(
            vec!["k1".into(), "k2".into()],
            vec!["m1".into(), "m2".into(), "m3".into()],
            None,
        )
    }

    #[test]
    fn rotation_is_sequential_over_models() {
        let mut r = rotation();
        let (_, m1) = r.next_attempt().unwrap();
        let (_, m2) = r.next_attempt().unwrap();
        let (_, m3) = r.next_attempt().unwrap();
        assert_eq!((m1.as_str(), m2.as_str(), m3.as_str()), ("m1", "m2", "m3"));
        // wraps around
        let (_, m1) = r.next_attempt().unwrap();
        assert_eq!(m1, "m1");
    }

    #[test]
    fn rotation_resumes_from_last_used() {
        let mut r = GeminiRotation::new(
            vec!["k1".into()],
            vec!["m1".into(), "m2".into()],
            Some("m2".into()),
        );
        let (_, m) = r.next_attempt().unwrap();
        assert_eq!(m, "m1"); // next after m2 wraps to m1
        let (_, m) = r.next_attempt().unwrap();
        assert_eq!(m, "m2");
    }

    #[test]
    fn last_used_outside_model_list_is_ignored() {
        // The .env LAST_USED_MODEL pin gotcha: a dead pinned model must not
        // wedge the rotation.
        let mut r = GeminiRotation::new(
            vec!["k1".into()],
            vec!["m1".into()],
            Some("gemini-2.5-pro".into()),
        );
        assert_eq!(r.next_attempt().unwrap().1, "m1");
    }

    #[test]
    fn failed_models_are_skipped() {
        let mut r = rotation();
        let (_, m1) = r.next_attempt().unwrap();
        r.mark_model_failed(&m1);
        let (_, m2) = r.next_attempt().unwrap();
        assert_eq!(m2, "m2");
        assert_eq!(r.remaining_models(), 2);
    }

    #[test]
    fn all_failed_resets_and_tries_again() {
        let mut r = rotation();
        r.mark_model_failed("m1");
        r.mark_model_failed("m2");
        r.mark_model_failed("m3");
        assert_eq!(r.remaining_models(), 0);
        assert!(r.next_attempt().is_some()); // reset happened
    }

    #[test]
    fn failed_keys_are_excluded_until_reset() {
        let mut r = rotation();
        r.mark_key_failed("k1");
        assert_eq!(r.remaining_keys(), 1);
        for _ in 0..10 {
            let (key, _) = r.next_attempt().unwrap();
            assert_eq!(key, "k2");
        }
    }

    #[test]
    fn success_clears_failed_marks() {
        let mut r = rotation();
        r.mark_key_and_model_failed("k1", "m1");
        r.mark_success("k1", "m1");
        assert_eq!(r.remaining_keys(), 2);
        assert_eq!(r.remaining_models(), 3);
    }

    #[test]
    fn extract_text_joins_parts() {
        let v = serde_json::json!({
            "candidates": [{ "content": { "parts": [
                { "text": "Hello" }, { "text": " world." }
            ]}}]
        });
        assert_eq!(extract_text(&v).unwrap(), "Hello world.");
    }

    #[test]
    fn extract_text_rejects_empty_and_missing() {
        let empty = serde_json::json!({
            "candidates": [{ "content": { "parts": [{ "text": "  " }] } }]
        });
        assert!(extract_text(&empty).is_err());
        let missing = serde_json::json!({});
        assert!(extract_text(&missing).is_err());
    }

    #[test]
    fn extract_text_reports_blocking() {
        let v = serde_json::json!({ "promptFeedback": { "blockReason": "SAFETY" } });
        match extract_text(&v) {
            Err(TranscribeError::Fatal(m)) => assert!(m.contains("SAFETY")),
            other => panic!("expected Fatal, got {other:?}"),
        }
    }

    #[test]
    fn no_keys_no_attempts() {
        let mut r = GeminiRotation::new(vec![], vec!["m1".into()], None);
        assert!(r.next_attempt().is_none());
    }
}
