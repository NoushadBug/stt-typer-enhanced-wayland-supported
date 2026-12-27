//! The settings form: a plain, serialisable picture of `Config` plus the
//! rules for accepting edits from the settings window.

use serde::{Deserialize, Serialize};
use stt_core::config::{Config, Language};

/// Upper bound for the custom instructions. They travel with every request.
pub const MAX_INSTRUCTIONS_CHARS: usize = 4000;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Settings {
    pub language: Language,
    pub auto_type: bool,
    pub input_device: String,
    pub custom_instructions: String,
    pub groq_enabled: bool,
    pub groq_api_keys: Vec<String>,
    pub groq_model: String,
    pub groq_translation_mode: bool,
    pub kilo_enabled: bool,
    /// Empty = try the free models without a key.
    pub kilo_api_key: String,
    pub kilo_model: String,
    pub gemini_keys: Vec<String>,
    pub gemini_models: Vec<String>,
    pub start_at_login: bool,
    /// Global hotkey to toggle recording (e.g. "CommandOrControl+Shift+Space").
    pub hotkey: String,
}

impl Settings {
    pub fn from_config(cfg: &Config, start_at_login: bool) -> Self {
        Settings {
            language: cfg.language,
            auto_type: cfg.auto_type,
            input_device: cfg.input_device.clone().unwrap_or_default(),
            custom_instructions: cfg.custom_instructions.clone(),
            groq_enabled: cfg.groq.enabled,
            groq_api_keys: cfg.groq.effective_keys(),
            groq_model: cfg.groq.model.clone(),
            groq_translation_mode: cfg.groq.translation_mode,
            kilo_enabled: cfg.kilo.enabled,
            kilo_api_key: cfg.kilo.api_key.clone().unwrap_or_default(),
            kilo_model: cfg.kilo.model.clone(),
            gemini_keys: cfg.gemini.keys.clone(),
            gemini_models: cfg.gemini.models.clone(),
            start_at_login,
            hotkey: cfg.hotkey.clone(),
        }
    }

    /// Tidy the editable fields and reject anything a session could not
    /// work with. The custom instructions themselves are the user's text and
    /// are only trimmed at the ends.
    pub fn normalised(self) -> Result<Self, String> {
        let custom_instructions = self.custom_instructions.trim().to_string();
        if custom_instructions.chars().count() > MAX_INSTRUCTIONS_CHARS {
            return Err(format!(
                "Custom instructions are limited to {MAX_INSTRUCTIONS_CHARS} characters."
            ));
        }
        let groq_model = self.groq_model.trim().to_string();
        if groq_model.is_empty() {
            return Err("The Groq model cannot be empty.".into());
        }
        let kilo_model = self.kilo_model.trim().to_string();
        if kilo_model.is_empty() {
            return Err("The Kilo model cannot be empty.".into());
        }
        let gemini_models = clean_lines(&self.gemini_models);
        if gemini_models.is_empty() {
            return Err("Add at least one Gemini model.".into());
        }
        Ok(Settings {
            input_device: self.input_device.trim().to_string(),
            custom_instructions,
            groq_model,
            groq_api_keys: clean_lines(&self.groq_api_keys),
            kilo_model,
            kilo_api_key: self.kilo_api_key.trim().to_string(),
            gemini_keys: clean_lines(&self.gemini_keys),
            gemini_models,
            hotkey: self.hotkey.trim().to_string(),
            ..self
        })
    }

    /// Write the edited fields into `cfg`. Fields the window does not show
    /// (the Kilo base URL, the model rotation position) keep their values.
    pub fn apply(&self, cfg: &mut Config) {
        cfg.language = self.language;
        cfg.auto_type = self.auto_type;
        let device = self.input_device.trim();
        cfg.input_device = (!device.is_empty()).then(|| device.to_string());
        cfg.custom_instructions = self.custom_instructions.clone();
        cfg.groq.enabled = self.groq_enabled;
        cfg.groq.api_keys = self.groq_api_keys.clone();
        cfg.groq.api_key = self.groq_api_keys.first().cloned();
        cfg.groq.model = self.groq_model.clone();
        cfg.groq.translation_mode = self.groq_translation_mode;
        cfg.kilo.enabled = self.kilo_enabled;
        cfg.kilo.api_key = (!self.kilo_api_key.is_empty()).then(|| self.kilo_api_key.clone());
        cfg.kilo.model = self.kilo_model.clone();
        cfg.gemini.keys = self.gemini_keys.clone();
        cfg.gemini.models = self.gemini_models.clone();
        cfg.hotkey = self.hotkey.clone();
    }
}

/// One entry per line, trimmed, blanks dropped, duplicates removed (the
/// first occurrence wins, so the order the user typed is kept).
pub fn clean_lines(items: &[String]) -> Vec<String> {
    let mut kept: Vec<String> = Vec::new();
    for item in items {
        let item = item.trim();
        if !item.is_empty() && !kept.iter().any(|k| k == item) {
            kept.push(item.to_string());
        }
    }
    kept
}

