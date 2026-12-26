//! Microphone recording via cpal, saved as 16 kHz mono 16-bit WAV —
//! the same format the Python version records (main.py:435-438).
//!
//! cpal reports whatever the *device* prefers (rate/channels/format), so
//! the raw stream is downmixed to mono and linearly resampled to 16 kHz
//! before writing. On Linux the mic is also unmuted and raised to 100%
//! before recording (port of `check_and_set_mic_volume`, main.py:279).

use std::path::Path;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use anyhow::{bail, Context, Result};

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};

use crate::level;

pub const TARGET_RATE: u32 = 16_000;

/// One finished recording: 16 kHz mono PCM.
#[derive(Debug, Clone)]
pub struct Recording {
    pub samples: Vec<i16>,
}

/// How long a device that has delivered nothing keeps its last reading: its
/// chunks are merely longer than a tick. (cpal's default period is 25 ms.)
const LEVEL_HOLD: Duration = Duration::from_millis(200);
/// The audio thread's loudness is a mean square in these units, which still
/// counts a floor at -100 dBFS.
const MEAN_SQUARE_UNIT: f32 = 1.0 / 2147483648.0;
/// The word the audio thread and the loop share: a count of chunks in its
/// upper half, the loudest mean square since the loop last read in its lower.
const ONE_CHUNK: u64 = 1 << 32;
const CHUNK_COUNT: u64 = 0xFFFF_FFFF_0000_0000;

/// List available input device names on the default audio host.
pub fn list_input_devices() -> Vec<String> {
    let host = cpal::default_host();
    let Ok(devices) = host.input_devices() else {
        return Vec::new();
    };
    let mut names: Vec<String> = devices
        .filter_map(|d| d.name().ok())
        .filter(|n| !n.trim().is_empty())
        .collect();
    names.sort();
    names.dedup();
    names
}

/// Record from the default input device until `stop` becomes true, calling
/// `on_level` every [`level::TICK`] with the loudness since the last call
/// (RMS, 0..1) — the loudest stretch of it, so a short syllable is never
/// missed between two ticks.
///
/// Blocks the calling thread. The stream is dropped (flushing cpal's internal
/// buffers) before returning.
pub fn record_until(stop: &AtomicBool, on_level: impl FnMut(f32)) -> Result<Recording> {
    record_until_device(None, stop, on_level)
}

/// Record from `device_name` (or the system default when `None` or not found).
pub fn record_until_device(
    device_name: Option<&str>,
    stop: &AtomicBool,
    mut on_level: impl FnMut(f32),
) -> Result<Recording> {
    let host = cpal::default_host();
    let requested = device_name.map(str::trim).filter(|s| !s.is_empty());
    let chosen = requested.and_then(|target| {
        host.input_devices()
            .ok()
            .and_then(|mut devs| devs.find(|d| d.name().ok().as_deref() == Some(target)))
            .or_else(|| {
                log::warn!("configured microphone {target:?} not found; falling back to default");
                None
            })
    });
    let device = chosen
        .or_else(|| host.default_input_device())
        .context("no default input device — is a microphone connected?")?;
    let supported = device
        .default_input_config()
        .context("no default input configuration for the microphone")?;
    let cfg: cpal::StreamConfig = supported.clone().into();
    let channels = cfg.channels.max(1) as usize;
    let rate = cfg.sample_rate.0;
    log::info!(
        "recording from {:?} @ {rate} Hz, {channels} ch, {:?}",
        device.name(),
        supported.sample_format()
    );

    // f32 is the common internal currency; i16 devices are widened.
    let samples: Arc<Mutex<Vec<f32>>> = Arc::new(Mutex::new(Vec::new()));
    // What the loop reads the level from; the audio thread only ever raises it.
    let heard = Arc::new(AtomicU64::new(0));
    let err_fn = |e| log::error!("audio stream error: {e}");

    let sink = samples.clone();
    let raised = heard.clone();
    let stream = match supported.sample_format() {
        cpal::SampleFormat::F32 => device.build_input_stream(
            &cfg,
            move |data: &[f32], _| {
                let energy: f32 = data.iter().map(|s| s * s).sum();
                sink.lock().unwrap().extend_from_slice(data);
                note_chunk(&raised, energy, data.len());
            },
            err_fn,
            None,
        )?,
        cpal::SampleFormat::I16 => device.build_input_stream(
            &cfg,
            move |data: &[i16], _| {
                let wide = |s: i16| s as f32 / i16::MAX as f32;
                let energy: f32 = data.iter().map(|&s| wide(s).powi(2)).sum();
                let mut buf = sink.lock().unwrap();
                buf.extend(data.iter().map(|&s| wide(s)));
                note_chunk(&raised, energy, data.len());
            },
            err_fn,
            None,
        )?,
        other => bail!("unsupported microphone sample format: {other:?}"),
    };
    stream.play().context("starting the microphone stream")?;

    let mut loudness = Loudness::default();
    while !stop.load(Ordering::SeqCst) {
        std::thread::sleep(level::TICK);
        on_level(loudness.measure(&heard));
    }
    drop(stream);

    let raw = Arc::try_unwrap(samples)
        .map(|m| m.into_inner().unwrap())
        .unwrap_or_default();
    log::info!(
        "captured {} frames ({} ch) @ {rate} Hz",
        raw.len() / channels,
        channels
    );

    let mono = downmix_mono(raw, channels);
    let out = resample(mono, rate, TARGET_RATE);
    Ok(Recording { samples: out })
}

