//! The settings and recording popup windows: local pages (`ui/dist`) that
//! talk to `commands.rs`. Both are created lazily and hidden on close so they
//! reopen immediately without reloading WebKitGTK.

use std::sync::atomic::{AtomicBool, Ordering};

use tauri::{
    AppHandle, LogicalSize, Manager, PhysicalPosition, Size, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder, WindowEvent, Wry,
};

pub const WINDOW: &str = "settings";
pub const POPUP_WINDOW: &str = "popup";

const POPUP_WIDTH: f64 = 440.0;
const POPUP_HEIGHT: f64 = 54.0;
const POPUP_TOP_MARGIN: i32 = 24;

/// Whether the popup page is up to be told about the recording's level.
static POPUP_LIVE: AtomicBool = AtomicBool::new(false);

pub fn popup_is_live() -> bool {
    POPUP_LIVE.load(Ordering::Relaxed)
}

pub fn open(app: &AppHandle) -> tauri::Result<()> {
    if let Some(window) = app.get_webview_window(WINDOW) {
        window.show()?;
        window.unminimize()?;
        window.set_focus()?;
        return Ok(());
    }
    let window = WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("stt-typer settings")
        .inner_size(860.0, 940.0)
        .min_inner_size(640.0, 620.0)
        .center()
        .resizable(true)
        .build()?;
    hide_on_close(&window, || {});
    Ok(())
}

/// Show the floating always-on-top recording popup without stealing focus
/// from the user's active application.
pub fn open_popup(app: &AppHandle) -> tauri::Result<()> {
    if let Some(window) = app.get_webview_window(POPUP_WINDOW) {
        enforce_popup_size(&window);
        position_popup_top_center(app, &window);
        window.show()?;
        let _ = window.set_always_on_top(true);
        let _ = window.set_visible_on_all_workspaces(true);
        POPUP_LIVE.store(true, Ordering::Relaxed);
        return Ok(());
    }
    popup_window(app, true)?;
    POPUP_LIVE.store(true, Ordering::Relaxed);
    Ok(())
}

pub fn hide_popup(app: &AppHandle) {
    POPUP_LIVE.store(false, Ordering::Relaxed);
    if let Some(window) = app.get_webview_window(POPUP_WINDOW) {
        if let Err(error) = window.hide() {
            log::error!("could not hide the recording popup: {error}");
        }
    }
}

/// The same popup page, never shown, for `--selftest`.
pub fn open_popup_hidden(app: &AppHandle) -> tauri::Result<()> {
    popup_window(app, false)?;
    POPUP_LIVE.store(true, Ordering::Relaxed);
    Ok(())
}

fn popup_window(app: &AppHandle, shown: bool) -> tauri::Result<WebviewWindow<Wry>> {
    let window = WebviewWindowBuilder::new(
        app,
        POPUP_WINDOW,
        WebviewUrl::App("index.html?view=popup".into()),
    )
    .title("stt-typer")
    .inner_size(POPUP_WIDTH, POPUP_HEIGHT)
    .min_inner_size(POPUP_WIDTH, POPUP_HEIGHT)
    .max_inner_size(POPUP_WIDTH, POPUP_HEIGHT)
    // On Linux GTK/GNOME, `resizable(false)` locks the window to GTK's ~200px
    // default minimum height; `resizable(true)` with min/max bounds allows 54px.
    .resizable(true)
    .decorations(false)
    .transparent(true)
    .always_on_top(true)
    .visible_on_all_workspaces(true)
    .skip_taskbar(true)
    .focused(false)
    .visible(shown)
    .build()?;
    enforce_popup_size(&window);
    if shown {
        position_popup_top_center(app, &window);
        let _ = window.set_always_on_top(true);
        let _ = window.set_visible_on_all_workspaces(true);
    }
    // Closed by the window manager rather than its own button: hidden all the same.
    hide_on_close(&window, || POPUP_LIVE.store(false, Ordering::Relaxed));
    Ok(window)
}

fn enforce_popup_size(window: &WebviewWindow<Wry>) {
    let size = Size::Logical(LogicalSize::new(POPUP_WIDTH, POPUP_HEIGHT));
    let _ = window.set_min_size(Some(size));
    let _ = window.set_max_size(Some(size));
    let _ = window.set_size(size);
}

fn position_popup_top_center(app: &AppHandle, window: &WebviewWindow<Wry>) {
    if let Ok(Some(monitor)) = app.primary_monitor() {
        let size = monitor.size();
        let pos = monitor.position();
        let scale = monitor.scale_factor();
        let popup_px_w = (POPUP_WIDTH * scale) as i32;
        let x = pos.x + (size.width as i32 - popup_px_w) / 2;
        let y = pos.y + (POPUP_TOP_MARGIN as f64 * scale) as i32;
        let _ = window.set_position(PhysicalPosition::new(x, y));
    }
}

/// The same page, never shown, for `--selftest`.
pub fn open_hidden(app: &AppHandle) -> tauri::Result<()> {
    let window = WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("stt-typer settings")
        .visible(false)
        .build()?;
    hide_on_close(&window, || {});
    Ok(())
}

/// Closing only hides the page, so it reopens at once. `after` runs once it
/// is out of sight.
fn hide_on_close(window: &WebviewWindow<Wry>, after: impl Fn() + Send + 'static) {
    let hidden = window.clone();
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            // Keep the page around; closing only hides it.
            api.prevent_close();
            if let Err(error) = hidden.hide() {
                log::error!("could not hide window: {error}");
            }
            after();
        }
    });
}
