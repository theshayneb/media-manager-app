"""Movies & TV's poster view (the user's approved mock-up): the folder's videos as 2:3 posters with
"Title (Year)" under each. It shows the table's own model and selection, so sorting, searching and
every action work the same in both views."""

from __future__ import annotations

import os
from collections import Counter

from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from music_manager.core.ffmpeg import find_ffmpeg
from music_manager.ui.workers import Background

from ..settings import cache_dir
from . import posters

TILE_W, TILE_H = 150, 225   # 2:3, like a movie poster
LABEL_H = 36                # two lines of the name
GAP = 22
PATH_ROLE = Qt.ItemDataRole.UserRole          # the video's path (set by MoviesWindow._fill)
LABEL_ROLE = Qt.ItemDataRole.UserRole + 2     # "Title (Year)"


def cover(image: QImage, w: int, h: int) -> QImage:
    """The picture scaled to fill w × h, the overflow cut off evenly (a landscape frame keeps its middle)."""
    if image.isNull():
        return image
    scaled = image.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation)
    return scaled.copy((scaled.width() - w) // 2, (scaled.height() - h) // 2, w, h)


class PosterLoader(QObject):
    """Posters read (or frames taken) in the background, only for the tiles that get painted."""

    ready = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.bg = Background(1)
        self.images: dict[str, QImage] = {}  # path -> picture (a null QImage = none found)
        self.asked: set[str] = set()
        self.gen = 0
        self.kind = "movies"
        self.alone: set[str] = set()  # videos that are the only one in their folder
        self.closing = False
        self.ffmpeg = find_ffmpeg()
        self.cache = cache_dir() / "movie-frames"

    def reset(self, kind: str, paths: list[str]) -> None:
        self.gen += 1
        self.kind = kind
        self.images.clear()
        self.asked.clear()
        counts = Counter(os.path.normcase(os.path.dirname(p)) for p in paths)
        self.alone = {p for p in paths if counts[os.path.normcase(os.path.dirname(p))] == 1}

    def image(self, path: str) -> QImage | None:
        """The poster if it's ready (null = none), else None and it's fetched."""
        if path in self.images:
            return self.images[path]
        if path not in self.asked:
            self.asked.add(path)
            gen = self.gen
            self.bg.run(lambda: self._load(path, gen), lambda img, _err: self._done(path, gen, img))
        return None

    def _load(self, path: str, gen: int) -> QImage | None:
        if gen != self.gen or self.closing:  # an old folder's tile: skip it
            return None
        found = posters.poster_for(path, self.kind, path in self.alone) or \
            posters.frame_for(path, self.cache, self.ffmpeg)
        return cover(QImage(found), TILE_W * 2, TILE_H * 2) if found else QImage()

    def _done(self, path: str, gen: int, img: QImage | None) -> None:
        if gen != self.gen or img is None:
            return
        self.images[path] = img
        self.ready.emit()

    def shutdown(self) -> None:
        self.closing = True
        self.bg.shutdown()


class PosterDelegate(QStyledItemDelegate):
    def __init__(self, loader: PosterLoader, parent: QObject | None = None):
        super().__init__(parent)
        self.loader = loader

    def sizeHint(self, _option, _index) -> QSize:  # type: ignore[no-untyped-def]  # noqa: N802
        return QSize(TILE_W + GAP, TILE_H + LABEL_H + 18)

    def paint(self, p: QPainter, option, index) -> None:  # type: ignore[no-untyped-def]
        path = index.data(PATH_ROLE) or ""
        label = index.data(LABEL_ROLE) or index.data(Qt.ItemDataRole.DisplayRole) or ""
        pal = option.palette
        r = option.rect
        tile = QRectF(r.x() + (r.width() - TILE_W) / 2, r.y() + 6, TILE_W, TILE_H)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(tile, 5, 5)
        img = self.loader.image(path) if path else QImage()
        if img is not None and not img.isNull():
            p.setClipPath(shape)
            p.drawImage(tile, img)
            p.setClipping(False)
        else:
            p.fillPath(shape, pal.alternateBase())
            p.setPen(QPen(pal.mid().color()))
            p.drawPath(shape)
            if img is not None:  # none found (not still loading)
                font = p.font()
                font.setPixelSize(34)
                p.setFont(font)
                p.setPen(pal.placeholderText().color())
                p.drawText(tile, Qt.AlignmentFlag.AlignCenter, "🎬")
        if option.state & QStyle.StateFlag.State_Selected:
            p.setPen(QPen(pal.highlight().color(), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(tile.adjusted(-3, -3, 3, 3), 7, 7)
        font = option.font
        p.setFont(font)
        p.setPen(pal.text().color())
        text_rect = QRect(r.x() + 4, int(tile.bottom()) + 6, r.width() - 8, LABEL_H)
        elided = p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, (r.width() - 8) * 2 - 20)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   elided)
        p.restore()


class PosterView(QListView):
    """The table's model shown as posters (set the model and the table's selection model after building)."""

    def __init__(self, loader: PosterLoader, parent=None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.loader = loader
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(TILE_W + GAP, TILE_H + LABEL_H + 18))
        self.setSpacing(0)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setItemDelegate(PosterDelegate(loader, self))
        self.setStyleSheet("QListView { padding: 10px; }")
        loader.ready.connect(self.viewport().update)
