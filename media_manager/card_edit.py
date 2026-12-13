"""Edit's card tools (the user's approved mock-ups): Text and Fill on digital scrapbook cards.

Each text box and each fill is a step, kept in fractions of the picture as shown (after the sliders, rotate and flip),
so the same steps draw the preview (screen size) and the saved file (full size). They're done in order, after the
sliders: a colour picked is the colour that comes out.

- Fill (flat): the area round the click whose colours are within the tolerance of the clicked one (or, "All
  matching", every such pixel on the card) becomes the colour.
- Recolour: the same area, but its average colour becomes exactly the colour picked and every pixel moves by the same
  amount, so the card's texture (paper grain, shading) stays.
- Text: in a box (wrapped to its width), any installed font, size in points (at the card's DPI), bold, italic,
  colour, alignment, line spacing; colour emoji come from the system's emoji font.
The saved card is a copy ("<name> - journaled.jpg"): the blank card stays (the user's choice).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

CARD_EXTS = {".jpg", ".jpeg", ".png"}  # the user's cards (Text and Fill are for these only)
COPY_SUFFIX = " - journaled"
DEFAULT_DPI = 300
ALIGNS = ("left", "center", "right", "justify")


@dataclass
class FillStep:
    x: float            # where it was clicked, as fractions of the picture
    y: float
    colour: str         # "#rrggbb"
    tolerance: int = 15  # 0 (that colour only) .. 100
    mode: str = "recolour"  # "flat" | "recolour"
    everywhere: bool = False  # All matching: not only the area round the click
    kind: str = field(default="fill", init=False)


@dataclass
class TextStep:
    box: tuple[float, float, float, float]  # left, top, right, bottom: fractions of the picture
    text: str
    family: str = "Segoe UI"
    size: float = 24.0  # points, at the card's DPI
    bold: bool = False
    italic: bool = False
    colour: str = "#000000"
    align: str = "left"
    spacing: float = 1.15  # line spacing (1.0 = the font's own)
    tracking: float = 0.0  # letter spacing in 1/1000 em (a template's text: Photoshop's tracking)
    caps: bool = False     # ALL CAPS (a template's text)
    leading: float = 0.0   # points between baselines; 0 = spacing (a template's text)
    kind: str = field(default="text", init=False)


Step = FillStep | TextStep


def can_card_edit(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in CARD_EXTS


def card_dpi(path: str) -> float:
    """The card's DPI (its point sizes are at this), from the file; 300 when it doesn't say (or says 72/96)."""
    try:
        with Image.open(path) as im:
            dpi = im.info.get("dpi", (0, 0))[0]
    except OSError:
        dpi = 0
    try:
        dpi = float(dpi)
    except (TypeError, ValueError):
        dpi = 0
    return dpi if dpi >= 150 else DEFAULT_DPI


def _free(path: Path) -> Path:
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def copy_path(path: str) -> Path:
    """Where the journaled card goes: beside the blank one, "<name> - journaled.<ext>" (never over a file)."""
    p = Path(path)
    return _free(p.with_name(f"{p.stem}{COPY_SUFFIX}{p.suffix}"))


def hex_rgb(colour: str) -> tuple[int, int, int]:
    colour = colour.lstrip("#")
    return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)


def rgb_hex(rgb) -> str:  # type: ignore[no-untyped-def]
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb[:3])


# ------------------------------------------------------------------ fill
def fill_mask(rgb: np.ndarray, x: int, y: int, tolerance: int, everywhere: bool) -> np.ndarray:
    """The pixels a fill at (x, y) changes: within tolerance (each of R, G, B within tolerance × 2.55) of the
    clicked colour, joined to the click (or anywhere, with everywhere)."""
    h, w = rgb.shape[:2]
    x, y = max(0, min(w - 1, x)), max(0, min(h - 1, y))
    limit = round(max(0, min(100, tolerance)) * 2.55)
    seed = rgb[y, x].astype(np.int16)
    if everywhere:
        return np.all(np.abs(rgb.astype(np.int16) - seed) <= limit, axis=2)
    import cv2

    mask = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
    cv2.floodFill(np.ascontiguousarray(rgb), mask, (x, y), (0, 0, 0), (limit,) * 3, (limit,) * 3, flags)
    return mask[1:-1, 1:-1] > 0


def do_fill(image: Image.Image, step: FillStep) -> Image.Image:
    alpha = image.getchannel("A") if image.mode in ("RGBA", "LA") or "transparency" in image.info else None
    rgb = np.array(image.convert("RGB"))
    h, w = rgb.shape[:2]
    mask = fill_mask(rgb, int(step.x * w), int(step.y * h), step.tolerance, step.everywhere)
    target = np.array(hex_rgb(step.colour), np.int16)
    if mask.any():
        if step.mode == "flat":
            rgb[mask] = target.astype(np.uint8)
        else:  # recolour: the area's average becomes the colour, every pixel shifted alike (texture kept)
            area = rgb[mask].astype(np.int16)
            shift = target - np.round(area.mean(axis=0)).astype(np.int16)
            rgb[mask] = np.clip(area + shift, 0, 255).astype(np.uint8)
    out = Image.fromarray(rgb, "RGB")
    if alpha is not None:
        out.putalpha(alpha)
    return out


def colour_at(image: Image.Image, fx: float, fy: float) -> str:
    """The colour at a spot (fractions of the picture), as "#rrggbb"."""
    w, h = image.size
    x, y = max(0, min(w - 1, int(fx * w))), max(0, min(h - 1, int(fy * h)))
    return rgb_hex(image.convert("RGB").getpixel((x, y)))


def palette(image: Image.Image, count: int = 7) -> list[str]:
    """A photo's main colours (most of the picture first), for the swatches under it."""
    small = image.convert("RGB")
    small.thumbnail((200, 200))
    quant = small.quantize(colors=count * 3, method=Image.Quantize.MEDIANCUT)
    pal = quant.getpalette() or []
    kept: list[tuple[int, ...]] = []
    for _n, i in sorted(quant.getcolors() or [], reverse=True):
        rgb = tuple(pal[i * 3:i * 3 + 3])
        if all(sum(abs(a - b) for a, b in zip(rgb, k, strict=True)) > 60 for k in kept):  # not one already there
            kept.append(rgb)
    return [rgb_hex(c) for c in kept[:count]]


