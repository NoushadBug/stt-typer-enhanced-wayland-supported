#!/usr/bin/env python3
"""Render the icon PNGs the Rust tray embeds.

Reuses stt_tray/icons.py so the Rust tray shows exactly the artwork the
Python tray draws: every state (idle, error, recording heartbeat,
processing spinner) for both languages at 16/24/32/48 px, plus the app
icon. The PNGs are committed and the tray embeds them with
``include_bytes!``, so users need neither Python nor the fonts.

Run from anywhere:  python3 rust/gen-icons.py
Output: rust/app/src-tauri/icons/tray/<state>-<lang>-<frame>-<size>.png
        rust/app/src-tauri/icons/app-icon-<size>.png
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw  # noqa: E402

from stt_tray import icons  # noqa: E402

ICON_DIR = os.path.join(ROOT, "rust", "app", "src-tauri", "icons")
WHITE = (255, 255, 255, 255)
APP_PLATE = (37, 99, 235, 255)
APP_ICON_SIZES = (48, 64, 128, 256, 512, 1024)


def app_icon(size: int) -> Image.Image:
    """Rounded deep-blue plate with the mic centred (no language letter)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    margin = size * 64 // 1024
    ImageDraw.Draw(img).rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=size * 180 // 1024,
        fill=APP_PLATE,
    )
    # _draw_mic places the mic left of centre to leave room for the language
    # letter; move it to the middle of the plate (design grid is 48 units,
    # the mic spans y = 8..34, so its centre sits 3 units above the middle).
    unit = size / 48
    mic = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icons._draw_mic(mic, WHITE, size)
    img.alpha_composite(mic, (round((24 - icons.MIC_CX) * unit), round(3 * unit)))
    return img


def main() -> None:
    tray_dir = os.path.join(ICON_DIR, "tray")
    os.makedirs(tray_dir, exist_ok=True)

    icon_set = icons.IconSet()
    written = 0
    for lang in ("en", "bn"):
        for size in icons.SIZES:
            for state, art in (("idle", icon_set.idle), ("error", icon_set.error)):
                art[lang][size].save(os.path.join(tray_dir, f"{state}-{lang}-{size}.png"))
                written += 1
        for prefix, frames in (("rec", icon_set.recording), ("proc", icon_set.processing)):
            for index, frame in enumerate(frames[lang]):
                for size in icons.SIZES:
                    frame[size].save(
                        os.path.join(tray_dir, f"{prefix}-{lang}-{index:02}-{size}.png"))
                    written += 1
    for size in APP_ICON_SIZES:
        app_icon(size).save(os.path.join(ICON_DIR, f"app-icon-{size}.png"))
        written += 1

    print(f"wrote {written} PNGs to {ICON_DIR}")


if __name__ == "__main__":
    main()
