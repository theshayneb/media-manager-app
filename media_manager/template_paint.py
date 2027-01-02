"""Draws a filled template from its pieces (template_layers): on screen (the Fill view) and at full size (Save card),
the same way, so what you see is what's saved. Qt (QtGui only: also used off the main thread for saving)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPainter

from . import template_fill
from .card_edit import PictureStep, TextStep, open_picture, shadow_mask, text_document
from .template_fill import Placement
from .template_layers import Layers, TextInfo


def to_qimage(image) -> QImage:  # type: ignore[no-untyped-def]
    """A PIL picture as a QImage (RGBA kept)."""
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    return QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888).copy()


def to_pil(image: QImage):  # type: ignore[no-untyped-def]
    from PIL import Image

    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombuffer("RGBA", (image.width(), image.height()), bytes(image.constBits()), "raw", "RGBA",
                            image.bytesPerLine(), 1).copy()


# ------------------------------------------------------------------ fonts
def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_family(postscript: str) -> str:
    """The installed font family for a template's font ("Montserrat-Regular" → "Montserrat"; "" when this PC
    hasn't got it)."""
    base = _plain(postscript.split("-")[0])
    if not base:
        return ""
    families = QFontDatabase.families()
    plain = {_plain(f): f for f in families}
    if base in plain:
        return plain[base]
    # "QuicksandBook" → "Quicksand" (a weight in the name), the longest family that starts it
    best = max((k for k in plain if len(k) >= 4 and base.startswith(k)), key=len, default="")
    return plain.get(best, "")


@dataclass
class TextArea:
    """A template's text as it starts (step) and the font it asks for."""
    info: TextInfo
    step: TextStep   # box as fractions of the template; size in points (px_per_pt = dpi / 72)
    missing: str     # the template's font when this PC hasn't got it ("" = found)


def text_areas(layers: Layers, dpi: float) -> list[TextArea]:
    """Each live text: its TextStep, in the template's font (or the app's when it's missing)."""
    w, h = layers.size
    out = []
    per_pt = dpi / 72
    for info in layers.texts:
        family = find_family(info.font)
        font = QFont(family or QFont().family())
        font.setPixelSize(max(1, round(info.size)))
        font.setBold(info.bold)
        font.setItalic(info.italic)
        if info.point:  # one line from its anchor: room to grow sideways, its baseline kept
            ascent = QFontMetricsF(font).ascent()
            x, base = info.anchor
            top, bottom = base - ascent, base - ascent + max(info.leading, info.size * 1.3) * 3
            if info.align == "center":
                half = min(x, w - x)
                left, right = x - half, x + half
            elif info.align == "right":
                left, right = 0.0, x
            else:
                left, right = x, float(w)
        else:
            left, top, right, bottom = info.box
        step = TextStep(box=(left / w, top / h, right / w, bottom / h), text=info.text, family=font.family(),
                        size=info.size / per_pt, bold=info.bold, italic=info.italic, colour=info.colour,
                        align="left" if info.point and info.align == "justify" else info.align,
                        spacing=1.0, tracking=info.tracking, caps=info.caps,
                        leading=(info.leading / per_pt) if not info.point else 0.0)
        out.append(TextArea(info, step, "" if family else info.font))
    return out


# ------------------------------------------------------------------ drawing
class Pictures:
    """The pieces' pictures as QImages, at one size (screen: a smaller copy; saving: full size)."""

    def __init__(self, layers: Layers, scale: float = 1.0):
        from PIL import Image

        self.layers, self.scale = layers, scale
        self.slabs: dict[int, QImage] = {}
        self.masks: dict[int, QImage | None] = {}
        self.texts: dict[int, QImage | None] = {}

        def shrink(image):  # type: ignore[no-untyped-def]  # (or bigger, for saving above its own size)
            if abs(scale - 1) < 0.001:
                return image
            return image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                                Image.Resampling.LANCZOS)

        for kind, n in layers.pieces:
            if kind == "slab":
                slab = layers.slab(n)
                if slab is not None:  # (None: every layer in it taken off this card)
                    self.slabs[n] = to_qimage(shrink(slab))
            elif kind == "spot":
                mask = layers.mask(n)
                self.masks[n] = to_qimage(_alpha(shrink(mask))) if mask is not None else None
            else:
                picture = layers.text_picture(n)
                self.texts[n] = to_qimage(shrink(picture)) if picture is not None else None


def _alpha(mask):  # type: ignore[no-untyped-def]
    """An L mask as a white RGBA picture with that alpha (drawn with DestinationIn)."""
    from PIL import Image

    out = Image.new("RGBA", mask.size, (255, 255, 255, 0))
    out.putalpha(mask.convert("L"))
    return out


