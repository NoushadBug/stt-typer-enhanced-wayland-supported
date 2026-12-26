//! User feedback: desktop notifications and sounds. Port of `feedback()`
//! (main.py:363): notifications only for outcomes (done/error) — start/stop
//! stay sound-only cues — plus the `last_event_was_error` flag the session
//! reports to the tray.

use std::sync::atomic::{AtomicBool, Ordering};

/// Set by `feedback("error", …)`, read by the session when it chooses its
/// final tray state (error lingers instead of returning to idle).
static LAST_EVENT_WAS_ERROR: AtomicBool = AtomicBool::new(false);

pub fn last_event_was_error() -> bool {
    LAST_EVENT_WAS_ERROR.load(Ordering::SeqCst)
}

/// One of: "start" | "stop" | "done" | "error".
pub fn feedback(event: &str, message: &str) {
    if event == "error" {
        LAST_EVENT_WAS_ERROR.store(true, Ordering::SeqCst);
    } else if event == "done" {
        LAST_EVENT_WAS_ERROR.store(false, Ordering::SeqCst);
    }

    // Desktop notifications for outcomes only, transient + auto-dismissed.
    match event {
        "done" => notify("stt: ✅ Text Typed", truncate(message, 100), "dialog-ok"),
        "error" => notify(
            "stt: ❌ Error",
            if message.is_empty() {
                "Something went wrong"
            } else {
                message
            },
            "dialog-error",
        ),
        _ => {}
    }

    // Sound cues via the system sound theme.
    let sound = match event {
        "start" => Some("device-added"),
        "stop" => Some("device-removed"),
        "done" => Some("message-new-instant"),
        "error" => Some("dialog-error"),
        _ => Some("bell"),
    };
    if let Some(sound) = sound {
        play_sound(sound);
    }
}

fn truncate(s: &str, max_chars: usize) -> &str {
    match s.char_indices().nth(max_chars) {
        Some((idx, _)) => &s[..idx],
        None => s,
    }
}

fn notify(summary: &str, body: &str, icon: &str) {
    use notify_rust::Notification;
    use notify_rust::Timeout;
    let mut notification = Notification::new();
    notification
        .summary(summary)
        .body(body)
        .icon(icon)
        .timeout(Timeout::Milliseconds(500));
    #[cfg(target_os = "linux")]
    notification.hint(notify_rust::Hint::Transient(true));
    let result = notification.show();
    if let Err(e) = result {
        log::debug!("notification failed: {e}");
    }
}

/// canberra-gtk-play on Linux; other platforms get no sound (v1).
#[cfg(target_os = "linux")]
fn play_sound(sound: &str) {
    use std::process::{Command, Stdio};
    let result = Command::new("canberra-gtk-play")
        .arg("-i")
        .arg(sound)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();
    match result {
        Ok(_) => {}
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => { /* not installed */ }
        Err(e) => log::debug!("sound cue failed: {e}"),
    }
}

#[cfg(not(target_os = "linux"))]
fn play_sound(_sound: &str) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn truncate_respects_chars() {
        assert_eq!(truncate("hello world", 5), "hello");
        assert_eq!(truncate("short", 50), "short");
    }
}
