"""Pillow-rendered tray icons.

All artwork is generated once at startup and cached in memory - the running
tray never re-renders, it only swaps cached ARGB pixmaps over D-Bus.

Icons are provided in several native sizes (``SIZES``) in every pixmap
array because tray hosts render at their own panel size; serving the
exact size avoids blurry downscaling (a 48px-only icon displayed at
14-20px loses the thin strokes).  Strokes are relatively bolder on the
smaller sizes so the glyph stays readable.

Icon design (square, transparent background), laid out on a 48-unit grid:

    * microphone glyph on the LEFT half, colored by state:
        idle  -> slate gray mic
        recording -> the whole icon becomes a pulsing red plate (heartbeat
                     animation: the plate swells/brightens in a lub-dub
                     rhythm) with a WHITE mic and WHITE language letter
        processing -> dimmed mic + rotating blue spinner ring (12 frames)
        error -> dimmed mic + red "!" (shown as the attention icon)
    * language letter on the RIGHT, beside the mic and slightly smaller
      than it (guaranteed visible on every tray host, unlike SNI overlay
      icons): a big "E" in blue for English / a big "ব" in green for
      Bengali, drawn with a dark outline so it stays readable on any
      panel and over the recording disc / spinner ring.
      Falls back to "B" in a Latin font when no Bengali font exists.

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

# Layout grid, in 48-unit design space (x right, y down).  Everything
# scales from these so mic, disc and letter stay aligned at any size.
MIC_CX = 13.5          # microphone center-line
MIC_CAPSULE_W = 10     # capsule (mic head) width / height
MIC_CAPSULE_H = 15
MIC_CAPSULE_Y0 = 8     # capsule top edge
MIC_CRADLE_R = 10      # U-cradle radius, centered on the capsule
MIC_BASE_Y = 34        # y of the desktop-stand base line
LETTER_CX = 36         # language letter center (big sizes)
LETTER_CY = 21         # == vertical center of the mic
LETTER_ZONE_HALF = 11  # glyph + outline span LETTER_CX +/- this (edge margin)
LETTER_H = 22          # letter glyph height, slightly smaller than the mic
LETTER_H_SMALL = 26    # small sizes get a proportionally bigger letter

# State colors.
C_IDLE = (142, 149, 158, 255)        # slate gray, readable on light & dark panels
C_RECORDING = (235, 72, 77, 255)     # signal red
C_PROCESSING = (77, 163, 255, 255)   # spinner blue
C_DIM = (142, 149, 158, 110)         # dimmed mic under the spinner
C_ERROR = (240, 82, 82, 255)

# Language letter colors.
C_LETTER_EN = (59, 130, 246, 255)    # blue
C_LETTER_BN = (34, 197, 94, 255)     # green
C_LETTER_OUTLINE = (15, 18, 22, 230)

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
    "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-Black.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Black.ttf",
)
_LATIN_FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
)

#: Whether any Bengali font exists (decides ব vs the Latin "B" fallback).
_HAS_BENGALI_FONT = any(os.path.exists(p) for p in _BENGALI_FONTS)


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
    cx = MIC_CX * unit
    w, h = MIC_CAPSULE_W * unit, MIC_CAPSULE_H * unit
    x0, y0 = cx - w / 2, MIC_CAPSULE_Y0 * unit
    # 1. capsule (microphone head)
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=w / 2, fill=color)
    # 2. cradle arc (U shape, open at the bottom)
    cy = y0 + h / 2
    r = MIC_CRADLE_R * unit
    draw.arc((cx - r, cy - r, cx + r, cy + r), start=20, end=160, fill=color, width=sw)
    # 3. stem + base
    draw.line((cx, cy + r + unit, cx, cy + r + 6 * unit), fill=color, width=sw)
    draw.line((cx - 5 * unit, MIC_BASE_Y * unit,
               cx + 5 * unit, MIC_BASE_Y * unit), fill=color, width=sw)
    img.alpha_composite(layer)


#: Fitted-font cache: (text, render size) -> font.  Icons are built once,
#: so this stays tiny.
_font_cache: Dict[Tuple[str, int], Optional[ImageFont.FreeTypeFont]] = {}


def _outline(size: int) -> int:
    return max(1, round(size / 22))


def _letter_anchor(size: int) -> Tuple[float, float, float]:
    """(cx, cy, zone_half) in pixels for this render size.

    Small sizes shift the letter left and widen its zone: a strictly
    48-unit-faithful letter would be ~4px tall at 16px - illegible - so
    it gets nearly the whole right half instead.
    """
    if size <= 20:
        return (35.5 / 48 * size, LETTER_CY / 48 * size, 11.5 / 48 * size)
    return (LETTER_CX / 48 * size, LETTER_CY / 48 * size,
            LETTER_ZONE_HALF / 48 * size)


def _letter_text(lang: str) -> Tuple[str, Tuple[str, ...]]:
    """The language letter and the font candidates that can render it."""
    if lang == "bn":
        if _HAS_BENGALI_FONT:
            return "ব", _BENGALI_FONTS
        return "B", _LATIN_FONTS      # no Bengali font on this distro
    return "E", _LATIN_FONTS


def _fitted_font(text: str, candidates: Tuple[str, ...], size: int
                 ) -> Optional[ImageFont.FreeTypeFont]:
    """Font whose ``text`` glyph fills the letter box (height-capped).

    A probe glyph is measured once, then the font is reloaded at the
    scale that makes the glyph ``LETTER_H`` tall.  Small render sizes
    boost the letter (an unscaled 22-unit glyph is ~7px at 16px - hard
    to read); the width cap keeps the glyph + outline inside the letter
    zone so nothing clips the icon edge.
    """
    key = (text, size)
    if key in _font_cache:
        return _font_cache[key]

    target_h = (LETTER_H_SMALL if size <= 20 else LETTER_H) / 48 * size
    sw = _outline(size)
    _, _, zone_half = _letter_anchor(size)
    max_w = 2 * (zone_half - sw)     # glyph box inside the outline
    font = None
    probe = _load_font(candidates, 100) if candidates else None
    if probe is not None:
        meas = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
        b = meas.textbbox((0, 0), text, font=probe)
        gh, gw = b[3] - b[1], b[2] - b[0]
        scale = min(target_h / gh if gh else 1.0,
                    max_w / gw if gw else 1.0)
        px = max(6, round(100 * scale))
        font = _load_font(candidates, px)
        # Integer font sizes overshoot the cap by a fraction of a pixel;
        # step down until glyph + outline provably fits the letter zone.
        while font is not None and px > 6:
            fb = meas.textbbox((0, 0), text, font=font, stroke_width=sw)
            if (fb[2] - fb[0]) <= 2 * zone_half:
                break
            px -= 1
            font = _load_font(candidates, px)
    if font is None:  # no truetype font at all - sized bitmap fallback
        try:
            font = ImageFont.load_default(size=max(6, round(target_h)))
        except TypeError:  # Pillow < 10 has no sized default font
            font = ImageFont.load_default()
    _font_cache[key] = font
    return font


def _draw_letter(img: Image.Image, text: str, candidates: Tuple[str, ...],
                 fill, size: int) -> None:
    """Draw a big letter beside the microphone, dark-outlined for contrast."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = _fitted_font(text, candidates, size)
    sw = _outline(size)
    cx, cy, _ = _letter_anchor(size)
    bbox = d.textbbox((0, 0), text, font=font, stroke_width=sw)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), text,
           font=font, fill=fill, stroke_width=sw, stroke_fill=C_LETTER_OUTLINE)
    img.alpha_composite(layer)