def paint(p: QPainter, page: QRectF, pictures: Pictures, places: list[Placement | None],
          photos: dict[str, QImage], steps: list[TextStep], areas: list[TextArea], dpi: float,
          show_text: bool = True, extras: list[tuple[PictureStep, QImage]] = ()) -> None:  # type: ignore[assignment]
    """The card in page (the template's whole picture fitted there): its pieces bottom to top, each photo cut to
    its spot's shape, each text as the template had it or as changed; the pictures put on it (extras) on top."""
    layers = pictures.layers
    w, h = layers.size
    sx, sy = page.width() / w, page.height() / h
    p.save()
    p.setClipRect(page)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    for kind, n in layers.pieces:
        if kind == "slab":
            image = pictures.slabs.get(n)
            if image is None:
                continue
            x, y = layers.slab_at[n] if n < len(layers.slab_at) else (0, 0)
            scale = pictures.scale
            p.drawImage(QRectF(page.left() + x * sx, page.top() + y * sy, image.width() / scale * sx,
                               image.height() / scale * sy), image)
        elif kind == "spot":
            place = places[n] if n < len(places) else None
            photo = photos.get(place.path) if place is not None else None
            if place is None or photo is None or photo.isNull():
                continue
            x0, y0, x1, y1 = layers.spot_boxes[n]
            r = QRectF(page.left() + x0 * sx, page.top() + y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy)
            iw, ih = max(1, round(r.width())), max(1, round(r.height()))
            piece = QImage(iw, ih, QImage.Format.Format_ARGB32_Premultiplied)
            piece.fill(Qt.GlobalColor.transparent)
            q = QPainter(piece)
            q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            c0, c1, c2, c3 = template_fill.crop_box((photo.width(), photo.height()), (x1 - x0, y1 - y0), place)
            q.drawImage(QRectF(0, 0, iw, ih), photo, QRectF(c0, c1, c2 - c0, c3 - c1))
            mask = pictures.masks.get(n)
            if mask is not None and layers.layered:
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                q.drawImage(QRectF(0, 0, iw, ih), mask)
            q.end()
            p.drawImage(r, piece)
        elif show_text:
            step = steps[n] if n < len(steps) else None
            area = areas[n] if n < len(areas) else None
            if step is None or area is None:
                continue
            original = pictures.texts.get(n)
            if step == area.step and original is not None:  # unchanged: exactly as Photoshop drew it
                x0, y0, x1, y1 = area.info.shown
                p.drawImage(QRectF(page.left() + x0 * sx, page.top() + y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy),
                            original)
            elif step.text.strip():
                draw_step(p, page, step, dpi)
    draw_pictures(p, page, extras)
    p.restore()


@lru_cache(maxsize=12)
def _shadow(path: str, _mtime: float, size: tuple[int, int], shadow: tuple[int, int], shorter: int
            ) -> tuple[QImage, int]:
    mask, at = shadow_mask(open_picture(path), size, shadow, shorter)
    return QImage(mask.tobytes(), mask.width, mask.height, mask.width, QImage.Format.Format_Alpha8).copy(), at


def draw_pictures(p: QPainter, page: QRectF, extras) -> None:  # type: ignore[no-untyped-def]
    """Pictures put on the card (a QR code, a small image), each in its box (fractions of the card), on top."""
    p.save()
    p.setClipRect(page)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for step, image in extras:
        if image is None or image.isNull():
            continue
        x0, y0, x1, y1 = step.box
        rect = QRectF(page.left() + x0 * page.width(), page.top() + y0 * page.height(),
                      (x1 - x0) * page.width(), (y1 - y0) * page.height())
        if step.shadow:
            try:
                dark, at = _shadow(step.path, os.path.getmtime(step.path),
                                   (max(1, round(rect.width())), max(1, round(rect.height()))), step.shadow,
                                   round(min(page.width(), page.height())))
                p.drawImage(rect.topLeft() + QPointF(at, at), dark)
            except (OSError, ValueError):  # (the file's gone since: no shadow, the picture as it was read)
                pass
        p.drawImage(rect, image)
    p.restore()


def draw_step(p: QPainter, page: QRectF, step: TextStep, dpi: float) -> None:
    """A text drawn in page; dpi: page pixels per inch of the card (its px per point = dpi / 72)."""
    x0, y0, x1, y1 = step.box
    left, top = page.left() + x0 * page.width(), page.top() + y0 * page.height()
    width, height = (x1 - x0) * page.width(), (y1 - y0) * page.height()
    doc = text_document(step, step.size * dpi / 72, width)
    p.save()
    p.translate(left, top)
    doc.drawContents(p, QRectF(0, 0, width, max(height, doc.size().height())))
    p.restore()


def render(layers: Layers, places: list[Placement | None], photos: dict[str, QImage], steps: list[TextStep],
           areas: list[TextArea], dpi: float, scale: float = 1.0,
           extras: list[tuple[PictureStep, QImage]] = ()) -> QImage:  # type: ignore[assignment]
    """The whole card at scale × the template's own pixels, on white (the photos, text and pictures put on it
    drawn at that size)."""
    w, h = round(layers.size[0] * scale), round(layers.size[1] * scale)
    out = QImage(w, h, QImage.Format.Format_ARGB32)
    out.fill(QColor("white"))
    p = QPainter(out)
    paint(p, QRectF(0, 0, w, h), Pictures(layers, scale), places, photos, steps, areas, dpi * scale, extras=extras)
    p.end()
    return out