/// The audio thread's share for one chunk. The word it raises counts the
/// chunks in its upper half and holds the loudest mean square since the loop
/// last read in its lower half — together, so the two always agree.
fn note_chunk(heard: &AtomicU64, energy: f32, samples: usize) {
    let mean_square = (energy / samples.max(1) as f32 / MEAN_SQUARE_UNIT) as u32;
    // One more chunk, and a level that only ever rises. Lock-free: retried
    // only if the loop reads in between.
    let mut word = heard.load(Ordering::Relaxed);
    loop {
        let next = (word & CHUNK_COUNT).wrapping_add(ONE_CHUNK)
            | u64::from((word as u32).max(mean_square));
        match heard.compare_exchange_weak(word, next, Ordering::Relaxed, Ordering::Relaxed) {
            Ok(_) => break,
            Err(current) => word = current,
        }
    }
}

/// The loop's reading of the audio thread's level, one tick at a time.
#[derive(Default)]
struct Loudness {
    /// How many chunks the audio thread had delivered at the last reading.
    chunks: u32,
    /// RMS of the loudest chunk of the last tick that had one.
    rms: f32,
    /// How long the device has delivered nothing.
    quiet_for: Duration,
}

impl Loudness {
    /// The loudest chunk since the last call. A tick without a chunk repeats
    /// the last reading until the device has been quiet for [`LEVEL_HOLD`];
    /// a chunk of digital silence is silence at once.
    fn measure(&mut self, heard: &AtomicU64) -> f32 {
        // Takes the level and leaves the count, in one step.
        let word = heard.fetch_and(CHUNK_COUNT, Ordering::Relaxed);
        let chunks = (word >> 32) as u32;
        let mean_square = (word as u32) as f32 * MEAN_SQUARE_UNIT;
        if chunks != self.chunks {
            self.chunks = chunks;
            self.rms = mean_square.sqrt();
            self.quiet_for = Duration::ZERO;
        } else {
            self.quiet_for += level::TICK;
        }
        if self.quiet_for >= LEVEL_HOLD {
            0.0
        } else {
            self.rms
        }
    }
}

/// Doctor helper: name of the default input device, or None.
pub fn probe_mic() -> Option<String> {
    let device = cpal::default_host().default_input_device()?;
    Some(device.name().unwrap_or_else(|_| "default input".into()))
}

/// Write the recording as a RIFF/WAVE file (16-bit PCM mono).
pub fn save_wav(path: &Path, recording: &Recording) -> Result<()> {
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let spec = hound::WavSpec {
        channels: 1,
        sample_rate: TARGET_RATE,
        bits_per_sample: 16,
        sample_format: hound::SampleFormat::Int,
    };
    let mut writer = hound::WavWriter::create(path, spec)
        .with_context(|| format!("creating wav {}", path.display()))?;
    for &sample in &recording.samples {
        writer.write_sample(sample)?;
    }
    writer
        .finalize()
        .with_context(|| format!("finalizing wav {}", path.display()))?;
    Ok(())
}

/// Average interleaved channels into a single mono channel.
fn downmix_mono(interleaved: Vec<f32>, channels: usize) -> Vec<f32> {
    if channels <= 1 {
        return interleaved;
    }
    interleaved
        .chunks(channels)
        .map(|frame| frame.iter().sum::<f32>() / frame.len() as f32)
        .collect()
}

/// Naive linear resampler — plenty for 16 kHz speech.
fn resample(input: Vec<f32>, from: u32, to: u32) -> Vec<i16> {
    if input.is_empty() {
        return Vec::new();
    }
    if from == to {
        return input
            .iter()
            .map(|&s| (s * i16::MAX as f32).clamp(i16::MIN as f32, i16::MAX as f32) as i16)
            .collect();
    }
    let step = from as f64 / to as f64;
    let out_len = ((input.len() as f64) / step).floor() as usize;
    let mut out = Vec::with_capacity(out_len);
    for i in 0..out_len {
        let pos = i as f64 * step;
        let idx = pos.floor() as usize;
        let frac = (pos - idx as f64) as f32;
        let a = input[idx.min(input.len() - 1)];
        let b = input[(idx + 1).min(input.len() - 1)];
        let v = a + (b - a) * frac;
        out.push((v * i16::MAX as f32).clamp(i16::MIN as f32, i16::MAX as f32) as i16);
    }
    out
}

