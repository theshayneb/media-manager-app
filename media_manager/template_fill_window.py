"""Fill a Photo Template (the user's approved mock-up): the template big, in Photos' photo area like Edit, its photo
spots numbered; the photos below to choose from. Drag inside a spot to move its photo, scroll to zoom it; drag a
photo from below onto a spot, or a spot's photo onto another spot to swap them (or ⇄ Swap photos). Save card makes
"<template> - MM-DD-YYYY.jpg" in the Project Life folder (template_fill.save_card)."""

from __future__ import annotations

import copy
import os

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background

from . import layouts, template_fill
from .template_fill import Placement

PREVIEW = 1400  # the photos and the template are shown from copies this big
BLUE = QColor("#4c8dff")
MIME = "application/x-media-manager-photo"


def to_qimage(image) -> QImage:  # type: ignore[no-untyped-def]
    from photo_manager.ui.grid import pil_to_qimage

    return pil_to_qimage(image)


class Canvas(QWidget):
    """The template with its spots, the photos drawn in them."""

    def __init__(self, view: FillView):
        super().__init__(view)
        self.view = view
        self.setAcceptDrops(True)
        self.setMinimumSize(300, 300)
        self.selected = 0
        self._press: tuple[int, QPointF, Placement | None] | None = None

    # ------------------------------------------------------------ where things are
    def page_rect(self) -> QRectF:
        image = self.view.template_image
        if image.isNull():
            return QRectF()
        area = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        scale = min(area.width() / image.width(), area.height() / image.height())
        w, h = image.width() * scale, image.height() * scale
        return QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)

    def spot_rect(self, n: int) -> QRectF:
        page, spot = self.page_rect(), self.view.spots[n]
        return QRectF(page.left() + spot.x * page.width(), page.top() + spot.y * page.height(),
                      spot.w * page.width(), spot.h * page.height())

    def spot_at(self, pos: QPointF) -> int:
        return next((n for n in range(len(self.view.spots)) if self.spot_rect(n).contains(pos)), -1)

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
        p.drawImage(page, self.view.template_image)
        badge = QFont(self.font())
        badge.setBold(True)
        for n, place in enumerate(self.view.places):
            r = self.spot_rect(n)
            photo = self.view.photo_image(place.path) if place else None
            if photo is not None and not photo.isNull():
                x0, y0, x1, y1 = template_fill.crop_box((photo.width(), photo.height()), (r.width(), r.height()),
                                                        place)
                p.drawImage(r, photo, QRectF(x0, y0, x1 - x0, y1 - y0))
            else:
                p.fillRect(r, QColor(255, 255, 255, 60))
                p.setPen(QPen(QColor("#f0a04b"), 1.5, Qt.PenStyle.DashLine))
                p.drawRect(r)
                p.setPen(QColor("#f0a04b"))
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
        p.end()

    # ------------------------------------------------------------ the mouse
    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self.spot_at(event.position())
        if n < 0 or event.button() != Qt.MouseButton.LeftButton:
            return
        self.selected = n
        place = self.view.places[n]
        self._press = (n, event.position(), copy.copy(place) if place else None)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._press is None:
            return
        n, start, before = self._press
        place = self.view.places[n]
        photo = self.view.photo_image(place.path) if place else None
        if place is None or before is None or photo is None:
            return
        place.cx, place.cy = before.cx, before.cy
        r = self.spot_rect(n)
        d = event.position() - start
        template_fill.moved(place, (photo.width(), photo.height()), (r.width(), r.height()), d.x(), d.y())
        self.setCursor(Qt.CursorShape.ClosedHandCursor if self.spot_at(event.position()) in (n, -1)
                       else Qt.CursorShape.DragMoveCursor)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.unsetCursor()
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

    # ------------------------------------------------------------ photos dropped from the strip
    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(MIME) and self.spot_at(event.position()) >= 0:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self.spot_at(event.position())
        if n < 0 or not event.mimeData().hasFormat(MIME):
            return
        path = bytes(event.mimeData().data(MIME)).decode("utf-8")
        self.view.put(path, n)
        event.acceptProposedAction()


