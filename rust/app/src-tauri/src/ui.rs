//! The settings window: a local page (ui/) that calls the commands in
//! commands.rs. It is created the first time it is opened and only hidden
//! when closed, so it reopens at once.

use tauri::{
    AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent, Wry,
};

pub const WINDOW: &str = "settings";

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
    hide_on_close(&window);
    Ok(())
}

/// The same page, never shown, for `--selftest`.
pub fn open_hidden(app: &AppHandle) -> tauri::Result<()> {
    let window = WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("stt-typer settings")
        .visible(false)
        .build()?;
    hide_on_close(&window);
    Ok(())
}

fn hide_on_close(window: &WebviewWindow<Wry>) {
    let hidden = window.clone();
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            // Keep the page around; closing only hides it.
            api.prevent_close();
            if let Err(error) = hidden.hide() {
                log::error!("could not hide the settings window: {error}");
            }
        }
    });
}
