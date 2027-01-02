"""Photos' cards from Obsidian (0.7.133, the user's request and approved mock-up, options A and B).

"Card library" in the Folders list under Photos, shown in Photos' own grid like the Library (photo_views), so Edit
(recolour, type on it), Fill, the Print basket and Details work on a card as on any photo: every card that has a
note (card_notes; not #archive), and a Filter in the right-hand panel in the Layouts tab's place (Details | Filter;
0.7.134, the user's request) with a chip per option of the user's lists (finding any of its terms), Brand and Kit
drop-downs. The top bar's search looks in the notes too. (0.7.133's Planned cards entry and Layouts' "From Obsidian"
are gone, 0.7.134/0.7.136: the finished cards are in the Project Life folder's weeks and days, the user's way.)
The cards' details come from their notes, not from the pictures (17,000 pictures aren't read): their date taken in
the grid is the note's Date. The notes are read in the background (at start, every 30 minutes, when shown).

Match a week (0.7.157, approved mock-up): the Filter's first card. A week chosen there picks Themes and Colors chips
(its daily notes' and its photos': week_match), the same as in the cards below; "No week" puts everything back."""
from __future__ import annotations

import os
import re
import threading
from datetime import date, datetime, timedelta

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import card_notes, obsidian, photo_library, week_match

LIBRARY = "card-library"
KEYS = (LIBRARY,)
NAMES = {LIBRARY: "Card library"}
CHIPS = ("type", "size", "colors", "themes", "project")  # chips; Brand and Kit are drop-downs (too many values)
ARRANGE = ("type", "size", "colors", "themes", "brand", "kit")  # Sort by / Group by these (0.7.139, the user's request)
ARRANGE_TITLES = {"size": "Card size"}  # (in the Sort/Group boxes, beside Photos' file "Size")
ARRANGE_KEY = "card:"  # (the Sort / Group boxes' data: "card:themes"…)
DROPS = ("brand", "kit")
# What a copy's name adds to its picture's: Print size's, Edit's, and the number a free name gets
_COPY_TAIL = re.compile(r"(?: - \d{1,2}(?:\.\d{1,2})?\s*[x×]\s*\d{1,2}(?:\.\d{1,2})? (?:Border|No)"
                        r"| - journaled| - edited| \(\d+\))$", re.I)
MATCH = "card:match"  # Sort by "Best match", while a week is matched (0.7.157)
WEEK_KEYS = ("themes", "colors")  # what a week chooses
WEEK_TYPES = ("filler", "journaling", "sticker", "stamp")  # Type chips a week lights (0.7.159; papers aren't matched)
WEEKS = 104  # in Match a week's list, back from this one
PICTURE = 44  # the week's small pictures
READ_AGAIN_MS = 30 * 60_000
FIRST_READ_MS = 45_000  # (not while the app is starting)
OUT_STYLE = ("QPushButton { padding: 1px 7px; border: 1px solid #c75050; border-radius: 9px; font-size: 11px;"
             " color: #e08a8a; background: rgba(199, 80, 80, 40); }")  # a chip clicked twice: left out (0.7.165)
CHIP_STYLE = ("QPushButton { padding: 1px 7px; border: 1px solid palette(mid); border-radius: 9px; font-size: 11px; }"
              " QPushButton:checked { background: #4a9e98; border-color: #4a9e98; color: white; }")


class _Relay(QObject):
    progress = Signal(int, int)
    done = Signal(object)


def is_card_view(view: dict | None) -> bool:
    return bool(view and view.get("cards"))


