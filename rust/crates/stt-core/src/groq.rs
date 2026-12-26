//! Groq Speech-to-Text provider — OpenAI-compatible `/audio/transcriptions`
//! and `/audio/translations` endpoints using Whisper models.
//!
//! - Transcriptions: spoken content → text in same language
//! - Translations: spoken content → text in English (translation mode)

use std::path::Path;

use async_trait::async_trait;
use serde_json::Value;

use crate::config::GroqConfig;
use crate::provider::{TranscribeError, TranscriptionProvider};

/// Whisper's `prompt` parameter has a 224-token limit; keep hints concise.
const MAX_WHISPER_PROMPT_CHARS: usize = 400;

/// Model required for Groq's `/audio/translations` endpoint
/// (`whisper-large-v3-turbo` does not support translations).
const GROQ_TRANSLATION_MODEL: &str = "whisper-large-v3";

pub struct GroqProvider {
    pub client: reqwest::Client,
    pub cfg: GroqConfig,
    pub language: Option<String>,
    pub custom_instructions: Option<String>,
    /// Kept for API compatibility; Groq's `/audio/translations` does not accept `language`.
    pub source_language: Option<String>,
}

impl GroqProvider {
    pub fn new(cfg: GroqConfig) -> Self {
        GroqProvider {
            client: crate::provider::shared_http_client(),
            cfg,
            language: None,
            custom_instructions: None,
            source_language: None,
        }
    }

    pub fn with_language_and_instructions(
        mut self,
        language: Option<&str>,
        custom_instructions: Option<&str>,
    ) -> Self {
        self.language = language.map(str::to_string);
        self.custom_instructions = custom_instructions.map(str::to_string);
        self
    }

    pub fn with_source_language(mut self, source_language: Option<&str>) -> Self {
        self.source_language = source_language.map(str::to_string);
        self
    }

    /// True when we should call `/audio/translations` (translates any spoken
    /// language, e.g. Bangla, into English). Only used when English is selected.
    fn use_translation_endpoint(&self) -> bool {
        self.cfg.translation_mode && self.language.as_deref() == Some("en")
    }

    fn effective_model(&self) -> &str {
        if self.use_translation_endpoint() && self.cfg.model.trim() == "whisper-large-v3-turbo" {
            GROQ_TRANSLATION_MODEL
        } else {
            &self.cfg.model
        }
    }

    fn endpoint(&self) -> String {
        if self.use_translation_endpoint() {
            format!("{}/audio/translations", self.cfg.base_url.trim_end_matches('/'))
        } else {
            format!("{}/audio/transcriptions", self.cfg.base_url.trim_end_matches('/'))
        }
    }
}

#[async_trait]
impl TranscriptionProvider for GroqProvider {
    fn name(&self) -> &'static str {
        "groq/whisper"
    }

    async fn transcribe(&self, wav: &Path, _prompt: &str) -> Result<String, TranscribeError> {
        let keys = self.cfg.effective_keys();
        if keys.is_empty() {
            return Err(TranscribeError::Auth);
        }

        let bytes = std::fs::read(wav)
            .map_err(|e| TranscribeError::Fatal(format!("cannot read audio file: {e}")))?;

        let boundary = format!(
            "----stt-typer-groq-{:x}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0)
        );
        let whisper_prompt = self
            .custom_instructions
            .as_deref()
            .map(str::trim)
            .filter(|p| !p.is_empty())
            .map(|p| p.chars().take(MAX_WHISPER_PROMPT_CHARS).collect::<String>());
        let translating = self.use_translation_endpoint();
        let body = build_multipart_body(
            &boundary,
            self.effective_model(),
            if translating { None } else { self.language.as_deref() },
            whisper_prompt.as_deref().unwrap_or(""),
            None,
            &bytes,
        );
        let endpoint = self.endpoint();
        let content_type = format!("multipart/form-data; boundary={boundary}");

        let mut last_err = TranscribeError::Auth;
        for (idx, key) in keys.iter().enumerate() {
            let response = match self
                .client
                .post(&endpoint)
                .timeout(std::time::Duration::from_secs(60))
                .bearer_auth(key)
                .header(reqwest::header::CONTENT_TYPE, &content_type)
                .body(body.clone())
                .send()
                .await
            {
                Ok(resp) => resp,
                Err(e) => {
                    if e.is_timeout() {
                        last_err = TranscribeError::Server;
                        if idx + 1 < keys.len() {
                            log::warn!(
                                "Groq key #{} timed out; rotating to next key",
                                idx + 1
                            );
                            continue;
                        }
                        return Err(last_err);
                    }
                    return Err(TranscribeError::Fatal(format!("network error: {e}")));
                }
            };

            let status = response.status().as_u16();
            let text = response
                .text()
                .await
                .map_err(|e| TranscribeError::Fatal(format!("reading response: {e}")))?;
            if status == 200 {
                let value: Value = serde_json::from_str(&text)
                    .map_err(|e| TranscribeError::Fatal(format!("invalid JSON response: {e}")))?;
                return extract_text(&value);
            }

            let err = crate::provider::classify(status, &text);
            let should_rotate = matches!(
                err,
                TranscribeError::Auth | TranscribeError::RateLimited | TranscribeError::Server
            );
            last_err = err;
            if should_rotate && idx + 1 < keys.len() {
                log::warn!(
                    "Groq key #{} failed (HTTP {status}); rotating to next key",
                    idx + 1
                );
                continue;
            }
            return Err(last_err);
        }

        Err(last_err)
    }
}