/// Unmute the mic and set volume to 100% when below 90% (PulseAudio).
/// Returns true when a change was made. Port of main.py:279; the pactl
/// output format is identical.
#[cfg(target_os = "linux")]
pub fn ensure_mic_volume() -> bool {
    use std::process::Command;

    let Ok(default_source) = Command::new("pactl").args(["get-default-source"]).output() else {
        log::warn!("pactl not found - cannot check microphone volume");
        return false;
    };
    if !default_source.status.success() {
        log::warn!("could not get default audio source");
        return false;
    }
    let default_source = String::from_utf8_lossy(&default_source.stdout)
        .trim()
        .to_string();
    let Ok(listing) = Command::new("pactl").args(["list", "sources"]).output() else {
        log::warn!("could not list audio sources");
        return false;
    };
    let listing = String::from_utf8_lossy(&listing.stdout);

    let mut in_target = false;
    let mut volume_percent: u32 = 0;
    let mut is_muted = false;
    for line in listing.lines() {
        let line = line.trim();
        if let Some(name) = line.strip_prefix("Name:") {
            in_target = name.trim() == default_source;
            continue;
        }
        if in_target {
            if let Some(mute) = line.strip_prefix("Mute:") {
                is_muted = mute.trim().eq_ignore_ascii_case("yes");
            }
            if line.starts_with("Volume:") && line.contains("front-left:") {
                // format: "front-left: 65536 / 100% / 0.00 dB"
                if let Some(pct_part) = line.split('/').nth(1) {
                    let digits: String = pct_part
                        .chars()
                        .filter(|c| c.is_ascii_digit())
                        .take(3)
                        .collect();
                    volume_percent = digits.parse().unwrap_or(0);
                }
                break;
            }
        }
    }

    if is_muted {
        let _ = Command::new("pactl")
            .args(["set-source-mute", &default_source, "0"])
            .status();
        log::info!("Microphone was muted - unmuted");
    }
    if volume_percent < 90 || is_muted {
        let _ = Command::new("pactl")
            .args(["set-source-volume", &default_source, "65536"])
            .status();
        log::info!("Microphone volume set to 100% (was {volume_percent}%)");
        return true;
    }
    log::debug!("Microphone volume OK at {volume_percent}%");
    false
}

#[cfg(not(target_os = "linux"))]
pub fn ensure_mic_volume() -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resample_preserves_silence() {
        let out = resample(vec![0.0; 160], 48_000, 16_000);
        assert_eq!(out.len(), 53); // 160 * 16000/48000 ≈ 53
        assert!(out.iter().all(|&s| s == 0));
    }

    #[test]
    fn resample_same_rate_converts_format() {
        let out = resample(vec![0.5, -0.5], 16_000, 16_000);
        assert_eq!(out.len(), 2);
        assert_eq!(out[0], (0.5 * i16::MAX as f32) as i16);
    }

    #[test]
    fn downmix_two_channels_averages() {
        let mono = downmix_mono(vec![1.0, -1.0, 0.5, -0.5], 2);
        assert_eq!(mono, vec![0.0, 0.0]);
    }

    #[test]
    fn downmix_mono_passthrough() {
        let mono = downmix_mono(vec![0.25, 0.75], 1);
        assert_eq!(mono, vec![0.25, 0.75]);
    }

    #[test]
    fn the_level_is_the_loudest_chunk_and_holds_while_the_device_is_quiet() {
        let heard = AtomicU64::new(0);
        let mut loudness = Loudness::default();
        assert_eq!(loudness.measure(&heard), 0.0, "nothing delivered yet");

        // Two chunks since the last tick, the quieter one last: the louder counts.
        note_chunk(&heard, 0.25 * 480.0, 480);
        note_chunk(&heard, 0.01 * 480.0, 480);
        assert_eq!(loudness.measure(&heard), 0.5);

        // Ticks without a chunk repeat the reading, up to the hold: eight
        // quiet ticks in all make 200 ms.
        let hold_ticks = LEVEL_HOLD.as_millis() / level::TICK.as_millis();
        for quiet in 1..hold_ticks {
            assert_eq!(loudness.measure(&heard), 0.5, "quiet tick {quiet}");
        }
        assert_eq!(loudness.measure(&heard), 0.0, "the device is gone");

        // A chunk of digital silence is silence at once, with no hold.
        note_chunk(&heard, 0.25 * 480.0, 480);
        assert_eq!(loudness.measure(&heard), 0.5);
        note_chunk(&heard, 0.0, 480);
        assert_eq!(loudness.measure(&heard), 0.0);
        // An empty chunk adds nothing and cancels nothing.
        note_chunk(&heard, 0.0, 0);
        assert_eq!(loudness.measure(&heard), 0.0);
        note_chunk(&heard, 0.25 * 480.0, 480);
        note_chunk(&heard, 0.0, 0);
        assert_eq!(loudness.measure(&heard), 0.5);
    }

    #[test]
    fn wav_roundtrip() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("t.wav");
        let rec = Recording {
            samples: vec![100, -100, 32000],
        };
        save_wav(&path, &rec).unwrap();
        let mut reader = hound::WavReader::open(&path).unwrap();
        assert_eq!(reader.spec().sample_rate, 16_000);
        assert_eq!(reader.spec().channels, 1);
        let read: Vec<i16> = reader.samples().map(Result::unwrap).collect();
        assert_eq!(read, vec![100, -100, 32000]);
    }
}
