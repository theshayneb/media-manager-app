"""The Layouts panel: a tab with Photos' Details (click Layouts, it covers Details; click Details, it's back).
Each layout's picture, its pockets, and whether they're filled by:
- in the Project Life folder (or a folder in it): the group of the Photos grid that the selected picture is in
  (a subfolder like Week 1, a week, "No date taken"…), dated or not;
- anywhere else: the print copies in the Project Life folder from the selected photo's week (else this week).
Weeks are the scrapbook's (photo_manager.ui.grid.album_week). Above the list: the week's spread (layouts.Plan):
the left page (the back of last week's right page, locked) and the right page you choose (double-click a
layout, or right-click it)."""

from __future__ import annotations

import html
import os
import re
import time
from collections import Counter
from datetime import date

from PySide6.QtCore import QMimeData, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background
from photo_manager.ui.grid import album_week

from . import day_plan, layouts, template_fill

FIT_COLOUR, SHORT_COLOUR = "#7cc47c", "#d8a050"


_ICONS: dict[tuple[str, float], QIcon] = {}


def layout_icon(path: str) -> QIcon | None:
    """A layout's picture for the list (PSDs too), made once per version of the file."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return None
    if key not in _ICONS:
        image = layouts.template_image(path, 192)
        if image is None:
            return None
        from photo_manager.ui.grid import pil_to_qimage

        _ICONS[key] = QIcon(QPixmap.fromImage(pil_to_qimage(image)))
    return _ICONS[key]


def pocket_picture(layout: layouts.Layout | None, mirrored: bool = False, w: int = 45, h: int = 60) -> QPixmap:
    """A small drawing of the layout's pockets (mirrored: the back of the sheet, as the next left page)."""
    pix = QPixmap(w, h)
    pix.fill(QColor("#f4f4f4"))
    p = QPainter(pix)
    p.setPen(QPen(QColor("#9aa0a8"), 1))
    p.drawRect(0, 0, w - 1, h - 1)
    if layout is None:
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "?")
    else:
        for pocket in layout.pockets:
            x = (1 - pocket.x - pocket.w) if mirrored else pocket.x
            r = QRectF(2 + x * (w - 4), 2 + pocket.y * (h - 4), pocket.w * (w - 4) - 2, pocket.h * (h - 4) - 2)
            p.fillRect(r, QColor("#ffffff"))
            p.drawRect(r)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, {"tall": "▯", "wide": "▭"}.get(pocket.shape, "□"))
    p.end()
    return pix


STRIP_HEIGHT = 56  # the thumbnails' height in the spread box


def small_pictures(paths) -> list[tuple[str, QImage]]:  # type: ignore[no-untyped-def]
    """(path, small picture) for the strip, read in the background (QImage, not QPixmap: that's for the GUI)."""
    from photo_manager.core import thumbs
    from photo_manager.ui.grid import pil_to_qimage

    out = []
    for path in paths:
        im = thumbs.thumbnail(path, STRIP_HEIGHT * 4)
        if im is not None:
            out.append((path, pil_to_qimage(im)))
    return out


PL_PAGE = "6x8"  # Project Life's album page until set (0.7.97: media.pl_page, the "Album page" box; it changes yearly)
HEADING = Qt.ItemDataRole.UserRole + 1  # a list row that's a fold-down heading: its name
BADGE = Qt.ItemDataRole.UserRole + 2    # (text, colour) on the heading's right
OPEN = Qt.ItemDataRole.UserRole + 3     # the heading is open
COUNT = Qt.ItemDataRole.UserRole + 4    # how many are under it
DIM = "#9aa0a8"


def same_size(a: str, b: str) -> bool:
    """ "3x4" and "4x3" are the same print size (turned)."""
    def dims(size: str) -> tuple[str, ...]:
        return tuple(sorted(size.lower().replace("×", "x").split("x")))
    return bool(a and b) and dims(a) == dims(b)


def pocket_size(pocket: layouts.Pocket, page: str) -> str:
    """A pocket's print size ("3x4"): December Daily's are named; a layout picture's from its share of the page,
    when that's whole inches."""
    if pocket.size:
        return pocket.size
    pw, ph = day_plan.inches(page)
    w, h = pocket.w * pw, pocket.h * ph
    if round(w) and round(h) and abs(w - round(w)) <= 0.3 and abs(h - round(h)) <= 0.3:
        return f"{round(w)}x{round(h)}"
    return ""


def page_summary(layout: layouts.Layout | None, page: str) -> str:
    """ "4 × 3x4, 2 × 4x6": a page's pockets by size (else by shape)."""
    if layout is None:
        return ""
    sizes = Counter(pocket_size(p, page) for p in layout.pockets)
    if "" in sizes:
        return layout.summary()
    return ", ".join(f"{n} × {size}" for size, n in sizes.items())


POCKET_MIME = "application/x-media-manager-pocket"  # a print dragged into a pocket (its path)
FITS_COLOUR, WRONG_COLOUR = "#4a9e98", "#e05555"  # the pocket under a dragged print (the approved mock-up)


