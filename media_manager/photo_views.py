"""Photos' label views (the user's approved mock-up): a label saved as its own Folders-list entry, e.g. "Mini album"
= the Red photos in Project Life. Clicking it shows only those photos, grouped and sorted its own way, with its own
Filter; the folder's own view (its Filter, grouping and sort) is left as it was and comes back when you leave.

A view: {"id", "name", "folder", "label", "group", "sort"} in MediaSettings.photo_views.
"""

from __future__ import annotations

import copy
import os
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import day_plan
from .december_daily import DayStrip, is_december_daily

LABELS = ["Red", "Yellow", "Green", "Blue", "Purple"]
KEY = "view:"


def _same(a: str, b: str) -> bool:
    return bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


class PhotoViews:
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        self.shell = shell
        self.photos = shell.photos
        self.media = shell.media
        self.active: dict | None = None
        self._main: dict = {}  # the folder's own Filter and sort, while a view is shown
        photos = self.photos
        photos.view_passes = None  # bars' search filter asks this too
        photos.save_label_view = self.new
        open_folder, set_group = photos.open_folder, photos.set_group

        def opening(folder: str) -> None:
            if self.active and not _same(folder, self.active["folder"]):
                self.leave()  # somewhere else: the view ends
            open_folder(folder)
            if self.active:
                self._apply_group()

        def grouping(key: str) -> None:
            if not self.active:
                set_group(key)
                return
            self.active["group"] = key
            self.media.save()
            if (key == "folder") != (photos.model.group_by == "folder"):  # subfolders' files in or out
                photos.open_folder(self.active["folder"])
            else:
                self._apply_group()

        photos.open_folder, photos.set_group = opening, grouping
        self.strip = DayStrip(photos, self.media)  # December Daily
        photos.day_strip = self.strip  # (the Layouts and Templates tabs read the day from it)
        photos.sort_combo.currentIndexChanged.connect(self._sorted)

    # -------------------------------------------------------------- the Folders list
    def entries(self) -> list[tuple[str, str, str]]:
        return [(KEY + v["id"], v["name"], f"The {v['label']} photos in {v['folder']}")
                for v in self.media.photo_views]

    def find(self, key: str) -> dict | None:
        return next((v for v in self.media.photo_views if KEY + v["id"] == key), None)

    # -------------------------------------------------------------- showing one
    def show(self, view: dict) -> None:
        photos = self.photos
        if not os.path.isdir(view["folder"]):
            photos.status.setText(f"Folder not found: {view['folder']}")
            return
        if self.active is None:
            self._main = {"filters": copy.deepcopy(photos.filters), "sort": photos.settings.sort_by}
        self.active = view
        photos.filters = {"types": set(), "labels": set(), "needs_rename": False, "no_keywords": False,
                          "printed": False, "not_printed": False, "missing": False}  # its own Filter
        label = view["label"]
        if is_december_daily(view.get("name", "")):  # every day of December, by day (approved mock-up)
            photos.model.every_day = 12
            view["group"] = "day"
            self.strip.page = view.get("page") or day_plan.DEFAULT_PAGE
        else:
            photos.model.every_day = None
        photos.view_passes = lambda item: bool(item.meta and item.meta.label == label)
        self._show_sort(view.get("sort") or self._main["sort"])
        photos.open_folder(view["folder"])
        photos.apply_filter()

    def leave(self) -> None:
        if self.active is None:
            return
        photos = self.photos
        self.active = None
        photos.model.every_day = None
        photos.view_passes = None
        photos.filters = self._main.get("filters", photos.filters)
        self._show_sort(self._main.get("sort", photos.settings.sort_by))
        folder = photos.model.folder
        key = photos.settings.folder_groups.get(os.path.normcase(folder or ""), photos.settings.group_by)
        photos._show_group(key)
        photos.apply_filter()

    def _show_sort(self, key: str) -> None:
        photos = self.photos
        combo = photos.sort_combo
        combo.blockSignals(True)
        combo.setCurrentIndex(max(0, combo.findData(key)))
        combo.blockSignals(False)
        photos.model.sort_by = key

    def _sorted(self) -> None:
        """The Sort box changed (Photo Manager has sorted already): in a view it's the view's own sort."""
        if self.active is None:
            return
        self.active["sort"] = self.photos.sort_combo.currentData()
        self.photos.settings.sort_by = self._main.get("sort", self.photos.settings.sort_by)  # the folder's stays
        self.media.save()

    def _apply_group(self) -> None:
        photos = self.photos
        photos._show_group(self.active.get("group") or photos.model.group_by)
        photos.regroup()

    # -------------------------------------------------------------- making, changing, removing
    def new(self) -> None:
        folder = self.photos.model.folder or self.media.print_folder
        view = {"id": uuid.uuid4().hex[:8], "name": "", "folder": folder, "label": "Red",
                "group": self.photos.model.group_by, "sort": self.photos.settings.sort_by}
        if self.edit(view, "Save a label view"):
            self.media.photo_views.append(view)
            self.media.save()
            self.shell.fill()
            item = self.shell._item("photos", KEY + view["id"])
            if item is not None:
                self.shell.list.setCurrentItem(item)
                self.shell._clicked(item)

    def edit(self, view: dict, title: str = "Edit the label view") -> bool:
        dialog = QDialog(self.photos)
        dialog.setWindowTitle(title)
        form = QFormLayout(dialog)
        name = QLineEdit(view["name"] or f"{view['label']} photos")
        form.addRow("Name", name)
        swatches = QWidget()
        row = QHBoxLayout(swatches)
        row.setContentsMargins(0, 0, 0, 0)
        group = QButtonGroup(dialog)
        from photo_manager.ui.grid import LABEL_COLORS

        for label in LABELS:
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(24, 20)
            b.setToolTip(label)
            b.setStyleSheet(f"QPushButton {{ background: {LABEL_COLORS[label].name()}; border-radius: 4px;"
                            " border: 2px solid transparent; }"
                            " QPushButton:checked { border: 3px solid palette(text); }")
            b.setChecked(label == view["label"])
            group.addButton(b)
            b.setProperty("label", label)
            row.addWidget(b)
        row.addStretch(1)
        form.addRow("Label", swatches)
        where = QLabel(view["folder"])
        where.setWordWrap(True)
        form.addRow("Look in", where)
        # December Daily: the album's page size (it changes each year; pages for 6 × 4 are built in)
        page = QComboBox()
        for size in day_plan.PAGE_SIZES:
            page.addItem(f"{day_plan.shown(size)} in", size)
        page.setCurrentIndex(max(0, page.findData(view.get("page") or day_plan.DEFAULT_PAGE)))
        page_note = QLabel("Set it each year; pages for 6 × 4 are built in.")
        page_note.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        page_box = QWidget()
        page_col = QVBoxLayout(page_box)
        page_col.setContentsMargins(0, 0, 0, 0)
        page_col.addWidget(page, 0, Qt.AlignmentFlag.AlignLeft)
        page_col.addWidget(page_note)
        form.addRow("Album page", page_box)

        def daily(text: str) -> None:
            form.setRowVisible(page_box, is_december_daily(text))

        name.textChanged.connect(daily)
        daily(name.text())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        checked = group.checkedButton()
        view["label"] = checked.property("label") if checked else view["label"]
        view["name"] = name.text().strip() or f"{view['label']} photos"
        if is_december_daily(view["name"]):
            view["page"] = page.currentData()
        return True

    def change(self, key: str) -> None:
        view = self.find(key)
        if view and self.edit(view):
            self.media.save()
            self.shell.fill()
            if self.active is view:
                self.show(view)

    def remove(self, key: str) -> None:
        view = self.find(key)
        if view is None:
            return
        if self.active is view:
            self.leave()
        self.media.photo_views.remove(view)
        self.media.save()
        self.shell.fill()
