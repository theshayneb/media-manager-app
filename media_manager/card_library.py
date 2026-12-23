"""Photos' cards from Obsidian (0.7.133, the user's request and approved mock-up, options A and B).

Two Folders-list entries under Photos, shown in Photos' own grid like the Library (photo_views), so Edit (recolour,
type on it), Fill, the Print basket and Details work on a card as on any photo:
- "Card library" (B): every card that has a note (card_notes), with a Filter card under the Folders list made of the
  notes' own values (Type, Size, Colors, Themes, Project, Brand, Kit). The top bar's search looks in the notes too.
- "Planned cards" (A): the cards whose note has a Project and a Date (the user fills them in in Obsidian), by week.
  The Layouts tab shows the ones planned for the shown week (December Daily: day) and album: "From Obsidian".
The cards' details come from their notes, not from the pictures (17,000 pictures aren't read): their date taken in
the grid is the note's Date. The notes are read in the background (at start, every 30 minutes, when shown)."""
from __future__ import annotations

import os
import threading
from datetime import date, datetime

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import card_notes, obsidian, photo_library

LIBRARY = "card-library"
PLANNED = "card-planned"
KEYS = (LIBRARY, PLANNED)
NAMES = {LIBRARY: "Card library", PLANNED: "Planned cards"}
CHIPS = ("type", "size", "colors", "project", "themes")  # chips; Brand and Kit are drop-downs (too many values)
DROPS = ("brand", "kit")
READ_AGAIN_MS = 30 * 60_000
FIRST_READ_MS = 45_000  # (not while the app is starting)
CHIP_STYLE = ("QPushButton { padding: 1px 7px; border: 1px solid palette(mid); border-radius: 9px; font-size: 11px; }"
              " QPushButton:checked { background: #4a9e98; border-color: #4a9e98; color: white; }")


class _Relay(QObject):
    progress = Signal(int, int)
    done = Signal(object)


def is_card_view(view: dict | None) -> bool:
    return bool(view and view.get("cards"))


def album_of(view: dict | None) -> str:
    """The album the grid shows: a label view's (December Daily's) name, else Project Life."""
    if view and not view.get("library") and not view.get("kind") and view.get("name"):
        return view["name"]
    return "Project Life"


def same_album(project: str, album: str) -> bool:
    """[[December Daily]] is the album "December Daily 2026" too (its name in it)."""
    p, a = project.casefold().strip(), album.casefold().strip()
    return bool(p) and (p == a or p in a)