def _drag_print(source: QWidget, path: str, pixmap: QPixmap | None) -> None:
    data = QMimeData()
    data.setData(POCKET_MIME, path.encode("utf-8"))
    drag = QDrag(source)
    drag.setMimeData(data)
    if pixmap is not None and not pixmap.isNull():
        small = pixmap.scaledToHeight(48, Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(small)
        drag.setHotSpot(small.rect().center())
    drag.exec(Qt.DropAction.MoveAction)


def _dragged(event) -> str | None:  # type: ignore[no-untyped-def]
    data = event.mimeData()
    return bytes(data.data(POCKET_MIME)).decode("utf-8") if data.hasFormat(POCKET_MIME) else None


class PageView(QWidget):
    """A page of the spread drawn with its pockets (the user's approved mock-up, 0.7.84): a print in a pocket shows
    its picture; an empty pocket is dashed orange with its size. Clicking an empty pocket = that size's templates."""

    empty_clicked = Signal(str)  # the empty pocket's size
    dropped = Signal(str, int)   # a print dropped on pocket n (0.7.93: the user's approved mock-up)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.movable = False  # prints can be dragged between pockets (a week's spread)
        self.shape_of = lambda _path: None  # a print's shape ("tall"…), set by the panel
        self._hover: tuple[int, bool] | None = None  # the pocket under a dragged print, and whether it fits
        self._press: tuple[QPointF, int] | None = None
        self.layout_: layouts.Layout | None = None
        self.page = PL_PAGE
        self.mirrored = False
        self.paths: list[str | None] = []  # per pocket: the print in it, or None
        self.pictures: dict[str, QPixmap] = {}
        self.setMouseTracking(True)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def show_page(self, layout: layouts.Layout | None, page: str, mirrored: bool = False,
                  paths: list[str | None] | None = None) -> None:
        self.layout_, self.page, self.mirrored = layout, page, mirrored
        self.paths = list(paths or [])
        self.updateGeometry()
        self.update()

    def set_pictures(self, pictures: dict[str, QPixmap]) -> None:
        self.pictures = pictures
        self.update()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        pw, ph = day_plan.inches(self.page)
        return max(30, round(width * ph / pw))

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(150, self.heightForWidth(150))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(60, self.heightForWidth(60))

    def _rects(self) -> list[QRectF]:
        w, h = self.width(), self.height()
        out = []
        for pocket in self.layout_.pockets if self.layout_ else []:
            x = (1 - pocket.x - pocket.w) if self.mirrored else pocket.x
            out.append(QRectF(3 + x * (w - 6) + 1.5, 3 + pocket.y * (h - 6) + 1.5,
                              pocket.w * (w - 6) - 3, pocket.h * (h - 6) - 3))
        return out

    def _path(self, i: int) -> str | None:
        return self.paths[i] if i < len(self.paths) else None

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#e9e6df"))
        if self.layout_ is None:
            p.setPen(QColor("#8a877f"))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "?")
            return
        font = p.font()
        font.setBold(True)
        font.setPointSizeF(max(7.0, font.pointSizeF() * 0.85))
        p.setFont(font)
        for i, (rect, pocket) in enumerate(zip(self._rects(), self.layout_.pockets, strict=True)):
            path = self._path(i)
            if path:
                pixmap = self.pictures.get(path)
                if pixmap is not None and not pixmap.isNull():  # (cover: cut to the pocket's shape)
                    ratio = pixmap.devicePixelRatio()
                    pw, ph = pixmap.width() / ratio, pixmap.height() / ratio
                    scale = max(rect.width() / pw, rect.height() / ph)
                    sw, sh = rect.width() / scale * ratio, rect.height() / scale * ratio
                    source = QRectF((pixmap.width() - sw) / 2, (pixmap.height() - sh) / 2, sw, sh)
                    p.drawPixmap(rect, pixmap, source)
                else:
                    p.fillRect(rect, QColor("#8fa274"))
            else:
                p.fillRect(rect, QColor("#f3e3c7"))
                pen = QPen(QColor(SHORT_COLOUR), 1.6, Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawRect(rect.adjusted(1, 1, -1, -1))
                p.setPen(QColor("#b07020"))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, pocket_size(pocket, self.page) or pocket.shape)
            if self._hover is not None and self._hover[0] == i:
                colour = QColor(FITS_COLOUR if self._hover[1] else WRONG_COLOUR)
                wash = QColor(colour)
                wash.setAlpha(70)
                p.fillRect(rect, wash)
                p.setPen(QPen(colour, 2.5))
                p.drawRect(rect.adjusted(1, 1, -1, -1))

    def _at(self, pos) -> int:  # type: ignore[no-untyped-def]
        for i, rect in enumerate(self._rects()):
            if rect.contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._drag_check(event):
            return
        i = self._at(event.position())
        empty = i >= 0 and not self._path(i)
        path = self._path(i) if i >= 0 else None
        self.setCursor(Qt.CursorShape.PointingHandCursor if empty else Qt.CursorShape.ArrowCursor)
        self.setCursor(Qt.CursorShape.OpenHandCursor if path and self.movable else
                       Qt.CursorShape.PointingHandCursor if empty else Qt.CursorShape.ArrowCursor)
        self.setToolTip((os.path.basename(path) + ("\n(drag it to another pocket)" if self.movable else ""))
                        if path else "Empty: click to see the templates this size" if empty else "")

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        i = self._at(event.position())
        if i >= 0 and not self._path(i) and self.layout_ is not None:
            self.empty_clicked.emit(pocket_size(self.layout_.pockets[i], self.page))
        self._press = (event.position(), i) if i >= 0 and self._path(i) and self.movable else None

    def mouseReleaseEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._press = None

    def _drag_check(self, event) -> bool:  # type: ignore[no-untyped-def]
        """A print in a pocket pulled far enough: dragged (to another pocket)."""
        if self._press is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return False
        start, i = self._press
        if (event.position() - start).manhattanLength() < 6:
            return False
        self._press = None
        path = self._path(i)
        if path:
            _drag_print(self, path, self.pictures.get(path))
        return True

    # Drops: a print over a pocket = blue if it's the pocket's shape, red if not (letting go there does nothing).
    def _over(self, event) -> int:  # type: ignore[no-untyped-def]
        path = _dragged(event)
        i = self._at(event.position()) if path and self.movable and self.layout_ is not None else -1
        fits = i >= 0 and self.shape_of(path) == self.layout_.pockets[i].shape
        hover = (i, fits) if i >= 0 else None
        if hover != self._hover:
            self._hover = hover
            self.update()
        return i if fits else -1

    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if _dragged(event) and self.movable:
            event.acceptProposedAction()
            self._over(event)

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if _dragged(event) and self.movable:
            event.acceptProposedAction()
            self._over(event)

    def dragLeaveEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._hover = None
        self.update()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        i = self._over(event)
        path = _dragged(event)
        self._hover = None
        self.update()
        if i >= 0 and path:
            event.acceptProposedAction()
            self.dropped.emit(path, i)


