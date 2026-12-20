"""Books: the EPUBs and PDFs in a Books folder, their covers, renaming by your own pattern (title and author
read from inside the book, else from the file name by your reading patterns), moving and deleting."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background

from ..columns import Columns
from ..settings import MediaSettings
from . import files
from .edit import split_series, write_info
from .info import book_info, epub_cover, pdf_cover
from .naming import DEFAULT_PATTERN, DEFAULT_READ, FIELDS, PatternError, compile_read, make_name, read_name, series_text

COLUMNS = ["Name", "Title", "Author", "Series", "Year", "New name"]
EDITABLE = {1: "title", 2: "author", 3: "series", 4: "year"}  # column → what it changes
FIELD_HELP = ("Fields: {title} {author} {series} {number} {year}. A field that's empty is left out with the "
              "dash or brackets next to it.")
READ_HELP = ("For what the book doesn't say itself (the title and author inside an EPUB or PDF come first): "
             "your new-name pattern, then these, top to bottom. Also  *  any text,  ?  one character,  #  one digit.")


def size_text(n: int) -> str:
    return f"{n / 1024 ** 2:.1f} MB" if n >= 1024 ** 2 else f"{max(1, n // 1024)} KB"


class NamesDialog(QDialog):
    """⚙ › Book names: the rename pattern, and the patterns that read names (like Photos' filename templates)."""

    def __init__(self, pattern: str, read: list[str], sample: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Book names")
        self.resize(620, 520)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>New names</b>"))
        self.pattern = QLineEdit(pattern)
        layout.addWidget(self.pattern)
        presets = QHBoxLayout()
        for text in ("{author} - {title}", "{title} - {author}", "{author} - {series} {number} - {title}"):
            b = QPushButton(text)
            b.setFlat(True)
            b.setStyleSheet("text-align: left; color: palette(link);")
            b.clicked.connect(lambda _=False, t=text: self.pattern.setText(t))
            presets.addWidget(b)
        presets.addStretch(1)
        layout.addLayout(presets)
        help_label = QLabel(FIELD_HELP)
        help_label.setWordWrap(True)
        help_label.setStyleSheet("color: palette(placeholder-text);")
        layout.addWidget(help_label)

        layout.addSpacing(10)
        layout.addWidget(QLabel("<b>Reading file names</b>"))
        read_help = QLabel(READ_HELP)
        read_help.setWordWrap(True)
        read_help.setStyleSheet("color: palette(placeholder-text);")
        layout.addWidget(read_help)
        row = QHBoxLayout()
        self.list = QListWidget()
        for p in read:
            self._add(p)
        row.addWidget(self.list, 1)
        side = QVBoxLayout()
        for text, slot in (("Add", lambda: self._add("{title}", edit=True)), ("Remove", self._remove),
                           ("Up", lambda: self._shift(-1)), ("Down", lambda: self._shift(1)),
                           ("Defaults", self._defaults)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, s=slot: s())
            side.addWidget(b)
        side.addStretch(1)
        row.addLayout(side)
        layout.addLayout(row, 1)

        test = QFormLayout()
        self.sample = QLineEdit(sample or "Brandon Sanderson - Mistborn 2 - The Well of Ascension.epub")
        test.addRow("Try a name:", self.sample)
        self.result = QLabel()
        self.result.setWordWrap(True)
        test.addRow("", self.result)
        layout.addLayout(test)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        layout.addWidget(buttons)
        for signal in (self.pattern.textChanged, self.sample.textChanged, self.list.itemChanged):
            signal.connect(lambda *_: self._try())
        self.list.model().rowsMoved.connect(lambda *_: self._try())
        self._try()

    def _add(self, text: str, edit: bool = False) -> None:
        self.list.addItem(text)
        item = self.list.item(self.list.count() - 1)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        if edit:
            self.list.setCurrentItem(item)
            self.list.editItem(item)
        self._try()

    def _remove(self) -> None:
        self.list.takeItem(self.list.currentRow())
        self._try()

    def _shift(self, step: int) -> None:
        row = self.list.currentRow()
        if 0 <= row + step < self.list.count() and row >= 0:
            item = self.list.takeItem(row)
            self.list.insertItem(row + step, item)
            self.list.setCurrentRow(row + step)
            self._try()

    def _defaults(self) -> None:
        self.list.clear()
        for p in DEFAULT_READ:
            self._add(p)

    def reads(self) -> list[str]:
        return [t for t in (self.list.item(r).text().strip() for r in range(self.list.count())) if t]

    def _try(self) -> None:
        if not hasattr(self, "ok"):  # (still being built)
            return
        problems = []
        for p in self.reads():
            try:
                compile_read(p)
            except PatternError as exc:
                problems.append(f"“{p}”: {exc}")
        pattern = self.pattern.text().strip()
        if not any("{" + f + "}" in pattern.lower() for f in FIELDS):
            problems.append("The new name needs at least one field, such as {title}.")
        self.ok.setEnabled(not problems)
        if problems:
            self.result.setText("<span style='color:#d05050'>" + "<br>".join(problems) + "</span>")
            return
        name = self.sample.text().strip()
        info = read_name(name, files.reading(pattern, self.reads()))
        found = ", ".join(f"{f}: {getattr(info, f)}" for f in FIELDS if getattr(info, f)) or "nothing"
        ext = os.path.splitext(name)[1] or ".epub"
        self.result.setText(f"Reads {found}<br>Becomes <b>{make_name(pattern, info, ext) or '— (no title)'}</b>")


class PlanDialog(QDialog):
    def __init__(self, rows: list, pattern: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Rename books")
        self.resize(900, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"New names: <b>{pattern}</b>   (⚙ › Book names… changes it)"))
        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(["Now", "Becomes", "Note"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for c, mode in enumerate((QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.Stretch,
                                  QHeaderView.ResizeMode.ResizeToContents)):
            table.horizontalHeader().setSectionResizeMode(c, mode)
        changes = 0
        for r, (book, dest, note) in enumerate(rows):
            table.setItem(r, 0, QTableWidgetItem(book.name))
            table.setItem(r, 1, QTableWidgetItem(os.path.basename(dest) if dest else "—"))
            table.setItem(r, 2, QTableWidgetItem(note))
            changes += bool(dest)
        layout.addWidget(table, 1)
        layout.addWidget(QLabel(f"{changes} of {len(rows)} will be renamed."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Rename")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(changes > 0)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class Cover(QLabel):
    """The selected book's cover, scaled to fit."""

    def __init__(self) -> None:
        super().__init__()
        self.image = QImage()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(200, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("color: palette(placeholder-text);")

    def show_image(self, image: QImage | None, text: str = "") -> None:
        self.image = image if image is not None else QImage()
        self._fit()
        if self.image.isNull():
            self.setText(text)

    def _fit(self) -> None:
        if self.image.isNull():
            self.setPixmap(QPixmap())
            return
        size = self.size() * self.devicePixelRatioF()
        pix = QPixmap.fromImage(self.image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        pix.setDevicePixelRatio(self.devicePixelRatioF())
        self.setPixmap(pix)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        self._fit()


def load_cover(path: str) -> QImage | None:
    if path.lower().endswith(".epub"):
        data = epub_cover(path)
        if data:
            image = QImage.fromData(data)
            return None if image.isNull() else image
        return None
    return pdf_cover(path)


class BooksWindow(QMainWindow):
    folders_changed = Signal()
    seen = Signal(str, list)   # a folder was opened: (folder, every book in it) are no longer new
    placed = Signal(list)      # books moved by Move to (not new where they landed)

    def __init__(self, settings: MediaSettings):
        super().__init__()
        self.settings = settings
        self.entry: dict = {}
        self.books: list[files.Book] = []
        self.bg = Background(1)
        self.cover_bg = Background(1)
        self._gen = 0
        self._cover_for = ""

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # Title, Author, Series and Year change by double-clicking them (the user's choice), saved into the book
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        for col, width in enumerate((260, 200, 150, 120, 50, 280)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(col, width)
        header.setStretchLastSection(True)
        self.columns = Columns(self.table, COLUMNS, lambda: self.settings.book_hidden,  # right-click: show/hide
                               self._save_hidden)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.doubleClicked.connect(lambda i: self.open_selected() if i.column() not in EDITABLE else None)
        self.table.itemChanged.connect(self._edited)
        self._filling = False
        for col in EDITABLE:
            self.table.horizontalHeaderItem(col).setToolTip("Double-click to change it (saved into the book)")
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.itemSelectionChanged.connect(self._selected)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        self.cover = Cover()
        self.cover.setMaximumHeight(460)
        rv.addWidget(self.cover, 1)
        self.about = QLabel("")
        self.about.setWordWrap(True)
        self.about.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.about.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rv.addWidget(self.about)
        rv.addStretch(1)

        split = QSplitter()
        split.addWidget(self.table)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([1000, 320])
        self.setCentralWidget(split)
        # J (0.7.116, the user's approved mock-up): the status bar like the other parts': what's selected and how
        # many on the left (summary), anything being done on the right (status: the window's messages).
        self.summary = QLabel("")
        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for label in (self.summary, self.status):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            label.setStyleSheet("color: palette(placeholder-text);")
        self.statusBar().addWidget(self.summary, 1)
        self.statusBar().addPermanentWidget(self.status, 1)
        self.table.itemSelectionChanged.connect(self._summarise)
        self._build_toolbar()

    # ------------------------------------------------------------ toolbar
    def _build_toolbar(self) -> None:
        bar = QToolBar("Books")
        bar.setMovable(False)
        self.addToolBar(bar)

        def act(text: str, slot, keys: str | None = None, tip: str = "") -> QAction:  # type: ignore[no-untyped-def]
            a = QAction(text, self)
            a.triggered.connect(lambda _=False: slot())
            if keys:
                a.setShortcut(QKeySequence(keys))
                a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            a.setToolTip(f"{tip or text}{f' ({keys})' if keys else ''}")
            self.addAction(a)
            bar.addAction(a)
            return a

        from .. import icons
        from ..bars import GEAR, FolderButton, label_as, line_icons, menu_button, shared_icons

        # The user's order (0.7.110): Rename by pattern, then the rest over on the right. Open is off the bar
        # (Enter and double-click still open a book).
        opener = act("Open", self.open_selected, "Return", "Open in its reading app")
        bar.removeAction(opener)
        by_pattern = act("Rename by pattern", self.rename_pattern, None,
                         "New names from your pattern (⚙ › Book names…)")
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        rename = act("Rename", self.rename_one, "F2", "Rename one book")
        move = act("Move to", self.move_selected, "Ctrl+M")
        delete = act("Delete", self.delete_selected, "Delete", "Send to the Recycle Bin")
        explorer = act("Show in Explorer", self.show_in_explorer, "Ctrl+E")
        bar.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(260)
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search)
        menu = QMenu(self)
        menu.addAction("Add a Books folder to the Folders list…", self.add_folder)
        menu.addSeparator()
        menu.addAction("Show this folder in Explorer", self.show_folder_in_explorer)
        self.where = FolderButton(menu)
        bar.addWidget(self.where)
        refresh = act("Refresh", self.reload, "F5")
        shared_icons(rename, move, delete, explorer, refresh)
        label_as(opener, "Open", "open")
        label_as(by_pattern, "Rename by pattern", "tag")
        icons.search_box(self.search)
        gear_menu = QMenu(self)
        gear_menu.addAction("Book names…", self.edit_names)
        self.columns.add_to(gear_menu)
        gear_menu.addSeparator()
        gear_menu.addAction("Remove this folder from the Folders list",
                            lambda: self.remove_folder(self.entry.get("path", "")) if self.entry else None)
        bar.addWidget(menu_button(GEAR, gear_menu, "Settings: book names, folder options", "settings"))
        line_icons(bar)

    # ------------------------------------------------------------ settings
    def _save_hidden(self, hidden: list[str]) -> None:
        self.settings.book_hidden = hidden
        self.settings.save()

    def pattern(self) -> str:
        return self.settings.book_pattern or DEFAULT_PATTERN

    def reads(self) -> list[str]:
        return self.settings.book_read if self.settings.book_read else list(DEFAULT_READ)

    def reads_all(self) -> list[str]:
        return files.reading(self.pattern(), self.reads())

    def edit_names(self) -> None:
        paths = self.selected_paths()
        dialog = NamesDialog(self.pattern(), self.reads(), os.path.basename(paths[0]) if paths else "", self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings.book_pattern = dialog.pattern.text().strip()
        self.settings.book_read = dialog.reads()
        self.settings.save()
        self._fill()

    # ------------------------------------------------------------ folders
    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add a Books folder")
        if not folder:
            return
        folder = os.path.normpath(folder)
        if not any(os.path.normcase(f["path"]) == os.path.normcase(folder) for f in self.settings.book_folders):
            self.settings.book_folders.append({"path": folder, "label": os.path.basename(folder) or folder})
            self.settings.save()
        self.folders_changed.emit()

    def remove_folder(self, path: str) -> None:
        self.settings.book_folders = [f for f in self.settings.book_folders
                                      if os.path.normcase(f["path"]) != os.path.normcase(path)]
        self.settings.save()
        self.folders_changed.emit()

    def open_entry(self, entry: dict) -> None:
        self.entry = entry
        self.where.set_path(entry.get("path", ""))
        self.reload()

    def reload(self) -> None:
        folder = self.entry.get("path", "")
        self._gen += 1
        gen = self._gen
        if not folder:
            self.table.setRowCount(0)
            self.status.setText("Add a Books folder with 📁 ▾.")
            return
        if not os.path.isdir(folder):
            self.table.setRowCount(0)
            self.status.setText(f"Can't open {folder} (is the drive connected?)")
            return
        self.status.setText(f"Reading {folder}…")

        def done(books, error) -> None:  # type: ignore[no-untyped-def]
            if gen != self._gen:
                return
            self.books = books or []
            if not error:
                self.seen.emit(folder, [b.path for b in self.books])
            self._fill()
            self.status.setText(error or "")
            self._summarise()

        self.bg.run(lambda: files.list_books(folder), done)

    def _fill(self) -> None:
        keep = set(self.selected_paths())
        base = self.entry.get("path", "")
        pattern, reads = self.pattern(), self.reads()
        self._filling = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.books))
        for r, b in enumerate(self.books):
            info = b.info(files.reading(pattern, reads))
            name = QTableWidgetItem(b.name)
            name.setData(Qt.ItemDataRole.UserRole, b.path)
            rel = os.path.relpath(b.folder, base) if base else b.folder
            name.setToolTip(f"{b.path}\n{size_text(b.size)}" + ("" if rel == "." else f"\nIn {rel}"))
            series = series_text(info)
            new = b.new_name(pattern, reads)
            new_item = QTableWidgetItem("✓ already" if new == b.name else (new or "— no title"))
            name.setFlags(name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            new_item.setFlags(new_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            for c, item in enumerate((name, QTableWidgetItem(info.title), QTableWidgetItem(info.author),
                                      QTableWidgetItem(series), QTableWidgetItem(info.year), new_item)):
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self._filling = False
        for r in range(self.table.rowCount()):
            if self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) in keep:
                self.table.selectRow(r)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        words = text.casefold().split()
        for r in range(self.table.rowCount()):
            row = " ".join(self.table.item(r, c).text().casefold() for c in range(4))
            self.table.setRowHidden(r, not all(w in row for w in words))

    def selected_paths(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]

    # ------------------------------------------------------------ changing a book's details
    def _edited(self, item: QTableWidgetItem) -> None:
        """A Title, Author, Series or Year cell was changed: saved into the book (with the row's other
        details as shown, so the file says all of them)."""
        field = EDITABLE.get(item.column())
        if self._filling or field is None:
            return
        path = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        book = next((b for b in self.books if b.path == path), None)
        if book is None:
            return
        text = " ".join(item.text().split())
        info = book.info(self.reads_all())
        if field == "series":
            series, number = split_series(text)
            if series == info.series and number == info.number:
                return
            info = replace(info, series=series, number=number if series else "")
        elif field == "year" and text and not re.fullmatch(r"\d{4}", text):
            QMessageBox.warning(self, "Year", "A year is four digits, such as 2021 (or nothing).")
            self._fill()
            return
        elif field == "title" and not text:
            QMessageBox.warning(self, "Title", "A book needs a title.")
            self._fill()
            return
        elif getattr(info, field) == text:
            return
        else:
            info = replace(info, **{field: text})
        QTimer.singleShot(0, self._fill)  # (New name follows at once)
        self.status.setText(f"Saving into {book.name}…")
        book.inside = info  # (shown at once; a quick next change starts from it, saved after this one)

        def done(_res, error) -> None:  # type: ignore[no-untyped-def]
            if error:
                QMessageBox.warning(self, "Couldn't save", f"{book.name}: {error}")
                book.inside = book_info(book.path)  # what the file really says
            else:
                self.status.setText(f"Saved into {book.name}.")
            self._fill()
            if self.selected_paths() == [book.path]:
                self._selected()

        self.bg.run(lambda: write_info(book.path, info), done)

    # ------------------------------------------------------------ the cover
    def _selected(self) -> None:
        paths = self.selected_paths()
        if len(paths) != 1:
            self._cover_for = ""
            self.cover.show_image(None, f"{len(paths)} books" if paths else "")
            self.about.setText("")
            return
        path = paths[0]
        book = next((b for b in self.books if b.path == path), None)
        if book is not None:
            inside, info = book.inside, book.info(self.reads_all())
            lines = [f"<b>{info.title or book.name}</b>"]
            if info.author:
                lines.append(info.author)
            if info.series:
                lines.append(series_text(info))
            details = [d for d in (info.year, "EPUB" if path.lower().endswith(".epub") else "PDF",
                                   size_text(book.size)) if d]
            lines.append(f"<span style='color: palette(placeholder-text)'>{' · '.join(details)}</span>")
            if not inside.title:
                lines.append("<span style='color: palette(placeholder-text)'>Read from the file name</span>")
            self.about.setText("<br>".join(lines))
        self._cover_for = path
        self.cover.show_image(None, "")

        def done(image, _error) -> None:  # type: ignore[no-untyped-def]
            if self._cover_for == path:
                self.cover.show_image(image, "No cover")

        self.cover_bg.run(lambda: load_cover(path), done)

    # ------------------------------------------------------------ files
    def _report(self, verb: str, count: int, failures) -> None:  # type: ignore[no-untyped-def]
        if failures:
            QMessageBox.warning(self, "Some books couldn't be changed",
                                "\n".join(f"• {os.path.basename(p)}: {e}" for p, e in failures[:12]))
        self.status.setText(f"{verb} {count} book{'s' if count != 1 else ''}.")
        self.reload()

    def _done(self, verb: str):  # type: ignore[no-untyped-def]
        return lambda res, err: self._report(verb, len((res or ({}, []))[0]), (res or ({}, []))[1])

    def open_selected(self) -> None:
        for p in self.selected_paths()[:5]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def rename_pattern(self) -> None:
        paths = set(self.selected_paths())
        books = [b for b in self.books if b.path in paths] or self.books
        if not books:
            return
        rows = files.rename_plan(books, self.pattern(), self.reads())
        if PlanDialog(rows, self.pattern(), self).exec() != QDialog.DialogCode.Accepted:
            return
        plan = {b.path: dest for b, dest, _n in rows if dest}
        self.bg.run(lambda: files.rename(plan), self._done("Renamed"))

    def rename_one(self) -> None:
        paths = self.selected_paths()
        if len(paths) != 1:
            return
        from music_manager.core.fileops import check_new_name
        from music_manager.ui.dialogs import ask_text

        old = os.path.basename(paths[0])
        book = next((b for b in self.books if b.path == paths[0]), None)
        suggestion = (book.new_name(self.pattern(), self.reads()) if book else "") or old
        name = ask_text(self, "Rename", "New name:", suggestion)
        if not name or name == old:
            return
        problem = check_new_name(paths[0], name)
        if problem:
            QMessageBox.warning(self, "Rename", problem)
            return
        plan = {paths[0]: os.path.join(os.path.dirname(paths[0]), name.strip())}
        self.bg.run(lambda: files.rename(plan), self._done("Renamed"))

    def move_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        last = self.settings.last_book_move  # starts in the folder used last
        start = last if last and os.path.isdir(last) else self.entry.get("path", "")
        folder = QFileDialog.getExistingDirectory(self, "Move to", start)
        if not folder:
            return
        self.settings.last_book_move = os.path.normpath(folder)
        self.settings.save()

        def done(res, err) -> None:  # type: ignore[no-untyped-def]
            moved, failures = res or ({}, [])
            self.placed.emit(list(moved.values()))
            self._report("Moved", len(moved), failures)

        self.bg.run(lambda: files.move(paths, folder), done)

    def delete_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        what = os.path.basename(paths[0]) if len(paths) == 1 else f"these {len(paths)} books"
        if QMessageBox.question(self, "Delete", f"Send {what} to the Recycle Bin?") != QMessageBox.StandardButton.Yes:
            return
        self.bg.run(lambda: files.recycle(paths),
                    lambda res, err: self._report("Deleted", len(paths) - len(res or []), res or []))

    def show_folder_in_explorer(self) -> None:
        folder = self.entry.get("path", "")
        if folder and os.path.isdir(folder) and sys.platform == "win32":
            os.startfile(folder)  # type: ignore[attr-defined]

    def show_in_explorer(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(paths[0])])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(paths[0])))

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        paths = self.selected_paths()
        if not paths:
            return
        menu = QMenu(self)
        menu.addAction("Open", self.open_selected)
        menu.addAction("Rename by pattern…", self.rename_pattern)
        if len(paths) == 1:
            menu.addAction("Rename… (F2)", self.rename_one)
        menu.addAction("Move to…", self.move_selected)
        menu.addAction("🗑 Delete", self.delete_selected)
        menu.addSeparator()
        menu.addAction("Show in Explorer", self.show_in_explorer)
        menu.addAction("Copy path", lambda: QGuiApplication.clipboard().setText("\n".join(paths)))
        menu.exec(self.table.viewport().mapToGlobal(pos))


    def _summarise(self) -> None:
        """J: "1 selected · 214 books" on the left of the status bar."""
        count = len(getattr(self, "books", []) or [])
        what = f"{count:,} book{'' if count == 1 else 's'}"
        rows = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        self.summary.setText(f"{rows} selected · {what}" if rows else what if count else "")
    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.bg.shutdown()
        self.cover_bg.pool.clear()
        self.cover_bg.shutdown(300)
        super().closeEvent(event)
