"""Pillow-rendered tray icons.

All artwork is generated once at startup and cached in memory - the running
tray never re-renders, it only swaps cached ARGB pixmaps over D-Bus.

Icons are provided in several native sizes (``SIZES``) in every pixmap
array because tray hosts render at their own panel size; serving the
exact size avoids blurry downscaling (a 48px-only icon displayed at
14-20px loses the thin strokes).  Strokes are relatively bolder on the
smaller sizes so the glyph stays readable, and the language badge shows
text on sizes >= 24px while smaller sizes use a solid color chip.

Icon design (square, transparent background):

    * microphone glyph, colored by state:
        idle  -> slate gray mic
        recording -> WHITE mic on a pulsing red disc (heartbeat animation,
                     the disc fades/swells in a lub-dub rhythm)
        processing -> dimmed mic + rotating blue spinner ring (12 frames)
        error -> dimmed mic + red "!" chip (shown as the attention icon)
    * language badge in the bottom-right corner (guaranteed visible on
      every tray host, unlike SNI overlay icons):
        "EN" on a blue chip / "বা" on a green chip
      falls back to "BN"/"EN" in a Latin font when no Bengali font exists.

Fonts are located from a candidate list so the tray works on distros with
different font packaging; the final fallback is Pillow's built-in font.
"""

from __future__ import annotations

import math
import os
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

#: Rendered sizes, small to large.  Hosts pick the closest match.
SIZES = (16, 24, 32, 48)
#: Smallest size at which the language badge shows text (a solid color
#: chip is used below this - text would be illegible).
BADGE_TEXT_MIN_SIZE = 24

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

#: Recording "heartbeat": one lub-dub cycle per loop of frames.
HEARTBEAT_FRAMES = 12
#: Disc opacity/size floor between beats (it never fully vanishes so the
#: white microphone stays legible on light panels).
HEARTBEAT_BASE_ALPHA = 80


def _heartbeat(t: float) -> float:
    """Lub-dub curve in [0, 1] over one cycle, ``t`` in [0, 1)."""
    def bump(center: float, width: float, amp: float) -> float:
        return amp * math.exp(-((t - center) ** 2) / (2 * width ** 2))
    return bump(0.12, 0.055, 1.0) + bump(0.34, 0.045, 0.55)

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


def _stroke(size: int) -> int:
    """Stroke width that stays visible after the host scales the icon."""
    return max(2, round(size * 3 / 48))


def _draw_mic(img: Image.Image, color, size: int) -> None:
    """Draw the microphone glyph onto ``img`` via an alpha-composited layer.

    ``color`` may carry alpha (used for the dimmed mic under the spinner).
    """
    sw = _stroke(size)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    unit = size / 48
    cx = size / 2
    w, h = 14 * unit, 20 * unit          # capsule size
    x0, y0 = cx - w / 2, 8 * unit
    # 1. capsule (microphone head)
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=w / 2, fill=color)
    # 2. cradle arc (U shape, open at the bottom)
    cy = y0 + h / 2
    r = 14 * unit
    draw.arc((cx - r, cy - r, cx + r, cy + r), start=20, end=160, fill=color, width=sw)
    # 3. stem + base
    draw.line((cx, cy + r + unit, cx, cy + r + 6 * unit), fill=color, width=sw)
    draw.line((cx - 7 * unit, cy + r + 8 * unit,
               cx + 7 * unit, cy + r + 8 * unit), fill=color, width=sw)
    img.alpha_composite(layer)


def _badge_text(lang: str, font_bengali: Optional[ImageFont.FreeTypeFont],
                font_latin: Optional[ImageFont.FreeTypeFont]) -> Tuple[str, Optional[ImageFont.FreeTypeFont]]:
    if lang == "bn":
        if font_bengali is not None:
            return "বা", font_bengali
        return "BN", font_latin
    return "EN", font_latin


def _draw_badge(img: Image.Image, lang: str, size: int,
                font_bengali: Optional[ImageFont.FreeTypeFont],
                font_latin: Optional[ImageFont.FreeTypeFont]):
    """Bake the language badge into the bottom-right corner of ``img``."""
    fill = C_BADGE_BN if lang == "bn" else C_BADGE_EN
    chip = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    unit = size / 48
    box = (26 * unit, 33 * unit, 46 * unit, 46 * unit)
    d.rounded_rectangle(box, radius=6 * unit, fill=fill,
                        outline=C_BADGE_OUTLINE, width=max(1, _stroke(size) - 1))

    if size >= BADGE_TEXT_MIN_SIZE:
        text, font = _badge_text(lang, font_bengali, font_latin)
        if font is None:
            try:
                font = ImageFont.load_default(size=max(7, round(size * 12 / 48)))
            except TypeError:  # Pillow < 10 has no sized default font
                font = ImageFont.load_default()
        bbox = d.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = box[0] + ((box[2] - box[0]) - tw) / 2 - bbox[0]
        ty = box[1] + ((box[3] - box[1]) - th) / 2 - bbox[1]
        d.text((tx, ty), text, font=font, fill=C_BADGE_TEXT)
    img.alpha_composite(chip)