class HeadingDelegate(QStyledItemDelegate):
    """A fold-down heading in the Layouts tab's lists: ▸/▾ name · count, and a note on the right (the user's
    approved mock-up). Other rows as usual."""

    def sizeHint(self, option, index) -> QSize:  # type: ignore[no-untyped-def]  # noqa: N802
        if index.data(HEADING):
            return QSize(option.rect.width(), option.fontMetrics.height() + 12)
        return super().sizeHint(option, index)

    def paint(self, painter, option, index) -> None:  # type: ignore[no-untyped-def]
        if not index.data(HEADING):
            super().paint(painter, option, index)
            return
        painter.save()
        r = option.rect
        if option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(r, option.palette.alternateBase())
        painter.setPen(QPen(option.palette.mid().color(), 1))
        painter.drawLine(r.left(), r.top(), r.right(), r.top())
        opened = bool(index.data(OPEN))
        font = QFont(option.font)
        font.setBold(True)
        text_rect = r.adjusted(4, 0, -6, 0)
        badge = index.data(BADGE)
        room = text_rect.width()
        if badge:  # the note on the right first; the name gets what's left (never drawn over each other)
            text, colour = badge
            text = option.fontMetrics.elidedText(text, Qt.TextElideMode.ElideMiddle, room // 2)
            painter.setFont(option.font)
            painter.setPen(QColor(colour))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, text)
            room -= option.fontMetrics.horizontalAdvance(text) + 10
        painter.setFont(font)
        painter.setPen(option.palette.text().color() if opened else QColor(DIM))
        name = painter.fontMetrics().elidedText(f"{'▾' if opened else '▸'}  {index.data(HEADING)}",
                                                Qt.TextElideMode.ElideRight, max(room, 20))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        x = text_rect.left() + painter.fontMetrics().horizontalAdvance(name)
        room -= painter.fontMetrics().horizontalAdvance(name)
        painter.setFont(option.font)
        painter.setPen(QColor(DIM))
        count = index.data(COUNT)
        if count is not None and room > option.fontMetrics.horizontalAdvance(f"  · {count}"):
            painter.drawText(QRect(x, r.top(), room, r.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"  · {count}")
        painter.restore()


def heading_item(name: str, count: int | None, opened: bool, badge: tuple[str, str] | None = None) -> QListWidgetItem:
    item = QListWidgetItem(name)
    item.setData(HEADING, name)
    item.setData(OPEN, opened)
    item.setData(COUNT, count)
    item.setData(BADGE, badge)
    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
    return item


class FitList(QListWidget):
    """A list as tall as its rows (the Layouts tab scrolls as a whole, so there's one scroll bar, not three)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setItemDelegate(HeadingDelegate(self))
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self.fit)
        self._width = -1
        for signal in (self.model().rowsInserted, self.model().rowsRemoved, self.model().modelReset,
                       self.model().layoutChanged, self.model().dataChanged):
            signal.connect(lambda *_a: self._soon.start())
        self.setFixedHeight(4)

    def fit(self) -> None:
        self.doItemsLayout()
        height = self.contentsSize().height() + 2 * self.frameWidth() + 2 if self.count() else 4
        if height != self.height():
            self.setFixedHeight(height)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        if self.width() != self._width:  # (words wrap again: other heights)
            self._width = self.width()
            self._soon.start()

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        event.ignore()  # (the tab scrolls)


SHORT = 34  # characters of a file name shown in the panels' lists (Bug 38)


def short(name: str, most: int = SHORT) -> str:
    """A long name cut in the middle with "…": one long word (MV5BMTE2MzRhYTkt…) can't wrap, and it held the whole
    panel at its width so it couldn't be made narrower (Bug 38)."""
    return name if len(name) <= most else name[: most - 12].rstrip() + "…" + name[-11:].lstrip()


class ThumbStrip(QWidget):
    """The week's print copies as small pictures, the same height, wrapping onto more rows; hover = the name,
    double-click = select it in the grid."""

    GAP = 5

    def __init__(self, opened, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.opened = opened
        self.movable = False  # its prints can be dragged into the spread's pockets (a week's)
        self._press: tuple[QPointF, str] | None = None
        self.pictures: list[tuple[str, QPixmap]] = []
        self.setMouseTracking(True)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_pictures(self, pictures: list[tuple[str, QImage]]) -> None:
        dpr = self.devicePixelRatioF()
        self.pictures = []
        for path, image in pictures:
            pixmap = QPixmap.fromImage(image).scaledToHeight(round(STRIP_HEIGHT * dpr),
                                                             Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(dpr)
            self.pictures.append((path, pixmap))
        self.updateGeometry()
        self.update()

    def _rects(self, width: int) -> list[QRect]:
        rects, x, y = [], 0, 0
        for _path, pixmap in self.pictures:
            w = round(pixmap.width() / pixmap.devicePixelRatio())
            if x and x + w > width:
                x, y = 0, y + STRIP_HEIGHT + self.GAP
            rects.append(QRect(x, y, w, STRIP_HEIGHT))
            x += w + self.GAP
        return rects

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        rects = self._rects(width)
        return rects[-1].bottom() + 1 if rects else 0

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, self.heightForWidth(max(200, self.width())))

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        painter = QPainter(self)
        for rect, (_path, pixmap) in zip(self._rects(self.width()), self.pictures, strict=True):
            painter.drawPixmap(rect, pixmap)
            painter.setPen(QPen(QColor(0, 0, 0, 160), 1))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))

    def _at(self, pos) -> str | None:  # type: ignore[no-untyped-def]
        for rect, (path, _pixmap) in zip(self._rects(self.width()), self.pictures, strict=True):
            if rect.contains(pos):
                return path
        return None

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        path = self._at(event.position().toPoint())
        self._press = (event.position(), path) if path and self.movable else None

    def mouseReleaseEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._press = None

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton and \
                (event.position() - self._press[0]).manhattanLength() >= 6:
            path = self._press[1]
            self._press = None
            _drag_print(self, path, dict(self.pictures).get(path))
            return
        path = self._at(event.position().toPoint())
        self.setToolTip(os.path.basename(path) if path else "")
        self.setCursor(Qt.CursorShape.PointingHandCursor if path else Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        path = self._at(event.position().toPoint())
        if path:
            self.opened(path)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        if self.heightForWidth(self.width()) != self.height():
            self.updateGeometry()


def labelled(photos, path: str) -> bool:  # type: ignore[no-untyped-def]
    """The photo has a label (as far as Photos and the label views know): it's for that label's album, not regular
    Project Life (the user's rule, 0.7.68)."""
    label_of = getattr(photos, "label_of", None)
    return bool(label_of(path)) if label_of is not None else False


class LayoutsPanel(QWidget):
    """The Layouts tab's spread and Pages (not shown itself: LayoutsTab lays out its parts)."""

    focus_changed = Signal(str, object, object)  # the album page's size, the empty pockets (Counter), the context

    def __init__(self, media, photos, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.media, self.photos = media, photos
        self.bg = Background(1)
        self.layouts: list[layouts.Layout] = []
        self.week: layouts.Week | None = None
        self._loaded_from: str | None = None
        self._scanned: tuple[object, float] | None = None
        self._busy = False
        self._again: tuple[bool, bool] | None = None  # a refresh asked for while reading: done after it
        self.album: tuple[int, int, date, date] | None = None  # the scrapbook week shown (year, number, …)
        self.day: date | None = None  # December Daily: the day shown (its spread instead of a week's)
        self._day_pictures: tuple = ()

        self.pages_open: bool | None = None  # the Pages fold-down: None = open until the right page is chosen
        self._context: tuple | None = None    # the week / day / group shown (a new one: the fold-downs again)
        self.empty: Counter = Counter()        # the spread's empty pockets by size (for Photo Templates' notes)

        # The spread (the user's approved mock-up, 0.7.84): both pages side by side with their pockets drawn,
        # described the same way; 🔒 = the left page can't be changed (the back of the page before).
        from . import icons

        self.left_pic, self.right_pic = PageView(), PageView()
        self.left_text, self.right_text = QLabel(""), QLabel("")
        self.left_clear, self.right_clear = QToolButton(text="✕"), QToolButton(text="✕")
        for text, clear, side in ((self.left_text, self.left_clear, "left"), (self.right_text, self.right_clear,
                                                                               "right")):
            text.setWordWrap(True)
            text.setTextFormat(Qt.TextFormat.RichText)
            clear.setAutoRaise(True)
            clear.setToolTip(f"Clear the {side} page")
            clear.clicked.connect(lambda _c=False, s=side: self.choose(s, None))
        self.spread = QFrame()
        self.spread.setFrameShape(QFrame.Shape.StyledPanel)
        grid = QGridLayout(self.spread)
        grid.setContentsMargins(8, 8, 8, 6)
        grid.setHorizontalSpacing(10)
        for col, (pic, text, clear) in enumerate(((self.left_pic, self.left_text, self.left_clear),
                                                  (self.right_pic, self.right_text, self.right_clear))):
            grid.addWidget(pic, 0, col)
            caption = QHBoxLayout()
            caption.setSpacing(2)
            caption.addWidget(text, 1)
            caption.addWidget(clear, 0, Qt.AlignmentFlag.AlignTop)
            grid.addLayout(caption, 1, col)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        # ↺ Reset: back to date order once prints were dragged (the user's request: a small blue button)
        self.reset_btn = QPushButton("Reset")
        self.reset_btn.setStyleSheet("QPushButton { background: #4a9e98; color: white; font-weight: bold;"
                                     " padding: 2px 10px; border-radius: 4px; }")
        self.reset_btn.setToolTip("Put the prints back in date order (where they were before you dragged them)")
        self.reset_btn.clicked.connect(self.reset_order)
        self.reset_btn.setVisible(False)
        grid.addWidget(self.reset_btn, 2, 0, 1, 2, Qt.AlignmentFlag.AlignLeft)
        for page_i, pic in enumerate((self.left_pic, self.right_pic)):
            pic.dropped.connect(lambda path, pocket, n=page_i: self.drop_print(n, pocket, path))
        self.spread_verdict = QLabel("")  # Planned (green) ·· Missing (orange)
        self.spread_verdict.setWordWrap(True)
        self.spread_verdict.setTextFormat(Qt.TextFormat.RichText)
        # The week's print copies, any size: what's already waiting to fill the spread
        self.waiting = QLabel("")
        self.waiting.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        self.strip = ThumbStrip(self.show_in_grid)

        self.heading = QLabel("")
        self.heading.setWordWrap(True)
        self.heading.setTextFormat(Qt.TextFormat.RichText)
        # "Album page" (0.7.97, the user's approved mock-up): Project Life's page size (media.pl_page), or the shown
        # December Daily view's (its "page", also in its Change… box). Set once a year.
        self.page_row = QWidget()
        row = QHBoxLayout(self.page_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.page_label = QLabel("Album page")
        self.page_label.setStyleSheet(f"color: {DIM};")
        self.page_box = QComboBox()
        self.page_box.setToolTip("Your album's page size (change it when a new year's album has another size)")
        for size in day_plan.PAGE_SIZES:
            self.page_box.addItem(day_plan.shown(size), size)
        self.page_box.activated.connect(lambda _i: self.set_page(self.page_box.currentData()))
        self.page_what = QLabel("Project Life")
        self.page_what.setStyleSheet(f"color: {DIM};")
        row.addWidget(self.page_label)
        row.addWidget(self.page_box)
        row.addWidget(self.page_what)
        row.addStretch(1)
        self.only_fit = QCheckBox("Only what fits")  # (the Layouts tab shares one with Photo Templates)
        self.only_fit.toggled.connect(lambda _on: self._fill())
        self.list = FitList()  # the Pages fold-down (layouts / December Daily's page protectors)
        self.list.setIconSize(QSize(72, 96))
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.itemDoubleClicked.connect(self._double_clicked)
        self.list.itemClicked.connect(self._fold)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        # Small buttons by the heading (no row of them at the bottom: the user's approved mock-up)
        folder_btn, prints_btn, again = QToolButton(), QToolButton(), QToolButton()
        for b, icon, tip in ((folder_btn, "folder", "Open the Digital Templates folder (add a picture of a layout "
                                                    "there)"),
                             (prints_btn, "print", "Open the Project Life folder (where Print size saves)"),
                             (again, "refresh", "Look again (layouts and print copies)")):
            icons.put(b, icon)
            b.setToolTip(tip)
            b.setAutoRaise(False)
        folder_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.media.layouts_folder)))
        prints_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.media.print_folder)))
        again.clicked.connect(lambda: self.refresh(force=True, layouts_too=True))
        self.header_buttons = [folder_btn, prints_btn, again]

    # ---------------------------------------------------------------- which week
    def week_start(self) -> str:
        return getattr(self.photos.settings, "week_start", "sunday")

    def album_week(self, inside: bool) -> tuple[int, int, date, date] | None:
        """The scrapbook week of the selected picture (elsewhere than Project Life, else this week)."""
        path = self.photos.grid.current_path()
        item = self.photos.model.item(path) if path else None
        meta = getattr(item, "meta", None)
        if meta is not None and meta.date_taken is not None:
            return album_week(meta.date_taken.date(), self.week_start())
        return None if inside else album_week(date.today(), self.week_start())

    def selected_group(self) -> tuple[str, list[str]] | None:
        """In the Project Life folder: (title, pictures) of the grid group the selected picture is in (the whole
        folder when it isn't grouped). Elsewhere None (the week's print copies count instead)."""
        model = self.photos.model
        folder = getattr(model, "folder", "")
        if getattr(self.photos, "showing_cards", False):  # (Card library: blank cards, not prints; 0.7.135)
            return None
        view = getattr(self.photos, "view_passes", None) is not None  # a label view: its own photos (a mini album)
        if not view and not layouts.is_inside(folder, self.media.print_folder):
            return None
        # (a labelled photo is for its label's album, not regular Project Life: the user's rule, 0.7.68)
        pictures = [i for i in model.items if i.kind == "image" and (view or not (i.meta and i.meta.label))]
        path = self.photos.grid.current_path()
        item = model.item(path) if path else None
        title = item.extra.get("group") if item is not None and model.grouped else None
        if title is None:
            return os.path.basename(folder), [i.path for i in pictures]
        return title, [i.path for i in pictures if i.extra.get("group") == title]

    def pl_page(self) -> str:
        """Project Life's album page size ("6x8"): the user's, set in the Album page box."""
        size = getattr(self.media, "pl_page", "") or PL_PAGE
        return size if size in day_plan.PAGE_SIZES else PL_PAGE

    def _show_page_box(self, size: str, what: str) -> None:
        index = self.page_box.findData(size)
        if index < 0:
            self.page_box.addItem(day_plan.shown(size), size)
            index = self.page_box.count() - 1
        self.page_box.setCurrentIndex(index)
        self.page_what.setText(what)

    def set_page(self, size: str | None) -> None:
        """A new album page size: the shown December Daily view's, else Project Life's."""
        if not size:
            return
        strip = self.day_strip()
        if strip is not None and strip.view is not None:
            if strip.view.get("page") == size:
                return
            strip.view["page"] = size
            strip.page = size
            self._save_media()
            strip.refresh()  # counted again (its changed signal shows the day again)
            self._fill_day(strip)
            return
        if self.pl_page() == size:
            return
        self.media.pl_page = size
        self._save_media()
        self.refresh(force=True)

    def _save_media(self) -> None:
        try:
            self.media.save()
        except (OSError, AttributeError):
            pass

    def day_strip(self):  # type: ignore[no-untyped-def]
        """December Daily's strip while its view is shown (then the day's spread is shown, not a week's)."""
        strip = getattr(self.photos, "day_strip", None)
        return strip if strip is not None and strip.wanted() else None

    def refresh(self, force: bool = False, layouts_too: bool = False) -> None:
        """Look at the week's print copies (and read the layouts the first time, or when asked)."""
        strip = self.day_strip()
        if strip is not None:
            self._fill_day(strip)
            return
        if self.day is not None:  # back from December Daily: the week again
            self.day, self._scanned = None, None
            force = True
        if self._busy:
            was = self._again or (False, False)
            self._again = (force or was[0], layouts_too or was[1])
            return
        group = self.selected_group()
        self.album = self.album_week(inside=group is not None)
        start, last = (self.album[2], self.album[3]) if self.album else (date.today(), date.today())
        what: object = start if group is None else (group[0], tuple(group[1]))
        recent = self._scanned and self._scanned[0] == what and time.time() - self._scanned[1] < 15
        reload_layouts = layouts_too or self._loaded_from != self.media.layouts_folder
        if recent and not force and not reload_layouts:
            return
        self._busy = True
        prints, templates = self.media.print_folder, self.media.layouts_folder

        def work():  # type: ignore[no-untyped-def]
            found = layouts.load_layouts(templates) if reload_layouts else None
            week = layouts.group_prints(group[1], group[0]) if group is not None else \
                layouts.week_prints(prints, start, last, skip=lambda p: labelled(self.photos, p))
            return found, week, small_pictures(week.paths)

        def done(result, error) -> None:  # type: ignore[no-untyped-def]
            self._busy = False
            again, self._again = self._again, None
            self._read(result, error, what, templates)
            if again is not None:  # the selection changed while reading (Bug 37)
                self.refresh(*again)

        self.bg.run(work, done)

    def _read(self, result, error, what, templates) -> None:  # type: ignore[no-untyped-def]
        if error or result is None:
            self.note.setText(f"Couldn't read: {error}")
            return
        found, week, pictures = result
        if found is not None:
            self.layouts, self._loaded_from = found, templates
        if self.day_strip() is not None:  # December Daily opened meanwhile: its day's pictures, not the week's
            return
        self.strip.set_pictures(pictures)
        self._day_pictures = ()
        self.week, self._scanned = week, (what, time.time())
        self._fill()

    # ---------------------------------------------------------------- showing it
    def _caption(self, side: str, name: str | None, layout: layouts.Layout | None, page: str,
                 locked: bool) -> str:
        """Both pages described the same way (the user's request): "Left: name 🔒" and its pockets."""
        if not name:
            how = "right-click a page below" if side == "Left" else "double-click a page below"
            return f'{side}: <span style="color: {DIM}">not chosen</span><br><span style="color: {DIM}">{how}</span>'
        about = page_summary(layout, page) if layout else "not in your layouts"
        return (f"{side}: <b>{html.escape(name)}</b>{' 🔒' if locked else ''}"
                f'<br><span style="color: {DIM}">{html.escape(about)}</span>')

    def _pictures(self) -> dict[str, QPixmap]:
        return dict(self.strip.pictures)

    def _focus(self, context: tuple, target: str, empty: Counter) -> None:
        """A new week/day: the Pages fold-down auto again; Photo Templates told the album's size and the empty
        pockets."""
        if context != self._context:
            self._context, self.pages_open = context, None
        self.empty = empty
        self.focus_changed.emit(target, empty, context)

    def _pages_heading(self, title: str, count: int, right_name: str | None) -> None:
        opened = self.pages_open if self.pages_open is not None else not right_name
        badge = (f"✓ {right_name}", FIT_COLOUR) if right_name else None
        self.list.addItem(heading_item(title, count, opened, badge))

    def _fold_pages(self) -> None:
        """Pages folded or opened: its rows hidden or shown (the heading is row 0)."""
        head = self.list.item(0) if self.list.count() else None
        if head is None or not head.data(HEADING):
            return
        opened = bool(head.data(OPEN))
        for row in range(1, self.list.count()):
            self.list.setRowHidden(row, not opened)
        self.list.fit()

    def _fold(self, item: QListWidgetItem) -> None:
        if not item.data(HEADING):
            return
        opened = not item.data(OPEN)
        self.pages_open = opened
        item.setData(OPEN, opened)
        self._fold_pages()

    def _double_clicked(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.ItemDataRole.UserRole)
        if name and not item.data(HEADING):
            self.choose("right", name)

    def _fill(self) -> None:
        week = self.week
        if week is None or self.day is not None:
            return
        self.list.setIconSize(QSize(72, 96))
        total = week.tall + week.wide + week.square
        counts = f"{week.tall} tall, {week.wide} wide" + (f", {week.square} square" if week.square else "")
        if week.start is None:  # a group of the grid, in the Project Life folder
            self.heading.setText(f"<b>{html.escape(week.title)}</b><br>"
                                 f'<span style="color: {DIM}">{total} picture{"" if total == 1 else "s"}: '
                                 f"{counts}</span>")
            context: tuple = ("group", week.title)
        else:
            year, number, first, last = self.album or album_week(week.start, self.week_start())
            self.heading.setText(f"<b>Week {number}</b><br>"
                                 f'<span style="color: {DIM}">{first:%a, %b} {first.day} – {last:%a, %b} {last.day}'
                                 "</span>")
            context = ("week", year, number)
        left, right = self._spread()
        self.heading.setToolTip("\n".join(week.names) or "No print copies from this week yet")
        right_name = self.plan().right(*self.album[:2]) if self.album else None
        if context != self._context:
            self._context, self.pages_open = context, None
        self.list.clear()
        self._pages_heading("Pages (your layouts)", len(self.layouts), right_name)
        for layout in self.layouts:
            fits, verdict = layouts.fit([left, layout] if left else layout, week)
            if left:
                verdict = "with the left page: " + verdict
            if self.only_fit.isChecked() and not fits:
                continue
            item = QListWidgetItem(f"{layout.name}\n{layout.summary()}\n{verdict}")
            icon = layout_icon(layout.path)
            if icon is not None:
                item.setIcon(icon)
            item.setForeground(QColor(FIT_COLOUR if fits else SHORT_COLOUR))
            item.setToolTip(layout.path + ("  (built in)" if layout.built_in else ""))
            item.setData(Qt.ItemDataRole.UserRole, layout.name)
            if layout is right:
                item.setText("✓ this week's right page\n" + item.text())
            self.list.addItem(item)
        self._fold_pages()
        notes = []
        if not os.path.isdir(self.media.layouts_folder):
            notes.append(f"Layouts folder not found: {self.media.layouts_folder}")
        if not os.path.isdir(self.media.print_folder):
            notes.append(f"Print copies folder not found: {self.media.print_folder}")
        elif week.undated and week.start is not None:
            notes.append(f"{week.undated} print cop{'y has' if week.undated == 1 else 'ies have'} no date taken "
                         "(not counted)")
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))
        self._show_page_box(self.pl_page(), "Project Life")
        self._focus(context, self.pl_page(), self.empty)

    # ---------------------------------------------------------------- December Daily: a day's spread
    def _fill_day(self, strip) -> None:  # type: ignore[no-untyped-def]
        """The day's spread (the user's approved mock-up): the left page (the back of the day before's right
        page, locked), the right page you choose, Planned/Missing by pocket size, the day's prints and cards,
        and the album's page protectors to choose from (day_plan)."""
        day = strip.current_day()
        if day is None:
            return
        self.day, self.album = day, None
        page = strip.page
        plan = strip.plan()
        left, locked, right = strip.spread(day, plan)
        left_name, _locked = plan.day_left(day)
        right_name = plan.day_right(day)
        fill = strip.fill_of(day) or day_plan.fill_day(left, right, page, [])
        when = day_plan.short_date(day)
        self.heading.setText(f"<b>{when}</b><br>"
                             f'<span style="color: {DIM}">{fill.filled} of {fill.total} pocket'
                             f'{"" if fill.total == 1 else "s"}</span>')
        self._show_page_box(page, "December Daily")
        self.heading.setToolTip("")
        self.spread.setVisible(True)
        sides = {"Left": [], "Right": []}  # type: dict[str, list[str | None]]
        for side, _size, path in fill.pockets:
            sides.setdefault(side, []).append(path)
        self.left_pic.show_page(left, page, mirrored=locked, paths=sides["Left"])
        self.right_pic.show_page(right, page, paths=sides["Right"])
        self._movable(False)  # (a day's prints go by the size in their names)
        self.reset_btn.setVisible(False)
        self.left_text.setText(self._caption("Left", left_name, left, page, locked))
        self.left_text.setToolTip(left.about if left else "")
        self.left_clear.setVisible(bool(left_name) and not locked)
        self.right_text.setText(self._caption("Right", right_name, right, page, False))
        self.right_text.setToolTip(right.about if right else "")
        self.right_clear.setVisible(bool(right_name))
        planned, missing = fill.planned(), fill.missing()
        line = f'<span style="color: {FIT_COLOUR}">Planned: {planned or "nothing yet"}</span>'
        if missing:
            line += f' ·· <span style="color: {SHORT_COLOUR}">Missing: {missing}</span>'
        self.spread_verdict.setText(line)
        paths = tuple(p for _s, _z, p in fill.pockets if p) + tuple(fill.extra)
        self.waiting.setText(f"{when}'s prints and cards ({len(paths)})"
                             + (f" · not in a pocket: {len(fill.extra)}" if fill.extra else ""))
        self.waiting.setVisible(bool(paths))
        self.strip.setVisible(bool(paths))
        if paths != self._day_pictures:
            self._day_pictures = paths
            self.strip.set_pictures([])

            def found(pictures, _error) -> None:  # type: ignore[no-untyped-def]
                if pictures is not None and self._day_pictures == paths:
                    self.strip.set_pictures(pictures)
                    self._show_pictures()

            self.bg.run(lambda: small_pictures(paths), found)
        self._show_pictures()
        context = ("day", day)
        if context != self._context:
            self._context, self.pages_open = context, None
        self.list.setIconSize(QSize(96, 64))
        self.list.clear()
        pages = day_plan.day_pages(page)
        self._pages_heading(f"Pages for a {day_plan.shown(page)} album", len(pages), right_name)
        for lay in pages:
            chosen = lay.name == right_name
            item = QListWidgetItem((f"✓ {when}'s right page · " if chosen else "") + f"{lay.name}\n{lay.about}\n"
                                   "built in")
            item.setIcon(QIcon(pocket_picture(lay, w=96, h=64)))
            item.setData(Qt.ItemDataRole.UserRole, lay.name)
            self.list.addItem(item)
        self._fold_pages()
        notes = []
        if fill.extra:
            names = ", ".join(os.path.basename(p) for p in fill.extra[:3]) + ("…" if len(fill.extra) > 3 else "")
            notes.append(f"Not in a pocket ({len(fill.extra)}): {names}")
        if not os.path.isdir(self.media.print_folder):
            notes.append(f"Print copies folder not found (the plan is kept there): {self.media.print_folder}")
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))
        self._focus(context, page, Counter(size for _s, size, path in fill.pockets if not path))

    def _show_pictures(self) -> None:
        pictures = self._pictures()
        self.left_pic.set_pictures(pictures)
        self.right_pic.set_pictures(pictures)

    # ---------------------------------------------------------------- the spread (page plan)
    def plan(self) -> layouts.Plan:
        return layouts.Plan(self.media.print_folder if os.path.isdir(self.media.print_folder) else "")

    def by_name(self, name: str | None) -> layouts.Layout | None:
        return next((lay for lay in self.layouts if lay.name == name), None) if name else None

    def _spread(self) -> tuple[layouts.Layout | None, layouts.Layout | None]:
        """Show this week's spread; returns its (left, right) layouts."""
        self.spread.setVisible(self.album is not None)
        if self.album is None:
            self.empty = Counter()
            return None, None
        year, number, _first, _last = self.album
        plan = self.plan()
        left_name, locked = plan.left(year, number)
        right_name = plan.right(year, number)
        left, right = self.by_name(left_name), self.by_name(right_name)
        placed = plan.placed(year, number)
        filled = layouts.assign([left, right], self.week, placed) if self.week is not None else [[], []]
        self.filled = filled
        self.left_pic.show_page(left, self.pl_page(), mirrored=locked, paths=filled[0])
        self.right_pic.show_page(right, self.pl_page(), paths=filled[1])
        self._movable(self.week is not None)
        self.reset_btn.setVisible(bool(placed))
        self._show_pictures()
        self.left_text.setText(self._caption("Left", left_name, left, self.pl_page(), locked))
        self.right_text.setText(self._caption("Right", right_name, right, self.pl_page(), False))
        self.left_text.setToolTip("")
        self.right_text.setToolTip("")
        self.left_clear.setVisible(bool(left_name) and not locked)
        self.right_clear.setVisible(bool(right_name))
        empty: Counter = Counter()
        for page, row in ((left, filled[0]), (right, filled[1])):
            for pocket, path in zip(page.pockets if page else [], row, strict=False):
                if not path:
                    empty[pocket_size(pocket, self.pl_page()) or pocket.shape] += 1
        self.empty = empty
        pages = [p for p in (left, right) if p]
        if self.week is not None:
            planned, missing = layouts.planned_missing(pages, self.week)
            line = f'<span style="color: {FIT_COLOUR}">Planned: {planned}</span>'
            if missing:
                line += f' ·· <span style="color: {SHORT_COLOUR}">Missing: {missing}</span>'
            self.spread_verdict.setText(line)
        else:
            self.spread_verdict.setText("")
        count = len(self.strip.pictures)
        self.waiting.setText(f"Waiting in Project Life ({count})")
        self.waiting.setVisible(bool(count))
        self.strip.setVisible(bool(count))
        return left, right

    # ---------------------------------------------------------------- prints dragged between pockets (0.7.93)
    def _movable(self, on: bool) -> None:
        shapes = dict(zip(self.week.paths, self.week.shapes, strict=False)) if on and self.week else {}
        for widget in (self.left_pic, self.right_pic, self.strip):
            widget.movable = on
        for pic in (self.left_pic, self.right_pic):
            pic.shape_of = shapes.get

    def drop_print(self, page_i: int, pocket_i: int, path: str) -> None:
        """A print dropped on a pocket its shape: it goes there; the print that was there takes its old pocket (or
        waits, if it came from the strip and wasn't in one)."""
        if self.album is None or self.week is None or path not in self.week.paths:
            return
        filled = [list(row) for row in getattr(self, "filled", [[], []])]
        page = (self.left_pic, self.right_pic)[page_i].layout_ if page_i < 2 else None
        if page_i >= len(filled) or pocket_i >= len(filled[page_i]) or page is None or \
                dict(zip(self.week.paths, self.week.shapes, strict=False)).get(path) != page.pockets[pocket_i].shape:
            return  # (only into a pocket its shape)
        was = next(((pi, ki) for pi, row in enumerate(filled) for ki, p in enumerate(row) if p == path), None)
        if was == (page_i, pocket_i):
            return
        there = filled[page_i][pocket_i]
        if was is not None:
            filled[was[0]][was[1]] = there  # (the same shape: it fits the old pocket)
        filled[page_i][pocket_i] = path
        year, number, _first, _last = self.album
        try:
            self.plan().place(year, number, layouts.placed_of(filled))
        except OSError as exc:
            QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
            return
        self._spread()

    def reset_order(self) -> None:
        if self.album is None:
            return
        year, number, _first, _last = self.album
        try:
            self.plan().place(year, number, None)
        except OSError as exc:
            QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
            return
        self._spread()

    def show_in_grid(self, path: str) -> None:
        """A thumbnail was double-clicked: that print copy, selected in the Photos grid."""
        photos = self.photos
        folder = os.path.dirname(path)
        if not layouts.is_inside(photos.model.folder or "", folder) or photos.model.row_of(path) < 0:
            photos.open_folder(folder)
        photos.grid.select_paths([path], current=path)
        row = photos.model.row_of(path)
        if row >= 0:
            photos.grid.scrollTo(photos.model.index(row))

    def choose(self, side: str, name: str | None) -> None:
        """Put a layout on this week's left or right page (None: clear it)."""
        self.pages_open = None  # (a right page chosen: Pages folds itself away)
        strip = self.day_strip()
        if strip is not None and self.day is not None:  # December Daily: that day's page
            try:
                strip.plan().choose_day(self.day, side, name)
            except OSError as exc:
                QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
                return
            strip.refresh()  # counted again
            self._fill_day(strip)
            return
        if self.album is None:
            return
        try:
            self.plan().choose(self.album[0], self.album[1], side, name)
        except OSError as exc:
            QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
            return
        self._fill()

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        if item is not None and item.data(HEADING):
            return
        strip = self.day_strip()
        if item is not None and strip is not None and self.day is not None:
            name, when = item.data(Qt.ItemDataRole.UserRole), day_plan.short_date(self.day)
            _left, locked = strip.plan().day_left(self.day)
            menu = QMenu(self)
            menu.addAction(f"Use for {when}'s right page", lambda: self.choose("right", name))
            if not locked:
                menu.addAction(f"Use for {when}'s left page", lambda: self.choose("left", name))
            menu.exec(self.list.viewport().mapToGlobal(pos))
            return
        if item is None or self.album is None:
            return
        name, number = item.data(Qt.ItemDataRole.UserRole), self.album[1]
        _left, locked = self.plan().left(self.album[0], number)
        menu = QMenu(self)
        menu.addAction(f"Use for Week {number}'s right page", lambda: self.choose("right", name))
        if not locked:
            menu.addAction(f"Use for Week {number}'s left page", lambda: self.choose("left", name))
        menu.exec(self.list.viewport().mapToGlobal(pos))


