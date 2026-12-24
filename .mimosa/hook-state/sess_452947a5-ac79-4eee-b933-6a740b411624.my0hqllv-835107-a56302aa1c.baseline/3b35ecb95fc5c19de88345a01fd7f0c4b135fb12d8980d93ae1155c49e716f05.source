//! Kilo Gateway provider — the free tier tried before the user's Gemini
//! keys. Speaks the OpenAI-compatible `/chat/completions` endpoint with
//! model `kilo-auto/free` (auto-routes to currently-free models).
//!
//! The user has no Kilo API key: requests are attempted keyless (best
//! effort), and *any* error — auth, audio-modality rejection, rate limit —
//! simply moves the chain on to Gemini. The settings UI can add a free
//! Kilo key later; until then this provider is a free shot at every
//! transcription.

use std::path::Path;

use crate::config::KiloConfig;
use crate::provider::{TranscribeError, TranscriptionProvider};
use async_trait::async_trait;
use base64::Engine;
use serde_json::{json, Value};

pub struct KiloProvider {
    pub client: reqwest::Client,
    pub cfg: KiloConfig,
}

impl KiloProvider {
    pub fn new(cfg: KiloConfig) -> Self {
        KiloProvider {
            client: reqwest::Client::builder()
                .user_agent("stt-typer-rs")
                .build()
                .expect("reqwest client"),
            cfg,
        }
    }

    fn endpoint(&self) -> String {
        format!(
            "{}/chat/completions",
            self.cfg.base_url.trim_end_matches('/')
        )
    }
}

#[async_trait]
impl TranscriptionProvider for KiloProvider {
    fn name(&self) -> &'static str {
        "kilo-auto/free"
    }

    async fn transcribe(&self, wav: &Path, prompt: &str) -> Result<String, TranscribeError> {
        let bytes = std::fs::read(wav)
            .map_err(|e| TranscribeError::Fatal(format!("cannot read audio file: {e}")))?;

        // OpenAI chat format with an input_audio content part.
        let body = json!({
            "model": self.cfg.model,
            "messages": [{
                "role": "user",
                "content": [
                    { "type": "text", "text": prompt },
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": base64::engine::general_purpose::STANDARD.encode(&bytes),
                            "format": "wav",
                        }
                    }
                ]
            }]
        });

        let mut request = self
            .client
            .post(self.endpoint())
            .timeout(std::time::Duration::from_secs(60))
            .json(&body);
        if let Some(key) = self.cfg.api_key.as_deref().filter(|k| !k.trim().is_empty()) {
            request = request.bearer_auth(key);
        }

        let response = request.send().await.map_err(|e| {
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

/// Pull the transcript out of an OpenAI-format response. `message.content`
/// may be a plain string or an array of typed parts.
pub fn extract_text(value: &Value) -> Result<String, TranscribeError> {
    let content = &value["choices"][0]["message"]["content"];
    let text = match content {
        Value::String(s) => s.clone(),
        Value::Array(parts) => parts
            .iter()
            .filter_map(|p| p["text"].as_str())
            .collect::<Vec<_>>()
            .join(""),
        _ => String::new(),
    };
    if text.trim().is_empty() {
        return Err(TranscribeError::Fatal("no transcription received".into()));
    }
    Ok(text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extract_string_content() {
        let v = serde_json::json!({
            "choices": [{ "message": { "content": "Hello there." } }]
        });
        assert_eq!(extract_text(&v).unwrap(), "Hello there.");
    }

    #[test]
    fn extract_array_content() {
        let v = serde_json::json!({
            "choices": [{ "message": { "content": [
                { "type": "text", "text": "Hi " },
                { "type": "text", "text": "again." }
            ]}}]
        });
        assert_eq!(extract_text(&v).unwrap(), "Hi again.");
    }

    #[test]
    fn missing_or_empty_content_is_an_error() {
        assert!(extract_text(&serde_json::json!({})).is_err());
        let v = serde_json::json!({ "choices": [{ "message": { "content": "" } }] });
        assert!(extract_text(&v).is_err());
    }

    #[test]
    fn endpoint_joins_base_and_path() {
        let p = KiloProvider::new(KiloConfig::default());
        assert_eq!(
            p.endpoint(),
            "https://api.kilo.ai/api/gateway/chat/completions"
        );
    }
}
