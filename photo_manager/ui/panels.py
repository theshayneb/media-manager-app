"""Sidebar panels: preview/info, color label, date taken, date from filename,
rename, and keyword buttons."""

from __future__ import annotations

import os
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSizePolicy, QToolButton, QToolTip,
    QVBoxLayout, QWidget,
)

from ..core import dates
from ..core.media import metadata_writable
from ..core.metadata import LABELS, date_args, flag_args, has_flag, keyword_args, label_args
from ..core.templates import match_any
from .flowlayout import FlowLayout
from .grid import LABEL_COLORS, Item

if TYPE_CHECKING:
    from ..core.settings import Settings

PREVIEW_ROWS = 300


class Controller(Protocol):
    settings: "Settings"
    exiftool_ok: bool

    def write_metadata(self, jobs: list[tuple[str, list[str]]], what: str) -> None: ...
    def rename_files(self, plan: dict[str, str]) -> None: ...
    def rename_pattern_changed(self) -> None: ...
    def edit_label_hotkeys(self) -> None: ...
    def edit_templates(self) -> None: ...


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("hint", True)
    return label


def _hide_when_empty(label: QLabel) -> QLabel:
    """Media Manager (the user's request): an empty line takes no room in the Details panel."""
    set_text = label.setText

    def shown(text: str) -> None:
        set_text(text)
        label.setVisible(bool(text))

    label.setText = shown  # type: ignore[method-assign]
    label.setVisible(bool(label.text()))
    return label


def _muted(text: str = "") -> QLabel:
    """Media Manager (cards, the user's approved mock-up): a grey label on a card's left or a result line."""
    label = QLabel(text)
    label.setProperty("hint", True)
    return label


def _form() -> QGridLayout:
    """Media Manager (cards): labels on the left, the boxes on the right."""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(6)
    grid.setColumnStretch(1, 1)
    return grid


def _row(*widgets: QWidget | None, stretch: int = 0) -> QHBoxLayout:
    """A row of widgets (None = a stretch); the widget at index `stretch` takes the room."""
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    for n, widget in enumerate(widgets):
        if widget is None:
            row.addStretch(1)
        else:
            row.addWidget(widget, 1 if n == stretch else 0)
    return row


def _few(lines: list[str], total: int, shown: int = 3) -> str:
    """A short list for several files: the first few, then "and N more"."""
    text = "\n".join(lines[:shown])
    return text + (f"\nand {total - shown} more" if total > shown else "")


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _writable(items: list[Item]) -> list[Item]:
    return [i for i in items if metadata_writable(i.path)]


# --------------------------------------------------------------------------
# Preview / info
# --------------------------------------------------------------------------

