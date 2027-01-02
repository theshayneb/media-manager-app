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
- Picture: another picture (a QR code, a small image) put on the card in a box, its proportions kept (also used on
  a Photo Template in the Fill window).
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
SHADOW = (35, 45)     # a shadow's size and darkness until they're changed
SHADOW_FAR = 0.05     # size 100: this far down and right, as a fraction of the card's shorter side
SHADOW_SOFT = 1.17    # its blur (sigma), per pixel it falls away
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
    spans: tuple = ()      # words bold/italic unlike the rest: (start, end, bold, italic), places in text
    kind: str = field(default="text", init=False)


@dataclass
class PictureStep:
    path: str
    box: tuple[float, float, float, float]  # left, top, right, bottom: fractions of the picture (may hang off it)
    shadow: tuple[int, int] | None = None  # its drop shadow: (size, darkness), 1..100 each; None = none
    kind: str = field(default="picture", init=False)


Step = FillStep | TextStep | PictureStep
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.heic *.heif *.webp *.gif *.bmp *.tif *.tiff)"
PICTURE_EXTS = {".png", ".jpg", ".jpeg", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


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
    put_spans(doc, step.bold, step.italic, step.spans)
    doc.setTextWidth(max(1.0, width))
    return doc


def spans_of(doc, bold: bool, italic: bool) -> tuple:  # type: ignore[no-untyped-def]
    """The words in a QTextDocument whose bold/italic differ from the box's (bold, italic): (start, end, b, i)."""
    out: list[list] = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid():
                fmt = frag.charFormat()
                b, i = fmt.fontWeight() >= 600, fmt.fontItalic()
                start, end = frag.position(), frag.position() + frag.length()
                if (b, i) != (bold, italic):
                    if out and out[-1][1] == start and out[-1][2:] == [b, i]:
                        out[-1][1] = end
                    else:
                        out.append([start, end, b, i])
            it += 1
        block = block.next()
    return tuple(tuple(span) for span in out)


def put_spans(doc, bold: bool, italic: bool, spans: tuple) -> None:  # type: ignore[no-untyped-def]
    """The box's bold/italic on all its text, then each span's on its words."""
    from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor

    last = max(0, doc.characterCount() - 1)

    def mark(start: int, end: int, b: bool, i: bool) -> None:
        cursor = QTextCursor(doc)
        cursor.setPosition(min(max(start, 0), last))
        cursor.setPosition(min(max(end, 0), last), QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Weight.Bold if b else QFont.Weight.Normal)
        fmt.setFontItalic(i)
        cursor.mergeCharFormat(fmt)

    mark(0, last, bold, italic)
    for start, end, b, i in spans:
        mark(start, end, b, i)


def rebase_spans(spans: tuple, old: tuple[bool, bool], new: tuple[bool, bool]) -> tuple:
    """The box made bold/italic as a whole: that style now goes for every word (other differences kept)."""
    out = []
    for start, end, b, i in spans:
        if new[0] != old[0]:
            b = new[0]
        if new[1] != old[1]:
            i = new[1]
        if (b, i) != new:
            out.append((start, end, b, i))
    return tuple(out)


def toggle_selection(edit, which: str) -> bool:  # type: ignore[no-untyped-def]
    """Bold or italic on just the words selected in a text editor (all on, or all off if they're all on);
    False when nothing is selected."""
    from PySide6.QtGui import QFont, QTextCharFormat

    cursor = edit.textCursor()
    if not cursor.hasSelection():
        return False
    doc = edit.document()
    a, b = cursor.selectionStart(), cursor.selectionEnd()
    inside = [s for s in spans_of(doc, False, False) if s[0] < b and s[1] > a]
    covered = sum(min(e, b) - max(s, a) for s, e, bb, ii in inside if (bb if which == "bold" else ii))
    on = covered < b - a  # not all of it yet: make it all
    fmt = QTextCharFormat()
    if which == "bold":
        fmt.setFontWeight(QFont.Weight.Bold if on else QFont.Weight.Normal)
    else:
        fmt.setFontItalic(on)
    cursor.mergeCharFormat(fmt)
    return True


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
        elif isinstance(step, PictureStep):
            image = draw_picture(image, step)
    return image


# ------------------------------------------------------------------ pictures put on a card
_opened: dict[tuple[str, float], Image.Image] = {}


def is_picture(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in PICTURE_EXTS


def open_picture(path: str) -> Image.Image:
    """A picture to put on a card: upright, RGBA (a PNG's transparency kept); the last few kept open."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        key = (path, 0.0)
    if key not in _opened:
        try:
            with Image.open(path) as im:
                from PIL import ImageOps

                im.seek(0)
                picture = ImageOps.exif_transpose(im).convert("RGBA")
        except OSError:  # (HEIC and the like: Photo Manager's opener)
            from photo_manager.core.thumbs import open_image

            picture = open_image(path).convert("RGBA")
        while len(_opened) >= 6:
            _opened.pop(next(iter(_opened)))
        _opened[key] = picture
    return _opened[key]


def place_picture(card: tuple[float, float], picture: tuple[int, int], at: tuple[float, float] = (0.5, 0.5),
                  share: float = 1 / 3) -> tuple[float, float, float, float]:
    """A new picture's box: its longer side share of the card's shorter side, centred at at (fractions), kept on
    the card."""
    cw, ch = card
    pw, ph = max(1, picture[0]), max(1, picture[1])
    scale = min(cw, ch) * share / max(pw, ph)
    w, h = min(1.0, pw * scale / cw), min(1.0, ph * scale / ch)
    x0 = min(max(at[0] - w / 2, 0.0), 1 - w)
    y0 = min(max(at[1] - h / 2, 0.0), 1 - h)
    return (x0, y0, x0 + w, y0 + h)


def move_box(box: tuple[float, float, float, float], dx: float, dy: float) -> tuple[float, float, float, float]:
    """A picture moved by dx, dy (fractions); its middle stays on the card (it may hang off an edge)."""
    x0, y0, x1, y1 = box
    cx = min(max((x0 + x1) / 2 + dx, 0.0), 1.0)
    cy = min(max((y0 + y1) / 2 + dy, 0.0), 1.0)
    hw, hh = (x1 - x0) / 2, (y1 - y0) / 2
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def snap_centre(box: tuple[float, float, float, float], near_x: float, near_y: float
                ) -> tuple[tuple[float, float, float, float], tuple[bool, bool]]:
    """A box being moved: its middle snaps to the card's middle when within near_x / near_y (fractions); also
    says whether it's centred left-right and top-bottom (the green lines, like Edit's crop box)."""
    x0, y0, x1, y1 = box
    dx, dy = 0.5 - (x0 + x1) / 2, 0.5 - (y0 + y1) / 2
    cx, cy = abs(dx) <= near_x, abs(dy) <= near_y
    if cx:
        x0, x1 = x0 + dx, x1 + dx
    if cy:
        y0, y1 = y0 + dy, y1 + dy
    return (x0, y0, x1, y1), (cx, cy)


def text_extent(step: TextStep, pixel_size: float, width: float) -> tuple[float, float, float]:
    """Where a text's words are inside its box (px): their left offset, width and height, as drawn."""
    doc = text_document(step, pixel_size, width)
    height = doc.size().height()
    doc.setTextWidth(-1)
    used = min(width, doc.idealWidth())
    left = {"center": (width - used) / 2, "right": width - used}.get(step.align, 0.0)
    return left, used, height


def snap_text(step: TextStep, box: tuple[float, float, float, float], card: tuple[float, float], pixel_size: float,
              near: float) -> tuple[tuple[float, float, float, float], tuple[bool, bool]]:
    """A text's box being moved: snapped so its words (not its box) sit in the card's middle when within near px;
    and whether they're centred each way."""
    cw, ch = card
    x0, y0, x1, y1 = box
    left, used, height = text_extent(step, pixel_size, (x1 - x0) * cw)
    words = (x0 + left / cw, y0, x0 + (left + used) / cw, y0 + height / ch)
    snapped, centred = snap_centre(words, near / cw, near / ch)
    dx, dy = snapped[0] - words[0], snapped[1] - words[1]
    return (x0 + dx, y0 + dy, x1 + dx, y1 + dy), centred


def text_centred(step: TextStep, card: tuple[float, float], pixel_size: float) -> tuple[bool, bool]:
    return snap_text(step, step.box, card, pixel_size, 0.75)[1]


def is_centred(box: tuple[float, float, float, float], near: float = 1e-4) -> tuple[bool, bool]:
    x0, y0, x1, y1 = box
    return abs((x0 + x1) / 2 - 0.5) <= near, abs((y0 + y1) / 2 - 0.5) <= near


def resize_box(box: tuple[float, float, float, float], corner: str, dx: float, dy: float, card: tuple[float, float],
               least: float = 12) -> tuple[float, float, float, float]:
    """A picture's corner ("tl", "tr", "bl", "br") dragged by dx, dy (fractions): its proportions kept, the
    opposite corner staying put; never under least px (card = the card's size in px)."""
    cw, ch = card
    x0, y0, x1, y1 = box
    w, h = (x1 - x0) * cw, (y1 - y0) * ch
    sx = 1 if "r" in corner else -1
    sy = 1 if "b" in corner else -1
    scale = max((w + sx * dx * cw) / max(w, 1e-9), (h + sy * dy * ch) / max(h, 1e-9))
    scale = max(scale, least / max(min(w, h), 1e-9))
    nw, nh = w * scale / cw, h * scale / ch
    left = x0 if sx > 0 else x1 - nw
    top = y0 if sy > 0 else y1 - nh
    return (left, top, left + nw, top + nh)


def shadow_mask(picture: Image.Image, size: tuple[int, int], shadow: tuple[int, int], shorter: float
                ) -> tuple[Image.Image, int]:
    """A picture's drop shadow (0.7.168, approved mock-up): how dark each pixel is (L), in the shape of the picture's
    solid parts at size, and where its corner goes, both ways, from the picture's (px). shorter: the card's shorter
    side in px, so every picture on a card is lit alike and the preview matches the saved card."""
    from PIL import ImageFilter

    far = SHADOW_FAR * shadow[0] / 100 * shorter
    soft = far * SHADOW_SOFT
    room = round(3 * soft) + 1
    mask = Image.new("L", (size[0] + 2 * room, size[1] + 2 * room))
    mask.paste(picture.getchannel("A").resize(size).point(lambda a: round(a * shadow[1] / 100)), (room, room))
    return mask.filter(ImageFilter.GaussianBlur(soft)), round(far) - room


def draw_picture(image: Image.Image, step: PictureStep) -> Image.Image:
    """The picture drawn in its box (stretched to it: its box keeps its proportions), on top."""
    try:
        picture = open_picture(step.path)
    except (OSError, ValueError):
        return image
    w, h = image.size
    x0, y0, x1, y1 = step.box
    left, top = round(x0 * w), round(y0 * h)
    pw, ph = max(1, round((x1 - x0) * w)), max(1, round((y1 - y0) * h))
    piece = picture.resize((pw, ph), Image.Resampling.LANCZOS)
    mode = image.mode
    out = image.convert("RGBA")
    if step.shadow:
        mask, at = shadow_mask(picture, (pw, ph), step.shadow, min(w, h))
        dark = Image.new("L", out.size)
        dark.paste(mask, (left + at, top + at))
        shade = Image.new("RGBA", out.size, (0, 0, 0, 0))
        shade.putalpha(dark)
        out = Image.alpha_composite(out, shade)
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    layer.paste(piece, (left, top))
    out = Image.alpha_composite(out, layer)
    return out if mode == "RGBA" else out.convert(mode if mode in ("RGB", "L") else "RGB")