class PhotoStrip(QListWidget):
    """The photos to choose from; dragged onto a spot (or double-clicked: into the selected spot)."""

    def __init__(self) -> None:
        super().__init__()
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setIconSize(QSize(96, 72))
        self.setFixedHeight(100)
        self.setMovement(QListView.Movement.Static)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def mimeData(self, items) -> QMimeData:  # type: ignore[no-untyped-def]  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(MIME, items[0].data(Qt.ItemDataRole.UserRole).encode("utf-8"))
        return data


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
        self._photos: dict[str, QImage] = {}
        self._thumbs: dict[str, QPixmap] = {}
        self._loading: set[str] = set()
        self.save_note = lambda: ""  # where it goes ("Saves … in Project Life at 600 DPI · …"), set by FillMode

        self.title = QLabel("")
        font = self.title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() + 1)
        self.title.setFont(font)
        self.swap_btn = QPushButton("⇄  Swap photos")
        self.swap_btn.setToolTip("Swap the selected spot's photo with the next spot's")
        self.swap_btn.clicked.connect(self.swap_selected)
        self.affinity_btn = QPushButton("Open in Affinity")
        self.affinity_btn.setToolTip("Open the template itself in its program")
        self.affinity_btn.clicked.connect(self.open_template)
        for b in (self.swap_btn, self.affinity_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.swap_btn)
        top.addWidget(self.affinity_btn)

        self.canvas = Canvas(self)
        self.choose = QLabel("Photos to choose from:")
        self.choose.setStyleSheet("color: palette(placeholder-text);")
        self.strip = PhotoStrip()
        self.strip.itemDoubleClicked.connect(
            lambda item: self.put(item.data(Qt.ItemDataRole.UserRole), self.canvas.selected))
        self.hint = QLabel("Drag inside a spot to move the photo · scroll to zoom it · drag a photo from below onto a "
                           "spot, or onto another spot to swap")
        self.hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")

        self.note = QLabel("")
        self.note.setStyleSheet("color: palette(placeholder-text);")
        self.note.setWordWrap(True)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self.finished.emit("cancel"))
        self.save_btn = QPushButton("Save card")
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet("QPushButton { background: #3b6fc4; color: white; font-weight: bold;"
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
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.hint)
        layout.addWidget(self.choose)
        layout.addWidget(self.strip)
        layout.addLayout(bottom)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ------------------------------------------------------------ loading
    def load(self, template: layouts.Template, chosen: list[str], candidates: list[str]) -> None:
        """The template, the chosen photos placed in its spots (by shape), the photos to choose from."""
        self.template = template
        self.spots = list(template.spots or [])
        self.template_image = to_qimage(layouts.template_image(template.path, PREVIEW) or
                                        template_fill.template_picture(template.path))
        self.title.setText(template.name)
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
        def make():  # type: ignore[no-untyped-def]
            from photo_manager.core.thumbs import thumbnail

            return thumbnail(path, 192)

        def done(image, _error) -> None:  # type: ignore[no-untyped-def]
            if image is not None:
                self._thumbs[path] = QPixmap.fromImage(to_qimage(image))
                self._badges()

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
        self.canvas.update()
        empty = sum(1 for place in self.places if place is None)
        self.note.setText(self.save_note() + (f"  ·  {empty} spot{'' if empty == 1 else 's'} still empty" if empty
                                            else ""))

    def open_template(self) -> None:
        if self.template is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.template.path))

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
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
        self.photos.stack.addWidget(self.view)
        self.view.finished.connect(self._finished)
        self.active = False

    def chosen_photos(self) -> list[str]:
        from photo_manager.core.media import kind

        return [p for p in self.photos.grid.selected_paths() if kind(p) == "image"][:12]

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
        self.view.save_note = lambda: (f"Saves “{template_fill.card_name(template.path, self._taken())}” in "
                                       f"{folder} at 600 DPI · its date and label from photo 1")
        self.view.changed()
        self.photos.stack.setCurrentWidget(self.view)
        self.active = True
        QTimer.singleShot(0, self.view.setFocus)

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
        template = self.view.template
        spots, places = list(self.view.spots), [copy.copy(p) for p in self.view.places]
        folder, taken, label, et = media.print_folder, self._taken(), self._label(), self.photos.et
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
            photos.status.setText(f"Saved {os.path.basename(dest)} in {os.path.basename(folder)}.")
            panel = getattr(self.shell, "layouts", None)
            if panel is not None:
                panel.refresh(force=True)

        self.photos.bg.run(lambda: template_fill.save_card(template.path, spots, places, folder, taken, label, et),
                           done)