class InfoPanel(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(150)
        self.preview.setFrameShape(QFrame.Shape.StyledPanel)
        self.name = QLabel()
        self.name.setWordWrap(True)
        self.name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details = _hint("")
        _hide_when_empty(self.name)
        _hide_when_empty(self.details)
        layout.addWidget(self.preview)
        layout.addWidget(self.name)
        layout.addWidget(self.details)

    def refresh(self, items: list[Item]) -> None:
        fmt = self.ctl.settings.display_format
        if not items:
            self.preview.clear()
            self.preview.setText("Nothing selected")
            self.name.setText("")
            self.details.setText("")
            return
        if len(items) > 1:
            self.preview.clear()
            self.preview.setText(f"{len(items)} files selected")
            self.name.setText("")
            self.details.setText(f"{sum(i.size for i in items) / 1_048_576:.1f} MB total")
            return
        item = items[0]
        if item.thumb is not None:
            self.preview.setPixmap(item.thumb.scaled(
                240, 150, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        else:
            self.preview.setText("No preview")
        self.name.setText(f"<b>{item.name}</b>")
        lines = []
        meta = item.meta
        if meta and meta.image_size:
            lines.append(meta.image_size)
        lines.append(f"{item.size / 1_048_576:.2f} MB")
        if meta and meta.file_created:
            lines.append(f"Windows created: {dates.format_display(meta.file_created, fmt)}")
        modified = _from_timestamp(item.mtime)  # (Media Manager, Bug 45)
        if modified is not None:
            lines.append(f"Modified: {dates.format_display(modified, fmt)}")
        self.details.setText("\n".join(lines))


# --------------------------------------------------------------------------
# Color labels
# --------------------------------------------------------------------------

class LabelPanel(QWidget):
    """Color label (one per photo) plus Star and Bookmark on/off flags."""

    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.items: list[Item] = []
        layout = QVBoxLayout(self)
        row = QHBoxLayout()  # everything on one row: colors, ★, 🔖, None, hotkeys
        row.setSpacing(3)
        self.buttons: dict[str, QPushButton] = {}
        for label in LABELS:
            btn = QPushButton()
            btn.setFixedSize(20, 18)
            btn.setProperty("swatch", True)  # Media Manager: not given the panel's button padding
            btn.setCheckable(True)
            color = LABEL_COLORS[label].name()
            btn.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 2px solid transparent; border-radius: 4px; }}"
                f"QPushButton:checked {{ border: 3px solid palette(text); }}")
            btn.clicked.connect(lambda _=False, name=label: self.apply(name))
            row.addWidget(btn)
            self.buttons[label] = btn
        row.addSpacing(3)
        self.flag_buttons: dict[str, QPushButton] = {}
        for flag, text in (("Star", "⭐"), ("Bookmark", "🔖")):
            btn = QPushButton(text)
            btn.setFixedSize(24, 22)  # icon only, like the color squares; the name is in the tooltip
            btn.setCheckable(True)
            btn.setProperty("flag", True)
            btn.clicked.connect(lambda _=False, f=flag: self.toggle_flag(f))
            row.addWidget(btn)
            self.flag_buttons[flag] = btn
        self.clear = QPushButton("⊘")  # None: icon only; the name is in the tooltip
        self.clear.setFixedSize(24, 22)
        self.clear.setProperty("flag", True)
        self.clear.clicked.connect(self.clear_all)
        row.addWidget(self.clear)
        row.addStretch(1)
        hotkeys = QToolButton()
        hotkeys.setText("⌨")
        hotkeys.setToolTip("Label hotkeys…")
        hotkeys.setAutoRaise(True)
        hotkeys.setFixedSize(22, 22)
        hotkeys.clicked.connect(ctl.edit_label_hotkeys)
        row.addWidget(hotkeys)
        layout.addLayout(row)
        self.update_tooltips()

    def update_tooltips(self) -> None:
        keys = self.ctl.settings.label_hotkeys

        def tip(name: str, text: str) -> str:
            return f"{text}  ({keys[name]})" if keys.get(name) else text

        for label, btn in self.buttons.items():
            btn.setToolTip(tip(label, label))
        self.clear.setToolTip(tip("None", "None: remove all labels (color, star and bookmark)"))
        self.flag_buttons["Star"].setToolTip(tip("Star", "Star (saved as a 5-star rating)"))
        self.flag_buttons["Bookmark"].setToolTip(tip("Bookmark", "Bookmark"))

    def refresh(self, items: list[Item]) -> None:
        self.items = items
        labels = {i.meta.label for i in items if i.meta}
        for label, btn in self.buttons.items():
            btn.setChecked(labels == {label})
        for flag, btn in self.flag_buttons.items():
            btn.setChecked(bool(items) and all(has_flag(i.meta, flag) for i in items))
        self.setEnabled(self.ctl.exiftool_ok and bool(_writable(items)))

    def apply(self, label: str) -> None:
        targets = _writable(self.items)
        if not targets:
            return
        # Clicking the label every selected photo already has clears it.
        if label and all(i.meta and i.meta.label == label for i in targets):
            label = ""
        self.ctl.write_metadata([(i.path, label_args(label)) for i in targets],
                                f"label {label or 'cleared'}")

    def clear_all(self) -> None:
        """None: remove the color label, the Star and the Bookmark."""
        targets = _writable(self.items)
        if not targets:
            return
        args = label_args("") + flag_args("Star", False)[1:] + flag_args("Bookmark", False)[1:]
        self.ctl.write_metadata([(i.path, args) for i in targets], "labels cleared")

    def toggle_flag(self, flag: str) -> None:
        targets = _writable(self.items)
        if not targets:
            self.refresh(self.items)
            return
        # Everyone has it -> remove from all; otherwise add to all.
        on = not all(has_flag(i.meta, flag) for i in targets)
        self.ctl.write_metadata([(i.path, flag_args(flag, on)) for i in targets],
                                f"{flag.lower()} {'added' if on else 'removed'}")


# --------------------------------------------------------------------------
# Date taken (typed, or from filename)
# --------------------------------------------------------------------------