class TemplatesPanel(QWidget):
    """Photo Templates: the cards and pages that go inside a pocket (the PSDs in Digital Templates that aren't
    Layouts), grouped by the size their names start with (3x4, 6x4, 3x8, 4x4, 6x8, 6x12…, Other). Click a
    heading to fold it. The photos selected in the grid are checked against each template's photo spots (the user's
    approved mock-up); double-click (Enter, or Fill…) fills one with them (template_fill_window); right-click opens
    it in its program (Windows' choice for it). Below: this week's cards. The shell fills it."""

    fill_requested = Signal(object)  # a layouts.Template

    def __init__(self, media, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.media = media
        self.cache_dir = None  # the shell sets Photos' thumbnail cache folder
        self.photos = None  # the shell sets Photos (labels: a labelled card isn't regular Project Life's)
        self.bg = Background(2)
        self.groups: dict[str, list[layouts.Template]] = {}
        self._icons: dict[tuple[str, float], QIcon] = {}
        # Which sizes are open (the user's approved mock-up, 0.7.84): the album page's size, the others folded
        # until opened; a new week or day starts so again. A size with an empty pocket in the spread says so.
        self.opened: set[str] = set()
        self.target = ""
        self.empty: Counter = Counter()
        self._context: tuple | None = None
        self.list = FitList()
        self.list.setIconSize(QSize(72, 96))
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.itemActivated.connect(self._activated)
        self.list.itemClicked.connect(self._fold)
        self.list.currentItemChanged.connect(lambda *_a: self._can_fill())
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        # The photos selected in the grid (the user's approved mock-up)
        self.selected: list[tuple[str, str | None]] = []  # (path, shape)
        self._chosen_key: tuple = ()
        self.chosen = QLabel("")
        self.chosen.setWordWrap(True)
        self.chosen_strip = ThumbStrip(lambda _path: None)
        self.chosen_strip.setVisible(False)
        self.only_fit = QCheckBox("Only what fits")  # (the Layouts tab shares one with Pages)
        self.only_fit.toggled.connect(lambda _on: self._fill())
        self.fill_btn = QPushButton("Fill ▸")
        self.fill_btn.setStyleSheet("QPushButton { background: #4a9e98; color: white; font-weight: bold;"
                                    " padding: 4px 10px; border-radius: 4px; }"
                                    " QPushButton:disabled { background: palette(button); color: palette(mid); }")
        self.fill_btn.setToolTip("Fill the chosen template with the selected photos (or double-click it)")
        self.fill_btn.clicked.connect(lambda: self._activated(self.list.currentItem()))
        self.fill_btn.setEnabled(False)
        self.cards = QLabel("")  # This week's cards
        self.cards.setTextFormat(Qt.TextFormat.RichText)
        self.cards.setWordWrap(True)
        self.cards.setVisible(False)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        self.note.setVisible(False)
        self.fill: day_plan.DayFill | None = None  # December Daily's day (its pockets are drawn in the spread)

    def set_templates(self, groups: dict[str, list[layouts.Template]]) -> None:
        self.groups = groups
        self._fill()

    def template(self, path: str | None) -> layouts.Template | None:
        return next((t for ts in self.groups.values() for t in ts if t.path == path), None) if path else None

    # ---------------------------------------------------------------- the photos selected in the grid
    def set_selection(self, paths: list[str], day: date | None = None, week_start: str = "sunday") -> None:
        """The photos selected (pictures only), photo 1's day: what fits, and this week's cards."""
        from photo_manager.core.media import kind

        paths = [p for p in paths if kind(p) == "image"][:12]
        self.selected = [(p, layouts.shape_of(p)) for p in paths]
        n = len(paths)
        shapes = [shape for _p, shape in self.selected if shape]
        self.chosen.setText(f"<b>{n} photo{'' if n == 1 else 's'} selected</b> · "
                            f'<span style="color: {DIM}">{template_fill.describe_shapes(shapes)}</span>' if n else
                            f'<span style="color: {DIM}">No photos selected: select some in the grid to see what '
                            "fits</span>")
        self.chosen_strip.setVisible(bool(n))
        key = tuple(paths)
        self._chosen_key = key
        self.chosen_strip.set_pictures([])
        if n:
            self.bg.run(lambda: small_pictures(paths),
                        lambda found, _e: self.chosen_strip.set_pictures(found) if found is not None
                        and self._chosen_key == key else None)
        self._show_cards(day, week_start)
        self._fill()

    def _show_cards(self, day: date | None, week_start: str) -> None:
        """This week's cards: in the Project Life folder, named "<template> - MM-DD-YYYY" in photo 1's week."""
        if self.fill is not None or day is None:  # (December Daily shows the day's pockets instead)
            self.cards.setVisible(False)
            return
        _year, number, first, last = album_week(day, week_start)
        found = []
        view = getattr(self.photos, "view_passes", None)
        for path in self._print_paths():
            if view is None and self.labelled(path):  # a mini album's card: not this week's regular one
                continue
            name = os.path.basename(path)
            card = layouts.card_of(name, self.groups)
            if card is not None and first <= card[1] <= last:
                found.append(card)
        lines = "".join(f'<br><span style="color: {FIT_COLOUR}">✓ {d:%b} {d.day} — {html.escape(short(t))}</span>'
                        for t, d in sorted(found, key=lambda c: c[1]))
        self.cards.setText(f"<b>Week {number}'s cards</b>" + (lines or '<br><span style="color: '
                                                                 'palette(placeholder-text)">None yet</span>'))
        self.cards.setVisible(True)

    def _print_paths(self) -> list[str]:
        folder = self.media.print_folder
        paths: list[str] = []
        if folder and os.path.isdir(folder):
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
                paths.extend(os.path.join(root, f) for f in files if f.lower().endswith(".jpg"))
                if root.count(os.sep) - folder.count(os.sep) >= 1:
                    dirs[:] = []
        return paths

    def labelled(self, path: str) -> bool:
        return labelled(self.photos, path)

    def _can_fill(self) -> None:
        item = self.list.currentItem()
        t = self.template(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None
        self.fill_btn.setEnabled(bool(t is not None and t.spots))

    def _activated(self, item: QListWidgetItem | None) -> None:
        """Double-click or Enter (or Fill…): fill a template that has photo spots; open any other one."""
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            return
        t = self.template(item.data(Qt.ItemDataRole.UserRole))
        if t is not None and t.spots:
            self.fill_requested.emit(t)
        else:
            self._open(item)

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        t = self.template(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None
        if t is None:
            return
        menu = QMenu(self)
        fill = menu.addAction("Fill with the selected photos…", lambda: self.fill_requested.emit(t))
        fill.setEnabled(bool(t.spots))
        from .open_with import open_label, open_with

        path = item.data(Qt.ItemDataRole.UserRole)
        menu.addAction(open_label(path), lambda: self._open(item))
        menu.addAction("Open with…", lambda: open_with(path))
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def set_day(self, day: date | None, fill: day_plan.DayFill | None) -> None:
        """December Daily's day (None: not in December Daily); its pockets are drawn in the spread."""
        self.fill = fill if day is not None else None

    def set_focus(self, target: str, empty: Counter, context: tuple) -> None:
        """The spread shown: the album page's size and its empty pockets by size. The fold-downs stay as you left
        them (0.7.96, the user's request: no opening/closing by themselves to match the page size)."""
        if context != self._context:
            self._context = context
        self.target, self.empty = target, Counter(empty)
        self._fill()

    def open_only(self, size: str) -> int:
        """An empty pocket was clicked: that size's templates open, the others folded. Returns the heading's row
        (-1: no templates that size)."""
        group = next((g for g in self.groups if same_size(g, size)), None)
        if group is None:
            return -1
        self.opened = {group}
        self._fill()
        return next((r for r in range(self.list.count()) if self.list.item(r).data(HEADING) == group), -1)

    def _empty_in(self, group: str) -> int:
        return sum(n for size, n in self.empty.items() if size and same_size(group, size))

    def _fill(self) -> None:
        current = self.list.currentItem()
        keep = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        self.list.clear()
        n = len(self.selected)
        # (the album page's size first, under Pages: the user's approved mock-up)
        order = sorted(self.groups, key=lambda g: not same_size(g, self.target))
        for group in order:
            templates = self.groups[group]
            opened = group in self.opened
            empty = self._empty_in(group)
            if empty:
                badge: tuple[str, str] | None = (f"{empty} empty pocket{'' if empty == 1 else 's'}", SHORT_COLOUR)
            elif same_size(group, self.target):
                badge = ("your album page", DIM)
            else:
                badge = None
            self.list.addItem(heading_item(group, len(templates), opened, badge))
            if not opened:
                continue
            for t in templates:
                text = f"{t.name}\n{t.summary()}"
                colour = None
                if self.selected and t.spots is not None:
                    ok, verdict = template_fill.fits(t.spots, [shape or "" for _p, shape in self.selected])
                    if self.only_fit.isChecked() and not ok:
                        continue
                    text += "\n" + verdict
                    colour = FIT_COLOUR if ok else SHORT_COLOUR
                elif self.selected and self.only_fit.isChecked():
                    continue
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, t.path)
                item.setToolTip(t.path)
                if colour:
                    item.setForeground(QColor(colour))
                self.list.addItem(item)
                self._icon(item, t.path)
                if t.path == keep:
                    self.list.setCurrentItem(item)
        self.fill_btn.setText(f"Fill with the {n} selected ▸" if n else "Fill ▸")
        self.note.setText("" if self.groups else "No templates in the Digital Templates folder yet (their names "
                          "start with the size, e.g. \"3x4 - …\").")
        self.note.setVisible(not self.groups)
        self._can_fill()

    def _fold(self, item: QListWidgetItem) -> None:
        group = item.data(HEADING)
        if not group:
            return
        self.opened ^= {group}
        self._fill()

    def _icon(self, item: QListWidgetItem, path: str) -> None:
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            return
        if key in self._icons:
            item.setIcon(self._icons[key])
            return

        def make():  # type: ignore[no-untyped-def]
            from photo_manager.core.thumbs import thumbnail

            # Photos' thumbnail cache on disk: a template is read (and, online-only, downloaded) once.
            return thumbnail(path, 192, self.cache_dir) or layouts.template_image(path, 192)

        def done(image, _error) -> None:  # type: ignore[no-untyped-def]
            if image is None:
                return
            from photo_manager.ui.grid import pil_to_qimage

            icon = QIcon(QPixmap.fromImage(pil_to_qimage(image)))
            self._icons[key] = icon
            for row in range(self.list.count()):  # (the list may have been filled again meanwhile)
                if self.list.item(row).data(Qt.ItemDataRole.UserRole) == path:
                    self.list.item(row).setIcon(icon)

        self.bg.run(make, done)

    def _open(self, item: QListWidgetItem) -> None:
        if not item.data(Qt.ItemDataRole.UserRole):
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)))


