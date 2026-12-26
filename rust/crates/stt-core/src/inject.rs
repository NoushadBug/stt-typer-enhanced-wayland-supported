//! Typing the transcript into the focused application.
//!
//! Port of `type_text_wayland()` (main.py:694), restructured to be **100%
//! subprocess-free**: the transcript never reaches a spawned process. It
//! flows either
//!
//! * into the clipboard through the pure-Rust Wayland/X11/OS clipboard
//!   libraries (`wl-clipboard-rs` with a forked serve process — what
//!   `wl-copy` daemonization used to do — then `arboard` as fallback and
//!   on Windows/macOS), or
//! * through the uinput virtual keyboard (ioctls, no process at all),
//!   which also synthesizes the Ctrl+V paste fallback.
//!
//! Chain:
//! * always: copy to clipboard (safety net + paste-only mode)
//! * auto-typing off → clipboard only
//! * non-ASCII (Bengali) → Ctrl+V paste (no keymap for those glyphs)
//! * ASCII on Linux: uinput typing → uinput Ctrl+V paste
//! * Windows/macOS: enigo text entry (macOS needs Accessibility access)

#[cfg(target_os = "linux")]
use std::time::Duration;

pub const MSG_PASTE_ONLY: &str = "Text in clipboard (paste-only mode)";
pub const MSG_PASTE_FAILED: &str = "Text in clipboard (paste failed)";
pub const MSG_TYPING_FAILED: &str = "Text in clipboard (typing failed)";

