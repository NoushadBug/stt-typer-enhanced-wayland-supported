//! The loudness of a running recording, for the tray's popup.
//!
//! The session owns the microphone and the popup belongs to the tray, so the
//! level crosses between them as one short line in a file next to the state
//! file: the session rewrites it while its loudness changes and the tray
//! reads it between state polls. The Python engine publishes the same line
//! and measures the same way (`main.py`, `LevelFeed`), so the popup follows
//! a session from either engine.

use std::fs::{self, File, OpenOptions};
use std::io::{Seek, SeekFrom, Write};
use std::time::Duration;

use crate::state;

/// How often the loudness is measured and, in the tray, read back.
pub const TICK: Duration = Duration::from_millis(25);

/// The floor starts here, dBFS (RMS): above the noise of most rooms, so a
/// recording never opens on room noise, and low enough for speech to clear
/// it at once.
const FLOOR_START_DB: f32 = -40.0;
/// Below this a room is silent as far as a microphone can tell.
const FLOOR_MIN_DB: f32 = -70.0;
/// Nothing louder than this is learned as "the room", however long it goes
/// on: a voice must still show above it.
const FLOOR_MAX_DB: f32 = -40.0;
/// How fast the floor may move, dB per second. Down quickly — a quiet moment
/// is proof — and up slowly, so that speech is not mistaken for the room.
const FLOOR_DOWN_DB_PER_S: f32 = 80.0;
const FLOOR_UP_DB_PER_S: f32 = 8.0;
/// Sound within this of the floor is the room, not the speaker.
const GATE_MARGIN_DB: f32 = 7.0;
/// The level reads 1 this far above the gate.
const RANGE_DB: f32 = 24.0;

/// Loudness above the noise floor, 0..1. The floor is learned as the
/// recording goes, so room noise alone reads 0 on any microphone and a voice
/// reads the same however hot the mic is.
#[derive(Debug)]
pub struct Meter {
    /// The quietest sound heard lately, dBFS (RMS).
    floor_db: f32,
}

impl Meter {
    pub fn new() -> Self {
        Meter {
            floor_db: FLOOR_START_DB,
        }
    }

    /// The level for one reading, `rms` being the loudest stretch of the
    /// last `elapsed` (0..1, full scale). No signal at all reads 0 and is
    /// not learned from: it says nothing about the room.
    pub fn push(&mut self, rms: f32, elapsed: Duration) -> f32 {
        if !(rms > 0.0 && rms.is_finite()) {
            return 0.0;
        }
        let db = 20.0 * rms.log10();
        let drift = if db < self.floor_db {
            -FLOOR_DOWN_DB_PER_S
        } else {
            FLOOR_UP_DB_PER_S
        };
        self.floor_db =
            (self.floor_db + drift * elapsed.as_secs_f32()).clamp(FLOOR_MIN_DB, FLOOR_MAX_DB);
        ((db - self.floor_db - GATE_MARGIN_DB) / RANGE_DB).clamp(0.0, 1.0)
    }
}

impl Default for Meter {
    fn default() -> Self {
        Meter::new()
    }
}

/// The session's side: a [`Meter`] that publishes to the tray, owning the
/// level file for as long as the recording runs.
#[derive(Debug)]
pub struct Feed {
    meter: Meter,
    /// `None` once the file has failed: the recording goes on without a level.
    file: Option<File>,
    /// What the file says, in thousandths. Only a change is written.
    written: Option<u16>,
}

impl Feed {
    /// Take over the level file for a recording that is about to be reported,
    /// starting it at silence: the popup must not open on the last loud moment
    /// of the recording before. `None` (logged) when it cannot be written.
    pub fn open() -> Option<Self> {
        let file = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .open(level_file_path());
        let file = match file {
            Ok(file) => file,
            Err(error) => {
                log::warn!("could not open the level file: {error}");
                return None;
            }
        };
        let mut feed = Feed {
            meter: Meter::new(),
            file: Some(file),
            written: None,
        };
        feed.write(0.0);
        feed.file.is_some().then_some(feed)
    }

    /// Note one reading (RMS, 0..1), a [`TICK`] after the last.
    pub fn push(&mut self, rms: f32) {
        let level = self.meter.push(rms, TICK);
        self.write(level);
    }