def _draw_attention_chip(img: Image.Image, size: int, font_latin):
    """Red chip with a white "!" for the error/attention icon."""
    chip = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(chip)
    unit = size / 48
    box = (26 * unit, 33 * unit, 46 * unit, 46 * unit)
    d.rounded_rectangle(box, radius=6 * unit, fill=C_ERROR,
                        outline=C_BADGE_OUTLINE, width=max(1, _stroke(size) - 1))
    font = None
    if size >= BADGE_TEXT_MIN_SIZE:
        if font_latin is not None:
            font = font_latin
        else:
            try:
                font = ImageFont.load_default(size=max(8, round(size * 14 / 48)))
            except TypeError:
                font = ImageFont.load_default()
    if font is not None:
        bbox = d.textbbox((0, 0), "!", font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = box[0] + ((box[2] - box[0]) - tw) / 2 - bbox[0]
        ty = box[1] + ((box[3] - box[1]) - th) / 2 - bbox[1]
        d.text((tx, ty), "!", font=font, fill=C_BADGE_TEXT)
    img.alpha_composite(chip)


def _heartbeat_frame(index: int, size: int) -> Image.Image:
    """One frame of the recording state: white mic on a pulsing red disc.

    The disc swells and brightens in a heartbeat rhythm, then settles
    back to a dim floor - the "disappear and reappear" pulse.
    """
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    beat = _heartbeat(index / HEARTBEAT_FRAMES)

    # pulsing red disc behind the microphone
    alpha = int(HEARTBEAT_BASE_ALPHA + (255 - HEARTBEAT_BASE_ALPHA) * beat)
    radius = (0.40 + 0.05 * beat) * size
    cx, cy = size / 2, 0.55 * size
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
              fill=(*C_RECORDING[:3], alpha))
    img.alpha_composite(layer)

    # solid white microphone on top
    _draw_mic(img, (255, 255, 255, 255), size)
    return img


def _spinner_frame(index: int, size: int) -> Image.Image:
    """One frame of the processing spinner ring over a dimmed mic."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    _draw_mic(img, C_DIM, size)
    d = ImageDraw.Draw(img)
    pad = round(size * 3 / 48)
    start = (360 // SPINNER_FRAMES) * index
    d.arc((pad, pad, size - pad, size - pad), start=start, end=start + SPINNER_SWEEP,
          fill=C_PROCESSING, width=_stroke(size) + 1)
    return img


class IconSet:
    """Pre-rendered artwork for every (state, language) combination.

    ``idle`` and ``error`` map language -> {size: PIL image}; the animated
    ``recording`` (heartbeat) and ``processing`` (spinner) states map
    language -> list of frame dicts.  Use :meth:`pixmap_set` to get the SNI
    ``a(iiay)`` body for one artwork dict.
    """

    def __init__(self):
        fonts = {}
        for size in SIZES:
            fonts[size] = (
                _load_font(_BENGALI_FONTS, max(7, round(size * 13 / 48))),
                _load_font(_LATIN_FONTS, max(7, round(size * 12 / 48))),
            )

        def state_art(color, lang, size):
            img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            _draw_mic(img, color, size)
            _draw_badge(img, lang, size, *fonts[size])
            return img

        def error_art(lang, size):
            img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            _draw_mic(img, C_DIM, size)
            _draw_attention_chip(img, size, fonts[size][1])
            return img

        self.idle: Dict[str, Dict[int, Image.Image]] = {
            lang: {s: state_art(C_IDLE, lang, s) for s in SIZES} for lang in ("en", "bn")
        }
        # Recording is animated: white mic over a heartbeat-pulsing red disc.
        self.recording: Dict[str, List[Dict[int, Image.Image]]] = {
            lang: [
                {s: self._finish_frame(_heartbeat_frame(i, s), lang, s, fonts[s])
                 for s in SIZES}
                for i in range(HEARTBEAT_FRAMES)
            ]
            for lang in ("en", "bn")
        }
        self.processing: Dict[str, List[Dict[int, Image.Image]]] = {
            lang: [
                {s: self._finish_frame(_spinner_frame(i, s), lang, s, fonts[s])
                 for s in SIZES}
                for i in range(SPINNER_FRAMES)
            ]
            for lang in ("en", "bn")
        }
        self.error: Dict[str, Dict[int, Image.Image]] = {
            lang: {s: error_art(lang, s) for s in SIZES} for lang in ("en", "bn")
        }

    @staticmethod
    def _finish_frame(img: Image.Image, lang: str, size: int, fonts) -> Image.Image:
        """Bake the language badge onto an animated frame."""
        _draw_badge(img, lang, size, *fonts)
        return img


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


def pixmap_set(art: Dict[int, Image.Image]) -> List[List]:
    """All sizes of one artwork as the SNI ``a(iiay)`` body.

    dbus-next requires STRUCT values as lists and BYTE arrays as bytes.
    """
    return [list(to_argb32(art[size])) for size in SIZES]