# ------------------------------------------------------------------ text
def text_document(step: TextStep, pixel_size: float, width: float):  # type: ignore[no-untyped-def]
    """The text laid out as it's drawn: in Qt (fonts, emoji, alignment, line spacing)."""
    from PySide6.QtGui import (
        QColor,
        QFont,
        QTextBlockFormat,
        QTextCharFormat,
        QTextCursor,
        QTextDocument,
        QTextOption,
    )

    doc = QTextDocument()
    doc.setDocumentMargin(0)
    font = QFont(step.family)
    font.setPixelSize(max(1, round(pixel_size)))
    font.setBold(step.bold)
    font.setItalic(step.italic)
    if step.tracking:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, step.tracking / 1000 * pixel_size)
    if step.caps:
        font.setCapitalization(QFont.Capitalization.AllUppercase)
    doc.setDefaultFont(font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(option)
    doc.setPlainText(step.text)
    cursor = QTextCursor(doc)
    cursor.select(QTextCursor.SelectionType.Document)
    block = QTextBlockFormat()
    block.setAlignment(align_flag(step.align))
    if step.leading > 0 and step.size > 0:
        block.setLineHeight(step.leading * pixel_size / step.size, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
    else:
        block.setLineHeight(step.spacing * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    cursor.mergeBlockFormat(block)
    chars = QTextCharFormat()
    chars.setForeground(QColor(step.colour))
    cursor.mergeCharFormat(chars)
    doc.setTextWidth(max(1.0, width))
    return doc


def align_flag(align: str):  # type: ignore[no-untyped-def]
    from PySide6.QtCore import Qt

    return {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
            "right": Qt.AlignmentFlag.AlignRight, "justify": Qt.AlignmentFlag.AlignJustify}.get(
        align, Qt.AlignmentFlag.AlignLeft)


def draw_text(image: Image.Image, step: TextStep, px_per_pt: float) -> Image.Image:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    rgba = image.convert("RGBA")
    w, h = rgba.size
    data = rgba.tobytes("raw", "RGBA")
    canvas = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    x0, y0, x1, y1 = step.box
    left, top, width, height = x0 * w, y0 * h, (x1 - x0) * w, (y1 - y0) * h
    doc = text_document(step, step.size * px_per_pt, width)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.translate(left, top)
    doc.drawContents(p, QRectF(0, 0, width, max(height, doc.size().height())))
    p.end()
    ptr = canvas.constBits()
    out = Image.frombuffer("RGBA", (w, h), bytes(ptr), "raw", "RGBA", canvas.bytesPerLine(), 1)
    if image.mode == "RGBA":
        return out
    return out.convert(image.mode if image.mode in ("RGB", "L") else "RGB")


def apply_steps(image: Image.Image, steps: list, px_per_pt: float) -> Image.Image:
    """Every step, in order: the picture as it's shown and saved."""
    for step in steps:
        if isinstance(step, FillStep):
            image = do_fill(image, step)
        elif isinstance(step, TextStep) and step.text.strip():
            image = draw_text(image, step, px_per_pt)
    return image