    /// Replace the file's one line, unless it already says this.
    fn write(&mut self, level: f32) {
        let thousandths = (level * 1000.0).round() as u16;
        if self.written == Some(thousandths) {
            return;
        }
        // A line of fixed width, rewritten in place: a reader sees either the
        // level before or the one now.
        let line = format!("{level:.3}\n");
        let Some(file) = &mut self.file else {
            return;
        };
        let written = file
            .seek(SeekFrom::Start(0))
            .and_then(|_| file.write_all(line.as_bytes()));
        match written {
            Ok(()) => self.written = Some(thousandths),
            Err(error) => {
                log::warn!("could not write the level file: {error}");
                self.file = None;
            }
        }
    }
}

impl Drop for Feed {
    fn drop(&mut self) {
        // A killed session leaves the file behind; the next recording
        // starts by truncating it.
        if self.file.is_some() {
            let _ = fs::remove_file(level_file_path());
        }
    }
}

/// The tray's side: the level the session last published. `None` when nothing
/// is recording or the file does not parse — nothing to show either way.
pub fn read() -> Option<f32> {
    let text = fs::read_to_string(level_file_path()).ok()?;
    let level = text.trim().parse::<f32>().ok()?;
    (0.0..=1.0).contains(&level).then_some(level)
}

fn level_file_path() -> std::path::PathBuf {
    state::runtime_dir().join("stt_typer_level")
}

#[cfg(test)]
mod tests {
    use super::*;

    const TICKS_PER_SECOND: usize = 40;
    /// Ordinary speech: -22 dBFS.
    fn voice() -> f32 {
        dbfs(-22.0)
    }
    /// A quiet room: -58 dBFS.
    fn room() -> f32 {
        dbfs(-58.0)
    }

    fn dbfs(db: f32) -> f32 {
        10f32.powf(db / 20.0)
    }

    /// A microphone that has listened to a quiet room for half a second.
    fn settled() -> Meter {
        let mut meter = Meter::new();
        for _ in 0..TICKS_PER_SECOND / 2 {
            meter.push(room(), TICK);
        }
        meter
    }

    #[test]
    fn no_signal_shows_nothing_and_teaches_nothing() {
        let mut meter = Meter::new();
        for _ in 0..TICKS_PER_SECOND {
            assert_eq!(meter.push(0.0, TICK), 0.0);
            assert_eq!(meter.push(f32::NAN, TICK), 0.0);
        }
        // The floor never moved, so speech reads exactly as on a fresh meter.
        assert_eq!(meter.push(voice(), TICK), Meter::new().push(voice(), TICK));
    }

    #[test]
    fn room_noise_alone_never_shows() {
        for noise in [-65.0, -58.0, -45.0, -41.0, -35.0] {
            let mut meter = Meter::new();
            for _ in 0..TICKS_PER_SECOND * 3 {
                assert_eq!(meter.push(dbfs(noise), TICK), 0.0, "noise at {noise} dBFS");
            }
        }
    }

    #[test]
    fn speech_shows_and_a_pause_clears_it() {
        let mut meter = settled();
        assert_eq!(meter.push(voice(), TICK), 1.0);
        assert!(
            (meter.push(dbfs(-40.0), TICK) - 0.45).abs() < 0.05,
            "a soft voice"
        );
        assert_eq!(meter.push(room(), TICK), 0.0, "the pause");
    }

    #[test]
    fn speech_shows_from_the_first_tick_without_a_leading_pause() {
        // The floor has not had a quiet moment to learn from yet, so the
        // voice is read against where it starts: 11 dB above the gate.
        let level = Meter::new().push(voice(), TICK);
        assert!((level - 11.0 / 24.0).abs() < 1e-4, "{level}");
    }

    #[test]
    fn a_noisier_room_is_learned_in_a_few_seconds() {
        let mut meter = settled();
        let fan = dbfs(-42.0);
        // The fan switches on: at first it is a sound…
        assert!((meter.push(fan, TICK) - 0.375).abs() < 0.05);
        // …then the floor rises to meet it.
        for _ in 0..TICKS_PER_SECOND * 3 {
            meter.push(fan, TICK);
        }
        assert_eq!(meter.push(fan, TICK), 0.0);
        // Speech is still speech above it — less so, the fan taking 16 dB of
        // the range — but plainly.
        assert!(meter.push(voice(), TICK) > 0.5);
    }