/// Build a `multipart/form-data` payload for `/audio/transcriptions` or `/audio/translations`.
pub fn build_multipart_body(
    boundary: &str,
    model: &str,
    language: Option<&str>,    // Destination language for transcription mode
    prompt: &str,
    source_language: Option<&str>, // Source language for translation mode
    wav_bytes: &[u8],
) -> Vec<u8> {
    let mut body = Vec::with_capacity(wav_bytes.len() + 512);

    fn push_field(body: &mut Vec<u8>, boundary: &str, name: &str, value: &str) {
        body.extend_from_slice(format!("--{boundary}\r\n").as_bytes());
        body.extend_from_slice(
            format!("Content-Disposition: form-data; name=\"{name}\"\r\n\r\n").as_bytes(),
        );
        body.extend_from_slice(value.as_bytes());
        body.extend_from_slice(b"\r\n");
    }

    push_field(&mut body, boundary, "model", model);
    push_field(&mut body, boundary, "response_format", "json");

    // Transcription mode: pass destination language
    if let Some(lang) = language.map(str::trim).filter(|l| !l.is_empty()) {
        push_field(&mut body, boundary, "language", lang);
    }

    // Translation mode: pass source language (e.g., "bn" for Bengali)
    if let Some(src_lang) = source_language.map(str::trim).filter(|l| !l.is_empty()) {
        push_field(&mut body, boundary, "language", src_lang);
    }

    if !prompt.trim().is_empty() {
        push_field(&mut body, boundary, "prompt", prompt.trim());
    }

    body.extend_from_slice(format!("--{boundary}\r\n").as_bytes());
    body.extend_from_slice(
        b"Content-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\n",
    );
    body.extend_from_slice(b"Content-Type: audio/wav\r\n\r\n");
    body.extend_from_slice(wav_bytes);
    body.extend_from_slice(format!("\r\n--{boundary}--\r\n").as_bytes());
    body
}

/// Pull the transcript out of a Groq `/audio/transcriptions` JSON response.
pub fn extract_text(value: &Value) -> Result<String, TranscribeError> {
    let text = value["text"].as_str().unwrap_or("");
    if text.trim().is_empty() {
        return Err(TranscribeError::Fatal("no transcription received".into()));
    }
    Ok(text.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn extracts_text_field_from_groq_json() {
        let out = extract_text(&json!({ "text": "Hello from Groq" })).unwrap();
        assert_eq!(out, "Hello from Groq");
        assert!(extract_text(&json!({ "text": "   " })).is_err());
    }

    #[test]
    fn multipart_body_contains_model_language_format_and_wav_bytes() {
        let body = build_multipart_body(
            "BOUND",
            "whisper-large-v3-turbo",
            Some("en"),
            "Keep punctuation",
            None,  // source_language
            b"RIFFDATA",
        );
        let text = String::from_utf8_lossy(&body);
        assert!(text.contains("--BOUND\r\n"));
        assert!(text.contains("name=\"model\"\r\n\r\nwhisper-large-v3-turbo"));
        assert!(text.contains("name=\"response_format\"\r\n\r\njson"));
        assert!(text.contains("name=\"language\"\r\n\r\nen"));
        assert!(text.contains("name=\"prompt\"\r\n\r\nKeep punctuation"));
        assert!(text.contains("filename=\"audio.wav\""));
        assert!(text.contains("RIFFDATA"));
        assert!(text.ends_with("--BOUND--\r\n"));
    }
}