class DatePanel(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.items: list[Item] = []
        layout = QVBoxLayout(self)
        # Media Manager (cards, the user's approved mock-up): labels on the left; a result line, not a table.
        form = _form()

        self.edit = QLineEdit()
        self.edit.setPlaceholderText("e.g. 6/14/24 6:32 pm")
        self.edit.setToolTip("Type a date and time, then press Enter or Set")
        self.edit.textChanged.connect(self._update_parsed)
        self.edit.returnPressed.connect(self.apply_typed)
        self.apply_btn = QPushButton("Set")
        self.apply_btn.setProperty("primary", True)  # Media Manager: blue, like Rename (the user's request)
        self.apply_btn.clicked.connect(self.apply_typed)
        form.addWidget(_muted("Date"), 0, 0)
        form.addLayout(_row(self.edit, self.apply_btn), 0, 1)
        self.current = _muted()  # the date it has now, in words, and where it came from
        self.current.setWordWrap(True)
        self.current.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addWidget(self.current, 1, 1)
        self.current.hide()  # Media Manager 0.7.130: not shown (the user's request; its words kept for the summary)
        self.parsed = _hide_when_empty(_hint(""))
        form.addWidget(self.parsed, 2, 1)

        # The Windows Created and Modified dates are always set to the same date (the user's request: the
        # "Also set Windows dates" checkbox is gone).

        self.template_combo = QComboBox()
        self.template_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.template_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.template_combo.setMinimumContentsLength(3)  # Media Manager: the row never widens the panel
        self.template_combo.setToolTip("Which filename template to read the date with (Auto tries every one)")
        self.template_combo.currentIndexChanged.connect(lambda _i: self._update_filename_preview())
        edit_templates = QToolButton()
        edit_templates.setText("Edit…")
        edit_templates.setToolTip("Edit filename templates")
        edit_templates.clicked.connect(ctl.edit_templates)
        form.addWidget(_muted("From name"), 3, 0)
        form.addLayout(_row(self.template_combo, edit_templates), 3, 1)
        self.result = _hide_when_empty(_muted())  # what the name gives: one line, or a few for several files
        self.result.setWordWrap(True)
        form.addWidget(self.result, 4, 1)
        layout.addLayout(form)
        self.filename_btn = QPushButton("Set from name")
        self.filename_btn.setProperty("primary", True)
        self.filename_btn.clicked.connect(self.apply_filename)
        layout.addLayout(_row(None, self.filename_btn))
        self._filename_plan: dict[str, datetime] = {}
        self.rows: list[tuple[str, str]] = []  # (file, new date taken) for the first PREVIEW_ROWS files
        self.reload_templates()

    # -- state --

    def reload_templates(self) -> None:
        current = self.template_combo.currentText()
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        self.template_combo.addItem("Auto")
        for template in self.ctl.settings.templates:
            self.template_combo.addItem(template.name)
        idx = self.template_combo.findText(current)
        self.template_combo.setCurrentIndex(max(0, idx))
        self.template_combo.blockSignals(False)
        self._update_filename_preview()

    def refresh(self, items: list[Item]) -> None:
        self.items = items
        fmt = self.ctl.settings.display_format
        loaded = [i for i in items if i.meta is not None]
        values = {i.meta.date_taken for i in loaded}  # type: ignore[union-attr]
        self.summary = ""  # for the card's heading (Media Manager)
        if not items:
            text = "Select photos to see their date."
        elif len(loaded) < len(items):
            text = "Reading…"
        elif len(values) == 1:
            value = next(iter(values))
            if value is None:
                text, self.summary = "No date taken", "not set"
            else:
                source = loaded[0].meta.date_source  # type: ignore[union-attr]
                text = f"{dates.format_display(value, fmt)}, a {value:%A}  ({source})"
                self.summary = dates.format_display(value, fmt).split(" ")[0]
        else:
            text, self.summary = f"Different dates on {len(items)} files", "different"
        self.current.setText(text)
        if len(items) == 1 and len(values) == 1 and next(iter(values)) is not None:
            self.edit.setText(dates.format_display(next(iter(values)), fmt))
        else:
            self.edit.clear()
        self._update_parsed()
        self._update_filename_preview()
        writable = bool(_writable(items)) and self.ctl.exiftool_ok
        for widget in (self.edit, self.apply_btn, self.filename_btn):
            widget.setEnabled(writable)

    def _update_parsed(self) -> None:
        text = self.edit.text().strip()
        if not text:
            self.parsed.setText("")
            return
        try:
            dates.parse_loose(text)
        except ValueError:
            self.parsed.setText("<span style='color:#e5484d'>Can't read that date</span>")
            return
        self.parsed.setText("")  # Media Manager 0.7.130: only "Can't read that date" shows (the user's request)

    def _templates(self):  # type: ignore[no-untyped-def]
        templates = self.ctl.settings.templates
        idx = self.template_combo.currentIndex()
        return templates if idx <= 0 else templates[idx - 1 : idx]

    def _update_filename_preview(self) -> None:
        self._filename_plan = {}
        templates = self._templates()
        fmt = self.ctl.settings.display_format
        self.rows = []
        for item in self.items:
            found = match_any(templates, item.name)
            if found:
                self._filename_plan[item.path] = found[1]
            if len(self.rows) < PREVIEW_ROWS:
                self.rows.append((item.name, dates.format_display(found[1], fmt) if found else ""))
        if len(self.items) == 1:
            name, new = self.rows[0]
            self.result.setText(f"→ {new}" if new else f"No date found in “{name}”")
        elif self.items:
            self.result.setText(_few([f"{name} → {new or 'no date'}" for name, new in self.rows], len(self.items)))
        else:
            self.result.setText("")
        n = len([p for p in self._filename_plan if metadata_writable(p)])
        self.filename_btn.setText(f"Set from name ({n} file{'s' if n != 1 else ''})" if len(self.items) > 1
                                  else "Set from name")
        self.filename_btn.setEnabled(n > 0 and self.ctl.exiftool_ok)

    # -- actions --

    def _write(self, new_dates: dict[str, datetime], what: str) -> None:
        jobs = [(p, date_args(p, dt, True)) for p, dt in new_dates.items() if metadata_writable(p)]
        if jobs:
            self.ctl.write_metadata(jobs, what)

    def apply_typed(self) -> None:
        try:
            dt = dates.parse_loose(self.edit.text())
        except ValueError:
            self.parsed.setText("<span style='color:#e5484d'>Can't read that date</span>")
            return
        self._write({i.path: dt for i in self.items}, "date taken")

    def apply_filename(self) -> None:
        self._write(dict(self._filename_plan), "date from filename")


# --------------------------------------------------------------------------
# Rename by date
# --------------------------------------------------------------------------

RENAME_SOURCES = {
    "taken": "Date taken",
    "created": "EXIF Create Date",
    "file_created": "Windows Created",
    "file_modified": "Windows Modified",
}
RENAME_SOURCE_TIPS = {
    "taken": "Date taken (EXIF DateTimeOriginal)",
    "created": "EXIF Create Date (when it was digitized)",
    "file_created": "The Windows Created date",
    "file_modified": "The Windows Modified date",
}
PATTERN_HELP = ("<b>Placeholders</b><br>{YYYY} {YY} year · {MM} month · {DD} day<br>"
                "{HH} hour 00–23 · {hh} hour 01–12 with {AMPM}<br>{mm} minute · {ss} second<br>"
                "{name} = the current name")


def _from_timestamp(seconds: float) -> datetime | None:
    """Media Manager (Bug 45): a file's time, or None when Windows can't convert it (before 1970: Errno 22)."""
    try:
        return datetime.fromtimestamp(seconds)
    except (OSError, OverflowError, ValueError):
        return None


def rename_date(item: Item, source: str) -> datetime | None:
    meta = item.meta
    if source == "file_modified":
        modified = _from_timestamp(item.mtime)
        return modified.replace(microsecond=0) if modified is not None else None
    if meta is None:
        return None
    if source == "created":
        return meta.create_date
    if source == "file_created":
        return meta.file_created
    return meta.date_taken


class RenamePanel(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.items: list[Item] = []
        layout = QVBoxLayout(self)
        self.source = QComboBox()
        self.source.setToolTip("Which date to name the files by")
        for key, label in RENAME_SOURCES.items():
            self.source.addItem(label, key)
            self.source.setItemData(self.source.count() - 1, RENAME_SOURCE_TIPS[key], Qt.ItemDataRole.ToolTipRole)
        self.source.setCurrentIndex(max(0, self.source.findData(ctl.settings.rename_source)))
        self.source.currentIndexChanged.connect(self._source_changed)
        self.pattern = QComboBox()
        self.pattern.setEditable(True)
        self.pattern.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.pattern.setToolTip("Pick a saved pattern or type your own. Patterns you use are added to this list.")
        self.pattern.addItems(ctl.settings.rename_presets)
        self.pattern.setCurrentText(ctl.settings.rename_pattern)
        self.pattern.lineEdit().setCursorPosition(0)  # show the start of a long pattern
        self.pattern.editTextChanged.connect(self._changed)
        self.pattern.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pattern.setMinimumContentsLength(10)
        self.pattern.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        help_btn = QToolButton()
        help_btn.setText("?")
        help_btn.setToolTip(PATTERN_HELP)
        help_btn.clicked.connect(lambda: QToolTip.showText(
            help_btn.mapToGlobal(help_btn.rect().bottomLeft()), PATTERN_HELP, help_btn))
        self.help_btn = help_btn
        # Media Manager (cards, the user's approved mock-up): labels on the left, the new name as a line,
        # and a last row with Move to… on the left (put there by the shell) and the blue Rename on the right.
        form = _form()
        form.addWidget(_muted("Use"), 0, 0)
        form.addWidget(self.source, 0, 1)
        form.addWidget(_muted("Pattern"), 1, 0)
        form.addLayout(_row(self.pattern, help_btn), 1, 1)
        self.new_title = _muted("New name")
        form.addWidget(self.new_title, 2, 0, Qt.AlignmentFlag.AlignTop)
        self.new_name = QLabel()
        self.new_name.setWordWrap(True)
        self.new_name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addWidget(self.new_name, 2, 1)
        layout.addLayout(form)
        self.example = _hide_when_empty(_hint(""))
        layout.addWidget(self.example)
        self.rows: list[tuple[str, str]] = []  # (file, new name) for the first PREVIEW_ROWS files
        self.button = QPushButton("Rename")
        self.button.setProperty("primary", True)
        self.button.clicked.connect(self.apply)
        self.foot = _row(None, self.button)
        layout.addSpacing(2)
        layout.addLayout(self.foot)

    def _source_changed(self) -> None:
        self.ctl.settings.rename_source = self.source.currentData()
        self.refresh(self.items)

    def _changed(self, text: str) -> None:
        self.ctl.settings.rename_pattern = text
        self.refresh(self.items)
        self.ctl.rename_pattern_changed()

    def _names(self) -> dict[str, str]:
        pattern = self.pattern.currentText().strip()
        if not pattern:
            return {}
        source = self.source.currentData()
        names = {}
        for item in self.items:
            dt = rename_date(item, source)
            if dt is not None:
                names[item.path] = dates.format_pattern(pattern, dt, os.path.splitext(item.name)[0])
        return names

    def plan(self) -> dict[str, str]:
        from ..core.fileops import plan_renames

        return plan_renames(self._names())

    def preview_rows(self) -> list[tuple[str, str]]:
        return list(self.rows)

    def refresh(self, items: list[Item]) -> None:
        self.items = items
        names = self._names()
        plan = self.plan()
        self.rows = []
        for item in items[:PREVIEW_ROWS]:
            if item.path in plan:
                new = os.path.basename(plan[item.path])
            elif item.path in names:
                new = "already named"
            else:
                new = "no date — skipped"
            self.rows.append((item.name, new))
        if len(items) == 1:
            self.new_name.setText(self.rows[0][1])
        else:
            self.new_name.setText(_few([f"{name} → {new}" for name, new in self.rows], len(items)))
        self.new_name.setToolTip("\n".join(f"{name} → {new}" for name, new in self.rows[:40]))
        self.new_title.setVisible(bool(items))
        self.new_name.setVisible(bool(items))
        skipped = len(items) - len(names)
        self.example.setText(f"{skipped} without that date will be skipped" if skipped and names else
                             ("Selected files don't have that date." if items and not names else ""))
        self.example.setVisible(bool(self.example.text()))
        self.summary = f"{len(items)} file{'s' if len(items) != 1 else ''}" if items else ""
        self.button.setText(f"Rename {len(plan)} file{'s' if len(plan) != 1 else ''}")
        self.button.setEnabled(bool(plan))

    def apply(self) -> None:
        plan = self.plan()
        pattern = self.pattern.currentText().strip()
        if pattern and pattern not in self.ctl.settings.rename_presets:
            self.ctl.settings.rename_presets.append(pattern)
            self.pattern.addItem(pattern)
        if plan:
            self.ctl.rename_files(plan)


# --------------------------------------------------------------------------
# Keyword buttons
# --------------------------------------------------------------------------

class KeywordPanel(QWidget):
    COLUMNS = 2

    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        self.items: list[Item] = []
        layout = QVBoxLayout(self)

        self.add_edit = QLineEdit()
        self.add_edit.setPlaceholderText("Add keywords…")
        self.add_edit.setToolTip("Adds to the selected files and to this set. Separate several with commas.")
        self.add_edit.returnPressed.connect(self._add_typed)
        from .keyword_completer import KeywordCompleter  # Media Manager: keywords suggested while typing

        self.completer = KeywordCompleter(self.add_edit)
        self.add_edit.setCompleter(self.completer)
        layout.addWidget(self.add_edit)

        row = QHBoxLayout()
        self.set_combo = QComboBox()
        self.set_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.set_combo.currentTextChanged.connect(self._set_changed)
        menu_btn = QToolButton()
        menu_btn.setText("⋯")
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(menu_btn)
        menu.addAction("New set…", self._new_set)
        menu.addAction("Edit this set…", self._edit_set)
        menu.addAction("Delete set", self._delete_set)
        menu.addSeparator()
        menu.addAction("Add the selection's keywords to this set", self._adopt_keywords)
        menu.addAction("Sort this set A–Z", self._sort_set)
        menu_btn.setMenu(menu)
        row.addWidget(self.set_combo, 1)
        row.addWidget(menu_btn)
        layout.addLayout(row)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(3)
        for col in range(self.COLUMNS):
            self.grid.setColumnStretch(col, 1)  # equal-width boxes
        layout.addWidget(self.grid_host)

        self.other_title = _hint("Other keywords (click to remove):")
        layout.addWidget(self.other_title)
        self.chips_host = QWidget()
        self.chips = FlowLayout(self.chips_host)
        layout.addWidget(self.chips_host)

        self.buttons: dict[str, QPushButton] = {}
        # Media Manager (0.7.108): set by the shell; right-click a keyword › "Rename “X” everywhere…"
        self.rename_keyword = None
        self._reload_sets()

    # -- sets --

    @property
    def keyword_set(self) -> list[str]:
        return self.ctl.settings.keyword_sets.setdefault(self.ctl.settings.current_keyword_set, [])

    def _reload_sets(self) -> None:
        self.set_combo.blockSignals(True)
        self.set_combo.clear()
        self.set_combo.addItems(list(self.ctl.settings.keyword_sets))
        self.set_combo.setCurrentText(self.ctl.settings.current_keyword_set)
        self.set_combo.blockSignals(False)
        self._build_buttons()

    def _set_changed(self, name: str) -> None:
        if name:
            self.ctl.settings.current_keyword_set = name
            self._build_buttons()

    def _new_set(self) -> None:
        name, ok = QInputDialog.getText(self, "New keyword set", "Name:")
        name = name.strip()
        if ok and name and name not in self.ctl.settings.keyword_sets:
            self.ctl.settings.keyword_sets[name] = []
            self.ctl.settings.current_keyword_set = name
            self._reload_sets()

    def _edit_set(self) -> None:
        from .dialogs import KeywordSetDialog

        old = self.ctl.settings.current_keyword_set
        sets = self.ctl.settings.keyword_sets
        dlg = KeywordSetDialog(old, list(sets.get(old, [])), [k for k in sets if k != old], self)
        if not dlg.exec():
            return
        name, keywords = dlg.result_value()
        self.ctl.settings.keyword_sets = {(name if k == old else k): (keywords if k == old else v)
                                          for k, v in sets.items()}
        self.ctl.settings.current_keyword_set = name
        self._reload_sets()

    def _delete_set(self) -> None:
        sets = self.ctl.settings.keyword_sets
        name = self.ctl.settings.current_keyword_set
        if len(sets) <= 1:
            QMessageBox.information(self, "Keyword sets", "You need at least one set.")
            return
        if QMessageBox.question(self, "Delete set", f"Delete the set “{name}”?\n"
                                "(Keywords already on photos are not touched.)") != QMessageBox.StandardButton.Yes:
            return
        del sets[name]
        self.ctl.settings.current_keyword_set = next(iter(sets))
        self._reload_sets()

    def _adopt_keywords(self) -> None:
        for kw in self._selection_counts():
            self._remember(kw)
        self._build_buttons()

    def _sort_set(self) -> None:
        self.keyword_set.sort(key=str.casefold)
        self._build_buttons()

    def _remember(self, keyword: str) -> str:
        """Add keyword to the current set if new; return its stored spelling."""
        for existing in self.keyword_set:
            if existing.casefold() == keyword.casefold():
                return existing
        self.keyword_set.append(keyword)
        return keyword

    def _forget(self, keyword: str) -> None:
        self.keyword_set[:] = [k for k in self.keyword_set if k != keyword]
        self._build_buttons()

    # -- buttons --

    def _build_buttons(self) -> None:
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        self.buttons = {}
        for n, kw in enumerate(self.keyword_set):
            btn = QPushButton(kw)
            btn.setProperty("keyword", True)
            btn.setToolTip(kw)
            # Same size for every box; long names are clipped rather than widening the column.
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _=False, k=kw: self.toggle(k))
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda _pos, k=kw, b=btn: self._button_menu(k, b))
            self.grid.addWidget(btn, n // self.COLUMNS, n % self.COLUMNS)
            self.buttons[kw.casefold()] = btn
        self.refresh(self.items)

    def _button_menu(self, keyword: str, button: QPushButton) -> None:
        menu = QMenu(self)
        if self.rename_keyword is not None:
            menu.addAction(f"Rename “{keyword}” everywhere…", lambda: self.rename_keyword(keyword))
        menu.addAction(f"Remove “{keyword}” from this set", lambda: self._forget(keyword))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def _chip_menu(self, keyword: str, chip: QPushButton) -> None:
        menu = QMenu(self)
        menu.addAction(f"Add “{keyword}” to this set", lambda: (self._remember(keyword), self._build_buttons()))
        if self.rename_keyword is not None:
            menu.addAction(f"Rename “{keyword}” everywhere…", lambda: self.rename_keyword(keyword))
        menu.exec(chip.mapToGlobal(chip.rect().bottomLeft()))

    def _selection_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        spelling: dict[str, str] = {}
        for item in self.items:
            for kw in item.meta.keywords if item.meta else []:
                key = kw.casefold()
                spelling.setdefault(key, kw)
                counts[key] = counts.get(key, 0) + 1
        return {spelling[k]: v for k, v in counts.items()}

    def refresh(self, items: list[Item]) -> None:
        # Media Manager: what to suggest while typing — every set's keywords and the folder's photos' keywords
        model = getattr(self.ctl, "model", None)
        self.completer.set_words([k for kws in self.ctl.settings.keyword_sets.values() for k in kws]
                                 + [k for i in getattr(model, "all_items", []) if i.meta for k in i.meta.keywords])
        self.items = items
        counts = {k.casefold(): v for k, v in self._selection_counts().items()}
        total = len(items)
        for key, btn in self.buttons.items():
            n = counts.get(key, 0)
            state = "all" if total and n == total else "some" if n else "none"
            if btn.property("state") != state:
                btn.setProperty("state", state)
                _repolish(btn)
            btn.setToolTip(f"On {n} of {total} selected" if total else "")

        self.chips.clear()
        others = [kw for kw in self._selection_counts() if kw.casefold() not in self.buttons]
        for kw in sorted(others, key=str.casefold):
            chip = QPushButton(f"{kw}  ×")
            chip.setProperty("chip", True)
            chip.setToolTip(f"Remove “{kw}” from the selected files")
            chip.clicked.connect(lambda _=False, k=kw: self._write(remove=[k]))
            if True:  # Media Manager (0.7.108; 0.7.160: "Add to this set" too)
                chip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                chip.customContextMenuRequested.connect(lambda _pos, k=kw, c=chip: self._chip_menu(k, c))
            self.chips.addWidget(chip)
        self.other_title.setVisible(bool(others))
        self.chips_host.setVisible(bool(others))
        enabled = self.ctl.exiftool_ok and bool(_writable(items))
        self.grid_host.setEnabled(enabled)
        self.chips_host.setEnabled(enabled)
        self.add_edit.setEnabled(self.ctl.exiftool_ok)

    def toggle(self, keyword: str) -> None:
        targets = _writable(self.items)
        if not targets:
            return
        key = keyword.casefold()
        everyone_has = all(i.meta and key in {k.casefold() for k in i.meta.keywords} for i in targets)
        if everyone_has:
            self._write(remove=[keyword])
        else:
            self._write(add=[keyword])

    def _add_typed(self) -> None:
        words = [w.strip() for w in self.add_edit.text().split(",") if w.strip()]
        if not words:
            return
        # Media Manager 0.7.160 (the user's rule): a typed keyword goes on the photos only, not into the set; a
        # spelling already in any set is used
        known = {k.casefold(): k for kws in self.ctl.settings.keyword_sets.values() for k in kws}
        known.update({k.casefold(): k for k in self.keyword_set})
        stored = [known.get(w.casefold(), w) for w in words]
        self.add_edit.clear()
        self._build_buttons()
        if _writable(self.items):
            self._write(add=stored)

    def _write(self, add: list[str] = (), remove: list[str] = ()) -> None:  # type: ignore[assignment]
        targets = _writable(self.items)
        jobs = []
        for item in targets:
            # Remove every spelling variant the file actually has.
            have = item.meta.keywords if item.meta else []
            rm = [k for k in have if k.casefold() in {r.casefold() for r in remove}]
            jobs.append((item.path, keyword_args(item.path, add=list(add), remove=rm or list(remove))))
        what = f"added {', '.join(add)}" if add else f"removed {', '.join(remove)}"
        self.ctl.write_metadata(jobs, what)


class Section(QFrame):
    """A sidebar panel. Media Manager (the user's approved mock-up): a card with a bold title and a grey
    summary on the right; not collapsible (the user never collapses them)."""

    def __init__(self, key: str, title: str, body: QWidget, collapsed: bool = False):
        super().__init__()
        self.key = key
        self.body = body
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)
        self.header = QLabel(title)
        self.header.setProperty("cardTitle", True)
        self.summary = QLabel()
        self.summary.setProperty("hint", True)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self.header)
        top.addStretch(1)
        top.addWidget(self.summary)
        layout.addLayout(top)
        if body.layout() is not None:
            body.layout().setContentsMargins(0, 0, 0, 0)
            body.layout().setSpacing(6)
        layout.addWidget(body)

    def set_summary(self, text: str) -> None:
        self.summary.setText(text)

    @property
    def collapsed(self) -> bool:
        return False


