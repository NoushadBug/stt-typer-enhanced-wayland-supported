//! stt-core — the shared engine behind STT Typer.
//!
//! Everything here is UI-free: the CLI (`stt-typer`) and the Tauri app both
//! build on it. Module map:
//!
//! * [`config`]   — user settings at `~/.config/stt-typer/config.toml`
//! * [`state`]    — shared state file with the tray (same schema as the
//!   Python `stt_tray` daemon)
//! * [`level`]    — the loudness of a running recording, for the tray's popup
//! * [`prompt`]   — built-in formatting rules + user custom instructions
//! * [`audio`]    — microphone recording via cpal → 16 kHz mono WAV
//! * [`provider`] — transcription trait, error classification, chain runner
//! * [`kilo`]     — Kilo Gateway provider (`kilo-auto/free`, best-effort)
//! * [`groq`]     — Groq Speech-to-Text provider (`whisper-large-v3-turbo`)
//! * [`gemini`]   — Gemini REST provider + key/model rotation state machine
//! * [`inject`]   — typing into the focused app (per-OS fallback chain)
//! * [`retry`]    — pending-retry + last-output cache files
//! * [`feedback`] — notifications and sounds
//! * [`session`]  — one record → transcribe → type session + process control

pub mod audio;
pub mod config;
pub mod feedback;
pub mod gemini;
pub mod groq;
pub mod inject;
pub mod kilo;
pub mod level;
pub mod prompt;
pub mod provider;
pub mod retry;
pub mod session;
pub mod state;