def _draw_badge(img: Image.Image, lang: str, size: int, fill=None):
    """Bake the big language letter (E / ব) into the right half of ``img``."""
    text, candidates = _letter_text(lang)
    if fill is None:
        fill = C_LETTER_BN if lang == "bn" else C_LETTER_EN
    _draw_letter(img, text, candidates, fill, size)


def _draw_attention_mark(img: Image.Image, size: int):
    """Big red "!" beside the dimmed mic for the error/attention icon."""
    _draw_letter(img, "!", _LATIN_FONTS, C_ERROR, size)


def _heartbeat_frame(index: int, size: int) -> Image.Image:
    """One frame of the recording state: white mic on a pulsing red plate.

    The plate fills nearly the whole icon (a few units of padding) so
    "recording" is unmissable even at panel size.  It swells and
    brightens in a heartbeat rhythm, then settles back to a dim floor -
    the "disappear and reappear" pulse.  The language letter is baked on
    top by :meth:`IconSet._finish_frame`, in white to match the mic.
    """
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    beat = _heartbeat(index / HEARTBEAT_FRAMES)

    alpha = int(HEARTBEAT_BASE_ALPHA + (255 - HEARTBEAT_BASE_ALPHA) * beat)
    unit = size / 48
    inset = (4.0 - 2.5 * beat) * unit
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((inset, inset, size - inset, size - inset),
                        radius=max(2, round(9 * unit)),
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
    pad = round(size * 4 / 48)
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
        def state_art(color, lang, size):
            img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            _draw_mic(img, color, size)
            _draw_badge(img, lang, size)
            return img

        def error_art(size):
            img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            _draw_mic(img, C_DIM, size)
            _draw_attention_mark(img, size)
            return img

        self.idle: Dict[str, Dict[int, Image.Image]] = {
            lang: {s: state_art(C_IDLE, lang, s) for s in SIZES} for lang in ("en", "bn")
        }
        # Recording is animated: white mic + white letter over a
        # heartbeat-pulsing red plate that fills the icon.
        self.recording: Dict[str, List[Dict[int, Image.Image]]] = {
            lang: [
                {s: self._finish_frame(_heartbeat_frame(i, s), lang, s,
                                       letter_fill=(255, 255, 255, 255))
                 for s in SIZES}
                for i in range(HEARTBEAT_FRAMES)
            ]
            for lang in ("en", "bn")
        }
        self.processing: Dict[str, List[Dict[int, Image.Image]]] = {
            lang: [
                {s: self._finish_frame(_spinner_frame(i, s), lang, s)
                 for s in SIZES}
                for i in range(SPINNER_FRAMES)
            ]
            for lang in ("en", "bn")
        }
        self.error: Dict[str, Dict[int, Image.Image]] = {
            lang: {s: error_art(s) for s in SIZES} for lang in ("en", "bn")
        }

    @staticmethod
    def _finish_frame(img: Image.Image, lang: str, size: int,
                      letter_fill=None) -> Image.Image:
        """Bake the language letter onto an animated frame."""
        _draw_badge(img, lang, size, fill=letter_fill)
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