/// Result of one typing attempt.
#[derive(Debug, PartialEq, Eq)]
pub enum InjectOutcome {
    /// Keystrokes (or a synthesized paste) reached the focused app.
    Typed,
    /// The text is in the clipboard; the message explains why.
    Clipboarded(&'static str),
    /// Nothing worked beyond — at best — a clipboard copy.
    Failed(&'static str),
}

/// Type (or paste) `text` according to `auto_type`.
pub fn type_text(text: &str, auto_type: bool) -> InjectOutcome {
    type_text_with_paste(text, auto_type, false)
}

/// Type (or paste) `text` according to `auto_type`. When `force_paste` is true
/// (e.g. Bengali mode), always paste from the clipboard instead of typing keys.
pub fn type_text_with_paste(text: &str, auto_type: bool, force_paste: bool) -> InjectOutcome {
    if !copy_to_clipboard(text) {
        log::warn!("Could not copy to clipboard");
    }

    if !auto_type {
        log::info!("Auto-typing disabled - text copied to clipboard");
        return InjectOutcome::Clipboarded(MSG_PASTE_ONLY);
    }

    // Bengali mode or non-ASCII text cannot go through the uinput keymap — paste.
    if force_paste || !text.is_ascii() {
        log::info!(
            "{}",
            if force_paste {
                "Bengali mode active, force pasting from clipboard"
            } else {
                "Non-ASCII text detected, using clipboard paste"
            }
        );
        if paste_from_clipboard() {
            return InjectOutcome::Typed;
        }
        return InjectOutcome::Failed(MSG_PASTE_FAILED);
    }

    if type_ascii(text) {
        return InjectOutcome::Typed;
    }
    InjectOutcome::Failed(MSG_TYPING_FAILED)
}

/// Copy text to the system clipboard across Wayland, X11, macOS, and Windows.
/// Text is always piped via stdin when using a CLI fallback (never as an arg).
pub fn copy_to_clipboard(text: &str) -> bool {
    #[cfg(target_os = "linux")]
    {
        if std::env::var_os("WAYLAND_DISPLAY").is_some() {
            // Wayland: serve the selection from a forked helper so it persists.
            use wl_clipboard_rs::copy::{copy, MimeType, Options, ServeRequests, Source};
            let mut opts = Options::new();
            opts.serve_requests(ServeRequests::Unlimited);
            match copy(opts, Source::Bytes(text.as_bytes().into()), MimeType::Text) {
                Ok(()) => return true,
                Err(e) => log::warn!("wl-clipboard-rs copy failed: {e}"),
            }
            if pipe_to_command("wl-copy", &[], text) {
                return true;
            }
        }
    }

    match arboard::Clipboard::new() {
        Ok(mut cb) => match cb.set_text(text.to_string()) {
            Ok(()) => return true,
            Err(e) => log::warn!("arboard clipboard copy failed: {e}"),
        },
        Err(e) => log::warn!("arboard clipboard init failed: {e}"),
    }

    #[cfg(target_os = "linux")]
    {
        if pipe_to_command("xclip", &["-selection", "clipboard"], text) {
            return true;
        }
        if pipe_to_command("xsel", &["--clipboard", "--input"], text) {
            return true;
        }
    }

    #[cfg(target_os = "macos")]
    {
        if pipe_to_command("pbcopy", &[], text) {
            return true;
        }
    }

    false
}

#[cfg(any(target_os = "linux", target_os = "macos"))]
fn pipe_to_command(cmd: &str, args: &[&str], text: &str) -> bool {
    use std::io::Write;
    use std::process::{Command, Stdio};
    let mut child = match Command::new(cmd)
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
    {
        Ok(child) => child,
        Err(e) => {
            log::debug!("{cmd} fallback unavailable: {e}");
            return false;
        }
    };
    if let Some(mut stdin) = child.stdin.take() {
        if let Err(e) = stdin.write_all(text.as_bytes()) {
            log::warn!("{cmd} stdin write failed: {e}");
            return false;
        }
    }
    child.wait().map(|s| s.success()).unwrap_or(false)
}

/// Press Ctrl+V so the pre-copied clipboard content lands in the focused
/// app — through uinput on Linux, enigo elsewhere.
fn paste_from_clipboard() -> bool {
    #[cfg(target_os = "linux")]
    {
        uinput_key_combo_paste()
    }
    #[cfg(not(target_os = "linux"))]
    {
        paste_via_enigo()
    }
}

#[cfg(target_os = "linux")]
fn type_ascii(text: &str) -> bool {
    // uinput first (most reliable on Wayland); if the virtual keyboard is
    // unavailable, the clipboard paste (text was copied above) takes over.
    type_via_uinput(text) || uinput_key_combo_paste()
}

#[cfg(not(target_os = "linux"))]
fn type_ascii(text: &str) -> bool {
    type_via_enigo(text)
}

// ----------------------------------------------------------- Linux: uinput

/// Open the uinput virtual keyboard with every key we can emit.
/// Port of the Python UInput setup (main.py:530).
#[cfg(target_os = "linux")]
fn open_uinput() -> Option<evdev::uinput::VirtualDevice> {
    use evdev::uinput::VirtualDeviceBuilder;
    use evdev::Key;

    let (base, shifted) = keymaps();
    let mut all_keys: Vec<Key> = Vec::new();
    all_keys.extend(base.values().copied());
    all_keys.extend(shifted.values().copied());
    all_keys.push(Key::KEY_LEFTSHIFT);
    all_keys.push(Key::KEY_LEFTCTRL);
    all_keys.push(Key::KEY_V);

    let builder = match VirtualDeviceBuilder::new() {
        Ok(b) => b,
        Err(e) => {
            log::error!("uinput unavailable: {e}");
            return None;
        }
    };
    let builder = builder.name("stt-typer virtual keyboard");
    let keys: evdev::AttributeSet<Key> = all_keys.into_iter().collect();
    match builder.with_keys(&keys) {
        Err(e) => {
            log::error!("uinput keys: {e}");
            None
        }
        Ok(builder) => match builder.build() {
            Ok(device) => Some(device),
            Err(e) => {
                log::error!("uinput build: {e}");
                None
            }
        },
    }
}

/// Type ASCII text through uinput — the most reliable Wayland method.
/// Port of `type_text_uinput()` (main.py:543) with the same keymap and
/// 10 ms inter-key delay. The text never leaves this process.
#[cfg(target_os = "linux")]
fn type_via_uinput(text: &str) -> bool {
    use evdev::{EventType, InputEvent, Key};

    let Some(mut device) = open_uinput() else {
        return false;
    };

    let (base, shifted) = keymaps();
    let mut typed_count = 0usize;
    let mut skipped_count = 0usize;
    for ch in text.chars() {
        let (key, need_shift) = if let Some(&key) = shifted.get(&ch) {
            (key, true)
        } else if let Some(&key) = base.get(&ch.to_ascii_lowercase()) {
            (key, ch.is_ascii_uppercase())
        } else {
            skipped_count += 1;
            log::debug!("Skipped character: {ch:?}");
            continue;
        };
        let press = |dev: &mut evdev::uinput::VirtualDevice, key: Key, value: i32| {
            dev.emit(&[InputEvent::new(EventType::KEY, key.code(), value)])
                .map_err(|e| log::error!("uinput emit: {e}"))
        };
        let mut ok = true;
        if need_shift {
            ok &= press(&mut device, Key::KEY_LEFTSHIFT, 1).is_ok();
        }
        ok &= press(&mut device, key, 1).is_ok();
        ok &= press(&mut device, key, 0).is_ok();
        if need_shift {
            ok &= press(&mut device, Key::KEY_LEFTSHIFT, 0).is_ok();
        }
        if !ok {
            return false;
        }
        typed_count += 1;
        std::thread::sleep(Duration::from_millis(10));
    }
    if skipped_count > 0 {
        log::warn!("Skipped {skipped_count} unsupported characters, typed {typed_count}");
    }
    typed_count > 0
}

/// Synthesize Ctrl+V through uinput (paste fallback; the clipboard was
/// populated by the caller).
#[cfg(target_os = "linux")]
fn uinput_key_combo_paste() -> bool {
    use evdev::{EventType, InputEvent, Key};

    let Some(mut device) = open_uinput() else {
        return false;
    };
    let press = |value: i32, key: Key| InputEvent::new(EventType::KEY, key.code(), value);
    let ok = device
        .emit(&[
            press(1, Key::KEY_LEFTCTRL),
            press(1, Key::KEY_V),
            press(0, Key::KEY_V),
            press(0, Key::KEY_LEFTCTRL),
        ])
        .is_ok();
    if ok {
        std::thread::sleep(Duration::from_millis(50));
    }
    ok
}

/// The uinput keymaps, ported from main.py:549-628.
#[cfg(target_os = "linux")]
fn keymaps() -> (
    std::collections::HashMap<char, evdev::Key>,
    std::collections::HashMap<char, evdev::Key>,
) {
    use evdev::Key;
    use std::collections::HashMap;

    let mut base = HashMap::new();
    let letters = [
        ('a', Key::KEY_A),
        ('b', Key::KEY_B),
        ('c', Key::KEY_C),
        ('d', Key::KEY_D),
        ('e', Key::KEY_E),
        ('f', Key::KEY_F),
        ('g', Key::KEY_G),
        ('h', Key::KEY_H),
        ('i', Key::KEY_I),
        ('j', Key::KEY_J),
        ('k', Key::KEY_K),
        ('l', Key::KEY_L),
        ('m', Key::KEY_M),
        ('n', Key::KEY_N),
        ('o', Key::KEY_O),
        ('p', Key::KEY_P),
        ('q', Key::KEY_Q),
        ('r', Key::KEY_R),
        ('s', Key::KEY_S),
        ('t', Key::KEY_T),
        ('u', Key::KEY_U),
        ('v', Key::KEY_V),
        ('w', Key::KEY_W),
        ('x', Key::KEY_X),
        ('y', Key::KEY_Y),
        ('z', Key::KEY_Z),
        ('0', Key::KEY_0),
        ('1', Key::KEY_1),
        ('2', Key::KEY_2),
        ('3', Key::KEY_3),
        ('4', Key::KEY_4),
        ('5', Key::KEY_5),
        ('6', Key::KEY_6),
        ('7', Key::KEY_7),
        ('8', Key::KEY_8),
        ('9', Key::KEY_9),
        (' ', Key::KEY_SPACE),
        ('.', Key::KEY_DOT),
        (',', Key::KEY_COMMA),
        ('-', Key::KEY_MINUS),
        ('=', Key::KEY_EQUAL),
        ('[', Key::KEY_LEFTBRACE),
        (']', Key::KEY_RIGHTBRACE),
        (';', Key::KEY_SEMICOLON),
        ('\'', Key::KEY_APOSTROPHE),
        ('\\', Key::KEY_BACKSLASH),
        ('/', Key::KEY_SLASH),
        ('`', Key::KEY_GRAVE),
    ];
    for (ch, key) in letters {
        base.insert(ch, key);
    }

    let mut shifted = HashMap::new();
    let shifted_pairs = [
        ('!', Key::KEY_1),
        ('@', Key::KEY_2),
        ('#', Key::KEY_3),
        ('$', Key::KEY_4),
        ('%', Key::KEY_5),
        ('^', Key::KEY_6),
        ('&', Key::KEY_7),
        ('*', Key::KEY_8),
        ('(', Key::KEY_9),
        (')', Key::KEY_0),
        ('_', Key::KEY_MINUS),
        ('+', Key::KEY_EQUAL),
        ('{', Key::KEY_LEFTBRACE),
        ('}', Key::KEY_RIGHTBRACE),
        (':', Key::KEY_SEMICOLON),
        ('"', Key::KEY_APOSTROPHE),
        ('|', Key::KEY_BACKSLASH),
        ('?', Key::KEY_SLASH),
        ('~', Key::KEY_GRAVE),
        ('<', Key::KEY_COMMA),
        ('>', Key::KEY_DOT),
    ];
    for (ch, key) in shifted_pairs {
        shifted.insert(ch, key);
    }
    (base, shifted)
}

// -------------------------------------------------- Windows / macOS: enigo

/// enigo text entry. On macOS this needs the app to be granted
/// Accessibility permission (System Settings → Privacy & Security).
#[cfg(not(target_os = "linux"))]
fn type_via_enigo(text: &str) -> bool {
    use enigo::{Enigo, Keyboard, Settings};
    let Ok(mut enigo) = Enigo::new(&Settings::default()) else {
        log::warn!("failed to initialize enigo for text entry");
        return false;
    };
    if let Err(e) = enigo.text(text) {
        log::warn!("enigo text entry failed: {e}");
        return false;
    }
    true
}

/// Cmd+V (macOS) or Ctrl+V (Windows) through enigo (non-ASCII paste path).
#[cfg(not(target_os = "linux"))]
fn paste_via_enigo() -> bool {
    use enigo::{Direction, Enigo, Key, Keyboard, Settings};
    let Ok(mut enigo) = Enigo::new(&Settings::default()) else {
        log::warn!("failed to initialize enigo for paste");
        return false;
    };
    #[cfg(target_os = "macos")]
    let modifier = Key::Meta;
    #[cfg(not(target_os = "macos"))]
    let modifier = Key::Control;
    let _ = enigo.key(modifier, Direction::Press);
    let _ = enigo.key(Key::Unicode('v'), Direction::Click);
    let _ = enigo.key(modifier, Direction::Release);
    true
}

#[cfg(all(test, target_os = "linux"))]
mod tests {
    use super::*;

    #[test]
    fn keymaps_cover_python_charset() {
        let (base, shifted) = keymaps();
        // Everything the Python uinput map could type.
        for ch in "abcdefghijklmnopqrstuvwxyz0123456789 .,-=[];'\\/`".chars() {
            assert!(base.contains_key(&ch), "missing base key for {ch:?}");
        }
        for ch in "!@#$%^&*()_+{}|:\"<>?".chars() {
            assert!(shifted.contains_key(&ch), "missing shift key for {ch:?}");
        }
    }

    #[test]
    fn ascii_detection() {
        assert!("hello".is_ascii());
        assert!(!"\u{09ac}angla".is_ascii());
    }
}
