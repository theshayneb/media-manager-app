"""Fill a Photo Template (the user's approved mock-ups): the template big, in Photos' photo area like Edit, its photo
spots numbered; the photos below to choose from. Drag inside a spot to move its photo, scroll to zoom it; drag a
photo from below onto a spot, or a spot's photo onto another spot to swap them (or ⇄ Swap photos).

A PSD is drawn from its layers (template_layers, read once in the background and cached; until then its flat
picture): each photo cut to its spot's shape, under the layers above it; its text on the right ("Text on this card",
TextPanel) to change; a text's box dragged to move it, its side handles to make it wider or narrower (the text
re-wraps). Pictures put on the card (＋ Add picture…, or dropped from Explorer or the strip outside the spots): on
top of everything, dragged to move, a corner to resize, Delete removes ("Pictures on this card"). The Print size
row is Edit's (size, White border, Week): its frame on the card, dragged to move
it when the shapes differ. Save card makes the print copy "<size> - <template> - MM-DD-YYYY.jpg" in the Project
Life folder (template_paint.render → print_size.make_print → template_fill.write_card)."""

from __future__ import annotations

import copy
import os
from dataclasses import replace

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background

from . import card_edit, date_choice, icons, layouts, print_size, template_fill, template_layers, template_paint
from .card_edit import PictureStep, TextStep
from .card_tools import HANDLE_CURSORS, SNAP, ShadowControls, draw_centre_lines, draw_handles, handle_at
from .template_fill import Placement

PREVIEW = 1400  # the photos and the template are shown from copies this big
BLUE = QColor("#4a9e98")
ORANGE = QColor("#f0a04b")
MIME = "application/x-media-manager-photo"


def to_qimage(image) -> QImage:  # type: ignore[no-untyped-def]
    from photo_manager.ui.grid import pil_to_qimage

    return pil_to_qimage(image)


