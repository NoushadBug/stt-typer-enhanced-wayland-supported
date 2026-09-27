"""Pillow-rendered tray icons.

All artwork is generated once at startup and cached in memory - the running
tray never re-renders, it only swaps cached ARGB pixmaps over D-Bus (about
2 KiB per update).

Icon design, 48x48 with transparency:

    * microphone glyph, colored by state:
        idle  -> neutral slate gray
        recording -> signal red
        processing -> dimmed mic + rotating blue spinner ring (12 frames)
        error -> red mic (shown as the SNI attention icon)
    * language badge baked into the bottom-right corner (guaranteed to be
      visible on every tray host, unlike SNI overlay icons):
        "EN" on a blue chip / "বা" on a green chip
      falls back to "BN"/"EN" in a Latin font when no Bengali font exists.

Fonts are located from a candidate list so the tray works on distros with
different font packaging; the final fallback is Pillow's built-in font.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

SIZE = 48

# State colors.
C_IDLE = (142, 149, 158, 255)        # slate gray, readable on light & dark panels
C_RECORDING = (235, 72, 77, 255)     # signal red
C_PROCESSING = (77, 163, 255, 255)   # spinner blue
C_DIM = (142, 149, 158, 110)         # dimmed mic under the spinner
C_ERROR = (240, 82, 82, 255)

# Language badge colors.
C_BADGE_EN = (59, 130, 246, 255)     # blue
C_BADGE_BN = (34, 197, 94, 255)      # green
C_BADGE_TEXT = (255, 255, 255, 255)
C_BADGE_OUTLINE = (15, 18, 22, 200)

SPINNER_FRAMES = 12
SPINNER_SWEEP = 110                  # degrees of arc per frame

_BENGALI_FONTS = (
    "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-SemiBold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    "/usr/share/fonts/truetype/notobengali/NotoSansBengali-Bold.ttf",
)
_LATIN_FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
)


def _load_font(candidates: Tuple[str, ...], size: int) -> Optional[ImageFont.FreeTypeFont]:
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return None


def _draw_mic(draw: ImageDraw.ImageDraw, color, alpha_image: Optional[Image.Image] = None):
    """Draw the microphone glyph, or composite it at reduced opacity.

    ``alpha_image`` is used for the dimmed mic under the spinner ring; when
    given, ``draw``/``color`` still define the glyph's own color.
    """
    if alpha_image is not None:
        layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        _draw_mic(ImageDraw.Draw(layer), color)
        alpha_image.alpha_composite(layer)
        return

    cx = SIZE / 2
    w, h = 14, 20                       # capsule size
    x0, y0 = int(cx - w / 2), 8
    # 1. capsule (microphone head)
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=w // 2, fill=color)
    # 2. cradle arc (U shape, open at the bottom); circle centered on the capsule
    cy = y0 + h / 2
    r = 14
    draw.arc((cx - r, cy - r, cx + r, cy + r), start=20, end=160, fill=color, width=3)
    # 3. stem + base
    draw.line((cx, cy + r + 1, cx, cy + r + 6), fill=color, width=3)
    draw.line((cx - 7, cy + r + 8, cx + 7, cy + r + 8), fill=color, width=3)


def _badge_text(lang: str, font_bengali: Optional[ImageFont.FreeTypeFont],
                font_latin: Optional[ImageFont.FreeTypeFont]) -> Tuple[str, Optional[ImageFont.FreeTypeFont]]:
    if lang == "bn":
        if font_bengali is not None:
            return "বা", font_bengali
        return "BN", font_latin
    return "EN", font_latin


def _draw_badge(img: Image.Image, lang: str,
                font_bengali: Optional[ImageFont.FreeTypeFont],
                font_latin: Optional[ImageFont.FreeTypeFont]):
    """Bake the language badge into the bottom-right corner of ``img``."""
    text, font = _badge_text(lang, font_bengali, font_latin)
    _draw_chip(img, text, font, C_BADGE_BN if lang == "bn" else C_BADGE_EN)


def _draw_chip(img: Image.Image, text: str, font, fill):
    """Draw a rounded corner chip with centered ``text`` (used for badges)."""
    if font is None:
        try:
            font = ImageFont.load_default(size=11)
        except TypeError:  # Pillow < 10 has no sized default font
            font = ImageFont.load_default()

    chip = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    box = (26, 33, 46, 46)
    d.rounded_rectangle(box, radius=6, fill=fill, outline=C_BADGE_OUTLINE, width=1)

    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = box[0] + ((box[2] - box[0]) - tw) / 2 - bbox[0]
    ty = box[1] + ((box[3] - box[1]) - th) / 2 - bbox[1]
    d.text((tx, ty), text, font=font, fill=C_BADGE_TEXT)
    img.alpha_composite(chip)


def _spinner_frame(index: int) -> Image.Image:
    """One frame of the processing spinner ring over a dimmed mic."""
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    _draw_mic(None, C_DIM, alpha_image=img)
    d = ImageDraw.Draw(img)
    start = (360 // SPINNER_FRAMES) * index
    d.arc((3, 3, SIZE - 3, SIZE - 3), start=start, end=start + SPINNER_SWEEP,
          fill=C_PROCESSING, width=4)
    return img


class IconSet:
    """Pre-rendered images for every (state, language) combination.

    Values are PIL RGBA images; use :func:`to_argb32` when handing them to
    the SNI backend.
    """

    def __init__(self):
        font_bn = _load_font(_BENGALI_FONTS, 13)
        font_latin = _load_font(_LATIN_FONTS, 12)
        font_attention = font_latin or _load_font(_LATIN_FONTS, 14)

        def finished(base: Image.Image, lang: str) -> Image.Image:
            _draw_badge(base, lang, font_bn, font_latin)
            return base

        def state_img(color) -> Image.Image:
            img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            _draw_mic(ImageDraw.Draw(img), color)
            return img

        self.idle: Dict[str, Image.Image] = {
            lang: finished(state_img(C_IDLE), lang) for lang in ("en", "bn")
        }
        self.recording: Dict[str, Image.Image] = {
            lang: finished(state_img(C_RECORDING), lang) for lang in ("en", "bn")
        }
        self.processing: Dict[str, List[Image.Image]] = {
            lang: [finished(_spinner_frame(i), lang) for i in range(SPINNER_FRAMES)]
            for lang in ("en", "bn")
        }
        # Attention/error icon: dim mic + red "!" chip - clearly distinct
        # from the solid-red recording mic, and language-independent (the
        # error state is transient).
        error_base = state_img(C_DIM)
        _draw_chip(error_base, "!", font_attention, C_ERROR)
        self.error: Dict[str, Image.Image] = {lang: error_base for lang in ("en", "bn")}

    def save_debug_pngs(self, directory: str):
        """Dump all icons as PNGs (used by tests and visual inspection)."""
        os.makedirs(directory, exist_ok=True)
        for lang in ("en", "bn"):
            self.idle[lang].save(os.path.join(directory, f"idle_{lang}.png"))
            self.recording[lang].save(os.path.join(directory, f"recording_{lang}.png"))
            self.error[lang].save(os.path.join(directory, f"error_{lang}.png"))
            for i, frame in enumerate(self.processing[lang][:4]):
                frame.save(os.path.join(directory, f"processing_{lang}_{i}.png"))


def to_argb32(img: Image.Image) -> Tuple[int, int, bytes]:
    """Convert a PIL RGBA image to the SNI pixmap form ``(w, h, ARGB32)``.

    StatusNotifierItem pixmaps are rows of big-endian ARGB32 pixels; Pillow
    has no direct RGBA->ARGB packer, so reorder the channels with stride
    slicing (done once per icon at generation time).
    """
    rgba = img.tobytes()
    argb = bytearray(len(rgba))
    argb[0::4] = rgba[3::4]  # A
    argb[1::4] = rgba[0::4]  # R
    argb[2::4] = rgba[1::4]  # G
    argb[3::4] = rgba[2::4]  # B
    return img.width, img.height, bytes(argb)
