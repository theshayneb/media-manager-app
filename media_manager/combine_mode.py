"""Photos › Combine (the user's approved mock-up, option A): the combined photo in Photos' photo area (like Edit),
its choices in a panel in the Folders panel's place. Combine saves it as a new photo and opens it in Edit."""

from __future__ import annotations

import os

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background

from . import combine
from .card_tools import CHECKED
from .photo_edit import can_edit

LAYOUT_NAMES = {"side": "Side by side", "stacked": "Stacked", "grid": "Grid"}
COLOURS = {"White": (255, 255, 255), "Black": (0, 0, 0)}


class SelectionOrder:
    """The order photos were selected in (Combine puts them together in that order)."""

    def __init__(self, grid) -> None:  # type: ignore[no-untyped-def]
        self.grid = grid
        self.order: list[str] = []
        grid.selectionModel().selectionChanged.connect(lambda *_: self._changed())

    def _changed(self) -> None:
        now = self.grid.selected_paths()
        chosen = set(now)
        self.order = [p for p in self.order if p in chosen] + [p for p in now if p not in self.order]

    def paths(self) -> list[str]:
        now = self.grid.selected_paths()
        chosen = set(now)
        kept = [p for p in self.order if p in chosen]
        return kept + [p for p in now if p not in kept]


def combinable(paths: list[str]) -> bool:
    return 2 <= len(paths) <= combine.MAX_PHOTOS and all(can_edit(p) for p in paths)