class CardLibrary:
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        from .settings import cache_dir

        self.shell, self.photos, self.media = shell, shell.photos, shell.media
        self.views = shell.photo_views
        self.index = card_notes.Cards(cache_dir() / "card-notes.json")
        self.cards: list[card_notes.Card] = []
        self.by_path: dict[str, card_notes.Card] = {}
        self.read_once = False
        self.reading = False
        self._again = False
        self.active = ""  # LIBRARY / PLANNED while shown
        self.online: set[str] = set()
        self._relay = _Relay()
        self._relay.progress.connect(self._progress)
        self._relay.done.connect(self._read_done)
        self.timer = QTimer(self.photos)
        self.timer.timeout.connect(self.read)
        self.timer.start(READ_AGAIN_MS)
        QTimer.singleShot(FIRST_READ_MS, self.read)
        self.panel = FilterPanel(self)
        self.panel.hide()
        self.photos.search_text = None  # bars' search: more text to look in for an item
        self.photos.copy_edits_to = self.copy_edits_to  # (Edit's Save: a card's picture is never changed)
        from . import protect

        protect.folders = lambda: [str(f)] if (f := self.folder()) is not None else []
        protect.install()  # (nothing in the notes folder is ever written, renamed, moved, deleted or tagged)
        read = self.photos._read_meta

        def read_meta(paths: list[str], generation: int | None = None) -> dict:
            """A card's details are its note's: its date taken = the note's Date. The picture isn't read."""
            if not self.active:
                return read(paths, generation)
            mine = [p for p in paths if os.path.normcase(p) in self.by_path]
            if not mine:
                return read(paths, generation)
            if generation is not None and generation != self.photos.model.generation:
                return {}
            others = [p for p in paths if os.path.normcase(p) not in self.by_path]
            result = read(others, generation) if others else {}
            for p in mine:
                result[p] = self._meta(self.by_path[os.path.normcase(p)])
            return result

        self.photos._read_meta = read_meta
        leave = self.views.leave

        def leaving() -> None:
            self.active = ""
            self.photos.search_text = None
            self.panel.hide()
            leave()

        self.views.leave = leaving
        start = self.views._start

        def starting(view: dict) -> None:  # (another view shown straight from this one: not cards any more)
            if not is_card_view(view) and self.active:
                self.active = ""
                self.photos.search_text = None
                self.panel.hide()
            start(view)

        self.views._start = starting

    # ---------------------------------------------------------------- where
    def folder(self):  # type: ignore[no-untyped-def]
        return card_notes.folder_of(obsidian.vault(self.media.obsidian_vault), self.media.card_notes_folder)

    def entries(self) -> list[tuple[str, str, str]]:
        folder = self.folder()
        if folder is None:
            return []
        name = self.shell.display_name
        return [(LIBRARY, name(LIBRARY, NAMES[LIBRARY]), f"Every card with a note in {folder}"),
                (PLANNED, name(PLANNED, NAMES[PLANNED]),
                 "The cards whose note has a Project and a Date (filled in in Obsidian), by week")]

    # ---------------------------------------------------------------- reading the notes (in the background)
    def read(self) -> None:
        if self.reading:
            self._again = True
            return
        folder = self.folder()
        if folder is None:
            return
        self.reading = True
        relay, index = self._relay, self.index

        def work() -> None:
            try:
                found = index.read(folder, lambda done, total: relay.progress.emit(done, total))
            except Exception:  # noqa: BLE001 (never take the app down over a note)
                found = None
            try:
                relay.done.emit(found)
            except RuntimeError:  # (the window closed meanwhile)
                pass

        threading.Thread(target=work, daemon=True).start()

    def _progress(self, done: int, total: int) -> None:
        if self.active and done < total:
            self.photos.status.setText(f"Reading card notes… {done:,} / {total:,}")

    def _read_done(self, found) -> None:  # type: ignore[no-untyped-def]
        self.reading = False
        if found is not None:
            self.cards = found
            self.by_path = {}
            for c in found:
                if c.path:
                    self.by_path.setdefault(os.path.normcase(c.path), c)
            self.read_once = True
            self.panel.refill()
            self.shell.cards_changed()
            if self.active:
                self._reshow()
        if self._again:
            self._again = False
            self.read()

    # ---------------------------------------------------------------- showing
    def view(self, key: str) -> dict:
        kept = self.media.card_views.get(key)
        if not isinstance(kept, dict):
            kept = {}
            self.media.card_views[key] = kept
        planned = key == PLANNED
        kept.setdefault("group", "week" if planned else "none")
        kept.setdefault("sort", "date" if planned else "name")
        kept.setdefault("reverse", planned)
        kept.setdefault("filters", {})
        kept.update(id=key, cards=True, library=True, name=NAMES[key])
        return kept

    def chosen(self) -> dict[str, set[str]]:
        if not self.active:
            return {}
        return {k: set(v) for k, v in self.view(self.active).get("filters", {}).items() if v}

    def set_chosen(self, key: str, values: set[str]) -> None:
        if not self.active:
            return
        view = self.view(self.active)
        view.setdefault("filters", {})[key] = sorted(values)
        self.media.save()
        self.photos.apply_filter()
        self.panel.show_counts()

    def shown_cards(self) -> list[card_notes.Card]:
        """The cards of the entry shown (Planned: those with a Project and a Date)."""
        if self.active == PLANNED:
            return [c for c in self.cards if c.project and c.day is not None]
        return self.cards

    def show(self, key: str) -> None:
        photos, views = self.photos, self.views
        folder = self.folder()
        if folder is None:
            photos.status.setText("No card notes folder (Obsidian vault › Hobbies › Digital Craft Supplies)")
            return
        view = self.view(key)
        views._start(view)
        self.active = key
        photos.model.every_day = None
        photos.hide_labelled = None
        views._show_sort(view.get("sort") or "name")
        views._show_reverse(view.get("reverse", False))
        online = self.online

        def listing() -> list:
            online.clear()
            out = []
            from photo_manager.core.media import kind

            for c in self.shown_cards():
                st = self.index.stats.get(os.path.normcase(c.path)) if c.path else None
                k = kind(c.path) if st is not None else None
                if k is None:
                    continue
                if photo_library.online_only(st):
                    online.add(os.path.normcase(c.path))
                out.append((c.path, k, st))
            seen: set[str] = set()
            return [f for f in out if not (os.path.normcase(f[0]) in seen or seen.add(os.path.normcase(f[0])))]

        photos.model.listing = listing
        photos.model.skip_reading = lambda path: os.path.normcase(path) in online  # (no thumbnail: not downloaded)
        photos.view_passes = self.passes
        photos.search_text = self.search_text
        views.where = str(folder)
        self.panel.refill()
        self.panel.show()
        if not self.read_once:
            photos.status.setText("Reading card notes…")
        self.read()
        photos.open_folder(views.where)
        photos.apply_filter()

    def _reshow(self) -> None:
        """New notes read while shown: the grid lists again (unchanged pictures keep what they had)."""
        photos = self.photos
        photos.open_folder(self.views.where)
        photos.apply_filter()
        skipped = self.index.skipped
        photos.status.setText(f"{len(self.shown_cards()):,} cards" + (
            f"  ·  {skipped:,} notes are only in OneDrive (not on this PC), so they weren't read" if skipped else ""))

    def passes(self, item) -> bool:  # type: ignore[no-untyped-def]
        card = self.by_path.get(os.path.normcase(item.path))
        if card is None:
            return False
        if self.active == PLANNED and not (card.project and card.day):
            return False
        return card_notes.passes(card, self.chosen())

    def search_text(self, item) -> str:  # type: ignore[no-untyped-def]
        card = self.by_path.get(os.path.normcase(item.path))
        if card is None:
            return ""
        return " ".join([card.title, *(v for k in card_notes.FIELDS for v in card.values(k))]).casefold()

    def _meta(self, card: card_notes.Card):  # type: ignore[no-untyped-def]
        from photo_manager.core.metadata import Meta

        d = card.day
        return Meta(date_taken=datetime(d.year, d.month, d.day, 12) if d else None, date_source="card note")

    def copy_edits_to(self, path: str) -> str:
        """Edit's Save on a card from the notes folder: a copy in the Project Life (print) folder, where the album
        work goes on (the user's way); the vault's picture is never changed. "" for any other photo."""
        from .layouts import is_inside

        folder = self.folder()
        if folder is None or not is_inside(os.path.dirname(path), str(folder)):
            return ""
        target = self.media.print_folder
        if not target or not os.path.isdir(target):
            raise PermissionError("Choose your Project Life (print) folder first: a card's edit is saved there, "
                                  "never in your Obsidian vault")
        return target

    def images_folder(self) -> str:
        folder = self.folder()
        return str(folder / card_notes.IMAGES) if folder is not None else ""

    # ---------------------------------------------------------------- the Layouts tab (A)
    def planned_for(self, album: str, first: date, last: date) -> list[card_notes.Card]:
        found = [c for c in self.cards if c.path and c.day is not None and first <= c.day <= last
                 and any(same_album(p, album) for p in c.project)]
        return sorted(found, key=lambda c: (c.date, c.title.casefold()))