class CardLibrary:
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        from .settings import cache_dir

        self.shell, self.photos, self.media = shell, shell.photos, shell.media
        self.views = shell.photo_views
        self.index = card_notes.Cards(cache_dir() / "card-notes.json")
        self.cards: list[card_notes.Card] = []
        self.by_path: dict[str, card_notes.Card] = {}
        self.by_stem: dict[str, card_notes.Card] = {}  # the picture's name without its ending (note_of)
        self.read_once = False
        self.reading = False
        self._again = False
        self.active = ""  # LIBRARY while shown
        self.online: set[str] = set()
        self._relay = _Relay()
        self._relay.progress.connect(self._progress)
        self._relay.done.connect(self._read_done)
        self.timer = QTimer(self.photos)
        self.timer.timeout.connect(self.read)
        self.timer.start(READ_AGAIN_MS)
        QTimer.singleShot(FIRST_READ_MS, self.read)
        self.panel = FilterPanel(self)
        self.photos.search_text = None  # bars' search: more text to look in for an item
        self.photos.showing_cards = False  # (Layouts: the grid's cards aren't Project Life's prints)
        self.photos.copy_edits_to = self.copy_edits_to  # (Edit's Save: a card's picture is never changed)
        self.photos.journal_folder = self.journal_folder  # (Edit's Text/Picture: the copy goes to Project Life)
        from . import protect

        protect.folders = self.protected_folders
        protect.labelled = self._labelled
        self.photos.open_card_note = self.open_note
        self.photos.grid.selectionModel().selectionChanged.connect(lambda *_: self._note_button())
        self.photos.model.modelReset.connect(self._note_button)  # (another folder: nothing selected)
        protect.install()  # (no untouched card is ever written, renamed, moved, deleted or tagged)
        read = self.photos._read_meta

        def read_meta(paths: list[str], generation: int | None = None) -> dict:
            """A card's details are its note's: its date taken = the note's Date. The picture isn't read. Outside Card
            library too for a labelled card (a label view, e.g. December Daily: 0.7.151)."""
            mine = [p for p in paths if self._from_note(p)]
            if not mine:
                return read(paths, generation)
            if generation is not None and generation != self.photos.model.generation:
                return {}
            others = [p for p in paths if not self._from_note(p)]
            result = read(others, generation) if others else {}
            for p in mine:
                result[p] = self._meta(self.by_path[os.path.normcase(p)])
            return result

        self.photos._read_meta = read_meta
        model = self.photos.model
        regroup = model.regroup

        def regrouping(*args, **kwargs):  # type: ignore[no-untyped-def]
            self._note_metas()  # (a labelled card's day is its note's, whatever was read or kept before)
            return regroup(*args, **kwargs)

        model.regroup = regrouping
        self.photos.labelled_cards = self.labelled_files
        leave = self.views.leave

        def leaving() -> None:
            self.active = ""
            self.photos.search_text = None
            self.photos.showing_cards = False
            self.shell.cards_side(False)
            leave()
            self._arrange_items(False)

        self.views.leave = leaving
        start = self.views._start

        def starting(view: dict) -> None:  # (another view shown straight from this one: not cards any more)
            if not is_card_view(view) and self.active:
                self.active = ""
                self.photos.search_text = None
                self.photos.showing_cards = False
                self.shell.cards_side(False)
            start(view)
            if not is_card_view(view):
                self._arrange_items(False)

        self.views._start = starting
        self.photos.model.group_fn = self._group_of
        self.photos.model.sort_fn = self._sort_of
        self._orders: dict[str, list[str]] = {}
        self._orders_of: int | None = None
        from music_manager.ui.workers import Background

        self.background = Background(1)  # (Match a week's notes and photos)
        self.week_pictures: list[QImage] = []
        self._week_asked = 0
        self._wanted: tuple[object, dict[str, list[set[str]]]] = (None, {})

    # ---------------------------------------------------------------- where
    def folder(self):  # type: ignore[no-untyped-def]
        return card_notes.folder_of(obsidian.vault(self.media.obsidian_vault), self.media.card_notes_folder)

    def entries(self) -> list[tuple[str, str, str]]:
        folder = self.folder()
        if folder is None:
            return []
        name = self.shell.display_name
        return [(LIBRARY, name(LIBRARY, NAMES[LIBRARY]), f"Every card with a note in {folder}")]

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
            self.by_path, self.by_stem = {}, {}
            for c in found:
                if c.path:
                    self.by_path.setdefault(os.path.normcase(c.path), c)
                    self.by_stem.setdefault(os.path.splitext(os.path.basename(c.path))[0].strip().casefold(), c)
            self.read_once = True
            self._note_button()
            self._orders_of = None  # (the groups' order made again)
            self.panel.refill()
            from . import card_picker

            card_picker.cards_read()  # (Insert's picker, if open)
            self.unlabel_old_copies()
            if self.active:
                self._reshow()
                if self.week() and "week_found" not in self.view(self.active):
                    self._look()
            elif (shown := getattr(self.shell.photo_views, "active", None)) and shown.get("label") and \
                    self.shell.kind == "photos":
                self.photos.sync_folder()  # (a label view: its cards with that label come in now)
        if self._again:
            self._again = False
            self.read()

    def unlabel_old_copies(self) -> None:
        """0.7.166 (the user: the IACB copy didn't show in Project Life): Print size copies of cards made before 0.7.165
        took the card's colour label, so Project Life hid them (and they couldn't be picked there to clear it). Their
        label is taken off, as 0.7.165 does for new copies. Only copies in the print folder (+ one level) whose name
        comes from a card's picture ("<card> - 6x4 No.jpg"); the cards themselves are never touched."""
        from .album_copies import originals

        folder = self.media.print_folder
        stems = {os.path.splitext(os.path.basename(c.path))[0].casefold() for c in self.cards if c.path}
        if not folder or not stems or not os.path.isdir(folder) or self.photos.et is None:
            return
        from . import protect

        found = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
            for f in files:
                path = os.path.join(root, f)
                if originals(f) & stems and not protect.protected(path):
                    found.append(path)
            if os.path.relpath(root, folder) != ".":
                dirs[:] = []
        if not found:
            return
        et = self.photos.et

        def work() -> list[str]:
            labels = et.read(found, ["-XMP:Label"])
            return [d["SourceFile"] for d in labels
                    if any(k.endswith("Label") and v for k, v in d.items() if k != "SourceFile")]

        def done(labelled, error) -> None:  # type: ignore[no-untyped-def]
            if error or not labelled:
                return
            from photo_manager.core.metadata import label_args

            self.photos.write_metadata([(p, label_args("")) for p in labelled], "no label on card copies")

        self.photos.bg.run(work, done)

    # ---------------------------------------------------------------- showing
    def view(self, key: str) -> dict:
        kept = self.media.card_views.get(key)
        if not isinstance(kept, dict):
            kept = {}
            self.media.card_views[key] = kept
        kept.setdefault("group", "none")
        kept.setdefault("sort", "name")
        kept.setdefault("reverse", False)
        kept.setdefault("filters", {})
        if kept["sort"] == MATCH and not kept.get("week"):
            kept["sort"] = "name"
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

    def leave_out(self) -> dict[str, set[str]]:
        """Chips clicked twice: cards whose only values are these are left out (0.7.165)."""
        if not self.active:
            return {}
        return {k: set(v) for k, v in self.view(self.active).get("leave_out", {}).items() if v}

    def set_leave_out(self, key: str, values: set[str]) -> None:
        if not self.active:
            return
        self.view(self.active).setdefault("leave_out", {})[key] = sorted(values)
        self.media.save()
        self.photos.apply_filter()
        self.panel.show_counts()

    def shown_cards(self) -> list[card_notes.Card]:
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
        self._arrange_items(True)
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
        photos.showing_cards = True
        views.where = str(folder)
        self.panel.refill()
        self.shell.cards_side(True)
        if not self.read_once:
            photos.status.setText("Reading card notes…")
        self.read()
        self._look()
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

    # ---------------------------------------------------------------- Match a week (0.7.157)
    def week(self) -> str:
        """The week matched ("2026-51"), or ""."""
        return str(self.view(self.active).get("week") or "") if self.active else ""

    def weeks(self) -> list[tuple[str, str]]:
        """(label, "year-number"), this week first."""
        from photo_manager.ui.grid import album_week

        start, out = self.photos.model.week_start, []
        today = day = date.today()
        for _n in range(WEEKS):
            year, number, first, last = album_week(day, start)
            out.append((f"Week {number} · {first:%b} {first.day} – {last:%b} {last.day}"
                        + (f", {year}" if year != today.year else ""), f"{year}-{number}"))
            day = first - timedelta(days=1)
        return out

    def set_week(self, week: str) -> None:
        """Match this week's cards: its chips replace Themes' and Colors', grouped by Type, best match first. "" = no
        week: the chips, group and sort from before."""
        if not self.active or week == self.week():
            return
        view = self.view(self.active)
        self._week_asked += 1
        self.week_pictures = []
        if week:
            if not view.get("week"):
                filters = view["filters"]
                view["week_before"] = {"filters": {k: list(filters.get(k, [])) for k in WEEK_KEYS + ("type",)},
                                       "group": view["group"], "sort": view["sort"], "reverse": view["reverse"]}
            view["week"] = week
            view.pop("week_found", None)
            self.panel.show_week()
            self._look()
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
        self._arranged(before.get("group", "none"), before.get("sort", "name"), before.get("reverse", False))

    def _arranged(self, group: str, sort: str, reverse: bool) -> None:
        view = self.view(self.active)
        view.update(group=group, sort=sort, reverse=reverse)
        self._arrange_items(True)
        self.views._show_sort(sort)
        self.views._show_reverse(reverse)
        self.photos._show_group(group)
        self.media.save()
        self.panel.refill()
        restore = getattr(self.photos, "restore_collapsed", None)
        if restore is not None:
            restore()
        self.photos.apply_filter()

    def _look(self) -> None:
        """The matched week's pictures, themes and colours, in the background. Its chips are chosen only the first
        time: after that they're the user's."""
        week = self.week()
        work = self.week_work(week)
        if work is None:
            return
        self._week_asked += 1
        asked = self._week_asked

        def done(result, _error) -> None:  # type: ignore[no-untyped-def]
            if asked != self._week_asked or not self.active or self.week() != week:
                return  # (another week was chosen meanwhile)
            found, self.week_pictures = result if result is not None else (week_match.Found(), [])
            view = self.view(self.active)
            if "week_found" not in view and not self.read_once:
                return  # (the cards aren't read yet: _read_done looks again)
            if not self.take_found(view, found):
                self.panel.show_week()
                return
            self._arranged(ARRANGE_KEY + "type", MATCH, False)

        self.background.run(work, done)

    def week_work(self, week: str):  # type: ignore[no-untyped-def]
        """The job that reads a week's photos and notes (run it in the background): (Found, small pictures); None
        for no week. Also used by Insert's card picker (card_picker.py)."""
        from .print_size import week_range

        days = week_range(week, self.photos.model.week_start) if week else None
        if days is None:
            return None
        start, last = days
        vault = obsidian.vault(self.media.obsidian_vault)
        prints, roots = self.media.print_folder, self.views.roots()
        meta = self.photos.model.meta_cache
        entries = list(meta.entries.items()) if meta is not None else []
        cache = self.photos.model.cache_dir
        label_of = getattr(self.photos, "label_of", None)

        def work() -> tuple[week_match.Found, list[QImage]]:
            from photo_manager.ui.grid import pil_to_qimage

            from .layouts import week_prints

            photos = list(week_prints(prints, start, last, skip=label_of).paths)  # (Project Life's, not an album's)
            if not photos:
                own = os.path.normcase(os.path.normpath(prints)) if prints else ""
                for root in roots:
                    if os.path.normcase(os.path.normpath(root)) != own:
                        photos += week_match.taken_between(entries, root, start, last)
            found = week_match.look(vault, start, last, photos, cache)
            return found, [pil_to_qimage(im) for _p, im in week_match.spread(found.pictures, 8)]

        return work

    def take_found(self, view: dict, found) -> bool:  # type: ignore[no-untyped-def]
        """A week's themes and colours into view["week_found"]; the first time, its chips are chosen too (Themes,
        Colors, and Type unless chosen: 0.7.159). True when it was the first time."""
        first = "week_found" not in view
        have = {k: {v.casefold() for v, n in card_notes.facets(self.cards, k) if n} for k in WEEK_KEYS}
        shown = {"themes": [t for t in found.themes if t in have["themes"]],
                 "colors": [c for c in found.colors if c in have["colors"]]}
        view["week_found"] = shown
        if not first:
            return False
        view["filters"]["themes"] = sorted(shown["themes"][:week_match.USED_THEMES])
        view["filters"]["colors"] = sorted(shown["colors"][:found.strong])
        # 0.7.159 (the user: so I can see what's chosen): the Type chips it matches light up too, unless
        # Type was already chosen (then that choice stays)
        if not view["filters"].get("type"):
            types = {v.casefold(): v for v, n in card_notes.facets(self.cards, "type") if n}
            view["filters"]["type"] = [types[t] for t in WEEK_TYPES if t in types]
        return True

    def _closeness(self, card: card_notes.Card) -> tuple[int, int]:
        chosen = {k: tuple(self.view(self.active)["filters"].get(k, [])) for k in WEEK_KEYS} if self.active else {}
        if self._wanted[0] != chosen:
            self._wanted = (chosen, {k: [card_notes.chip_pieces(k, v) for v in vs] for k, vs in chosen.items()})
        return week_match.closeness(card, self._wanted[1])

    # ---------------------------------------------------------------- Sort by / Group by a note's values
    def _arrange_items(self, on: bool) -> None:
        """Type, Size, Colors, Themes, Brand and Kit in the Sort and Group boxes while Card library is shown."""
        photos = self.photos
        for combo in (photos.sort_combo, photos.group_combo):
            combo.blockSignals(True)
            for i in reversed(range(combo.count())):
                if str(combo.itemData(i) or "").startswith(ARRANGE_KEY):
                    combo.removeItem(i)
            if on:
                for key in ARRANGE:  # ("Card size": Photos' own "Size" = the file's bytes; 0.7.149)
                    combo.addItem(ARRANGE_TITLES.get(key, card_notes.TITLES[key]), ARRANGE_KEY + key)
                if combo is photos.sort_combo and self.week():
                    combo.addItem("Best match", MATCH)
            now = photos.model.sort_by if combo is photos.sort_combo else photos.model.group_by
            combo.setCurrentIndex(max(0, combo.findData(now)))
            combo.blockSignals(False)
        if not on:
            model = photos.model
            if str(model.group_by).startswith(ARRANGE_KEY):
                model.group_by = "none"
            if str(model.sort_by).startswith(ARRANGE_KEY):
                model.sort_by = photos.settings.sort_by if not str(photos.settings.sort_by).startswith(
                    ARRANGE_KEY) else "name"

    def _order(self, key: str) -> list[str]:
        if self._orders_of != id(self.cards):
            self._orders, self._orders_of = {}, id(self.cards)
        if key not in self._orders:
            self._orders[key] = card_notes.chip_order(self.cards, key)
        return self._orders[key]

    def _group_of(self, item, group_by: str) -> list[tuple[tuple, str]]:  # type: ignore[no-untyped-def]
        """A card's groups for "card:<key>": one per chip that finds it (the Filter's order), else "No <key>"."""
        if not str(group_by).startswith(ARRANGE_KEY):
            return []
        key = group_by[len(ARRANGE_KEY):]
        card = self.by_path.get(os.path.normcase(item.path))
        title = card_notes.TITLES.get(key, key)
        if card is None:
            return [((2,), f"No {title}")]
        if key in card_notes.SPLIT:
            order = self._order(key)
            chips = card_notes.chips_of(card, key, order)
            return [((0, order.index(c)), _shown(c)) for c in chips] or [((1,), f"No {title}")]
        values = card_notes.chips_of(card, key, [])
        return [((0, v.casefold()), v) for v in values] or [((1,), f"No {title}")]

    def _sort_of(self, item, sort_by: str) -> tuple:  # type: ignore[no-untyped-def]
        """Sorted by a card's first chip (the Filter's order) or its Brand/Kit; none last."""
        key = str(sort_by)[len(ARRANGE_KEY):]
        card = self.by_path.get(os.path.normcase(item.path))
        if card is None or not str(sort_by).startswith(ARRANGE_KEY):
            return (2,)
        if sort_by == MATCH:
            return (0, *self._closeness(card))
        if key in card_notes.SPLIT:
            order = self._order(key)
            chips = card_notes.chips_of(card, key, order)
            return (0, order.index(chips[0])) if chips else (1,)
        values = card_notes.chips_of(card, key, [])
        return (0, values[0].casefold()) if values else (1,)

    def passes(self, item) -> bool:  # type: ignore[no-untyped-def]
        card = self.by_path.get(os.path.normcase(item.path))
        if card is None:
            return False
        if card_notes.left_out(card, self.leave_out()):
            return False
        return week_match.passes(card, self.chosen()) if self.week() else card_notes.passes(card, self.chosen())

    def search_text(self, item) -> str:  # type: ignore[no-untyped-def]
        card = self.by_path.get(os.path.normcase(item.path))
        if card is None:
            return ""
        return " ".join([card.title, *(v for k in card_notes.FIELDS for v in card.values(k))]).casefold()

    def _meta(self, card: card_notes.Card):  # type: ignore[no-untyped-def]
        from photo_manager.core.metadata import Meta

        d = card.day
        label = self.media.card_labels.get(os.path.basename(card.path).lower(), "") if card.path else ""
        return Meta(date_taken=datetime(d.year, d.month, d.day, 12) if d else None, date_source="card note",
                    label=label)

    def _from_note(self, path: str) -> bool:
        """path is a card whose details come from its note: every card in Card library, and a labelled card anywhere."""
        card = self.by_path.get(os.path.normcase(path))
        return card is not None and bool(self.active or self.media.card_labels.get(os.path.basename(path).lower()))

    def _note_metas(self) -> None:
        """Before a regroup: each card shown that takes its details from its note gets them (0.7.151: a red card in
        December Daily sat in "No date taken", its picture read instead of its note)."""
        if not self.by_path:
            return
        for item in self.photos.model.all_items:
            if not self._from_note(item.path):
                continue
            card = self.by_path[os.path.normcase(item.path)]
            meta = item.meta
            want = self._meta(card)
            if meta is None or meta.date_source != "card note" or meta.label != want.label or \
                    meta.date_taken != want.date_taken:
                item.meta = want

    def labelled_files(self, label: str) -> list[tuple[str, str, os.stat_result]]:
        """The cards with this colour label, for a label view's listing (0.7.151: December Daily lists its red cards;
        it looked only in Camera Roll and Project Life)."""
        if not label or not self.by_path:
            return []
        from photo_manager.core.media import kind

        names = {n for n, lab in self.media.card_labels.items() if lab == label}
        out = []
        for key, card in self.by_path.items():
            if os.path.basename(card.path).lower() not in names:
                continue
            st = self.index.stats.get(key)
            if st is None:
                try:
                    st = os.stat(card.path)
                except OSError:
                    continue
            k = kind(card.path)
            if k is not None:
                out.append((card.path, k, st))
        return out

    def _note_button(self) -> None:
        """bars' "Note": on while the selected picture has a note, whatever folder is shown (0.7.168)."""
        action = getattr(self.photos, "note_action", None)
        if action is None:
            return
        try:
            paths = self.photos.grid.selected_paths()
        except RuntimeError:  # (the window closed meanwhile)
            return
        if paths and not self.read_once and not self.reading:
            self.read()  # (the notes aren't read yet: just started; _read_done looks again)
        action.setEnabled(bool(paths and self.note_of(paths[0])))

    def note_of(self, path: str) -> str:
        """The note (.md) a picture belongs to ("" = none): a card's, or a copy's of one by its name ("<card> - 6x4
        No.jpg", "<card> - journaled.jpg", a copy of a copy; 0.7.168)."""
        card = self.by_path.get(os.path.normcase(path))
        name = os.path.splitext(os.path.basename(path))[0].strip()
        while card is None:
            card = self.by_stem.get(name.casefold())
            tail = _COPY_TAIL.search(name)
            if tail is None:
                break
            name = name[:tail.start()].strip()
        return card.note if card is not None else ""

    def open_note(self) -> None:
        """The selected card's note in Obsidian (0.7.150, the user's request): obsidian://open?path=…, which
        Obsidian opens in the vault holding it."""
        from urllib.parse import quote

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        paths = self.photos.grid.selected_paths()
        note = self.note_of(paths[0]) if paths else ""
        if not note:
            self.photos.status.setText("Select a card to open its note in Obsidian")
            return
        url = "obsidian://open?path=" + quote(os.path.abspath(note), safe="")
        if not QDesktopServices.openUrl(QUrl(url)):
            self.photos.status.setText("Couldn't open Obsidian (is it installed?)")
            return
        self.photos.status.setText(f"Opened {os.path.basename(note)} in Obsidian")

    def _labelled(self, path: str, label: str) -> None:
        """A card's colour label, written into its picture (protect: the one change allowed), noted here so Card
        library shows it without reading every picture (0.7.149)."""
        key = os.path.basename(path).lower()  # (by name, like the notes find their pictures: the same on every PC)
        labels = dict(self.media.card_labels)
        if label:
            labels[key] = label
        else:
            labels.pop(key, None)
        self.media.card_labels = labels

    def copy_edits_to(self, path: str) -> str:
        """Edit's Save on an untouched card (in the notes' Images folder, the user's rule): a copy in the Project Life
        (print) folder; the card is never changed. "" for any other photo: its edit is saved over it (0.7.143: any
        photo under the notes folder was taken for a card, so Project Life's edits became copies)."""
        from . import protect

        if not protect.protected(path):
            return ""
        target = self.media.print_folder
        if not target or not os.path.isdir(target):
            raise PermissionError("Choose your Project Life (print) folder first: a card's edit is saved there, "
                                  "never in your Obsidian vault")
        return target

    def journal_folder(self) -> str:
        """Where a photo with text or a picture added goes (the user's rule: into Project Life, like Print size)."""
        target = self.media.print_folder
        return target if target and os.path.isdir(target) else ""

    def protected_folders(self) -> list[str]:
        """The untouched cards' folder: the notes' Images (the user's rule), else the notes folder itself."""
        images = self.images_folder()
        if images and os.path.isdir(images):
            return [images]
        folder = self.folder()
        return [str(folder)] if folder is not None else []

    def images_folder(self) -> str:
        folder = self.folder()
        return str(folder / card_notes.IMAGES) if folder is not None else ""