class Canvas(QWidget):
    """The card: the template with its spots and text, the photos drawn in them, Print size's frame."""

    def __init__(self, view: FillView):
        super().__init__(view)
        self.view = view
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setMinimumSize(300, 300)
        self.selected = 0
        self.picked = -1  # the picture put on the card that's chosen (view.extras)
        self._press: tuple[int, QPointF, Placement | None] | None = None
        self._frame_press: tuple[QPointF, tuple[float, float]] | None = None
        # a text's box or a picture being dragged: ("text"|"picture", n, handle ("" = move), start, its box, moved)
        self._box_press: tuple[str, int, str, QPointF, tuple, bool] | None = None
        self.centred = (False, False)  # the box being moved is in the card's middle: green lines (Edit's crop box's)

    # ------------------------------------------------------------ where things are
    def template_size(self) -> tuple[int, int]:
        layers = self.view.layers
        if layers is not None:
            return layers.size
        image = self.view.template_image
        return (image.width(), image.height()) if not image.isNull() else (0, 0)

    def page_rect(self) -> QRectF:
        """Where the whole template is drawn (room left round it for the print border)."""
        w, h = self.template_size()
        if not w or not h:
            return QRectF()
        area = QRectF(self.rect()).adjusted(24, 24, -24, -24)
        scale = min(area.width() / w, area.height() / h)
        return QRectF(QRectF(area.center().x() - w * scale / 2, area.center().y() - h * scale / 2, w * scale,
                             h * scale).toAlignedRect())  # (whole pixels: no seams at its edges)

    def to_page(self, box) -> QRectF:  # type: ignore[no-untyped-def]
        """A box in template px → on screen."""
        page = self.page_rect()
        w, h = self.template_size()
        sx, sy = page.width() / w, page.height() / h
        x0, y0, x1, y1 = box
        return QRectF(page.left() + x0 * sx, page.top() + y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy)

    def spot_rect(self, n: int) -> QRectF:
        layers = self.view.layers
        if layers is not None:
            return self.to_page(layers.spot_boxes[n]).intersected(self.page_rect())
        page, spot = self.page_rect(), self.view.spots[n]
        return QRectF(page.left() + spot.x * page.width(), page.top() + spot.y * page.height(),
                      spot.w * page.width(), spot.h * page.height())

    def spot_at(self, pos: QPointF) -> int:
        """The spot under pos (the top one where spots overlap)."""
        layers = self.view.layers
        order = [n for kind, n in layers.pieces if kind == "spot"] if layers is not None \
            else list(range(len(self.view.spots)))
        return next((n for n in reversed(order) if n < len(self.view.spots) and self.spot_rect(n).contains(pos)), -1)

    def text_rect(self, n: int) -> QRectF:
        view = self.view
        area, step = view.areas[n], view.steps[n]
        if step == area.step:
            return self.to_page(area.info.shown)
        page = self.page_rect()
        from .card_edit import text_document

        x0, y0, x1, y1 = step.box
        width = (x1 - x0) * page.width()
        doc = text_document(step, step.size * self.screen_dpi() / 72, width)
        doc.setTextWidth(-1)
        used = min(width, doc.idealWidth())
        left = page.left() + x0 * page.width()
        if step.align == "center":
            left += (width - used) / 2
        elif step.align == "right":
            left += width - used
        doc = text_document(step, step.size * self.screen_dpi() / 72, width)
        return QRectF(left, page.top() + y0 * page.height(), max(used, 8), max(doc.size().height(), 8))

    def text_box_rect(self, n: int) -> QRectF:
        """The chosen text's box: as wide as its step's box (where it wraps), as tall as its text."""
        from .card_edit import text_document

        page, step = self.page_rect(), self.view.steps[n]
        x0, y0, x1, _y1 = step.box
        width = (x1 - x0) * page.width()
        doc = text_document(step, step.size * self.screen_dpi() / 72, width)
        return QRectF(page.left() + x0 * page.width(), page.top() + y0 * page.height(), width,
                      max(doc.size().height(), 8))

    def text_at(self, pos: QPointF) -> int:
        view = self.view
        if view.layers is None:
            return -1
        current = view.text_panel.current
        if 0 <= current < len(view.steps) and current not in view.removed_texts \
                and self.text_box_rect(current).adjusted(-4, -4, 4, 4).contains(pos):
            return current
        return next((n for n in range(len(view.areas)) if n not in view.removed_texts
                     and self.text_rect(n).adjusted(-4, -4, 4, 4).contains(pos)), -1)

    def extra_rect(self, n: int) -> QRectF:
        page = self.page_rect()
        x0, y0, x1, y1 = self.view.extras[n].box
        return QRectF(page.left() + x0 * page.width(), page.top() + y0 * page.height(), (x1 - x0) * page.width(),
                      (y1 - y0) * page.height())

    def extra_at(self, pos: QPointF) -> int:
        """The top picture put on the card under pos, -1 = none."""
        return next((n for n in reversed(range(len(self.view.extras))) if self.extra_rect(n).contains(pos)), -1)

    def _grab_at(self, pos: QPointF) -> tuple[str, int, str] | None:
        """What a press at pos takes hold of: the chosen picture's or text's handle, a picture, the chosen text."""
        view = self.view
        if 0 <= self.picked < len(view.extras):
            corner = handle_at(self.extra_rect(self.picked), pos)
            if corner:
                return ("picture", self.picked, corner)
        current = view.text_panel.current
        if view.layers is not None and 0 <= current < len(view.steps):
            side = handle_at(self.text_box_rect(current).adjusted(-4, -4, 4, 4), pos, sides=True)
            if side:
                return ("text", current, side)
        n = self.extra_at(pos)
        if n >= 0:
            return ("picture", n, "")
        return None

    def screen_dpi(self) -> float:
        """Screen px per inch of the card."""
        w, _h = self.template_size()
        return self.view.dpi * self.page_rect().width() / w if w else self.view.dpi

    def frame_rect(self) -> QRectF:
        """Print size's frame (what's printed, inside the border), on whole pixels."""
        box = self.view.print_box()
        return QRectF(self.to_page(box).toAlignedRect()) if box else QRectF()

    # ------------------------------------------------------------ drawing
    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#1b1c1f"))
        page = self.page_rect()
        if page.isEmpty():
            p.end()
            return
        view = self.view
        if view.pictures is not None:
            p.fillRect(page, QColor("white"))
            template_paint.paint(p, page, view.pictures, view.places, view.shown_photos(), view.steps, view.areas,
                                 self.screen_dpi(), extras=view.shown_extras())
        else:  # its flat picture, until its layers are read
            p.drawImage(page, view.template_image)
            for n, place in enumerate(view.places):
                r = self.spot_rect(n)
                photo = view.photo_image(place.path) if place else None
                if photo is not None and not photo.isNull():
                    x0, y0, x1, y1 = template_fill.crop_box((photo.width(), photo.height()), (r.width(), r.height()),
                                                            place)
                    p.drawImage(r, photo, QRectF(x0, y0, x1 - x0, y1 - y0))
            template_paint.draw_pictures(p, page, view.shown_extras())
        self._paint_print(p, page)
        badge = QFont(self.font())
        badge.setBold(True)
        for n, place in enumerate(view.places):
            r = self.spot_rect(n)
            if place is None:
                p.fillRect(r, QColor(255, 255, 255, 60))
                p.setPen(QPen(ORANGE, 1.5, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r)
                p.setPen(ORANGE)
                p.drawText(r, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, "Drag a photo here")
            if n == self.selected:
                p.setPen(QPen(BLUE, 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r)
            b = QRectF(r.left() + 8, r.top() + 8, 26, 26)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawEllipse(b)
            p.setPen(QColor("white"))
            p.setFont(badge)
            p.drawText(b, Qt.AlignmentFlag.AlignCenter, str(n + 1))
        if view.layers is not None:  # the text areas: dashed; the one being changed orange, with its handles
            for n in range(len(view.areas)):
                if n in view.removed_texts:  # (taken off the card: no box)
                    continue
                p.setBrush(Qt.BrushStyle.NoBrush)
                if n == view.text_panel.current:
                    draw_handles(p, self.text_box_rect(n).adjusted(-4, -4, 4, 4), sides=True, colour=ORANGE.name())
                    continue
                p.setPen(QPen(QColor(128, 128, 128, 200), 1.2, Qt.PenStyle.DashLine))
                p.drawRect(self.text_rect(n).adjusted(-4, -4, 4, 4))
        if 0 <= self.picked < len(view.extras):
            draw_handles(p, self.extra_rect(self.picked))
        hovered = view.hovered_rect()
        if hovered is not None:  # "Layers on this card": the row under the mouse, outlined (blue dashes)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(BLUE, 2, Qt.PenStyle.DashLine))
            p.drawRect(hovered.adjusted(-3, -3, 3, 3))
        if self._box_press is not None and self._box_press[5]:
            draw_centre_lines(p, page, self.centred)
        if view.loading:
            p.setPen(QColor("#e6e7ea"))
            note = QRectF(page.left(), page.bottom() + 2, page.width(), 20)
            p.drawText(note, Qt.AlignmentFlag.AlignCenter,
                       "Reading the template's layers (its text, its spots' shapes)…")
        p.end()

    def _paint_print(self, p: QPainter, page: QRectF) -> None:
        """Print size: outside the frame dimmed; the white border drawn round it as it will print."""
        frame = self.frame_rect()
        if frame.isEmpty():
            return
        size, border = self.view.chosen_size(), self.view.border.isChecked()
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        inner = QPainterPath()
        inner.addRect(frame)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)  # (no seams where the band meets the page)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawPath(outside.subtracted(inner).intersected(self._page_path(page)))
        if border:
            pw, _ph = size.photo_part(True)
            b = print_size.BORDER / pw * frame.width()
            band = QPainterPath()
            band.addRect(frame.adjusted(-b, -b, b, b))
            band = band.subtracted(inner)
            p.setBrush(QColor("white"))
            p.drawPath(band)
        p.restore()

    @staticmethod
    def _page_path(page: QRectF) -> QPainterPath:
        path = QPainterPath()
        path.addRect(page)
        return path

    # ------------------------------------------------------------ the mouse
    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        pos = event.position()
        if event.button() == Qt.MouseButton.RightButton:
            n = self.extra_at(pos)
            if n >= 0:
                self.picked = n
                self.view.changed()
                menu = QMenu(self)
                menu.addAction("Remove picture", lambda: self.view.remove_picture(n))
                menu.exec(event.globalPosition().toPoint())
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        grab = self._grab_at(pos)
        if grab is not None:
            kind, n, handle = grab
            if kind == "picture":
                self.picked = n
                box = self.view.extras[n].box
            else:
                box = self.view.steps[n].box
            self._box_press = (kind, n, handle, pos, box, False)
            self.view.changed()
            return
        if self.picked >= 0:
            self.picked = -1
            self.view.changed()
        t = self.text_at(pos)
        if t >= 0:
            self.view.text_panel.select(t, focus=True)
            self._box_press = ("text", t, "", pos, self.view.steps[t].box, False)
            self.update()
            return
        n = self.spot_at(pos)
        if n < 0:
            if self.view.frame_movable():  # outside the spots: Print size's frame moves (where the shapes differ)
                self._frame_press = (pos, self.view.frame_at)
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            return
        self.selected = n
        place = self.view.places[n]
        self._press = (n, pos, copy.copy(place) if place else None)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._box_press is not None:
            self._drag_box(event.position())
            return
        if self._frame_press is not None:
            start, (ax, ay) = self._frame_press
            frame, page = self.frame_rect(), self.page_rect()
            room_x, room_y = page.width() - frame.width(), page.height() - frame.height()
            d = event.position() - start
            fx = ax + (d.x() / room_x if room_x > 1 else 0)
            fy = ay + (d.y() / room_y if room_y > 1 else 0)
            self.view.frame_at = (min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0))
            self.update()
            return
        if self._press is None:
            pos = event.position()
            grab = self._grab_at(pos)
            if grab is not None:
                self.setCursor(HANDLE_CURSORS.get(grab[2], Qt.CursorShape.SizeAllCursor))
                return
            self.setCursor(Qt.CursorShape.IBeamCursor if self.text_at(pos) >= 0 else
                           Qt.CursorShape.OpenHandCursor if self.spot_at(pos) >= 0 else
                           Qt.CursorShape.SizeAllCursor if self.view.frame_movable() and
                           self.page_rect().contains(pos) else Qt.CursorShape.ArrowCursor)
            return
        n, start, before = self._press
        place = self.view.places[n]
        photo = self.view.photo_image(place.path) if place else None
        if place is None or before is None or photo is None:
            return
        place.cx, place.cy = before.cx, before.cy
        r = self.spot_rect(n)
        if self.view.layers is not None:
            r = self.to_page(self.view.layers.spot_boxes[n])
        d = event.position() - start
        template_fill.moved(place, (photo.width(), photo.height()), (r.width(), r.height()), d.x(), d.y())
        self.setCursor(Qt.CursorShape.ClosedHandCursor if self.spot_at(event.position()) in (n, -1)
                       else Qt.CursorShape.DragMoveCursor)
        self.update()

    def _drag_box(self, pos: QPointF) -> None:
        """A text's box or a picture moved (or resized by its handle) as the mouse goes."""
        kind, n, handle, start, box, moved = self._box_press  # type: ignore[misc]
        if not moved and (pos - start).manhattanLength() < 3:
            return  # (a click: a text stays exactly as the template drew it)
        self._box_press = (kind, n, handle, start, box, True)
        page = self.page_rect()
        if page.width() <= 0 or page.height() <= 0:
            return
        dx, dy = (pos.x() - start.x()) / page.width(), (pos.y() - start.y()) / page.height()
        view = self.view
        near = (SNAP / page.width(), SNAP / page.height())
        if kind == "picture":
            if handle:
                new = card_edit.resize_box(box, handle, dx, dy, (page.width(), page.height()))
                self.centred = card_edit.is_centred(new)
            else:
                new, self.centred = card_edit.snap_centre(card_edit.move_box(box, dx, dy), *near)
            view.extras[n] = replace(view.extras[n], box=new)
        else:
            x0, y0, x1, y1 = box
            least = 24 / page.width()  # (never narrower than this on screen)
            if "l" in handle:
                x0 = min(x0 + dx, x1 - least)
            elif "r" in handle:
                x1 = max(x1 + dx, x0 + least)
            if not handle:
                (x0, y0, x1, y1), _c = self._snap_text(n, card_edit.move_box(box, dx, dy))
            view.steps[n] = replace(view.steps[n], box=(x0, y0, x1, y1))
            step = view.steps[n]
            self.centred = card_edit.text_centred(step, (page.width(), page.height()),
                                                  step.size * self.screen_dpi() / 72)
        self.update()

    def _snap_text(self, n: int, box: tuple) -> tuple[tuple, tuple[bool, bool]]:
        """A text being moved: its words (as they're drawn) snap to the card's middle."""
        page, step = self.page_rect(), self.view.steps[n]
        return card_edit.snap_text(step, box, (page.width(), page.height()), step.size * self.screen_dpi() / 72, SNAP)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.unsetCursor()
        if self._box_press is not None:
            self.centred = (False, False)
            self.update()
            kind, _n, _handle, _start, _box, moved = self._box_press
            self._box_press = None
            if moved:
                self.view.changed()
            return
        if self._frame_press is not None:
            self._frame_press = None
            return
        if self._press is None:
            return
        n, _start, before = self._press
        self._press = None
        other = self.spot_at(event.position())
        if other >= 0 and other != n:  # dropped on another spot: swap them
            if before is not None:
                self.view.places[n] = before
            self.view.swap(n, other)
            self.selected = other
        self.view.changed()

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self.spot_at(event.position())
        place = self.view.places[n] if n >= 0 else None
        if place is None:
            return
        place.zoom = min(6.0, max(1.0, place.zoom * 1.1 ** (event.angleDelta().y() / 120)))
        self.selected = n
        self.update()

    # ------------------------------------------------------------ photos dropped from the strip, pictures from Explorer
    @staticmethod
    def _files(event) -> list[str]:  # type: ignore[no-untyped-def]
        data = event.mimeData()
        if not data.hasUrls():
            return []
        return [u.toLocalFile() for u in data.urls() if u.isLocalFile() and card_edit.is_picture(u.toLocalFile())]

    def _at(self, pos: QPointF) -> tuple[float, float]:
        page = self.page_rect()
        if page.width() <= 0:
            return (0.5, 0.5)
        return (min(max((pos.x() - page.left()) / page.width(), 0.0), 1.0),
                min(max((pos.y() - page.top()) / page.height(), 0.0), 1.0))

    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(MIME) or self._files(event):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if (event.mimeData().hasFormat(MIME) or self._files(event)) and self.page_rect().contains(event.position()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        """A photo from the strip: into the spot it's dropped on (elsewhere on the card: put on it as a picture);
        pictures from Explorer: put on the card where they're dropped."""
        pos = event.position()
        if event.mimeData().hasFormat(MIME):
            path = bytes(event.mimeData().data(MIME)).decode("utf-8")
            n = self.spot_at(pos)
            if n >= 0:
                self.view.put(path, n)
            else:
                self.view.add_picture(path, self._at(pos))
            event.acceptProposedAction()
            return
        files = self._files(event)
        for path in files:
            self.view.add_picture(path, self._at(pos))
        if files:
            event.acceptProposedAction()



def _log(text: str) -> None:
    """Bug 59: what went wrong with the strip's pictures, in cache_dir()/fill.log (newest last)."""
    from datetime import datetime

    from .settings import cache_dir

    try:
        with open(cache_dir() / "fill.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")
    except OSError:
        pass

class PhotoStrip(QListWidget):
    """The photos to choose from; dragged onto a spot (or double-clicked: into the selected spot)."""

    def __init__(self) -> None:
        super().__init__()
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setIconSize(QSize(96, 72))
        self.setFixedHeight(100)
        # Every photo the same slot (Bug 41: thumbnails arriving later at other shapes were drawn on top of each
        # other, as Qt didn't lay the strip out again)
        self.setGridSize(QSize(104, 80))
        self.setUniformItemSizes(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def mimeData(self, items) -> QMimeData:  # type: ignore[no-untyped-def]  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(MIME, items[0].data(Qt.ItemDataRole.UserRole).encode("utf-8"))
        return data


class TextPanel(QFrame):
    """"Text on this card" (the user's approved mock-up): each of the template's texts in a box to change, and the
    chosen one's font, size, alignment, bold/italic and colour; Back to the template's text."""

    def __init__(self, view: FillView):
        super().__init__(view)
        self.view = view
        self.current = -1
        self.edits: list[QPlainTextEdit] = []
        self.setFixedWidth(320)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        title = QLabel("Text on this card")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        hint = QLabel("The template's own text, ready to change. Click text on the card or a box here. Select "
                      "words to make just them B or I.")
        self.title, self.hint = title, hint
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(placeholder-text);")
        self.boxes = QVBoxLayout()
        self.boxes.setSpacing(6)
        holder = QWidget()
        holder.setLayout(self.boxes)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(holder)
        self.scroll = scroll

        self.which = QLabel("")
        self.which.setFont(font)
        self.font_box = QFontComboBox()
        self.font_box.currentFontChanged.connect(lambda f: self._style(family=f.family()))
        self.size = QDoubleSpinBox()
        self.size.setRange(2, 400)
        self.size.setDecimals(1)
        self.size.setSuffix(" pt")
        self.size.valueChanged.connect(lambda v: self._style(size=float(v)))
        self.aligns = QButtonGroup(self)
        self.align_buttons: dict[str, QToolButton] = {}
        row = QHBoxLayout()
        row.addWidget(self.size)
        for key, label, tip in (("left", "≡L", "Left"), ("center", "≡C", "Centre"), ("right", "≡R", "Right"),
                                ("justify", "≡J", "Justify")):
            b = QToolButton()
            b.setText(label)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.clicked.connect(lambda _c, key=key: self._style(align=key))
            self.aligns.addButton(b)
            self.align_buttons[key] = b
            row.addWidget(b)
        self.bold = QToolButton()
        self.bold.setText("B")
        self.bold.setCheckable(True)
        self.bold.clicked.connect(lambda on: self._bold_italic("bold", bool(on)))
        self.italic = QToolButton()
        self.italic.setText("I")
        self.italic.setCheckable(True)
        self.italic.clicked.connect(lambda on: self._bold_italic("italic", bool(on)))
        row.addWidget(self.bold)
        row.addWidget(self.italic)
        self.colours = QHBoxLayout()
        self.colours.setSpacing(4)
        self.back = QPushButton("↺  Back to the template's text")
        self.back.clicked.connect(self.reset)
        self.missing = QLabel("")
        self.missing.setWordWrap(True)
        self.missing.setStyleSheet("color: palette(placeholder-text);")

        style = QWidget()
        form = QVBoxLayout(style)
        form.setContentsMargins(0, 0, 0, 0)
        form.addWidget(self.which)
        for label, widget in (("Font", self.font_box),):
            line = QHBoxLayout()
            line.addWidget(QLabel(label))
            line.addWidget(widget, 1)
            form.addLayout(line)
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("Size"))
        size_row.addLayout(row, 1)
        form.addLayout(size_row)
        colour_row = QHBoxLayout()
        colour_row.addWidget(QLabel("Colour"))
        colour_row.addLayout(self.colours, 1)
        form.addLayout(colour_row)
        form.addWidget(self.back)
        self.style_box = style

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(scroll, 1)
        self.layers_box = LayersBox(view)  # "Layers on this card": under the text list (the approved mock-up)
        layout.addWidget(self.layers_box)
        layout.addWidget(style)
        layout.addWidget(self.missing)
        self._quiet = False

    def fill(self) -> None:
        """The view's texts (after its layers are read)."""
        while self.boxes.count():
            item = self.boxes.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.edits = []
        for n, step in enumerate(self.view.steps):
            edit = QPlainTextEdit(step.text)
            edit.setTabChangesFocus(True)
            card_edit.put_spans(edit.document(), step.bold, step.italic, step.spans)
            lines = max(1, min(6, step.text.count("\n") + 1 + len(step.text) // 40))
            edit.setFixedHeight(int(edit.fontMetrics().lineSpacing() * lines + 14))
            edit.textChanged.connect(lambda n=n: self._typed(n))
            edit.installEventFilter(self)
            edit.setVisible(n not in self.view.removed_texts)  # (taken off the card: "Layers on this card")
            self.boxes.addWidget(edit)
            self.edits.append(edit)
        self.boxes.addStretch(1)
        missing = sorted({a.missing for a in self.view.areas if a.missing})
        self.missing.setText(("Not on this PC: " + ", ".join(missing) + " — a close font is used instead when "
                              "you change that text.") if missing else "")
        self.current = -1
        shown = [n for n in range(len(self.edits)) if n not in self.view.removed_texts]
        self.select(shown[0] if shown else -1)
        texts = bool(shown)
        for widget in (self.title, self.hint, self.scroll):
            widget.setVisible(texts)
        missing_left = sorted({a.missing for n, a in enumerate(self.view.areas)
                               if a.missing and n not in self.view.removed_texts})
        self.missing.setVisible(bool(missing_left))
        self.layers_box.fill()
        if not texts:
            self.style_box.setVisible(False)
        self.setVisible(texts or self.layers_box.has_parts())
        self.view.show_side()

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.FocusIn and obj in self.edits:
            self.select(self.edits.index(obj))
        return False

    def select(self, n: int, focus: bool = False) -> None:
        if n == self.current and not focus:
            return
        self.current = n
        for i, edit in enumerate(self.edits):
            edit.setStyleSheet("QPlainTextEdit { border: 2px solid #f0a04b; }" if i == n else "")
        self.style_box.setEnabled(n >= 0)
        if n < 0:
            self.view.canvas.update()
            return
        step = self.view.steps[n]
        self._quiet = True
        self.which.setText(f"Text {n + 1}")
        from PySide6.QtGui import QFont as _QFont

        self.font_box.setCurrentFont(_QFont(step.family))
        self.size.setValue(step.size)
        self.align_buttons.get(step.align, self.align_buttons["left"]).setChecked(True)
        self.bold.setChecked(step.bold)
        self.italic.setChecked(step.italic)
        self._show_colours(step.colour)
        self._quiet = False
        if focus:
            self.edits[n].setFocus()
        self.view.canvas.update()

    def _show_colours(self, current: str) -> None:
        while self.colours.count():
            item = self.colours.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        colours = list(dict.fromkeys([a.step.colour for a in self.view.areas] + ["#000000", "#ffffff", current]))
        for colour in colours[:7]:
            b = QToolButton()
            b.setFixedSize(22, 22)
            ring = "2px solid #4a9e98" if colour.lower() == current.lower() else "1px solid #777"
            b.setStyleSheet(f"QToolButton {{ background: {colour}; border: {ring}; border-radius: 11px; }}")
            b.setToolTip(colour)
            b.clicked.connect(lambda _c, colour=colour: self._style(colour=colour))
            self.colours.addWidget(b)
        pick = QToolButton()
        pick.setText("＋ pick")
        pick.setAutoRaise(True)
        pick.clicked.connect(self._pick)
        self.colours.addWidget(pick)
        self.colours.addStretch(1)

    def _pick(self) -> None:
        if self.current < 0:
            return
        colour = QColorDialog.getColor(QColor(self.view.steps[self.current].colour), self, "Text colour")
        if colour.isValid():
            self._style(colour=colour.name())

    def _typed(self, n: int) -> None:
        if self._quiet or n >= len(self.view.steps):
            return
        step = self.view.steps[n]
        spans = card_edit.spans_of(self.edits[n].document(), step.bold, step.italic)
        self.view.steps[n] = replace(step, text=self.edits[n].toPlainText(), spans=spans)
        self.select(n)
        self.view.canvas.update()

    def _bold_italic(self, which: str, on: bool) -> None:
        """B / I: just the words selected in the text's box here, if any; else all of the text."""
        n = self.current
        if n < 0 or self._quiet:
            return
        edit = self.edits[n]
        if card_edit.toggle_selection(edit, which):
            button = self.bold if which == "bold" else self.italic
            button.setChecked(not on)  # (the whole text's stays as it was)
            self._typed(n)
            return
        step = self.view.steps[n]
        new = (on, step.italic) if which == "bold" else (step.bold, on)
        spans = card_edit.rebase_spans(step.spans, (step.bold, step.italic), new)
        self._quiet = True
        card_edit.put_spans(edit.document(), *new, spans)
        self._quiet = False
        self.view.steps[n] = replace(step, bold=new[0], italic=new[1], spans=spans)
        self.view.canvas.update()

    def _style(self, **change) -> None:  # type: ignore[no-untyped-def]
        if self._quiet or self.current < 0:
            return
        self.view.steps[self.current] = replace(self.view.steps[self.current], **change)
        if "colour" in change:
            self._show_colours(change["colour"])
        self.view.canvas.update()

    def reset(self) -> None:
        """The chosen text back as the template has it."""
        n = self.current
        if n < 0:
            return
        self.view.steps[n] = self.view.areas[n].step
        self._quiet = True
        self.edits[n].setPlainText(self.view.steps[n].text)
        card_edit.put_spans(self.edits[n].document(), self.view.steps[n].bold, self.view.steps[n].italic, ())
        self._quiet = False
        self.current = -1
        self.select(n)


class LayerRow(QFrame):
    """A row of "Layers on this card"; hovering it outlines its layer on the card."""

    def __init__(self, view: FillView, key: tuple[str, int]):
        super().__init__()
        self.view, self.key = view, key

    def enterEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.view.hover(self.key)

    def leaveEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.view.hover(None)


class _Elided(QLabel):
    """A name cut with … to the room it has (Bug 44: a long layer name pushed the list sideways)."""

    def __init__(self, text: str):
        super().__init__(text)
        self.full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(20)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, self.width()))


class LayersBox(QWidget):
    """"Layers on this card" (the user's approved mock-up, 0.7.88): the template's picture layers, top first, each
    with a small picture; ✕ takes one off this card only (the template file is never changed), ↺ Bring back (or
    Ctrl+Z) puts it back; hovering a row outlines it on the card."""

    def __init__(self, view: FillView):
        super().__init__()
        self.view = view
        title = QLabel("Layers on this card")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        hint = QLabel("The template's pictures and icons. ✕ takes one off this card (the template stays as it is). "
                      "Hover = shown on the card.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        self.rows.setContentsMargins(0, 0, 0, 0)
        holder = QWidget()
        holder.setLayout(self.rows)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # (Bug 44: names cut with …)
        self.scroll.setWidget(holder)
        self.scroll.setMaximumHeight(260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 4)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.scroll)
        layout.addStretch(1)  # (no text on the card: the box stays at the top, not spread out)
        self.holder = holder
        self.setVisible(False)

    def has_parts(self) -> bool:
        layers = self.view.base_layers
        return layers is not None and (bool(layers.parts) or bool(self.view.areas))

    def fill(self) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()  # (gone at once, not when Qt deletes it)
                item.widget().deleteLater()
        view, layers = self.view, self.view.base_layers
        if not self.has_parts():
            self.setVisible(False)
            return
        from .layouts_panel import short

        rows: list[tuple[tuple[str, int], str, QPixmap | None]] = []
        for n, area in enumerate(view.areas):  # the template's texts (taken off whole, box and all: 0.7.89)
            first = area.info.text.strip().splitlines()[0] if area.info.text.strip() else "text"
            rows.append((("text", n), f"Text: “{short(first, 24)}”", view.text_picture(n)))
        for n, part in enumerate(layers.parts):  # type: ignore[union-attr]
            rows.append((("part", n), part.name, view.part_picture(n)))
        for key, label, picture in rows:
            gone = view.is_removed(key)
            row = LayerRow(view, key)
            line = QHBoxLayout(row)
            line.setContentsMargins(4, 2, 2, 2)
            thumb = QLabel()
            thumb.setFixedSize(36, 36)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background: white; border-radius: 3px;")
            if picture is not None:
                thumb.setPixmap(picture)
            name = _Elided(label)
            name.setToolTip(label)
            if gone:
                strike = name.font()
                strike.setStrikeOut(True)
                name.setFont(strike)
                name.setStyleSheet("color: palette(placeholder-text);")
            button = QToolButton()
            button.setAutoRaise(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if gone:
                button.setText("↺ Bring back")
                button.setStyleSheet("color: #7cb0ff;")
                button.setToolTip("Put this back on the card")
                button.clicked.connect(lambda _c=False, k=key: view.bring_back(k))
            else:
                button.setText("✕")
                button.setToolTip("Take this off the card (the template stays as it is)")
                button.clicked.connect(lambda _c=False, k=key: view.remove(k))
            line.addWidget(thumb)
            line.addWidget(name, 1)
            line.addWidget(button)
            self.rows.addWidget(row)
        self.setVisible(True)
        rows = [self.rows.itemAt(i).widget() for i in range(self.rows.count())]
        tall = sum(r.sizeHint().height() for r in rows) + self.rows.spacing() * max(0, len(rows) - 1)
        self.scroll.setFixedHeight(min(260, tall + 4))  # (as tall as its rows; more than that scrolls)


class PicturesBox(QFrame):
    """"Pictures on this card" (the user's approved mock-up): each picture put on the card, ✕ to take it off."""

    def __init__(self, view: FillView):
        super().__init__(view)
        self.view = view
        self.setFrameShape(QFrame.Shape.StyledPanel)
        title = QLabel("Pictures on this card")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        hint = QLabel("Drag to move · a corner to resize · Delete removes")
        hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.addWidget(title)
        layout.addLayout(self.rows)
        self.shadow = ShadowControls(QCheckBox("Shadow"), wide=False)
        self.shadow.changed.connect(view.set_shadow)
        layout.addWidget(self.shadow)
        layout.addWidget(hint)
        self.setVisible(False)

    def fill(self) -> None:
        picked = self.view.canvas.picked
        self.shadow.show_step(self.view.extras[picked] if 0 <= picked < len(self.view.extras) else None)
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        view = self.view
        for n, step in enumerate(view.extras):
            row = QFrame()
            chosen = n == view.canvas.picked
            row.setStyleSheet("QFrame { border: 2px solid #4a9e98; border-radius: 3px; }" if chosen else "")
            line = QHBoxLayout(row)
            line.setContentsMargins(4, 2, 2, 2)
            thumb = QLabel()
            image = view.extra_image(step.path)
            if image is not None and not image.isNull():
                thumb.setPixmap(QPixmap.fromImage(image).scaled(QSize(28, 28), Qt.AspectRatioMode.KeepAspectRatio,
                                                                Qt.TransformationMode.SmoothTransformation))
            thumb.setFixedSize(30, 30)
            thumb.setStyleSheet("border: none;")
            name = QLabel(os.path.basename(step.path))
            name.setToolTip(step.path)
            name.setStyleSheet("border: none;")
            name.mousePressEvent = lambda _e, n=n: view.pick_picture(n)  # type: ignore[method-assign]
            thumb.mousePressEvent = lambda _e, n=n: view.pick_picture(n)  # type: ignore[method-assign]
            remove = QToolButton()
            remove.setText("✕")
            remove.setAutoRaise(True)
            remove.setToolTip("Take this picture off the card")
            remove.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            remove.clicked.connect(lambda _c=False, n=n: view.remove_picture(n))
            line.addWidget(thumb)
            line.addWidget(name, 1)
            line.addWidget(remove)
            self.rows.addWidget(row)
        self.setVisible(bool(view.extras))


class FillView(QWidget):
    finished = Signal(str)  # "save" | "cancel"

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.bg = Background(2)
        self.template: layouts.Template | None = None
        self.template_image = QImage()
        self.spots: list[layouts.Pocket] = []
        self.places: list[Placement | None] = []
        self.candidates: list[str] = []
        self.photos_model = lambda: None  # (Photos' model, set by FillMode: the grid's thumbnails)
        self._photos: dict[str, QImage] = {}
        self._thumbs: dict[str, QPixmap] = {}
        self._loading: set[str] = set()
        self.save_note = lambda: ""  # where it goes ("Saves … in Project Life · …"), set by FillMode
        self.fill_weeks = lambda: None  # FillMode: the Week list for photo 1
        # Its layers (template_layers), when read: drawn from them; else its flat picture
        self.layers: template_layers.Layers | None = None
        self.pictures: template_paint.Pictures | None = None
        self.areas: list[template_paint.TextArea] = []
        self.steps: list[TextStep] = []
        self.loading = False
        self.dpi = 300.0  # the template's pixels per inch (its pixels / the inches in its name)
        self.frame_at = (0.5, 0.5)  # Print size's frame, in the room left over
        self.extras: list[PictureStep] = []  # pictures put on the card (boxes: fractions of the template)
        self._extra_images: dict[str, QImage] = {}
        # "Layers on this card": the template's own pieces (base_layers) and the parts taken off (layers = without)
        self.base_layers: template_layers.Layers | None = None
        self.removed: set[int] = set()
        self.removed_texts: dict[int, TextStep] = {}  # texts taken off (their step before, for Bring back)
        self.removed_order: list[tuple[str, int]] = []  # (Ctrl+Z brings the last back)
        self.hovered: tuple[str, int] | None = None
        self._part_pictures: dict[int, QPixmap] = {}

        self.title = QLabel("")
        font = self.title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() + 1)
        self.title.setFont(font)
        self.swap_btn = QPushButton("⇄  Swap photos")
        self.swap_btn.setToolTip("Swap the selected spot's photo with the next spot's")
        self.swap_btn.clicked.connect(self.swap_selected)
        self.add_btn = QPushButton("＋  Insert")  # (the user's word, 0.7.96)
        self.add_btn.setToolTip("Put a picture on the card: a QR code, a small image (or drag one onto the card "
                                "from Explorer)")
        from . import card_picker

        card_picker.add_menu(self.add_btn, self.add_picture, self.choose_file, self._photo_day)
        self.open_btn = QPushButton("Open")  # (open_with.open_label; the top bar's Open icon, the user's request)
        icons.put(self.open_btn, "open")
        self.open_btn.setToolTip("Open the template itself in the External Editor")
        self.open_btn.clicked.connect(self.open_template)
        self.open_more = QToolButton()
        self.open_more.setText("▾")
        self.open_more.setToolTip("Open with another program")
        more = QMenu(self.open_more)
        more.addAction("Open with…", self.open_template_with)
        self.open_more.setMenu(more)
        self.open_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        for b in (self.swap_btn, self.add_btn, self.open_btn, self.open_more):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.swap_btn)
        top.addWidget(self.add_btn)
        top.addWidget(self.open_btn)
        top.addWidget(self.open_more)
        top.setSpacing(4)

        # Print size (Edit's row, the user's request): one button per size, White border, the week
        prow = QHBoxLayout()
        prow.addWidget(QLabel("Print size:"))
        self.sizes = QButtonGroup(self)
        self.sizes.setExclusive(True)
        self.size_buttons: dict[str, QPushButton] = {}
        for size in print_size.SIZES:
            button = QPushButton(f"{size.name} ({size.shape})")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.sizes.addButton(button)
            self.size_buttons[size.name] = button
            prow.addWidget(button)
        self.size_buttons[print_size.SIZES[0].name].setChecked(True)
        self.border = QCheckBox("White border")
        self.border.setChecked(True)
        self.border.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.week = QComboBox()
        self.week.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.week.setMinimumContentsLength(30)
        self.week.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.week.setToolTip("The week of the scrapbook this card is for: it gets a date taken in that week")
        prow.addWidget(self.border)
        prow.addWidget(QLabel("  Date:"))  # (as Edit's Print size: the user's request, 0.7.84)
        prow.addWidget(self.week)
        prow.addStretch(1)
        self.sizes.buttonToggled.connect(lambda _b, on: self._size_changed() if on else None)
        self.border.toggled.connect(lambda _on: self._size_changed())
        self.week.currentIndexChanged.connect(lambda _i: self.changed())

        self.canvas = Canvas(self)
        self.text_panel = TextPanel(self)
        self.text_panel.setVisible(False)
        self.pictures_box = PicturesBox(self)
        self.side = QWidget()
        self.side.setFixedWidth(320)
        side = QVBoxLayout(self.side)
        side.setContentsMargins(0, 0, 0, 0)
        side.addWidget(self.text_panel, 1)
        side.addWidget(self.pictures_box)
        side.addStretch(0)
        middle = QHBoxLayout()
        middle.addWidget(self.canvas, 1)
        middle.addWidget(self.side)
        self.choose = QLabel("Photos to choose from:")
        self.choose.setStyleSheet("color: palette(placeholder-text);")
        self.strip = PhotoStrip()
        self.strip.itemDoubleClicked.connect(
            lambda item: self.put(item.data(Qt.ItemDataRole.UserRole), self.canvas.selected))
        self.hint = QLabel("Drag inside a spot to move the photo · scroll to zoom it · drag a photo from below onto a "
                           "spot, or onto another spot to swap · click text to change it, drag it to move it · "
                           "drop pictures from Explorer onto the card")
        self.hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")

        self.note = QLabel("")
        self.note.setStyleSheet("color: palette(placeholder-text);")
        self.note.setWordWrap(True)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self.finished.emit("cancel"))
        self.save_btn = QPushButton("Save card")
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet("QPushButton { background: #4a9e98; color: white; font-weight: bold;"
                                    " padding: 4px 14px; border-radius: 4px; }")
        self.save_btn.clicked.connect(lambda: self.finished.emit("save"))
        for b in (cancel, self.save_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bottom = QHBoxLayout()
        bottom.addWidget(self.note, 1)
        bottom.addWidget(cancel)
        bottom.addWidget(self.save_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.addLayout(top)
        layout.addLayout(prow)
        layout.addLayout(middle, 1)
        layout.addWidget(self.hint)
        layout.addWidget(self.choose)
        layout.addWidget(self.strip)
        layout.addLayout(bottom)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ------------------------------------------------------------ loading
    def load(self, template: layouts.Template, chosen: list[str], candidates: list[str]) -> None:
        """The template, the chosen photos placed in its spots (by shape), the photos to choose from; its layers
        read in the background."""
        from .open_with import open_label

        self.template = template
        self.spots = list(template.spots or [])
        self.template_image = to_qimage(layouts.template_image(template.path, PREVIEW) or
                                        template_fill.template_picture(template.path))
        self.layers, self.pictures, self.areas, self.steps = None, None, [], []
        self.base_layers, self.removed, self.removed_order, self.hovered = None, set(), [], None
        self.removed_texts = {}
        self._part_pictures = {}
        self.extras, self.canvas.picked = [], -1
        self.text_panel.fill()
        self.title.setText(template.name)
        self.open_btn.setText(open_label(template.path))
        shapes = [(p, layouts.shape_of(p)) for p in chosen]
        self.places = template_fill.first_placements(self.spots, shapes)
        self.candidates = list(dict.fromkeys([*chosen, *candidates]))
        self.canvas.selected = 0
        self.swap_btn.setEnabled(len(self.spots) > 1)
        self.strip.clear()
        for path in self.candidates:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(os.path.basename(path))
            self.strip.addItem(item)
        for path in self.candidates:
            self._thumb(path)
        for place in self.places:
            if place is not None:
                self.photo_image(place.path)
        # Print size: the size in its name; the frame in the middle
        w, h = self._template_pixels()
        name = template_fill.default_size(template.name, (w, h))
        self.size_buttons[name].blockSignals(True)
        self.size_buttons[name].setChecked(True)
        self.size_buttons[name].blockSignals(False)
        self.frame_at = (0.5, 0.5)
        self.dpi = self._dpi((w, h))
        self.fill_weeks()
        self.changed()
        self._read_layers(template)

    def _template_pixels(self) -> tuple[int, int]:
        if self.layers is not None:
            return self.layers.size
        from .layouts import psd_layers

        if self.template is not None and self.template.path.lower().endswith(".psd"):
            try:
                w, h, _l = psd_layers(self.template.path)
                return w, h
            except (OSError, ValueError):
                pass
        return self.template_image.width(), self.template_image.height()

    def _dpi(self, size: tuple[int, int]) -> float:
        """Its pixels per inch: its pixels / the inches its name gives (else 300)."""
        if self.template is None or not size[0]:
            return 300.0
        inches = template_fill.card_pixels(self.template.name, size)
        if inches == size:  # no size in the name
            return 300.0
        return size[0] / (inches[0] / template_fill.DPI)

    def _read_layers(self, template: layouts.Template) -> None:
        self.loading = True
        path, spots = template.path, list(template.spots or [])

        def work():  # type: ignore[no-untyped-def]
            layers = template_layers.read(path, spots)
            w, _h = layers.size
            return layers, template_paint.Pictures(layers, min(1.0, PREVIEW / max(layers.size)))

        def done(result, error) -> None:  # type: ignore[no-untyped-def]
            if self.template is None or self.template.path != path:
                return  # (another template opened meanwhile)
            self.loading = False
            if error or result is None:
                self.canvas.update()
                return
            layers, pictures = result
            self.layers, self.pictures, self.base_layers = layers, pictures, layers
            if len(layers.spots) == len(self.spots):
                self.spots = list(layers.spots)
            self.dpi = self._dpi(layers.size)
            self.areas = template_paint.text_areas(layers, self.dpi)
            self.steps = [a.step for a in self.areas]
            self.text_panel.fill()
            self.changed()

        self.bg.run(work, done)

    def shown_photos(self) -> dict[str, QImage]:
        out = {}
        for place in self.places:
            if place is not None:
                image = self.photo_image(place.path)
                if image is not None and not image.isNull():
                    out[place.path] = image
        return out

    # ------------------------------------------------------------ pictures put on the card
    def extra_image(self, path: str) -> QImage | None:
        return self._extra_images.get(path)

    def shown_extras(self) -> list[tuple[PictureStep, QImage]]:
        return [(step, self._extra_images[step.path]) for step in self.extras if step.path in self._extra_images]

    def choose_picture(self) -> None:
        """＋ Insert: the Card library's cards to pick from (0.7.162, approved mock-up A), else a file."""
        from . import card_picker

        if card_picker.available():
            card_picker.open_picker(self.window(), self.add_picture, self._photo_day(), self.choose_file)
            return
        self.choose_file()

    def _photo_day(self):  # type: ignore[no-untyped-def]
        """The first photo's day (the week the card picker opens on)."""
        from . import card_picker

        for row in range(self.strip.count()):
            day = card_picker.day_of(self.strip.item(row).data(Qt.ItemDataRole.UserRole))
            if day is not None:
                return day
        return None

    def choose_file(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        start = os.path.dirname(self.template.path) if self.template is not None else ""
        path, _f = QFileDialog.getOpenFileName(self, "A picture to put on the card", start, card_edit.PICTURE_FILTER)
        if path:
            self.add_picture(path)

    def add_picture(self, path: str, at: tuple[float, float] = (0.5, 0.5)) -> bool:
        """A picture put on the card, centred at at (fractions of the card), chosen."""
        w, h = self.canvas.template_size()
        if not w or not h:
            return False
        try:
            picture = card_edit.open_picture(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Add picture", f"Couldn't open {os.path.basename(path)}:\n{exc}")
            return False
        if path not in self._extra_images:
            shown = picture.copy()
            shown.thumbnail((PREVIEW, PREVIEW))
            self._extra_images[path] = template_paint.to_qimage(shown)
        self.extras.append(PictureStep(path, card_edit.place_picture((w, h), picture.size, at)))
        self.canvas.picked = len(self.extras) - 1
        self.changed()
        from . import card_picker

        card_picker.remember(path)  # (Insert's recent pictures)
        return True

    def set_shadow(self, shadow: tuple[int, int] | None) -> None:
        n = self.canvas.picked
        if 0 <= n < len(self.extras):
            self.extras[n] = replace(self.extras[n], shadow=shadow)
            self.pictures_box.shadow.show_step(self.extras[n])
            self.canvas.update()

    def remove_picture(self, n: int) -> None:
        if 0 <= n < len(self.extras):
            del self.extras[n]
            self.canvas.picked = -1
            self.changed()

    # ------------------------------------------------------------ Layers on this card
    def part_picture(self, n: int) -> QPixmap | None:
        if n not in self._part_pictures and self.base_layers is not None:
            picture = self.base_layers.part_picture(n)
            if picture is None:
                return None
            self._part_pictures[n] = QPixmap.fromImage(to_qimage(picture)).scaled(
                QSize(32, 32), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self._part_pictures.get(n)

    def text_picture(self, n: int) -> QPixmap | None:
        key = -1 - n  # (kept with the parts' small pictures)
        if key not in self._part_pictures and self.base_layers is not None:
            picture = self.base_layers.text_picture(n)
            if picture is None:
                return None
            self._part_pictures[key] = QPixmap.fromImage(to_qimage(picture)).scaled(
                QSize(32, 32), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self._part_pictures.get(key)

    def is_removed(self, key: tuple[str, int]) -> bool:
        kind, n = key
        return n in (self.removed_texts if kind == "text" else self.removed)

    def remove(self, key: tuple[str, int]) -> None:
        """Take a picture layer ("part") or a text off this card."""
        kind, n = key
        if self.is_removed(key):
            return
        self.removed_order.append(key)
        if kind == "text":
            if not 0 <= n < len(self.steps):
                return
            self.removed_texts[n] = self.steps[n]
            self.steps[n] = replace(self.steps[n], text="", spans=())  # (an empty text draws nothing)
            self.text_panel.fill()
            self.changed()
        else:
            self.removed.add(n)
            self._redraw_parts()

    def bring_back(self, key: tuple[str, int]) -> None:
        kind, n = key
        if not self.is_removed(key):
            return
        if key in self.removed_order:
            self.removed_order.remove(key)
        if kind == "text":
            self.steps[n] = self.removed_texts.pop(n)
            self.text_panel.fill()
            self.changed()
        else:
            self.removed.discard(n)
            self._redraw_parts()

    def remove_part(self, n: int) -> None:
        self.remove(("part", n))

    def hover(self, key: tuple[str, int] | None) -> None:
        self.hovered = key
        self.canvas.update()

    def hover_part(self, n: int) -> None:
        self.hover(("part", n) if n >= 0 else None)

    def hovered_rect(self) -> QRectF | None:
        if self.hovered is None:
            return None
        kind, n = self.hovered
        if kind == "text":
            return self.canvas.text_rect(n) if 0 <= n < len(self.steps) and self.layers is not None else None
        return self.part_rect(n)

    def part_rect(self, n: int) -> QRectF | None:
        layers = self.base_layers
        if layers is None or not 0 <= n < len(layers.parts):
            return None
        return self.canvas.to_page(layers.parts[n].box).intersected(self.canvas.page_rect())

    def _redraw_parts(self) -> None:
        """The card drawn again without the parts taken off (in the background: the PSD is read again)."""
        base, removed = self.base_layers, frozenset(self.removed)
        self.text_panel.layers_box.fill()
        if base is None or self.template is None:
            return
        path = self.template.path

        def work():  # type: ignore[no-untyped-def]
            layers = template_layers.without(path, base, removed)
            return layers, template_paint.Pictures(layers, min(1.0, PREVIEW / max(layers.size)))

        def done(result, error) -> None:  # type: ignore[no-untyped-def]
            if error or result is None or self.base_layers is not base or frozenset(self.removed) != removed:
                return  # (another template, or changed again meanwhile: that one's drawing counts)
            self.layers, self.pictures = result
            self.changed()

        self.bg.run(work, done)

    def pick_picture(self, n: int) -> None:
        self.canvas.picked = n
        self.changed()

    # ------------------------------------------------------------ Print size
    def chosen_size(self) -> print_size.PrintSize:
        return next(print_size.BY_NAME[name] for name, b in self.size_buttons.items() if b.isChecked())

    def print_box(self) -> tuple[float, float, float, float] | None:
        """The frame on the card (template px)."""
        w, h = self.canvas.template_size()
        if not w or not h:
            return None
        return template_fill.print_box((w, h), self.chosen_size().ratio(self.border.isChecked()), self.frame_at)

    def frame_movable(self) -> bool:
        box = self.print_box()
        if box is None:
            return False
        w, h = self.canvas.template_size()
        return (box[2] - box[0]) < w - 1 or (box[3] - box[1]) < h - 1

    def _size_changed(self) -> None:
        self.frame_at = (0.5, 0.5)
        self.changed()

    def photo_image(self, path: str) -> QImage | None:
        """A photo as shown (read once, in the background; None until it's read)."""
        if path in self._photos:
            return self._photos[path]
        if path not in self._loading:
            self._loading.add(path)

            def done(image, _error, path=path) -> None:  # type: ignore[no-untyped-def]
                self._loading.discard(path)
                self._photos[path] = to_qimage(image) if image is not None else QImage()
                self.canvas.update()

            self.bg.run(lambda: template_fill.open_photo(path, PREVIEW), done)
        return None

    def _thumb(self, path: str) -> None:
        """A strip photo's picture: the grid's own thumbnail when it has one (Bug 59: the strip stayed empty on the
        user's PC, cause not found), else made in the background with the grid's cache; failures go to fill.log."""
        model = self.photos_model()
        item = model.item(path) if model is not None else None
        if item is not None and getattr(item, "thumb", None) is not None and not item.thumb.isNull():
            self._thumbs[path] = item.thumb
            self._badges()
            return
        cache = getattr(model, "cache_dir", None)

        def make():  # type: ignore[no-untyped-def]
            from photo_manager.core.thumbs import thumbnail
            from photo_manager.ui.grid import THUMB_PIXELS

            return thumbnail(path, THUMB_PIXELS, cache)

        def done(image, error) -> None:  # type: ignore[no-untyped-def]
            try:
                if image is None:
                    _log(f"no thumbnail for {path}: {error or 'unreadable'}")
                    return
                self._thumbs[path] = QPixmap.fromImage(to_qimage(image))
                self._badges()
            except Exception as exc:  # noqa: BLE001 - noted, never lost
                _log(f"thumbnail for {path} failed: {exc!r}")

        self.bg.run(make, done)

    def _badges(self) -> None:
        """Each photo in the strip: its spot's number on it when it's in one."""
        used = {place.path: n + 1 for n, place in enumerate(self.places) if place}
        for row in range(self.strip.count()):
            item = self.strip.item(row)
            path = item.data(Qt.ItemDataRole.UserRole)
            base = self._thumbs.get(path)
            if base is None:
                continue
            pix = base.scaled(QSize(96, 72), Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
            if path in used:
                p = QPainter(pix)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.fillRect(pix.rect(), QColor(0, 0, 0, 110))
                b = QRectF(pix.width() - 26, 4, 22, 22)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(BLUE)
                p.drawEllipse(b)
                p.setPen(QColor("white"))
                f = QFont(self.font())
                f.setBold(True)
                p.setFont(f)
                p.drawText(b, Qt.AlignmentFlag.AlignCenter, str(used[path]))
                p.end()
            item.setIcon(QIcon(pix))
        self.strip.doItemsLayout()  # (Bug 59: laid out again as pictures arrive)
        self.strip.viewport().update()

    # ------------------------------------------------------------ changes
    def put(self, path: str, n: int) -> None:
        """A photo into spot n (if it's in another spot already, the two swap)."""
        if not path or not 0 <= n < len(self.spots):
            return
        was = next((i for i, place in enumerate(self.places) if place and place.path == path), -1)
        if was == n:
            return
        if was >= 0:
            self.swap(was, n)
        else:
            self.places[n] = Placement(path)
            self.photo_image(path)
        self.canvas.selected = n
        self.changed()

    def swap(self, a: int, b: int) -> None:
        """Two spots swap photos (each starts centred: the spots' shapes differ)."""
        pa, pb = self.places[a], self.places[b]
        self.places[a] = Placement(pb.path) if pb else None
        self.places[b] = Placement(pa.path) if pa else None

    def swap_selected(self) -> None:
        if len(self.spots) < 2:
            return
        a = self.canvas.selected
        b = (a + 1) % len(self.spots)
        self.swap(a, b)
        self.canvas.selected = b
        self.changed()

    def changed(self) -> None:
        self._badges()
        self.pictures_box.fill()
        self.show_side()
        self.canvas.update()

    def show_side(self) -> None:
        """The right-hand column: shown while the card has text to change or pictures put on it."""
        self.side.setVisible(bool(self.text_panel.edits) or bool(self.extras) or self.text_panel.layers_box.has_parts())
        empty = sum(1 for place in self.places if place is None)
        self.note.setText(self.save_note() + (f"  ·  {empty} spot{'' if empty == 1 else 's'} still empty" if empty
                                            else ""))

    def open_template(self) -> None:
        from .open_with import open_file

        if self.template is not None:
            open_file(self.template.path)

    def open_template_with(self) -> None:
        from .open_with import open_with

        if self.template is not None:
            open_with(self.template.path)

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if isinstance(self.focusWidget(), QPlainTextEdit) and event.key() != Qt.Key.Key_Escape:
            super().keyPressEvent(event)
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.canvas.picked >= 0:
            self.remove_picture(self.canvas.picked)
        elif event.key() == Qt.Key.Key_Z and event.modifiers() & Qt.KeyboardModifier.ControlModifier \
                and self.removed_order:
            self.bring_back(self.removed_order[-1])
        elif event.key() == Qt.Key.Key_Escape:
            self.finished.emit("cancel")
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.finished.emit("save")
        else:
            super().keyPressEvent(event)


class FillMode:
    """The Fill view as a page of Photos' stack (like Edit): in from the Photo Templates tab, out to the grid."""

    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        self.shell, self.photos = shell, shell.photos
        self.view = FillView()
        self.view.photos_model = lambda: self.photos.model
        self.photos.stack.addWidget(self.view)
        self.view.finished.connect(self._finished)
        self.view.fill_weeks = self._fill_weeks
        self.active = False

    def _week_start(self) -> str:
        return getattr(self.photos.settings, "week_start", "sunday")

    def _fill_weeks(self) -> None:
        """Print size's Week list: photo 1's week chosen (no photo with a date: the week chosen last)."""
        items, current = print_size.week_choices(self._taken(), self.shell.media.last_print_week, self._week_start())
        combo = self.view.week
        combo.blockSignals(True)
        combo.clear()
        for label, data in items:
            combo.addItem(label, data)
        combo.setCurrentIndex(current)
        date_choice.add_choose(combo, self._week_start())  # + "Choose a date…" (a calendar)
        combo.blockSignals(False)

    def _card_date(self):  # type: ignore[no-untyped-def]
        """The card's date taken: photo 1's, moved into the week chosen (or the day chosen on the calendar)."""
        taken, week = self._taken(), self.view.week.currentData() or ""
        day = date_choice.chosen_day(week)
        if day is not None:
            return date_choice.on_day(taken, day)
        days = print_size.week_range(week, self._week_start()) if week else None
        return print_size.week_date(taken, *days, self._week_start()) if days else taken

    def chosen_photos(self) -> list[str]:
        from photo_manager.core.media import kind

        chosen = [p for p in self.photos.grid.selected_paths() if kind(p) == "image"][:12]
        if not chosen:  # (Bug 59: the grid's selection gone meanwhile: the photos the Templates tab counted)
            templates = getattr(self.shell, "templates", None)
            chosen = [p for p, _shape in getattr(templates, "selected", [])][:12]
        return chosen

    def candidates(self, chosen: list[str]) -> list[str]:
        """The photos to choose from after the chosen ones: the open folder's photos from photo 1's day and the
        week before it (newest first)."""
        model = self.photos.model
        first = model.item(chosen[0]) if chosen else None
        day = first.meta.date_taken.date() if first is not None and first.meta and first.meta.date_taken else None
        out = []
        for item in model.all_items:
            taken = item.meta.date_taken if item.meta else None
            if item.kind != "image" or taken is None or day is None:
                continue
            if 0 <= (day - taken.date()).days <= 7:
                out.append((taken, item.path))
        return [p for _t, p in sorted(out, reverse=True)][:40]

    def start(self, template: layouts.Template) -> None:
        if not template.spots:
            QMessageBox.information(self.photos, "Fill", f"{template.name} has no photo spots (layers named "
                                    "\"photo\").")
            return
        edit = getattr(self.shell, "edit", None)
        if edit is not None and edit.active and not edit.leave_asking():
            return
        chosen = self.chosen_photos()
        try:
            self.view.load(template, chosen, self.candidates(chosen))
        except Exception as exc:  # noqa: BLE001 - a template that can't be read
            QMessageBox.warning(self.photos, "Fill", f"Couldn't open the template:\n{exc}")
            return
        folder = os.path.basename(self.shell.media.print_folder or "") or "the Project Life folder"

        def note() -> str:
            size, border = self.view.chosen_size(), self.view.border.isChecked()
            name = template_fill.card_name(template.path, self._card_date(), size.name)
            return (f"Saves “{name}” in {folder} · a {size.name} print copy"
                    f"{', white border' if border else ''} ({size.width} × {size.height} px) · photo 1's label")

        self.view.save_note = note
        self.view.changed()
        self.photos.stack.setCurrentWidget(self.view)
        self.active = True
        QTimer.singleShot(0, self.view.setFocus)
        strip = self.view.strip

        def shown() -> None:  # (Bug 59: the strip laid out once it's on screen, and what it holds noted)
            strip.doItemsLayout()
            _log(f"opened {os.path.basename(template.path)}: {len(chosen)} chosen, {strip.count()} in the strip, "
                 f"{len(self.view._thumbs)} pictures ready, strip {strip.width()}×{strip.height()} "
                 f"{'shown' if strip.isVisible() else 'hidden'}")

        QTimer.singleShot(1500, shown)

    def leave(self) -> None:
        self.active = False
        self.photos.stack.setCurrentWidget(self.photos.grid)
        self.photos.grid.setFocus()

    def _first(self):  # type: ignore[no-untyped-def]
        place = next((p for p in self.view.places if p), None)
        return self.photos.model.item(place.path) if place else None

    def _taken(self):  # type: ignore[no-untyped-def]
        item = self._first()
        return item.meta.date_taken if item is not None and item.meta else None

    def _label(self) -> str:
        item = self._first()
        label = item.meta.label if item is not None and item.meta else ""
        views = getattr(self.shell, "photo_views", None)
        if not label and views is not None and views.active:  # made inside a label view: that label
            label = views.active.get("label", "")
        return label or ""

    def _finished(self, result: str) -> None:
        if result != "save":
            self.leave()
            return
        if not any(self.view.places):
            QMessageBox.information(self.photos, "Fill", "Put a photo in a spot first.")
            return
        media = self.shell.media
        if not os.path.isdir(media.print_folder):
            from PySide6.QtWidgets import QFileDialog

            folder = QFileDialog.getExistingDirectory(self.photos, "Where should cards go?")
            if not folder:
                return
            media.print_folder = folder
        view = self.view
        template = view.template
        spots, places = list(view.spots), [copy.copy(p) for p in view.places]
        layers, steps, areas, dpi = view.layers, list(view.steps), list(view.areas), view.dpi
        extras = list(view.extras)
        size, border, box = view.chosen_size(), view.border.isChecked(), view.print_box()
        folder, taken, label, et = media.print_folder, self._card_date(), self._label(), self.photos.et
        if view.week.currentData() and date_choice.chosen_day(view.week.currentData()) is None:
            media.last_print_week = view.week.currentData()
        self.photos.status.setText("Saving the card…")
        self.leave()

        def done(dest, error) -> None:  # type: ignore[no-untyped-def]
            if error or not dest:
                QMessageBox.warning(self.photos, "Fill", f"The card wasn't saved:\n{error}")
                self.photos.status.setText("Card not saved.")
                return
            photos = self.photos
            if layouts.is_inside(os.path.dirname(dest), photos.model.folder or ""):
                photos.model.add_path(dest)
                photos.regroup(select=[dest], current=dest)
                photos._show_count()
                photos._load_meta([dest])  # (its date taken and label: Bug 42, it showed "No date taken")
            photos.status.setText(f"Saved {os.path.basename(dest)} in {os.path.basename(folder)}.")
            views = getattr(self.shell, "photo_views", None)
            if views is not None:  # (the card has photo 1's label: its label view shows it now)
                views.copied(dest, label or "")
            panel = getattr(self.shell, "layouts", None)
            if panel is not None:
                panel.refresh(force=True)

        self.photos.bg.run(lambda: make_card(template.path, spots, places, layers, steps, areas, dpi, size, border,
                                             box, folder, taken, label, et, extras), done)


def make_card(path: str, spots, places, layers, steps, areas, dpi, size, border, box,  # type: ignore[no-untyped-def]
              folder, taken, label, et, extras=()) -> str:
    """The card as a Print size print copy: drawn from the template's layers at the print's own pixels (the
    pictures put on it at full size, on top), cut to Print size's frame, the white border added; saved by
    template_fill.write_card."""
    if layers is None:  # (saved before its layers were read)
        layers = template_layers.read(path, spots)
        areas = template_paint.text_areas(layers, dpi)
        steps = [a.step for a in areas]
    w, h = layers.size
    box = box or template_fill.print_box((w, h), size.ratio(border))
    part_w, _part_h = size.photo_part(border)
    scale = part_w / max(1.0, box[2] - box[0])
    photos = {p.path: to_qimage(template_fill.open_photo(p.path)) for p in places if p is not None}
    on_top = [(step, template_paint.to_qimage(card_edit.open_picture(step.path))) for step in extras]
    card = template_paint.to_pil(template_paint.render(layers, places, photos, steps, areas, dpi, scale,
                                                       extras=on_top))
    out = print_size.make_print(card, tuple(v * scale for v in box), size, border)
    return template_fill.write_card(out, template_fill.card_name(path, taken, size.name), folder, taken, label, et)
