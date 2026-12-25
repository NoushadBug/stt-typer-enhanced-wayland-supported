//! Groq Speech-to-Text provider — OpenAI-compatible `/audio/transcriptions`
//! endpoint using Whisper models (`whisper-large-v3-turbo`, `whisper-large-v3`).

use std::path::Path;

use async_trait::async_trait;
use serde_json::Value;

use crate::config::GroqConfig;
use crate::provider::{TranscribeError, TranscriptionProvider};

pub struct GroqProvider {
    pub client: reqwest::Client,
    pub cfg: GroqConfig,
}

impl GroqProvider {
    pub fn new(cfg: GroqConfig) -> Self {
        GroqProvider {
            client: reqwest::Client::builder()
                .user_agent("stt-typer-rs")
                .build()
                .expect("reqwest client"),
            cfg,
        }
    }

    fn endpoint(&self) -> String {
        format!(
            "{}/audio/transcriptions",
            self.cfg.base_url.trim_end_matches('/')
        )
    }
}

#[async_trait]
impl TranscriptionProvider for GroqProvider {
    fn name(&self) -> &'static str {
        "groq/whisper"
    }

    async fn transcribe(&self, wav: &Path, prompt: &str) -> Result<String, TranscribeError> {
        let key = self
            .cfg
            .api_key
            .as_deref()
            .map(str::trim)
            .filter(|k| !k.is_empty())
            .ok_or(TranscribeError::Auth)?;

        let bytes = std::fs::read(wav)
            .map_err(|e| TranscribeError::Fatal(format!("cannot read audio file: {e}")))?;

        let boundary = format!(
            "----stt-typer-groq-{:x}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0)
        );
        let body = build_multipart_body(&boundary, &self.cfg.model, prompt, &bytes);

        let response = self
            .client
            .post(self.endpoint())
            .timeout(std::time::Duration::from_secs(60))
            .bearer_auth(key)
            .header(
                reqwest::header::CONTENT_TYPE,
                format!("multipart/form-data; boundary={boundary}"),
            )
            .body(body)
            .send()
            .await
            .map_err(|e| {
                if e.is_timeout() {
                    TranscribeError::Server
                } else {
                    TranscribeError::Fatal(format!("network error: {e}"))
                }
            })?;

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

/// Build a `multipart/form-data` payload for `/audio/transcriptions`.
pub fn build_multipart_body(
    boundary: &str,
    model: &str,
    prompt: &str,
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
    fn multipart_body_contains_model_format_and_wav_bytes() {
        let body = build_multipart_body("BOUND", "whisper-large-v3-turbo", "Keep punctuation", b"RIFFDATA");
        let text = String::from_utf8_lossy(&body);
        assert!(text.contains("--BOUND\r\n"));
        assert!(text.contains("name=\"model\"\r\n\r\nwhisper-large-v3-turbo"));
        assert!(text.contains("name=\"response_format\"\r\n\r\njson"));
        assert!(text.contains("name=\"prompt\"\r\n\r\nKeep punctuation"));
        assert!(text.contains("filename=\"audio.wav\""));
        assert!(text.contains("RIFFDATA"));
        assert!(text.ends_with("--BOUND--\r\n"));
    }
}
