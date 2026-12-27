//! User configuration: `~/.config/stt-typer/config.toml`.
//!
//! On first run the config is created from defaults and — best effort —
//! imported from the legacy Python `.env` (API keys, language, auto-type,
//! last used model) so switching to the Rust version keeps the user's
//! setup working.

use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};

/// Default Gemini model rotation (audio-capable), same order as the Python
/// `ModelManager::MODELS` in main.py. `gemini-3.8-flash` first, cheap
/// flash-lite models last.
pub const DEFAULT_MODELS: &[&str] = &[
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
];

/// Kilo Gateway base URL (OpenAI-compatible API).
pub const KILO_DEFAULT_BASE_URL: &str = "https://api.kilo.ai/api/gateway";

/// Groq OpenAI-compatible Audio Transcriptions base URL.
pub const GROQ_DEFAULT_BASE_URL: &str = "https://api.groq.com/openai/v1";
pub const GROQ_DEFAULT_MODEL: &str = "whisper-large-v3-turbo";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
pub enum Language {
    #[default]
    #[serde(rename = "en")]
    English,
    #[serde(rename = "bn")]
    Bengali,
}

impl Language {
    pub fn code(self) -> &'static str {
        match self {
            Language::English => "en",
            Language::Bengali => "bn",
        }
    }

    pub fn is_bengali(self) -> bool {
        self == Language::Bengali
    }

    pub fn label(self) -> &'static str {
        match self {
            Language::English => "English",
            Language::Bengali => "Bengali",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct KiloConfig {
    /// Try the Kilo Gateway before the Gemini keys.
    pub enabled: bool,
    /// Optional; keyless requests are attempted when unset (best effort —
    /// the chain falls back to Gemini on any error).
    pub api_key: Option<String>,
    /// OpenAI-compatible base URL, overridable for testing.
    pub base_url: String,
    /// Model id; `kilo-auto/free` routes to currently-free models.
    pub model: String,
}

impl Default for KiloConfig {
    fn default() -> Self {
        KiloConfig {
            enabled: true,
            api_key: None,
            base_url: KILO_DEFAULT_BASE_URL.to_string(),
            model: "kilo-auto/free".to_string(),
        }
    }
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct GroqConfig {
    /// Try Groq Whisper before Kilo/Gemini when enabled.
    pub enabled: bool,
    /// Single Groq API key (`gsk_...`), kept for backward compatibility.
    pub api_key: Option<String>,
    /// Multiple Groq API keys (`gsk_...`), rotated automatically on error.
    pub api_keys: Vec<String>,
    /// OpenAI-compatible base URL, overridable for testing.
    pub base_url: String,
    /// Whisper model id (e.g. `whisper-large-v3-turbo`, `whisper-large-v3`).
    pub model: String,
    /// When enabled (default: true), speaking in another language (e.g. Bangla)
    /// while English is selected uses Groq's `/audio/translations` endpoint
    /// (with `whisper-large-v3`) to output English text. When Bengali is
    /// selected, `/audio/transcriptions` is used with `language = "bn"`.
    #[serde(default = "default_true")]
    pub translation_mode: bool,
}

impl GroqConfig {
    /// Returns all configured, trimmed, deduplicated non-empty API keys
    /// (`api_key` first if set, then `api_keys`).
    pub fn effective_keys(&self) -> Vec<String> {
        let mut keys = Vec::new();
        if let Some(k) = self.api_key.as_deref().map(str::trim).filter(|k| !k.is_empty()) {
            keys.push(k.to_string());
        }
        for k in &self.api_keys {
            let trimmed = k.trim();
            if !trimmed.is_empty() && !keys.iter().any(|existing| existing == trimmed) {
                keys.push(trimmed.to_string());
            }
        }
        keys
    }
}

impl Default for GroqConfig {
    fn default() -> Self {
        GroqConfig {
            enabled: false,
            api_key: None,
            api_keys: Vec::new(),
            base_url: GROQ_DEFAULT_BASE_URL.to_string(),
            model: GROQ_DEFAULT_MODEL.to_string(),
            translation_mode: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct GeminiConfig {
    /// Rotated randomly for load balancing (GOOGLE_API_KEY, _2, _3, ...).
    pub keys: Vec<String>,
    /// Rotated sequentially; see [`DEFAULT_MODELS`].
    pub models: Vec<String>,
    /// Rotation resume point (validated against `models` on use).
    pub last_used: Option<String>,
}

impl Default for GeminiConfig {
    fn default() -> Self {
        GeminiConfig {
            keys: Vec::new(),
            models: DEFAULT_MODELS.iter().map(|s| s.to_string()).collect(),
            last_used: None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    pub language: Language,
    /// true = type into the focused app; false = paste-only (clipboard).
    pub auto_type: bool,
    /// Optional input device name; None = system default microphone.
    pub input_device: Option<String>,
    /// User-authored instructions appended to every transcription prompt
    /// as the highest-priority section. Empty/absent = built-in rules only.
    pub custom_instructions: String,
    /// Global hotkey to toggle recording (e.g. "CommandOrControl+Shift+Space").
    /// Empty string means hotkey is disabled.
    pub hotkey: String,
    pub groq: GroqConfig,
    pub kilo: KiloConfig,
    pub gemini: GeminiConfig,
}

/// Platform-appropriate default global hotkey to toggle recording.
pub fn default_hotkey() -> &'static str {
    #[cfg(target_os = "macos")]
    {
        "Super+Shift+Space"
    }
    #[cfg(not(target_os = "macos"))]
    {
        "Control+Shift+Space"
    }
}

impl Default for Config {
    fn default() -> Self {
        Config {
            language: Language::English,
            auto_type: true,
            input_device: None,
            custom_instructions: String::new(),
            hotkey: default_hotkey().to_string(),
            groq: GroqConfig::default(),
            kilo: KiloConfig::default(),
            gemini: GeminiConfig::default(),
        }
    }
}

impl Config {
    pub fn path() -> PathBuf {
        dirs::config_dir()
            .unwrap_or_else(|| PathBuf::from("."))
            .join("stt-typer")
            .join("config.toml")
    }

    /// Trimmed custom instructions, or None when unset/blank.
    pub fn custom_instructions(&self) -> Option<&str> {
        let t = self.custom_instructions.trim();
        if t.is_empty() {
            None
        } else {
            Some(t)
        }
    }

    /// Load the config, creating it (with a best-effort legacy `.env`
    /// import) when it does not exist yet.
    pub fn load_or_init() -> Result<Config> {
        let path = Self::path();
        if path.exists() {
            return Self::load_from(&path);
        }
        let mut cfg = Config::default();
        if let Some(env_path) = legacy_env_path() {
            match cfg.import_env(&env_path) {
                Ok(n) if n > 0 => {
                    log::info!("imported {} setting(s) from {}", n, env_path.display())
                }
                Ok(_) => {}
                Err(e) => log::warn!("legacy import failed: {e}"),
            }
        }
        cfg.save()?;
        Ok(cfg)
    }

    pub fn load_from(path: &Path) -> Result<Config> {
        let raw = fs::read_to_string(path)
            .with_context(|| format!("reading config {}", path.display()))?;
        let cfg: Config =
            toml::from_str(&raw).with_context(|| format!("parsing config {}", path.display()))?;
        Ok(cfg)
    }

    pub fn save(&self) -> Result<()> {
        let path = Self::path();
        if let Some(dir) = path.parent() {
            fs::create_dir_all(dir)?;
        }
        let raw = toml::to_string_pretty(self).context("serializing config")?;
        fs::write(&path, raw)?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            // The file holds API keys: keep it user-only.
            let _ = fs::set_permissions(&path, fs::Permissions::from_mode(0o600));
        }
        Ok(())
    }

    /// Import settings from a legacy Python `.env` file. Returns the number
    /// of settings applied.
    pub fn import_env(&mut self, path: &Path) -> Result<usize> {
        let raw = fs::read_to_string(path)
            .with_context(|| format!("reading legacy env {}", path.display()))?;
        let mut applied = 0usize;
        let pairs = parse_env(&raw);

        for (key, value) in &pairs {
            match key.as_str() {
                // Single key, or a comma-separated list under the plural name.
                "GOOGLE_API_KEY" => {
                    self.push_gemini_key(value);
                    applied += 1;
                }
                "GOOGLE_API_KEYS" => {
                    for k in value.split(',').map(str::trim).filter(|s| !s.is_empty()) {
                        self.push_gemini_key(k);
                        applied += 1;
                    }
                }
                "BENGALI_MODE" => {
                    self.language = if value == "1" {
                        Language::Bengali
                    } else {
                        Language::English
                    };
                    applied += 1;
                }
                "AUTO_TYPE_ENABLED" => {
                    self.auto_type = value != "0";
                    applied += 1;
                }
                "LAST_USED_MODEL" if !value.is_empty() => {
                    self.gemini.last_used = Some(value.clone());
                    applied += 1;
                }
                _ => {}
            }
        }
        // Numbered extras: GOOGLE_API_KEY_2, _3, ...
        for (key, value) in &pairs {
            if let Some(rest) = key.strip_prefix("GOOGLE_API_KEY_") {
                if !rest.is_empty() && rest.chars().all(|c| c.is_ascii_digit()) {
                    self.push_gemini_key(value);
                    applied += 1;
                }
            }
        }
        Ok(applied)
    }

    fn push_gemini_key(&mut self, key: &str) {
        if !key.is_empty() && !self.gemini.keys.iter().any(|k| k == key) {
            self.gemini.keys.push(key.to_string());
        }
    }
}

/// Candidate locations of the legacy Python `.env`, in priority order.
fn legacy_env_path() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("STT_TYPER_LEGACY_DOTENV") {
        if Path::new(&p).exists() {
            return Some(PathBuf::from(p));
        }
    }
    if Path::new(".env").exists() {
        return Some(PathBuf::from(".env"));
    }
    // The original Python checkout location on this machine.
    if let Some(home) = dirs::home_dir() {
        let p = home.join("stt-typer").join(".env");
        if p.exists() {
            return Some(p);
        }
    }
    None
}

/// Minimal .env parser: KEY=VALUE lines, comments and blanks ignored,
/// surrounding quotes stripped, `export ` prefix tolerated.
fn parse_env(raw: &str) -> Vec<(String, String)> {
    raw.lines()
        .map(|l| l.trim())
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .filter_map(|l| {
            let l = l.strip_prefix("export ").unwrap_or(l);
            let (k, v) = l.split_once('=')?;
            let k = k.trim().to_string();
            let v = v.trim();
            let v = v.strip_prefix('"').unwrap_or(v);
            let v = v.strip_suffix('"').unwrap_or(v);
            Some((k, v.to_string()))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_models_match_python_order() {
        assert_eq!(DEFAULT_MODELS[0], "gemini-3.8-flash");
        assert!(DEFAULT_MODELS.contains(&"gemini-3.1-flash-lite"));
        assert!(!DEFAULT_MODELS.iter().any(|m| m.contains("pro")));
    }

    #[test]
    fn custom_instructions_blank_is_none() {
        let cfg = Config::default();
        assert!(cfg.custom_instructions().is_none());
        let mut cfg = cfg;
        cfg.custom_instructions = "  Always be brief.  ".into();
        assert_eq!(cfg.custom_instructions(), Some("Always be brief."));
    }

    #[test]
    fn config_roundtrip() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("config.toml");
        let mut cfg = Config::default();
        cfg.gemini.keys = vec!["key-1".into(), "key-2".into()];
        cfg.language = Language::Bengali;
        cfg.auto_type = false;
        cfg.custom_instructions = "Address me as Sir".into();
        fs::write(&path, toml::to_string_pretty(&cfg).unwrap()).unwrap();
        let back = Config::load_from(&path).unwrap();
        assert_eq!(back.language, Language::Bengali);
        assert!(!back.auto_type);
        assert_eq!(back.gemini.keys, vec!["key-1", "key-2"]);
        assert_eq!(back.custom_instructions(), Some("Address me as Sir"));
    }

    #[test]
    fn import_env_reads_legacy_settings() {
        let dir = tempfile::tempdir().unwrap();
        let env = dir.path().join(".env");
        fs::write(
            &env,
            "# legacy\n\
             GOOGLE_API_KEY=first\n\
             GOOGLE_API_KEY_2=second\n\
             GOOGLE_API_KEY_4=fourth\n\
             BENGALI_MODE=1\n\
             AUTO_TYPE_ENABLED=0\n\
             LAST_USED_MODEL=gemini-3.7-flash\n",
        )
        .unwrap();
        let mut cfg = Config::default();
        cfg.import_env(&env).unwrap();
        assert_eq!(cfg.gemini.keys, vec!["first", "second", "fourth"]);
        assert_eq!(cfg.language, Language::Bengali);
        assert!(!cfg.auto_type);
        assert_eq!(cfg.gemini.last_used.as_deref(), Some("gemini-3.7-flash"));
    }

    #[test]
    fn language_serializes_as_code() {
        assert_eq!(serde_json::to_string(&Language::Bengali).unwrap(), "\"bn\"");
        let l: Language = serde_json::from_str("\"en\"").unwrap();
        assert_eq!(l, Language::English);
    }
}