    #[test]
    fn the_floor_stays_within_its_bounds() {
        // However long a steady loud signal goes on, the floor never learns
        // it as "the room": ordinary speech still clears the gate.
        let mut loud = Meter::new();
        for _ in 0..TICKS_PER_SECOND * 5 {
            loud.push(1.0, TICK);
        }
        assert!((loud.push(voice(), TICK) - 11.0 / 24.0).abs() < 1e-4);

        // However long near-silence goes on, the floor stops at -70 dBFS…
        let mut silent = Meter::new();
        for _ in 0..TICKS_PER_SECOND {
            silent.push(f32::MIN_POSITIVE, TICK);
        }
        assert_eq!(silent.floor_db, -70.0);
        // …and speech still reads as full scale from there.
        assert_eq!(silent.push(voice(), TICK), 1.0);
    }

    #[test]
    fn a_dropout_does_not_open_the_gate() {
        let mut meter = settled();
        // The stream hiccups for three ticks…
        for _ in 0..3 {
            assert_eq!(meter.push(f32::MIN_POSITIVE, TICK), 0.0);
        }
        // …and the room is still the room once it is back.
        assert_eq!(meter.push(room(), TICK), 0.0);
    }

    // ------------------------------------------------------ the level file

    /// Points the level file at a private directory for one test and keeps
    /// the tests using it one at a time (they share the process).
    struct Scratch {
        _dir: tempfile::TempDir,
        _lock: std::sync::MutexGuard<'static, ()>,
    }

    static SCRATCH_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

    fn scratch() -> Scratch {
        let lock = SCRATCH_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let dir = tempfile::tempdir().expect("scratch dir");
        std::env::set_var("XDG_RUNTIME_DIR", dir.path());
        Scratch {
            _dir: dir,
            _lock: lock,
        }
    }

    #[test]
    fn the_feed_publishes_changes_and_leaves_no_file_behind() {
        let _scratch = scratch();
        let _ = fs::remove_file(level_file_path());
        assert_eq!(read(), None, "nothing is recording");

        let mut feed = Feed::open().expect("the level file can be written");
        assert_eq!(
            fs::read_to_string(level_file_path()).unwrap(),
            "0.000\n",
            "a recording starts in silence"
        );
        feed.push(voice());
        let shown = read().expect("a level");
        assert!(shown > 0.4, "speech is published as {shown}");
        assert_eq!(feed.written, Some((shown * 1000.0).round() as u16));
        // One line, always the same width, rewritten where the last one was.
        assert_eq!(
            fs::read_to_string(level_file_path()).unwrap(),
            format!("{shown:.3}\n")
        );
        feed.push(0.0);
        assert_eq!(fs::read_to_string(level_file_path()).unwrap(), "0.000\n");

        drop(feed);
        assert_eq!(read(), None, "the file goes with the recording");
    }

    #[test]
    fn a_recording_starts_by_clearing_the_one_before() {
        let _scratch = scratch();
        fs::write(level_file_path(), "0.900\n").expect("a leftover level");
        assert_eq!(read(), Some(0.9));
        let _feed = Feed::open().expect("the level file can be written");
        assert_eq!(read(), Some(0.0), "not the last loud moment of before");
    }

    #[test]
    fn only_a_level_between_silence_and_full_scale_is_read() {
        let _scratch = scratch();
        for (text, expected) in [
            ("0.250\n", Some(0.25)),
            ("0.25", Some(0.25)),
            (" 0.250\n\n", Some(0.25)),
            ("1.000\n", Some(1.0)),
            ("", None),
            ("0.4\n0.9\n", None),
            ("1.5\n", None),
            ("-0.2\n", None),
            ("loud\n", None),
        ] {
            fs::write(level_file_path(), text).expect("a level file");
            assert_eq!(read(), expected, "{text:?}");
        }
    }
}
