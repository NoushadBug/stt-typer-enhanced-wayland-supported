// Prevents an additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    // On Linux Wayland compositors (GNOME, KDE), native xdg-shell ignores
    // always-on-top and window positioning for security. Using XWayland when
    // DISPLAY is available enables _NET_WM_STATE_ABOVE and top-center placement.
    #[cfg(target_os = "linux")]
    if std::env::var_os("GDK_BACKEND").is_none() && std::env::var_os("DISPLAY").is_some() {
        std::env::set_var("GDK_BACKEND", "x11");
    }

    stt_typer_tray::run();
}
