//! Microphone recording via cpal, saved as 16 kHz mono 16-bit WAV —
//! the same format the Python version records (main.py:435-438).
//!
//! cpal reports whatever the *device* prefers (rate/channels/format), so
//! the raw stream is downmixed to mono and linearly resampled to 16 kHz
//! before writing. On Linux the mic is also unmuted and raised to 100%
//! before recording (port of `check_and_set_mic_volume`, main.py:279).

use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use anyhow::{bail, Context, Result};

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};

pub const TARGET_RATE: u32 = 16_000;

/// One finished recording: 16 kHz mono PCM.
#[derive(Debug, Clone)]
pub struct Recording {
    pub samples: Vec<i16>,
}

/// Record from the default input device until `stop` becomes true.
///
/// Blocks the calling thread; poll cadence 50 ms. The stream is dropped
/// (flushing cpal's internal buffers) before returning.
pub fn record_until(stop: &AtomicBool) -> Result<Recording> {
    let host = cpal::default_host();
    let device = host
        .default_input_device()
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
    let err_fn = |e| log::error!("audio stream error: {e}");

    let sink = samples.clone();
    let stream = match supported.sample_format() {
        cpal::SampleFormat::F32 => device.build_input_stream(
            &cfg,
            move |data: &[f32], _| sink.lock().unwrap().extend_from_slice(data),
            err_fn,
            None,
        )?,
        cpal::SampleFormat::I16 => device.build_input_stream(
            &cfg,
            move |data: &[i16], _| {
                let mut buf = sink.lock().unwrap();
                buf.extend(data.iter().map(|&s| s as f32 / i16::MAX as f32));
            },
            err_fn,
            None,
        )?,
        other => bail!("unsupported microphone sample format: {other:?}"),
    };
    stream.play().context("starting the microphone stream")?;

    while !stop.load(Ordering::SeqCst) {
        std::thread::sleep(Duration::from_millis(50));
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