def _empty(layout) -> None:  # type: ignore[no-untyped-def]
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()  # (at once: deleteLater waits for the event loop)
            item.widget().deleteLater()
        elif item.layout() is not None:
            _empty(item.layout())
            item.layout().deleteLater()


class FilterPanel(QWidget):
    """The Filter card under the Folders list while a card entry is shown: chips of the notes' own values (several in
    one property: any of them; several properties: all of them), Brand and Kit drop-downs, Clear."""

    def __init__(self, library: CardLibrary) -> None:
        super().__init__()
        from .cards import Card, Cards

        self.library = library
        self.chips: dict[str, list[QPushButton]] = {}
        self.drops: dict[str, QComboBox] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        content = Cards()
        self.count = QLabel("")
        self.count.setStyleSheet("color: palette(placeholder-text);")
        self.card = Card("Filter", self.count)
        content.box.addWidget(self.card)
        content.box.addStretch(1)
        self.scroll.setWidget(content)
        self.body_box = QVBoxLayout()  # (straight in the card: no widget of its own to paint or squeeze)
        self.body_box.setContentsMargins(0, 0, 0, 0)
        self.body_box.setSpacing(4)
        self.card.add(layout=self.body_box)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.clear = QPushButton("Clear")
        self.clear.clicked.connect(self._clear)
        foot.addWidget(self.clear)
        self.card.add(layout=foot)

    def refill(self) -> None:
        from photo_manager.ui.flowlayout import FlowLayout

        _empty(self.body_box)
        self.chips, self.drops = {}, {}
        lib = self.library
        cards = lib.shown_cards()
        chosen = lib.chosen()
        if not lib.read_once:
            note = QLabel("Reading your card notes…")
            note.setStyleSheet("color: palette(placeholder-text);")
            self.body_box.addWidget(note)
            self.count.setText("")
            return
        for key in CHIPS:
            values = card_notes.facets(cards, key)
            if not values:
                continue
            self.body_box.addWidget(self._title(card_notes.TITLES[key]))
            holder = QWidget()
            flow = FlowLayout(holder)
            flow.setContentsMargins(0, 0, 0, 0)
            buttons = []
            picked = {v.casefold() for v in chosen.get(key, set())}
            for value, n in values:
                b = QPushButton(f"{value}  {n}".replace("&", "&&"))  # (& alone would underline the next letter)
                b.setCheckable(True)
                b.setChecked(value.casefold() in picked)
                b.setStyleSheet(CHIP_STYLE)
                b.setProperty("value", value)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.toggled.connect(lambda _on, k=key: self._chips_changed(k))
                flow.addWidget(b)
                buttons.append(b)
            self.chips[key] = buttons
            self.body_box.addWidget(holder)
        for key in DROPS:
            values = card_notes.facets(cards, key)
            if not values:
                continue
            row = QHBoxLayout()
            label = self._title(card_notes.TITLES[key])
            label.setMinimumWidth(40)
            row.addWidget(label)
            combo = QComboBox()
            combo.addItem("Any", "")
            for value, n in sorted(values, key=lambda v: v[0].casefold()):
                combo.addItem(f"{value} ({n})", value)
            now = next(iter(chosen.get(key, set())), "")
            combo.setCurrentIndex(max(0, combo.findData(now)))
            combo.currentIndexChanged.connect(lambda _i, k=key, c=combo: lib.set_chosen(k, {c.currentData()}
                                                                                    if c.currentData() else set()))
            combo.setMinimumContentsLength(6)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            row.addWidget(combo, 1)
            self.drops[key] = combo
            self.body_box.addLayout(row)
        self.show_counts()

    def _title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        return label

    def _chips_changed(self, key: str) -> None:
        self.library.set_chosen(key, {b.property("value") for b in self.chips.get(key, []) if b.isChecked()})

    def _clear(self) -> None:
        lib = self.library
        if not lib.active:
            return
        lib.view(lib.active)["filters"] = {}
        lib.media.save()
        self.refill()
        lib.photos.apply_filter()

    def show_counts(self) -> None:
        lib = self.library
        cards = lib.shown_cards()
        chosen = lib.chosen()
        n = sum(1 for c in cards if c.path and card_notes.passes(c, chosen))
        self.count.setText(f"{n:,} of {sum(1 for c in cards if c.path):,}" if chosen else
                           f"{sum(1 for c in cards if c.path):,} cards")
        self.clear.setEnabled(bool(chosen))