#[cfg(test)]
mod tests {
    use super::*;

    /// An invented, obviously fake token, built from a number so the tests
    /// never contain anything that looks like a credential.
    fn token(n: u32) -> String {
        format!("not-a-real-token-{n}")
    }

    fn sample() -> Settings {
        Settings {
            language: Language::English,
            auto_type: false,
            input_device: String::new(),
            custom_instructions: String::new(),
            groq_enabled: false,
            groq_api_keys: Vec::new(),
            groq_model: "whisper-large-v3-turbo".into(),
            groq_translation_mode: false,
            kilo_enabled: true,
            kilo_api_key: String::new(),
            kilo_model: "kilo-auto/free".into(),
            gemini_keys: vec![token(1)],
            gemini_models: vec!["model-a".into()],
            start_at_login: false,
            hotkey: String::new(),
        }
    }

    #[test]
    fn normalising_trims_and_dedups_in_order() {
        let mut settings = sample();
        settings.gemini_keys = vec![
            format!("  {} ", token(1)),
            String::new(),
            token(2),
            token(1),
            "   ".into(),
        ];
        settings.gemini_models = vec!["m2".into(), " m1 ".into(), "m2".into(), "m3 ".into()];
        settings.kilo_api_key = format!("  {}  ", token(9));
        settings.custom_instructions = "\n  Always be brief.  \n".into();
        let settings = settings.normalised().unwrap();
        assert_eq!(settings.gemini_keys, [token(1), token(2)]);
        assert_eq!(settings.gemini_models, ["m2", "m1", "m3"]);
        assert_eq!(settings.kilo_api_key, token(9));
        assert_eq!(settings.custom_instructions, "Always be brief.");
    }

    #[test]
    fn normalising_rejects_what_breaks_a_session() {
        let mut settings = sample();
        settings.gemini_models = vec!["   ".into()];
        assert_eq!(
            settings.normalised().unwrap_err(),
            "Add at least one Gemini model."
        );
        let mut settings = sample();
        settings.groq_model = "  ".into();
        assert_eq!(
            settings.normalised().unwrap_err(),
            "The Groq model cannot be empty."
        );
        let mut settings = sample();
        settings.kilo_model = "  ".into();
        assert_eq!(
            settings.normalised().unwrap_err(),
            "The Kilo model cannot be empty."
        );
        let mut settings = sample();
        settings.custom_instructions = "x".repeat(MAX_INSTRUCTIONS_CHARS + 1);
        assert!(settings.normalised().unwrap_err().contains("4000"));
    }

    #[test]
    fn applying_only_touches_the_edited_fields() {
        let mut cfg = Config {
            gemini: stt_core::config::GeminiConfig {
                last_used: Some("gemini-3.5-flash".into()),
                ..stt_core::config::GeminiConfig::default()
            },
            kilo: stt_core::config::KiloConfig {
                base_url: "http://localhost:9999".into(),
                ..stt_core::config::KiloConfig::default()
            },
            ..Config::default()
        };
        let mut settings = sample();
        settings.language = Language::Bengali;
        settings.auto_type = true;
        settings.custom_instructions = "Address me as Sir\nand be brief".into();
        settings.kilo_api_key = token(4);
        settings.gemini_keys = vec![token(1), token(2)];
        settings.apply(&mut cfg);
        assert_eq!(cfg.language, Language::Bengali);
        assert!(cfg.auto_type);
        assert_eq!(cfg.custom_instructions, "Address me as Sir\nand be brief");
        assert_eq!(cfg.kilo.api_key.as_deref(), Some(token(4).as_str()));
        assert_eq!(cfg.gemini.keys, [token(1), token(2)]);
        assert_eq!(cfg.gemini.last_used.as_deref(), Some("gemini-3.5-flash"));
        assert_eq!(cfg.kilo.base_url, "http://localhost:9999");

        // An emptied key field means "no key", not an empty bearer token.
        settings.kilo_api_key = String::new();
        settings.apply(&mut cfg);
        assert_eq!(cfg.kilo.api_key, None);
    }

    #[test]
    fn settings_and_config_round_trip() {
        let cfg = Config {
            custom_instructions: "Formal tone only".into(),
            hotkey: "Control+Shift+Space".into(),
            kilo: stt_core::config::KiloConfig {
                api_key: Some(token(5)),
                ..stt_core::config::KiloConfig::default()
            },
            ..Config::default()
        };
        let settings = Settings::from_config(&cfg, true);
        assert!(settings.start_at_login);
        assert_eq!(settings.hotkey, "Control+Shift+Space");
        let mut back = Config::default();
        settings.apply(&mut back);
        assert_eq!(back.custom_instructions, "Formal tone only");
        assert_eq!(back.hotkey, "Control+Shift+Space");
        assert_eq!(back.kilo.api_key, cfg.kilo.api_key);
    }
}
