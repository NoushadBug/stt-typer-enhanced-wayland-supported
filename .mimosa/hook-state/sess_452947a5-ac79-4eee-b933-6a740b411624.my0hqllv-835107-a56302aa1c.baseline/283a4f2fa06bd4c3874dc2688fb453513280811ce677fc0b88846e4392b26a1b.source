//! Tray artwork, embedded at build time. The PNGs are rendered from the
//! Python tray's own design by `rust/gen-icons.py`; 32 px is the size the
//! tray serves, since a tray icon carries one image per state.

use std::sync::OnceLock;

use stt_core::config::Language;
use tauri::image::Image;

use crate::model::{Phase, View};

const FRAMES: usize = 12;

macro_rules! strip {
    ($prefix:literal, $lang:literal) => {
        [
            include_bytes!(concat!($prefix, $lang, "-00-32.png")),
            include_bytes!(concat!($prefix, $lang, "-01-32.png")),
            include_bytes!(concat!($prefix, $lang, "-02-32.png")),
            include_bytes!(concat!($prefix, $lang, "-03-32.png")),
            include_bytes!(concat!($prefix, $lang, "-04-32.png")),
            include_bytes!(concat!($prefix, $lang, "-05-32.png")),
            include_bytes!(concat!($prefix, $lang, "-06-32.png")),
            include_bytes!(concat!($prefix, $lang, "-07-32.png")),
            include_bytes!(concat!($prefix, $lang, "-08-32.png")),
            include_bytes!(concat!($prefix, $lang, "-09-32.png")),
            include_bytes!(concat!($prefix, $lang, "-10-32.png")),
            include_bytes!(concat!($prefix, $lang, "-11-32.png")),
        ]
    };
}

static IDLE: [[&[u8]; 1]; 2] = [
    [include_bytes!("../icons/tray/idle-en-32.png")],
    [include_bytes!("../icons/tray/idle-bn-32.png")],
];
static ERROR: [[&[u8]; 1]; 2] = [
    [include_bytes!("../icons/tray/error-en-32.png")],
    [include_bytes!("../icons/tray/error-bn-32.png")],
];
static RECORDING: [[&[u8]; FRAMES]; 2] = [
    strip!("../icons/tray/rec-", "en"),
    strip!("../icons/tray/rec-", "bn"),
];
static PROCESSING: [[&[u8]; FRAMES]; 2] = [
    strip!("../icons/tray/proc-", "en"),
    strip!("../icons/tray/proc-", "bn"),
];

/// All frames decoded to RGBA, built on first use.
pub struct Icons {
    idle: [[Image<'static>; 1]; 2],
    error: [[Image<'static>; 1]; 2],
    recording: [[Image<'static>; FRAMES]; 2],
    processing: [[Image<'static>; FRAMES]; 2],
}

static ICONS: OnceLock<Icons> = OnceLock::new();

fn decode<const N: usize>(pngs: [[&'static [u8]; N]; 2]) -> [[Image<'static>; N]; 2] {
    pngs.map(|lang| lang.map(|png| Image::from_bytes(png).expect("embedded tray icon is a PNG")))
}

/// The image to show for `view` at animation step `tick`.
pub fn frame(view: &View, tick: usize) -> &'static Image<'static> {
    let icons = ICONS.get_or_init(|| Icons {
        idle: decode(IDLE),
        error: decode(ERROR),
        recording: decode(RECORDING),
        processing: decode(PROCESSING),
    });
    let language = match view.language {
        Language::English => 0,
        Language::Bengali => 1,
    };
    let i = tick % FRAMES;
    match view.phase {
        Phase::Recording => &icons.recording[language][i],
        Phase::Transcribing | Phase::Typing => &icons.processing[language][i],
        Phase::Error => &icons.error[language][0],
        Phase::Idle => &icons.idle[language][0],
    }
}