class CombinePanel(QWidget):
    changed = Signal()
    done = Signal(bool)  # True = Combine, False = Cancel

    def __init__(self) -> None:
        super().__init__()
        self.colour = (255, 255, 255)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 10, 10, 10)
        self.title = QLabel()
        v.addWidget(self.title)
        v.addWidget(QLabel("<b>Layout</b>"))
        row = QHBoxLayout()
        self.layouts = QButtonGroup(self)
        for key, name in LAYOUT_NAMES.items():
            b = QPushButton(name)
            b.setCheckable(True)
            b.setStyleSheet(CHECKED)
            b.setProperty("key", key)
            self.layouts.addButton(b)
            row.addWidget(b)
        self.layouts.buttons()[0].setChecked(True)
        self.layouts.buttonClicked.connect(lambda _b: self.changed.emit())
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(QLabel("<b>Order</b>  (as you selected them)"))
        self.order = QListWidget()
        self.order.setFixedHeight(86)
        v.addWidget(self.order)
        row = QHBoxLayout()
        for text, tip, step in (("↑", "Earlier", -1), ("↓", "Later", 1)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, s=step: self._shift(s))
            row.addWidget(b)
        swap = QPushButton("⇄ Swap")
        swap.setToolTip("The other way round")
        swap.clicked.connect(self._swap)
        row.addWidget(swap)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(QLabel("<b>Gap</b>"))
        row = QHBoxLayout()
        self.gap = QSlider(Qt.Orientation.Horizontal)
        self.gap.setRange(0, 200)
        self.gap.setValue(combine.GAP)
        self.gap_label = QLabel(f"{combine.GAP} px")
        self.gap_label.setMinimumWidth(48)
        self.gap.valueChanged.connect(lambda n: (self.gap_label.setText(f"{n} px"), self.changed.emit()))
        row.addWidget(self.gap, 1)
        row.addWidget(self.gap_label)
        v.addLayout(row)
        row = QHBoxLayout()
        self.colours = QButtonGroup(self)
        for name in (*COLOURS, "Pick…"):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setStyleSheet(CHECKED)
            self.colours.addButton(b)
            row.addWidget(b)
        self.colours.buttons()[0].setChecked(True)
        self.colours.buttonClicked.connect(self._colour)
        row.addStretch(1)
        v.addLayout(row)
        note = QLabel("Same height, nothing cut off. Then edit it like any photo (Curves, Crop, Print size…). "
                      "Saved as a new photo beside the first one; the originals stay.")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        v.addWidget(note)
        v.addStretch(1)
        row = QHBoxLayout()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(lambda: self.done.emit(False))
        self.ok = QPushButton("Combine")
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda: self.done.emit(True))
        row.addWidget(cancel)
        row.addWidget(self.ok)
        v.addLayout(row)
        self.setMinimumWidth(300)

    def load(self, paths: list[str]) -> None:
        self.title.setText(f"<span style='font-size:14px'><b>Combine {len(paths)} photos</b></span>")
        self.order.clear()
        for p in paths:
            self.order.addItem(os.path.basename(p))
            self.order.item(self.order.count() - 1).setData(Qt.ItemDataRole.UserRole, p)
        self._number()
        grid = self.layouts.buttons()[2]
        grid.setEnabled(len(paths) > 2)
        if not grid.isEnabled() and grid.isChecked():
            self.layouts.buttons()[0].setChecked(True)

    def _number(self) -> None:
        for r in range(self.order.count()):
            item = self.order.item(r)
            item.setText(f"{r + 1}  {os.path.basename(item.data(Qt.ItemDataRole.UserRole))}")

    def paths(self) -> list[str]:
        return [self.order.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.order.count())]

    def _shift(self, step: int) -> None:
        row = self.order.currentRow()
        if row < 0 or not 0 <= row + step < self.order.count():
            return
        item = self.order.takeItem(row)
        self.order.insertItem(row + step, item)
        self.order.setCurrentRow(row + step)
        self._number()
        self.changed.emit()

    def _swap(self) -> None:
        paths = self.paths()[::-1]
        current = self.order.currentRow()
        self.load(paths)
        if current >= 0:
            self.order.setCurrentRow(len(paths) - 1 - current, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.changed.emit()

    def _colour(self, button) -> None:  # type: ignore[no-untyped-def]
        name = button.text()
        if name in COLOURS:
            self.colour = COLOURS[name]
        else:
            picked = QColorDialog.getColor(QColor(*self.colour), self, "Gap colour")
            if picked.isValid():
                self.colour = (picked.red(), picked.green(), picked.blue())
                button.setText("Pick…")
                button.setToolTip(picked.name())
        self.changed.emit()

    def choice(self) -> combine.Combine:
        key = self.layouts.checkedButton().property("key") if self.layouts.checkedButton() else "side"
        return combine.Combine(key, self.gap.value(), self.colour)


class CombineView(QWidget):
    """The combined photo, as it will be (made small to show quickly)."""

    def __init__(self) -> None:
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.picture.setStyleSheet("background: #1d1e22;")
        v.addWidget(self.picture, 1)
        self.info = QLabel("")
        self.info.setStyleSheet("color: palette(placeholder-text);")
        v.addWidget(self.info)
        self.image = QImage()

    def show_image(self, image: QImage) -> None:
        self.image = image
        self._fit()

    def _fit(self) -> None:
        if self.image.isNull():
            self.picture.setPixmap(QPixmap())
            return
        ratio = self.picture.devicePixelRatioF()
        pix = QPixmap.fromImage(self.image.scaled(self.picture.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        pix.setDevicePixelRatio(ratio)
        self.picture.setPixmap(pix)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        self._fit()


def to_qimage(im) -> QImage:  # type: ignore[no-untyped-def]
    data = im.convert("RGB").tobytes()
    return QImage(data, im.width, im.height, im.width * 3, QImage.Format.Format_RGB888).copy()


class CombineMode:
    """Combine as a page of Photos' stack: in with 2–4 selected photos, out to the grid (or on into Edit)."""

    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        self.shell, self.photos = shell, shell.photos
        self.view = CombineView()
        self.panel = CombinePanel()
        self.photos.stack.addWidget(self.view)
        self.dock = shell._dock("Combine", "media-combine", self.panel)
        self.dock.hide()
        self.order = SelectionOrder(self.photos.grid)
        self.bg = Background(1)
        self.active = False
        self._gen = 0
        self.soon = QTimer(self.view)  # (goes with the window)
        self.soon.setSingleShot(True)
        self.soon.setInterval(120)
        self.soon.timeout.connect(self._preview)
        self.panel.changed.connect(self.soon.start)
        self.panel.done.connect(self._done)
        self.escape = QShortcut(QKeySequence("Escape"), self.view)
        self.escape.activated.connect(lambda: self._done(False))

    def selected(self) -> list[str]:
        return self.order.paths()

    def start(self, paths: list[str] | None = None) -> None:
        paths = paths if paths is not None else self.selected()
        if not combinable(paths):
            QMessageBox.information(self.photos, "Combine",
                                    f"Select 2 to {combine.MAX_PHOTOS} photos (JPG, PNG or HEIC) to combine, in the "
                                    "order you want them.")
            return
        edit = getattr(self.shell, "edit", None)
        if edit is not None and edit.active and not edit.leave_asking():
            return
        shell = self.shell
        self.panel.load(paths)
        self.view.show_image(QImage())
        self.view.info.setText("Putting them together…")
        shell._remember_widths()
        area = shell.dockWidgetArea(shell.folders_dock)
        shell.addDockWidget(area, self.dock)
        shell.folders_dock.hide()
        self.dock.show()
        self.photos.stack.setCurrentWidget(self.view)
        self.active = True
        self._preview()
        QTimer.singleShot(0, lambda: shell.resizeDocks([self.dock], [self.panel.minimumWidth() + 20],
                                                       Qt.Orientation.Horizontal))
        self.view.setFocus()

    def _preview(self) -> None:
        if not self.active:
            return
        self._gen += 1
        gen, paths, how = self._gen, self.panel.paths(), self.panel.choice()

        def done(image, error) -> None:  # type: ignore[no-untyped-def]
            if gen != self._gen or not self.active:
                return
            if error:
                self.view.info.setText(f"Couldn't put them together: {error}")
                return
            self.view.show_image(image)
            self.view.info.setText(f"{len(paths)} photos combined · saved as a new photo; the originals stay")

        self.bg.run(lambda: to_qimage(combine.preview(paths, how)), done)

    def _done(self, ok: bool) -> None:
        if not self.active:
            return
        if not ok:
            self.leave()
            return
        paths, how = self.panel.paths(), self.panel.choice()
        self.panel.ok.setEnabled(False)
        self.view.info.setText("Saving the combined photo…")

        def saved(dest, error) -> None:  # type: ignore[no-untyped-def]
            self.panel.ok.setEnabled(True)
            if error:
                QMessageBox.warning(self.photos, "Combine", f"Couldn't save the combined photo:\n{error}")
                return
            self.leave(back_to_grid=False)
            self.photos.sync_folder()  # (the new photo shows in the grid)
            edit = getattr(self.shell, "edit", None)
            if edit is not None:
                edit.enter(dest)

        self.bg.run(lambda: combine.save(paths, how), saved)

    def leave(self, back_to_grid: bool = True) -> None:
        self.active = False
        self._gen += 1
        self.dock.hide()
        if back_to_grid:
            self.shell.folders_dock.show()
            self.photos.stack.setCurrentWidget(self.photos.grid)
            self.photos.grid.setFocus()
            QTimer.singleShot(0, self.shell._restore_widths)

    def stop(self) -> None:
        self.bg.pool.clear()
        self.bg.shutdown(2000)
