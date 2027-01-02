"""Insert › From Card library (0.7.162, the user's request and approved mock-up A): a window with the Card library's
cards and its own Filter (Match a week, Type, Themes, Colors…, the same FilterPanel), search and sort. It opens on
the photo's own week. Double-click a card, press Insert, or drag it onto the photo: it goes on the card; the window
stays open for more. Its choices are kept in media.card_picker (apart from the Card library's own).

Insert's ▾ menu (`add_menu`): From Card library…, From a file…, and the last pictures inserted (media.insert_recent).
The cards' pictures are only read (the user's rule: nothing in the Images folder is ever changed).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import card_notes, week_match

RECENT = 5       # pictures kept in Insert's menu
THUMB = 150      # the grid's pictures (longest side)
SIDE = 340       # the Filter's width
_SHELL = None    # MediaWindow (install)
_WINDOW: CardPicker | None = None


def install(shell) -> None:  # type: ignore[no-untyped-def]
    global _SHELL
    _SHELL = shell


def _library():  # type: ignore[no-untyped-def]
    return getattr(_SHELL, "card_library", None) if _SHELL is not None else None


def available() -> bool:
    lib = _library()
    return lib is not None and lib.folder() is not None


def day_of(path: str) -> date | None:
    """A photo's day taken (Photos' own reading), for the week the picker opens on."""
    photos = getattr(_SHELL, "photos", None)
    item = photos.model.item(path) if photos is not None and path else None
    taken = item.meta.date_taken if item is not None and item.meta is not None else None
    return taken.date() if taken is not None else None


def cards_read() -> None:
    """The Card library read its notes: an open picker shows them."""
    if _WINDOW is not None and _WINDOW.isVisible():
        _WINDOW.panel.refill()
        _WINDOW.refresh()
        if _WINDOW.state.week() and "week_found" not in _WINDOW.state.view():
            _WINDOW.state.look()


def last_shadow() -> tuple[int, int]:
    """The size and darkness a shadow was given last (Insert's Shadow in Edit and Fill)."""
    from .card_edit import SHADOW

    lib = _library()
    kept = lib.media.card_shadow if lib is not None else []
    return (int(kept[0]), int(kept[1])) if len(kept) == 2 else SHADOW


def keep_shadow(shadow: tuple[int, int]) -> None:
    lib = _library()
    if lib is not None:
        lib.media.card_shadow = list(shadow)  # (written with the other settings: a slider drag is many changes)


def remember(path: str) -> None:
    """A picture put on a card: first in Insert's recent list."""
    lib = _library()
    if lib is None or not path:
        return
    key = os.path.normcase(path)
    lib.media.insert_recent = [path] + [p for p in lib.media.insert_recent if os.path.normcase(p) != key][:RECENT - 1]
    try:
        lib.media.save()
    except OSError:
        pass


def add_menu(button: QPushButton, pick: Callable[[str], object], from_file: Callable[[], object],
             day: Callable[[], date | None]) -> None:
    """Insert's ▾ menu on button: From Card library…, From a file…, the recent pictures."""
    menu = QMenu(button)

    def fill() -> None:
        menu.clear()
        lib = _library()
        a = menu.addAction("From Card library…", lambda: open_picker(button.window(), pick, day(), from_file))
        a.setEnabled(available())
        menu.addAction("From a file…", from_file)
        recent = [p for p in (lib.media.insert_recent if lib is not None else []) if os.path.isfile(p)]
        if recent:
            menu.addSeparator()
            for p in recent:
                name = os.path.splitext(os.path.basename(p))[0].replace("&", "&&")
                menu.addAction(f"Recent: {name}", lambda p=p: pick(p))

    menu.aboutToShow.connect(fill)
    button.setMenu(menu)
    if not button.text().endswith("▾"):
        button.setText(button.text().rstrip("…") + "  ▾")


def add_photo_menu(button: QPushButton, pick: Callable[[str], bool], from_file: Callable[[], object]) -> None:
    """Photo's ▾ menu (0.7.169, approved mock-up): From Media Manager ▸ (the Folders list's Photos entries, each
    opened in a window to pick from), From a file…."""
    menu = QMenu(button)
    folders = menu.addMenu("From Media Manager")
    menu.addAction("From a file…", from_file)

    def fill() -> None:
        folders.clear()
        pops = getattr(_SHELL, "pop_outs", None)
        for key, name, colour in pops.entries() if pops is not None else []:
            a = folders.addAction(name.replace("&", "&&"), lambda k=key, n=name: pops.open(k, n, pick))
            if colour:
                dot = QPixmap(12, 12)
                dot.fill(QColor(colour))
                a.setIcon(QIcon(dot))
        folders.menuAction().setEnabled(not folders.isEmpty())

    menu.aboutToShow.connect(fill)
    button.setMenu(menu)


def open_picker(parent: QWidget, pick: Callable[[str], object], day: date | None,
                from_file: Callable[[], object] | None = None) -> CardPicker | None:
    """The picker (one window; a second Insert brings it back, now putting cards where this Insert is)."""
    global _WINDOW
    lib = _library()
    if lib is None or lib.folder() is None:
        return None
    if _WINDOW is None or _WINDOW.parent() is not parent:
        if _WINDOW is not None:
            _WINDOW.close()
        _WINDOW = CardPicker(lib, parent)
    _WINDOW.pick, _WINDOW.from_file = pick, from_file
    _WINDOW.start(day or date.today())
    _WINDOW.show()
    _WINDOW.raise_()
    _WINDOW.activateWindow()
    return _WINDOW


# ------------------------------------------------------------------ what the Filter panel works on
class _State:
    """The picker's choices, in the shape FilterPanel expects of a CardLibrary (chosen, set_chosen, week…)."""

    active = "picker"

    def __init__(self, lib, picker: CardPicker) -> None:  # type: ignore[no-untyped-def]
        self.lib, self.picker, self.media = lib, picker, lib.media
        self.week_pictures: list[QImage] = []
        self._asked = 0

    @property
    def read_once(self) -> bool:
        return self.lib.read_once

    def shown_cards(self) -> list[card_notes.Card]:
        return self.lib.cards

    def view(self, _key: str = "") -> dict:
        kept = self.media.card_picker
        if not isinstance(kept, dict):
            kept = self.media.card_picker = {}
        kept.setdefault("filters", {})
        kept.setdefault("sort", "match")
        return kept

    def chosen(self) -> dict[str, set[str]]:
        return {k: set(v) for k, v in self.view().get("filters", {}).items() if v}

    def set_chosen(self, key: str, values: set[str]) -> None:
        self.view()["filters"][key] = sorted(values)
        self.media.save()
        self.refilter()
        self.picker.panel.show_counts()

    def leave_out(self) -> dict[str, set[str]]:
        return {k: set(v) for k, v in self.view().get("leave_out", {}).items() if v}

    def set_leave_out(self, key: str, values: set[str]) -> None:
        self.view().setdefault("leave_out", {})[key] = sorted(values)
        self.media.save()
        self.refilter()
        self.picker.panel.show_counts()

    def refilter(self) -> None:
        self.picker.refresh()

    def weeks(self) -> list[tuple[str, str]]:
        return self.lib.weeks()

    def week(self) -> str:
        return str(self.view().get("week") or "")

    def set_week(self, week: str) -> None:
        """As CardLibrary.set_week: a week chooses its chips; No week puts back what was chosen before."""
        from .card_library import WEEK_KEYS

        if week == self.week():
            return
        view = self.view()
        self.week_pictures = []
        if week:
            if not view.get("week"):
                filters = view["filters"]
                view["week_before"] = {"filters": {k: list(filters.get(k, [])) for k in WEEK_KEYS + ("type",)}}
            view["week"] = week
            view.pop("week_found", None)
            self.picker.panel.show_week()
            self.look()
            return
        before = view.pop("week_before", None) or {}
        view.pop("week", None)
        view.pop("week_found", None)
        for key in WEEK_KEYS + ("type",):
            values = before.get("filters", {}).get(key)
            if values:
                view["filters"][key] = list(values)
            else:
                view["filters"].pop(key, None)
        self.media.save()
        self.picker.panel.refill()
        self.refilter()

    def look(self) -> None:
        week = self.week()
        work = self.lib.week_work(week)
        if work is None:
            return
        self._asked += 1
        asked = self._asked

        def done(result, _error) -> None:  # type: ignore[no-untyped-def]
            if asked != self._asked or self.week() != week or not self.picker.isVisible():
                return
            found, self.week_pictures = result if result is not None else (week_match.Found(), [])
            self.lib.take_found(self.view(), found)
            self.media.save()
            self.picker.panel.refill()
            self.refilter()

        self.lib.background.run(work, done)


# ------------------------------------------------------------------ the grid
class _Thumbs(QObject):
    done = Signal(str, QImage)


class _Cards(QAbstractListModel):
    """The cards shown: their pictures loaded in the background as the grid asks for them."""

    def __init__(self, lib) -> None:  # type: ignore[no-untyped-def]
        super().__init__()
        from photo_manager.ui.workers import Background

        self.lib = lib
        self.cards: list[card_notes.Card] = []
        self.images: dict[str, QPixmap] = {}
        self.asked: set[str] = set()
        self.bg = Background(2)
        self.relay = _Thumbs()
        self.relay.done.connect(self._loaded)
        self.ratio = 1.0  # (the screen's: set by CardPicker)
        self.blank = QPixmap(QSize(THUMB * 4 // 5, THUMB))
        self.blank.fill(QColor(0, 0, 0, 0))

    def set_cards(self, cards: list[card_notes.Card]) -> None:
        self.beginResetModel()
        self.cards = cards
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # type: ignore[no-untyped-def]  # noqa: B008, N802
        return 0 if parent.isValid() else len(self.cards)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):  # type: ignore[no-untyped-def]
        if not index.isValid():
            return None
        card = self.cards[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            size = card.values("size")
            return (f"{size[0]} · " if size else "") + card.title
        if role == Qt.ItemDataRole.ToolTipRole:
            return card.title
        if role == Qt.ItemDataRole.DecorationRole:
            image = self.images.get(card.path)
            if image is None:
                self._ask(card.path)
                return self.blank
            return image
        if role == Qt.ItemDataRole.UserRole:
            return card.path
        return None

    def flags(self, index):  # type: ignore[no-untyped-def]
        return super().flags(index) | Qt.ItemFlag.ItemIsDragEnabled

    def mimeTypes(self) -> list[str]:  # noqa: N802
        return ["text/uri-list"]

    def mimeData(self, indexes):  # type: ignore[no-untyped-def]  # noqa: N802
        """A card dragged onto the photo: as a file from Explorer (Edit and Fill take those)."""
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(self.cards[i.row()].path) for i in indexes[:1]])
        return data

    def _ask(self, path: str) -> None:
        if path in self.asked:
            return
        self.asked.add(path)
        from photo_manager.core import thumbs

        from .photo_library import online_only

        st = self.lib.index.stats.get(os.path.normcase(path))
        if st is not None and online_only(st):
            return  # (only in OneDrive: not downloaded just to show it)
        cache, relay = self.lib.photos.model.cache_dir, self.relay

        def work() -> None:
            from photo_manager.ui.grid import THUMB_PIXELS, pil_to_qimage

            im = thumbs.thumbnail(path, THUMB_PIXELS, cache)  # (Photos' own, usually made already)
            if im is not None:
                try:
                    relay.done.emit(path, pil_to_qimage(im))
                except RuntimeError:
                    pass

        self.bg.run(work)

    def _loaded(self, path: str, image: QImage) -> None:
        ratio = self.ratio
        pixmap = QPixmap.fromImage(image.scaled(int(THUMB * ratio), int(THUMB * ratio),
                                                Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation))
        pixmap.setDevicePixelRatio(ratio)  # (sharp on a scaled screen, and no bigger than THUMB)
        self.images[path] = pixmap
        for row, card in enumerate(self.cards):
            if card.path == path:
                i = self.index(row)
                self.dataChanged.emit(i, i, [Qt.ItemDataRole.DecorationRole])


def card_grid(model: _Cards, parent: QWidget) -> QListView:
    """The grid the cards are shown in (also pop_out's)."""
    grid = QListView()
    grid.setViewMode(QListView.ViewMode.IconMode)
    grid.setIconSize(QSize(THUMB, THUMB))
    grid.setGridSize(QSize(THUMB + 16, THUMB + 16 + parent.fontMetrics().height()))
    grid.setResizeMode(QListView.ResizeMode.Adjust)
    grid.setMovement(QListView.Movement.Static)
    grid.setUniformItemSizes(True)
    grid.setWordWrap(False)
    grid.setTextElideMode(Qt.TextElideMode.ElideRight)
    grid.setDragEnabled(True)
    grid.setDragDropMode(QListView.DragDropMode.DragOnly)
    grid.setModel(model)
    return grid


class CardPicker(QDialog):
    def __init__(self, lib, parent: QWidget) -> None:  # type: ignore[no-untyped-def]
        super().__init__(parent)
        from .card_library import FilterPanel

        self.lib = lib
        self.pick: Callable[[str], object] = lambda _p: None
        self.setWindowTitle("Insert from Card library")
        self.setModal(False)
        self.resize(1100, 680)
        self.state = _State(lib, self)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        title = QLabel("Insert from Card library")
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        top.addWidget(title)
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.search.textChanged.connect(lambda _t: self.refresh())
        top.addWidget(self.search)
        top.addWidget(QLabel("Sort"))
        self.sort = QComboBox()
        self.sort.addItem("Best match", "match")
        self.sort.addItem("Name", "name")
        self.sort.addItem("Card size", "size")
        self.sort.activated.connect(self._sorted)
        top.addWidget(self.sort)
        lay.addLayout(top)

        body = QHBoxLayout()
        self.model = _Cards(lib)
        self.grid = card_grid(self.model, self)
        self.grid.doubleClicked.connect(lambda i: self._insert(i.data(Qt.ItemDataRole.UserRole)))
        self.grid.selectionModel().selectionChanged.connect(lambda *_a: self._can_insert())
        body.addWidget(self.grid, 1)
        self.panel = FilterPanel(self.state)
        self.panel.setFixedWidth(SIDE)
        body.addWidget(self.panel)
        lay.addLayout(body, 1)

        foot = QHBoxLayout()
        self.count = QLabel("")
        self.count.setStyleSheet("color: palette(placeholder-text);")
        foot.addWidget(self.count, 1)
        from_file = QPushButton("From a file…")
        from_file.clicked.connect(self._from_file)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        from .edit_view import primary

        self.insert_btn = primary(QPushButton("Insert"), "image")
        self.insert_btn.clicked.connect(self._insert_selected)
        for b in (from_file, close, self.insert_btn):
            b.setAutoDefault(False)  # (Enter in the search box doesn't insert or open a file)
            foot.addWidget(b)
        lay.addLayout(foot)
        self.from_file: Callable[[], object] | None = None
        self.model.ratio = self.devicePixelRatioF()
        self.search.setFocus()
        self._can_insert()

    # ---------------------------------------------------------------- showing
    def start(self, day: date) -> None:
        """Opened (again) for a photo of this day: its week matched."""
        from photo_manager.ui.grid import album_week

        year, number, _first, _last = album_week(day, self.lib.photos.model.week_start)
        view = self.state.view()
        self.sort.setCurrentIndex(max(0, self.sort.findData(view.get("sort", "match"))))
        if not self.lib.read_once:
            self.lib.read()
        week = f"{year}-{number}"
        if self.state.week() == week:
            self.panel.refill()
            self.refresh()
            if "week_found" not in view:
                self.state.look()
            return
        self.state.set_week(week)
        self.panel.refill()
        self.refresh()

    def shown(self) -> list[card_notes.Card]:
        state = self.state
        chosen = state.chosen()
        words = self.search.text().strip()
        passes = week_match.passes if state.week() else card_notes.passes
        out = state.leave_out()
        cards = [c for c in self.lib.cards if c.path and passes(c, chosen) and not card_notes.left_out(c, out)
                 and (not words or card_notes.passes(c, {}, words))]
        sort = self.sort.currentData()
        if sort == "match" and state.week():
            from .card_library import WEEK_KEYS

            wanted = {k: [card_notes.chip_pieces(k, v) for v in chosen.get(k, set())] for k in WEEK_KEYS}
            cards.sort(key=lambda c: (week_match.closeness(c, wanted), c.title.casefold()))
        elif sort == "size":
            cards.sort(key=lambda c: (c.values("size")[:1] or ["~"], c.title.casefold()))
        else:
            cards.sort(key=lambda c: c.title.casefold())
        return cards

    def refresh(self) -> None:
        if not self.lib.read_once:
            self.count.setText("Reading your card notes…")
            return
        cards = self.shown()
        self.model.set_cards(cards)
        n = len(cards)
        self.count.setText(f"{n:,} card{'s' if n != 1 else ''} match  ·  double-click or drag onto the photo to "
                           "insert; this window stays open")
        self._can_insert()

    def _sorted(self) -> None:
        self.state.view()["sort"] = self.sort.currentData()
        self.lib.media.save()
        self.refresh()

    # ---------------------------------------------------------------- inserting
    def _can_insert(self) -> None:
        self.insert_btn.setEnabled(bool(self.grid.selectionModel().selectedIndexes()))

    def _insert_selected(self) -> None:
        for i in self.grid.selectionModel().selectedIndexes()[:1]:
            self._insert(i.data(Qt.ItemDataRole.UserRole))

    def _insert(self, path: str | None) -> None:
        if path:
            self.pick(path)

    def _from_file(self) -> None:
        if self.from_file is not None:
            self.from_file()

    def done(self, result: int) -> None:  # noqa: D102 - closing: no more thumbnails wanted
        self.state._asked += 1
        super().done(result)