def _summaries(items: list[Item]) -> dict[str, str]:
    """Media Manager (cards): the grey words beside each card's title."""
    if not items:
        return {}
    metas = [i.meta for i in items if i.meta]
    if not metas:  # still reading
        return {}
    labels = sorted({m.label for m in metas if m.label})
    flags = [f for f in ("Star", "Bookmark") if metas and all(has_flag(m, f) for m in metas)]
    words = labels + [f.lower() for f in flags]
    keywords = {k.casefold() for m in metas for k in m.keywords}
    where = "this photo" if len(items) == 1 else "the selection"
    places = {(m.city or m.state or m.country or "") for m in metas}
    place = next(iter(places)) if len(places) == 1 else None
    return {
        "labels": ", ".join(words) if words else "none",
        "keywords": f"{len(keywords)} on {where}" if keywords else "none",
        "location": "different" if place is None else (place or "not set"),
    }


PANELS = {
    "info": "Preview",
    "labels": "Labels",
    "keywords": "Keywords",
    "dates": "Date taken",
    "location": "Location",  # Media Manager: City / State / Country
    "rename": "Rename",
}


class Sidebar(QWidget):
    def __init__(self, ctl: Controller):
        super().__init__()
        self.ctl = ctl
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)  # Media Manager (0.7.116, uniform A): as Folders' cards (was 6)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("background:#5c2b00;color:white;padding:6px;border-radius:4px;")
        self.warning.setVisible(False)
        layout.addWidget(self.warning)
        self.info = InfoPanel(ctl)
        self.labels = LabelPanel(ctl)
        self.keywords = KeywordPanel(ctl)
        self.dates = DatePanel(ctl)
        self.rename = RenamePanel(ctl)
        from .location_panel import LocationPanel  # Media Manager

        self.location = LocationPanel(ctl)
        self.sections: dict[str, Section] = {}
        layout.setSpacing(10)  # Media Manager (uniform A: 10 px between cards; was 8)
        for key, title in PANELS.items():
            section = Section(key, title, getattr(self, key))
            section.setVisible(key not in ctl.settings.hidden_panels)
            self.sections[key] = section
            layout.addWidget(section)
        layout.addStretch(1)

    def set_panel_visible(self, key: str, visible: bool) -> None:
        self.sections[key].setVisible(visible)
        hidden = [k for k, s in self.sections.items() if s.isHidden()]
        self.ctl.settings.hidden_panels = hidden

    def refresh(self, items: list[Item]) -> None:
        for panel in (self.info, self.labels, self.keywords, self.dates, self.location, self.rename):
            panel.refresh(items)
        words = _summaries(items)
        words["dates"] = self.dates.summary
        words["rename"] = self.rename.summary
        for key, section in self.sections.items():
            section.set_summary(words.get(key, ""))