class LayoutsTab(QWidget):
    """The one Layouts tab behind Details (the user's approved mock-up, 0.7.84): the week's (or December Daily
    day's) heading and small buttons, the spread, Planned/Missing, the waiting prints, the week's cards, the selected
    photos, then one list of fold-downs: Pages (the page protectors) and every template size. Fill and "Only what
    fits" stay at the bottom. LayoutsPanel and TemplatesPanel keep the workings; this lays out their parts."""

    def __init__(self, pages: LayoutsPanel, cards: TemplatesPanel, parent: QWidget | None = None):
        super().__init__(parent)
        self.pages, self.cards = pages, cards
        pages.setParent(self)
        cards.setParent(self)
        pages.hide()
        cards.hide()
        # L (0.7.116, the user's approved mock-up): the parts in Details' cards. The parts keep their own texts
        # (they're set by LayoutsPanel/TemplatesPanel as before); each card's title and summary follow them.
        from .cards import Card, Cards, FollowShown

        content = Cards()
        box = content.box
        self.week_card = Card(" ")
        self.week_line = QLabel("")
        self.week_line.setWordWrap(True)
        self.week_line.setStyleSheet(f"color: {DIM};")
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self.week_line, 1)
        for b in pages.header_buttons:
            top.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.week_card.add(layout=top)
        self.week_card.add(pages.page_row)
        pages.heading.setParent(pages)  # (kept out of sight in the hidden panel: its text goes into the card)
        self.week_card.header.setWordWrap(True)
        box.addWidget(self.week_card)
        self.spread_card = Card("Spread", pages.spread_verdict)
        pages.spread_verdict.setWordWrap(False)  # always one line (the user's request, 0.7.118)
        pages.spread_verdict.setMinimumWidth(1)  # (a long one is cut off rather than widening the panel)
        self.spread_card.add(pages.spread)
        pages.spread.setFrameShape(QFrame.Shape.NoFrame)  # (the card is its frame)
        pages.spread.layout().setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.spread_card)
        self.waiting_card = Card("Waiting")
        pages.waiting.setParent(pages)  # (its text: the card's title and summary)
        self.waiting_card.add(pages.strip)
        box.addWidget(self.waiting_card)
        self.cards_card = Card(" ")
        cards.cards.setParent(cards)  # (its text: the card's title and lines; shown or not: the card follows it)
        self.cards_lines = QLabel("")
        self.cards_lines.setTextFormat(Qt.TextFormat.RichText)
        self.cards_lines.setWordWrap(True)
        self.cards_card.add(self.cards_lines)
        box.addWidget(self.cards_card)
        # From Obsidian (0.7.133, the user's approved mock-up A): the cards whose note plans them for this week
        # (December Daily: day) and album; the shell fills it (card_library). Double-click = Edit.
        self.obsidian_count = QLabel("")
        self.obsidian_card = Card("From Obsidian", self.obsidian_count)
        self.obsidian_strip = ThumbStrip(lambda _path: None)
        self.obsidian_card.add(self.obsidian_strip)
        self.obsidian_card.setVisible(False)
        box.addWidget(self.obsidian_card)
        chosen = QFrame()
        chosen.setObjectName("chosen")
        chosen.setStyleSheet("QFrame#chosen { background: rgba(74, 158, 152, 40); border: 1px solid #4a9e98;"
                             " border-radius: 6px; }")
        inner = QVBoxLayout(chosen)
        inner.setContentsMargins(8, 6, 8, 6)
        inner.addWidget(cards.chosen)
        inner.addWidget(cards.chosen_strip)
        box.addWidget(chosen)
        chosen.setVisible(False)  # (not shown since 0.7.93, the user's request: Fill's button says how many)
        self.pages_card = Card()  # (its fold-down's own heading row is its title)
        self.pages_card.add(pages.list)
        box.addWidget(self.pages_card)
        self.templates_card = Card("Photo Templates")
        self.templates_card.add(cards.list)
        for lst in (pages.list, cards.list):  # (on the card's own colour)
            lst.setStyleSheet("QListWidget { background: transparent; }")
        box.addWidget(self.templates_card)
        notes = QVBoxLayout()
        notes.setContentsMargins(2, 0, 2, 0)
        notes.addWidget(pages.note)
        notes.addWidget(cards.note)
        box.addLayout(notes)
        box.addStretch(1)
        self._follow = [FollowShown(self.spread_card, [pages.spread]),
                        FollowShown(self.waiting_card, [pages.strip]),
                        FollowShown(self.cards_card, [cards.cards]),
                        FollowShown(self.pages_card, [pages.list]),
                        FollowShown(self.templates_card, [cards.list])]
        self._mirror(pages.heading, self._week_text)
        self._mirror(pages.waiting, self._waiting_text)
        self._mirror(cards.cards, self._cards_text)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setWidget(content)
        self.scroll.setMinimumWidth(220)  # (Bug 38: nothing in it can lock the dock's width; it scrolls instead)
        bottom = QHBoxLayout()  # Only what fits on the left, Fill on the right (L)
        bottom.setContentsMargins(12, 6, 8, 8)
        only = cards.only_fit  # one box for both lists
        pages.only_fit.deleteLater()
        pages.only_fit = only
        only.toggled.connect(lambda _on: pages._fill())
        bottom.addWidget(only)
        bottom.addStretch(1)
        bottom.addWidget(cards.fill_btn)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.scroll, 1)
        layout.addLayout(bottom)
        pages.focus_changed.connect(cards.set_focus)
        for view in (pages.left_pic, pages.right_pic):
            view.empty_clicked.connect(self.open_size)
        for lst in (pages.list, cards.list):
            lst.currentItemChanged.connect(lambda item, _old, lst=lst: self._show(lst, item))

    @staticmethod
    def _mirror(label: QLabel, show) -> None:  # type: ignore[no-untyped-def]
        """Whenever the label's text is set, `show` puts it into its card too."""
        set_text = label.setText

        def mirrored(text: str) -> None:
            set_text(text)
            show(text)

        label.setText = mirrored  # type: ignore[method-assign]
        show(label.text())

    @staticmethod
    def _split(text: str) -> tuple[str, str]:
        """"<b>title</b><br>rest" → (title, rest)."""
        m = re.match(r"\s*<b>(.*?)</b>(?:<br>)?(.*)", text, re.S)
        return (m.group(1), m.group(2)) if m else (text, "")

    def _week_text(self, text: str) -> None:
        title, rest = self._split(text)
        self.week_card.set_title(title or " ")
        self.week_line.setText(rest)
        self.week_card.header.setToolTip(self.pages.heading.toolTip())

    def _waiting_text(self, text: str) -> None:
        m = re.match(r"(.*) \((\d+)\)(?: · not in a pocket: (\d+))?$", text)
        if not m:
            self.waiting_card.set_title("Waiting")
            self.waiting_card.set_summary(text)
            return
        what, count, extra = m.groups()
        if what.startswith("Waiting in "):
            self.waiting_card.set_title("Waiting")
            self.waiting_card.set_summary(f"{count} in {what[len('Waiting in '):]}")
        else:
            self.waiting_card.set_title(html.escape(what, quote=False))
            self.waiting_card.set_summary(count + (f" · {extra} not in a pocket" if extra else ""))

    def _cards_text(self, text: str) -> None:
        title, rest = self._split(text)
        self.cards_card.set_title(title or " ")
        none = "None yet" in rest
        self.cards_card.set_summary("None yet" if none else "")
        self.cards_lines.setText("" if none else rest.removeprefix("<br>"))
        self.cards_lines.setVisible(not none and bool(rest))

    def open_size(self, size: str) -> None:
        """An empty pocket clicked: its size's templates open (the others fold), scrolled to."""
        row = self.cards.open_only(size)
        if row >= 0:
            QTimer.singleShot(0, lambda: self._show(self.cards.list, self.cards.list.item(row), top=True))

    def _show(self, lst: QListWidget, item: QListWidgetItem | None, top: bool = False) -> None:
        """Keep the chosen row in sight (the lists don't scroll: the tab does)."""
        if item is None:
            return
        lst.fit()
        rect = lst.visualItemRect(item)
        widget = self.scroll.widget()
        y = lst.mapTo(widget, rect.topLeft()).y()
        if top:
            self.scroll.verticalScrollBar().setValue(y)
        else:
            self.scroll.ensureVisible(0, y + rect.height() // 2, 0, rect.height() // 2 + 4)