def _shown(chip: str) -> str:
    """A group's heading: the chip with a capital ("christmas" → "Christmas"; "n/a" stays)."""
    return chip if chip == "n/a" else chip[:1].upper() + chip[1:]


def _chip(text: str, value: str, on: bool) -> QPushButton:
    b = QPushButton(text.replace("&", "&&"))  # (& alone would underline the next letter)
    b.setCheckable(True)
    b.setChecked(on)
    b.setStyleSheet(CHIP_STYLE)
    b.setProperty("value", value)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def _empty(layout) -> None:  # type: ignore[no-untyped-def]
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()  # (at once: deleteLater waits for the event loop)
            item.widget().deleteLater()
        elif item.layout() is not None:
            _empty(item.layout())
            item.layout().deleteLater()


class _Weeks(QComboBox):
    """The week list: the mouse wheel scrolls the panel, it doesn't change the week."""

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        event.ignore()


class _Pictures(QWidget):
    """The week's small pictures, as many as fit whole: never makes the panel wider."""

    def __init__(self, images: list[QImage]) -> None:
        super().__init__()
        self.images = images
        self.setFixedHeight(PICTURE)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(20, PICTURE)

    sizeHint = minimumSizeHint  # noqa: N815

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        painter, x, ratio = QPainter(self), 0, self.devicePixelRatioF()
        for image in self.images:
            size = image.size().scaled(PICTURE, PICTURE, Qt.AspectRatioMode.KeepAspectRatio)
            if x + size.width() > self.width():
                break
            small = image.scaled(size * ratio, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            small.setDevicePixelRatio(ratio)
            painter.drawImage(x, (PICTURE - size.height()) // 2, small)
            x += size.width() + 4
        painter.end()


class FilterPanel(QWidget):
    """Card library's Filter (in the right-hand panel, Layouts' place): one card per property (Type, Size, Colors,
    Themes, Project: chips; Brand & Kit: drop-downs in one card; 0.7.138, the user's approved mock-up). Several chips in
    a card: any of them; several cards: all of them. A chip no card has isn't shown; each card's Clear (header,
    while it has a choice) clears it."""

    def __init__(self, library: CardLibrary) -> None:
        super().__init__()
        from .cards import Cards

        self.library = library
        self.chips: dict[str, list[QPushButton]] = {}
        self.drops: dict[str, QComboBox] = {}
        self.clears: dict[tuple[str, ...], QPushButton] = {}
        self.week_chips: dict[str, list[QPushButton]] = {}  # Match a week's: the same choices as chips'
        self.out_rows: dict[str, QWidget] = {}  # each chip card's "Leaving out:" line
        self.week_combo: QComboBox | None = None
        self.week_box: QVBoxLayout | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        content = Cards()
        self.body_box = QVBoxLayout()  # (the cards, made again by refill)
        self.body_box.setContentsMargins(0, 0, 0, 0)
        self.body_box.setSpacing(content.box.spacing())
        content.box.addLayout(self.body_box)
        content.box.addStretch(1)
        self.scroll.setWidget(content)

    def _card(self, title: str, keys: tuple[str, ...]):  # type: ignore[no-untyped-def]
        from .cards import Card

        clear = QPushButton("Clear")
        clear.setFlat(True)
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.setStyleSheet("QPushButton { padding: 0 4px; border: none; color: palette(placeholder-text); }"
                            "QPushButton:hover { color: palette(highlight); }")
        clear.clicked.connect(lambda: self._clear(keys))
        self.clears[keys] = clear
        card = Card(title, clear)
        self.body_box.addWidget(card)
        return card

    def refill(self) -> None:
        from photo_manager.ui.flowlayout import FlowLayout

        _empty(self.body_box)
        self.chips, self.drops, self.clears, self.week_chips = {}, {}, {}, {}
        self.out_rows = {}
        self.week_combo = self.week_box = None
        lib = self.library
        cards = lib.shown_cards()
        chosen = lib.chosen()
        if not lib.read_once:
            note = QLabel("Reading your card notes…")
            note.setStyleSheet("color: palette(placeholder-text);")
            self.body_box.addWidget(note)
            return
        if lib.active:
            self._week_card()
        for key in CHIPS:
            picked = {v.casefold() for v in chosen.get(key, set())}
            values = [(v, n) for v, n in card_notes.facets(cards, key) if n or v.casefold() in picked]
            if key == "themes":  # (A to Z, n/a last: the user's request)
                values.sort(key=lambda c: (c[0].casefold() == "n/a", c[0].casefold()))
            if not values:
                continue
            card = self._card(card_notes.TITLES[key], (key,))
            holder = QWidget()
            flow = FlowLayout(holder)
            flow.setContentsMargins(0, 0, 0, 0)
            buttons = []
            for value, n in values:
                b = _chip(f"{value}  {n}", value, value.casefold() in picked)
                b.setProperty("words", f"{value}  {n}")
                b.clicked.connect(lambda _on, k=key, v=value: self._cycle(k, v))
                flow.addWidget(b)
                buttons.append(b)
            self.chips[key] = buttons
            card.add(holder)
            out_row = QWidget()  # "Leaving out:" its chips clicked twice (0.7.165), at the card's foot
            out_row.setVisible(False)
            self.out_rows[key] = out_row
            card.add(out_row)
        drops = [(key, card_notes.facets(cards, key)) for key in DROPS]
        drops = [(k, v) for k, v in drops if v]
        if drops:
            card = self._card(" & ".join(card_notes.TITLES[k] for k, _v in drops), tuple(k for k, _v in drops))
            for key, values in drops:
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
                combo.currentIndexChanged.connect(lambda _i, k=key, c=combo: lib.set_chosen(
                    k, {c.currentData()} if c.currentData() else set()))
                combo.setMinimumContentsLength(6)
                combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                row.addWidget(combo, 1)
                self.drops[key] = combo
                card.add(layout=row)
        self.show_counts()

    # ---------------------------------------------------------------- Match a week
    def _week_card(self) -> None:
        from .cards import Card

        lib = self.library
        card = Card("Match a week")
        combo = self.week_combo = _Weeks()
        combo.addItem("No week", "")
        weeks = lib.weeks()
        now = lib.week()
        if now and all(key != now for _label, key in weeks):  # (older than the list goes)
            year, number = now.split("-")
            weeks.append((f"Week {number}, {year}", now))
        for label, key in weeks:
            combo.addItem(label, key)
        combo.setCurrentIndex(max(0, combo.findData(now)))
        combo.setMaxVisibleItems(20)
        combo.setMinimumContentsLength(6)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.activated.connect(lambda _i: lib.set_week(combo.currentData()))
        card.add(combo)
        self.week_box = QVBoxLayout()
        self.week_box.setContentsMargins(0, 0, 0, 0)
        self.week_box.setSpacing(6)
        card.add(layout=self.week_box)
        self.body_box.addWidget(card)
        self.show_week()

    def _week_values(self, key: str) -> list[str]:
        """What the week has, strongest first, then anything else chosen: both boxes always agree."""
        lib = self.library
        found = list((lib.view(lib.active).get("week_found") or {}).get(key, []))
        return found + sorted(v for v in lib.chosen().get(key, set()) if v not in found)

    def show_week(self) -> None:
        """The matched week's pictures and chips (nothing with No week, or while it's being read)."""
        from photo_manager.ui.flowlayout import FlowLayout

        lib = self.library
        if self.week_box is None or not lib.active:
            return
        _empty(self.week_box)
        self.week_chips = {}
        view = lib.view(lib.active)
        if not view.get("week") or "week_found" not in view:
            return
        if lib.week_pictures:
            self.week_box.addWidget(_Pictures(lib.week_pictures))
        for key in WEEK_KEYS:
            values = self._week_values(key)
            if not values:
                continue
            self.week_box.addWidget(self._title(card_notes.TITLES[key]))
            holder = QWidget()
            flow = FlowLayout(holder)
            flow.setContentsMargins(0, 0, 0, 0)
            picked = lib.chosen().get(key, set())
            self.week_chips[key] = []
            for value in values:
                b = _chip(value, value, value in picked)
                b.toggled.connect(lambda on, k=key, v=value: self._week_chip(k, v, on))
                flow.addWidget(b)
                self.week_chips[key].append(b)
            self.week_box.addWidget(holder)

    def _week_chip(self, key: str, value: str, on: bool) -> None:
        chosen = self.library.chosen().get(key, set())
        self.library.set_chosen(key, chosen | {value} if on else chosen - {value})

    def _agree(self) -> None:
        """Every chip shows what's chosen, here and in Match a week."""
        lib = self.library
        chosen = lib.chosen()
        if lib.week() and any([b.property("value") for b in self.week_chips.get(k, [])] != self._week_values(k)
                              for k in WEEK_KEYS) and "week_found" in lib.view(lib.active):
            self.show_week()
        for chips in (self.chips, self.week_chips):
            for key, buttons in chips.items():
                picked = {v.casefold() for v in chosen.get(key, set())}
                for b in buttons:
                    b.blockSignals(True)
                    b.setChecked(b.property("value").casefold() in picked)
                    b.blockSignals(False)

    def _title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        return label

    def _chips_changed(self, key: str) -> None:
        self.library.set_chosen(key, {b.property("value") for b in self.chips.get(key, []) if b.isChecked()})

    def _cycle(self, key: str, value: str) -> None:
        """A chip's click (the user's approved mock-up A, 0.7.165): off → shown (teal) → left out when it's the card's
        only one (red) → off."""
        lib = self.library
        chosen, out = lib.chosen().get(key, set()), lib.leave_out().get(key, set())
        if value in out:
            lib.set_leave_out(key, out - {value})
        elif value in chosen:
            lib.set_chosen(key, chosen - {value})
            lib.set_leave_out(key, out | {value})
        else:
            lib.set_chosen(key, chosen | {value})
        self.show_counts()

    def _show_out(self) -> None:
        """Left-out chips red ("✕ only christmas"), and each card's "Leaving out:" line at its foot."""
        from photo_manager.ui.flowlayout import FlowLayout

        out = self.library.leave_out()
        for key, buttons in self.chips.items():
            gone = out.get(key, set())
            for b in buttons:
                value = b.property("value")
                if value in gone:
                    b.setText(f"✕ only {b.property('words')}".replace("&", "&&"))
                    b.setStyleSheet(OUT_STYLE)
                    b.blockSignals(True)
                    b.setChecked(False)
                    b.blockSignals(False)
                else:
                    b.setText(str(b.property("words")).replace("&", "&&"))
                    b.setStyleSheet(CHIP_STYLE)
            row = self.out_rows.get(key)
            if row is None:
                continue
            if row.layout() is None:
                flow = FlowLayout(row)
                flow.setContentsMargins(0, 2, 0, 0)
            flow = row.layout()
            _empty(flow)
            if gone:
                flow.addWidget(QLabel("Leaving out:"))
                for value in sorted(gone, key=str.casefold):
                    x = QPushButton(f"only {value}  ✕".replace("&", "&&"))
                    x.setStyleSheet(OUT_STYLE)
                    x.setCursor(Qt.CursorShape.PointingHandCursor)
                    x.setToolTip("Show them again")
                    x.setProperty("value", value)
                    x.clicked.connect(lambda _on, k=key, v=value: self._cycle(k, v))
                    flow.addWidget(x)
            row.setVisible(bool(gone))

    def _clear(self, keys: tuple[str, ...] | None = None) -> None:
        """Clear one card's choices (keys), or all of them."""
        lib = self.library
        if not lib.active:
            return
        filters = lib.view(lib.active).setdefault("filters", {})
        out = lib.view(lib.active).setdefault("leave_out", {})
        for key in keys if keys is not None else list(filters):
            filters.pop(key, None)
        for key in keys if keys is not None else list(out):
            out.pop(key, None)
        lib.media.save()
        self.refill()
        (getattr(lib, "refilter", None) or lib.photos.apply_filter)()

    def show_counts(self) -> None:
        """Each card's Clear shows while it has a choice; the chips in Match a week agree with the cards'."""
        self._agree()
        self._show_out()
        chosen, out = self.library.chosen(), self.library.leave_out()
        for keys, clear in self.clears.items():
            clear.setVisible(any(chosen.get(k) or out.get(k) for k in keys))
