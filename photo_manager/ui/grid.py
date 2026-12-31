"""Thumbnail grid: model (with optional group headers), painting and view."""

from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PIL import Image
from PySide6.QtCore import (
    QAbstractListModel, QModelIndex, QObject, QRect, QRunnable, QSize, Qt,
    QThreadPool, QTimer, Signal,
)
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from ..core import dates, thumbs
from ..core.meta_cache import MetaCache
from ..core.media import kind
from ..core.metadata import LABELS, Meta, format_duration
from ..core.templates import follows_pattern

THUMB_PIXELS = 320  # generated once, scaled down for display
INFO_LINE = 16
HEADER_HEIGHT = 34
# Media Manager ("Year, then month", the Library): a year's heading a little bigger than the months' (the user's
# choice: the month headings as big as the week ones)
YEAR_BIGGER = 4   # points over the font (a month/week heading: 1)
YEAR_EXTRA = 8    # px taller
MONTH_INDENT = 14

LABEL_COLORS = {
    "Red": QColor("#e5484d"),
    "Yellow": QColor("#f5c400"),
    "Green": QColor("#30a46c"),
    "Blue": QColor("#3e8ef7"),
    "Purple": QColor("#8e4ec6"),
}

EMPTY_DAY = QColor("#f0a04b")  # Media Manager: a December Daily day with nothing yet (approved mock-up)
STARTED_DAY = QColor("#c9b458")  # … some of its pockets filled

GROUPS = {
    "none": "No grouping",
    "day": "Day taken",
    "week": "Week taken",
    "month": "Month taken",
    "yearmonth": "Year, then month",  # Media Manager: the Library (a year heading over its months)
    "label": "Label",
    "type": "File type",
    "folder": "Subfolder",  # Media Manager: the open folder's subfolders too, a group each
    "size": "Template size",  # Media Manager: by the size a file's name starts with ("3x4 - …")
}

# Media Manager's "Template size" groups (as its Photo Templates tab): the page-protector layouts ("PL …")
# first, then these sizes, any other size, and the files whose names have none.
SIZE_ORDER = ["3x4", "6x4", "3x8", "4x4", "6x8", "6x12"]
LAYOUTS_GROUP, NO_SIZE = "Layouts (PL)", "No size in the name"


def size_key(name: str) -> tuple[tuple, str]:
    stem = os.path.splitext(name)[0].strip()
    if stem.upper().startswith("PL"):
        return (0,), LAYOUTS_GROUP
    m = re.match(r"(\d+)\s*[x×]\s*(\d+)", stem, re.IGNORECASE)
    if not m:
        return (3,), NO_SIZE
    size = f"{m.group(1)}x{m.group(2)}"
    if size in SIZE_ORDER:
        return (1, SIZE_ORDER.index(size)), size
    return (2, int(m.group(1)), int(m.group(2))), size

TOP_FOLDER = "In this folder"  # the "Subfolder" group of the files not in a subfolder


def scan_media(folder: str, subfolders: bool = False) -> list[tuple[str, str, os.stat_result]]:
    """(path, kind, stat) of the photos and videos in folder (and, Media Manager's "Subfolder" grouping,
    in its subfolders: not hidden ones like .thumbnails or $RECYCLE.BIN)."""
    found: list[tuple[str, str, os.stat_result]] = []
    dirs: list[str] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if subfolders and not entry.name.startswith((".", "$", "@", "#")):
                            dirs.append(entry.path)
                        continue
                    if not entry.is_file():
                        continue
                    k = kind(entry.name)
                    if k:
                        found.append((entry.path, k, entry.stat()))
                except OSError:
                    continue
    except OSError:
        return found
    for sub in sorted(dirs):
        found.extend(scan_media(sub, True))
    return found

# Extra lines that can be shown under each filename.
INFO_FIELDS = {
    "date": "Date taken",
    "size": "Dimensions",
    "filesize": "File size",
    "keywords": "Keywords",
    "location": "Location",  # Media Manager (0.7.153): city, state, country
    "label": "Label",  # Media Manager (0.7.153)
}

ItemRole = Qt.ItemDataRole.UserRole + 1


@dataclass
class Item:
    path: str
    kind: str
    size: int
    mtime: float
    meta: Meta | None = None
    thumb: QPixmap | None = None
    thumb_state: str = "none"  # none | pending | done | failed
    extra: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


@dataclass
class GroupHeader:
    title: str
    paths: list[str]
    collapsed: bool = False
    empty: bool = False  # Media Manager: a day with nothing yet (every_day)
    note: str = ""       # Media Manager: said after the title instead of the count ("3 of 5 pockets")
    started: bool = False  # … in STARTED_DAY (some of the day's pockets filled)
    year: bool = False   # Media Manager ("yearmonth"): a year's heading, over its month headings
    parent: str = ""     # … a month's year (folded with it)
    shown: str = ""      # … drawn instead of the title (a month: "December"; its title "December 2026" is unique)


def pil_to_qimage(im: Image.Image) -> QImage:
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    data = im.tobytes("raw", "RGBA")
    return QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888).copy()


class _ThumbSignals(QObject):
    ready = Signal(str, int, object)  # path, generation, QImage | None


class _ThumbTask(QRunnable):
    def __init__(self, signals: _ThumbSignals, path: str, generation: int, cache_dir: Path | None):
        super().__init__()
        self.signals, self.path, self.generation, self.cache_dir = signals, path, generation, cache_dir

    def run(self) -> None:
        im = thumbs.thumbnail(self.path, THUMB_PIXELS, self.cache_dir)
        self.signals.ready.emit(self.path, self.generation, pil_to_qimage(im) if im else None)


def _natural_key(name: str) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name.casefold())]


# Media Manager: Meta made up without reading the file (the Library's online-only files dated by name, Card library's
# cards dated by their note): never kept in the meta cache, so a folder never opens with them as if read
NOT_KEPT = {"name", "card note"}
DATE_GROUPS = ("day", "week", "month", "yearmonth")  # (their "No date taken" group stays last when reversed)


def group_key(item: Item, group_by: str, week_start: str) -> tuple[tuple, str]:
    """(sort key, header title) for an item under a grouping mode."""
    meta = item.meta
    if group_by == "label":
        # One group per exact combination, e.g. "Red ⭐", "⭐ 🔖", "No label".
        label = meta.label if meta else ""
        color = LABELS.index(label) if label in LABELS else len(LABELS)
        star = bool(meta and meta.starred)
        mark = bool(meta and meta.bookmarked)
        parts = ([label] if color < len(LABELS) else []) + (["⭐"] if star else []) + (["🔖"] if mark else [])
        return (color, not star, not mark), "  ".join(parts) or "No label"
    if group_by == "type":
        label = type_label(item.path)
        return (item.kind == "video", label), label or "Other"
    if group_by == "size":
        return size_key(item.name)
    if group_by == "folder":  # its subfolder of the open folder (Week 1, Week 2… in number order)
        sub = item.extra.get("subfolder", "")
        return ((1, *_natural_key(sub)) if sub else (0,)), (sub or TOP_FOLDER)
    dt = meta.date_taken if meta else None
    if dt is None:
        return ((1,), "No date taken")
    if group_by == "day":
        return ((0, dt.year, dt.month, dt.day), f"{dt:%A, %B} {dt.day}, {dt.year}")
    if group_by in ("month", "yearmonth"):
        return ((0, dt.year, dt.month), f"{dt:%B %Y}")
    # week: the user's scrapbook weeks (album_week)
    year, number, start, end = album_week(dt.date(), week_start)
    title = (f"Week {number}  ·  {start:%a, %b} {start.day}  –  {end:%a, %b} {end.day}, {end.year}")
    return ((0, start.toordinal()), title)


def album_week(day: date, week_start: str = "sunday") -> tuple[int, int, date, date]:
    """Media Manager: (year, week number, first day, last day) as the user's scrapbook counts weeks. Each year
    starts its own Week 1 on January 1; a first week shorter than 4 days is part of Week 1 with the next full
    week (2026: Thu Jan 1 – Sat Jan 10; 2027: Fri Jan 1 – Sat Jan 9); the last week ends on December 31."""
    year = day.year
    jan1 = date(year, 1, 1)
    offset = (jan1.weekday() + 1) % 7 if week_start == "sunday" else jan1.weekday()
    short = (7 - offset) % 7  # days before the first full week
    first_end = jan1 + timedelta(days=(short + 6) if 0 < short < 4 else (short - 1) if short else 6)
    dec31 = date(year, 12, 31)
    if day <= first_end:
        return year, 1, jan1, min(first_end, dec31)
    n = (day - first_end).days - 1
    start = first_end + timedelta(days=1 + n // 7 * 7)
    return year, 2 + n // 7, start, min(start + timedelta(days=6), dec31)


def album_week_dates(year: int, number: int, week_start: str = "sunday") -> tuple[date, date] | None:
    """The first and last day of the year's Week number (None if the year has no such week)."""
    first = album_week(date(year, 1, 1), week_start)
    if number == 1:
        return first[2], first[3]
    start = first[3] + timedelta(days=1 + 7 * (number - 2))
    if start.year != year:
        return None
    return start, min(start + timedelta(days=6), date(year, 12, 31))


def week_number(week_start_day: date, week_start: str) -> tuple[int, int]:
    """(year, week number) for a week beginning on week_start_day.

    Monday weeks use ISO 8601 numbering. Sunday weeks use the US convention:
    week 1 is the week containing January 1.
    """
    if week_start == "monday":
        iso = week_start_day.isocalendar()
        return iso[0], iso[1]
    year = (week_start_day + timedelta(days=6)).year  # the week belongs to the year it ends in
    jan1 = date(year, 1, 1)
    first = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)
    return year, (week_start_day - first).days // 7 + 1


class PhotoModel(QAbstractListModel):
    """Rows are photos, plus a header row before each group when grouping is on."""

    def __init__(self, cache_dir: Path | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.all_items: list[Item] = []      # every photo in the folder
        self.items: list[Item] = []          # the ones shown (filtered), in display order
        self.rows: list[Item | GroupHeader] = []
        self.filter_fn = None                # Item -> bool, or None for no filter
        self._by_path: dict[str, Item] = {}
        self.folder = ""
        self.generation = 0
        self.sort_by = "name"
        self.reverse = False  # Media Manager: the Sort reversed (newest first, Z-A, biggest first; groups too)
        self.group_by = "none"
        self.week_start = "sunday"
        self.collapsed: set[str] = set()  # titles of collapsed groups
        # Media Manager (December Daily): grouped by day, every day of this month shows, empty ones too
        self.every_day: int | None = None
        self.every_day_year = 0
        self.cache_dir = cache_dir
        self._row_of: dict[str, int] = {}
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max(2, min(6, (os.cpu_count() or 4) - 1)))
        self._signals = _ThumbSignals()
        self._signals.ready.connect(self._on_thumb)
        # Media Manager: what was read from each photo, kept between folders and runs (see meta_cache)
        self.listing = None  # Media Manager: a label view's own list of photos (see scan)
        self.with_subfolders = None  # Media Manager: folder -> True = its subfolders always listed (Camera Roll)
        self.skip_reading = None  # Media Manager (the Library): path -> True for a file not to be read (only online)
        # Media Manager (Card library): groupings/sorts of its own — group_fn(item, group_by) -> [(key, title)…] for a
        # group_by not in GROUPS (an item may be in several groups: shown once in each), sort_fn(item, sort_by) -> key
        self.group_fn = None
        self.sort_fn = None
        self._rows_of: dict[str, list[int]] = {}
        self.row_groups: list[str] = []
        self.meta_cache = MetaCache(cache_dir.parent / "photo-meta.json" if cache_dir is not None else None)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(5000)
        self._save_timer.timeout.connect(self.meta_cache.save)

    # -- loading -----------------------------------------------------------

    def load_folder(self, folder: str) -> None:
        self._pool.clear()
        self.generation += 1
        # Media Manager: what's already known about an unchanged file (its dates, keywords, thumbnail) is kept, so
        # F5 or coming back doesn't put everything in "No date taken" until it's read again.
        old = {os.path.normcase(i.path): i for i in self.all_items}
        items = []
        for path, k, st in self.scan(folder):
            known = old.get(os.path.normcase(path))
            if known is not None and known.size == st.st_size and known.mtime == st.st_mtime:
                if known.thumb_state == "pending":  # (its thumbnail work was just cancelled)
                    known.thumb_state = "none"
                known.path = path
                items.append(known)
            else:
                item = Item(path, k, st.st_size, st.st_mtime)
                item.meta = self.meta_cache.get(path, st.st_size, st.st_mtime)  # known from before: no wait
                if item.meta is not None and item.meta.date_source in NOT_KEPT:  # (a stand-in kept by 0.7.140 or
                    item.meta = None  # older: read it properly)
                items.append(item)
        self.folder = folder
        self.all_items = items
        self.regroup()

    def scan(self, folder: str) -> list[tuple[str, str, os.stat_result]]:
        """What load_folder/sync_folder list. Media Manager: a label view lists its own photos (listing), from
        any folder."""
        if self.listing is not None:
            return self.listing()
        always = self.with_subfolders is not None and self.with_subfolders(folder)
        return scan_media(folder, subfolders=always or self.group_by == "folder")

    def regroup(self) -> None:
        """Re-sort and rebuild group headers (resets the view; callers restore selection)."""
        self.beginResetModel()
        self._by_path = {os.path.normcase(i.path): i for i in self.all_items}
        self.items = [i for i in self.all_items if self.filter_fn is None or self.filter_fn(i)]
        self._sort_items()
        rows: list[Item | GroupHeader] = []
        row_groups: list[str] = []
        custom = self.group_fn is not None and self.group_by not in GROUPS and self.group_by != "none"
        if custom or (self.group_by in GROUPS and self.group_by != "none"):
            groups: dict[tuple, tuple[str, list[Item]]] = {}
            for item in self.items:
                if custom:
                    for key, title in self.group_fn(item, self.group_by) or []:
                        groups.setdefault(key, (title, []))[1].append(item)
                    continue
                if self.group_by == "folder":
                    try:
                        sub = os.path.relpath(os.path.dirname(item.path), self.folder) if self.folder else "."
                    except ValueError:  # (a label view's photo on another drive)
                        sub = os.path.dirname(item.path)
                    item.extra["subfolder"] = "" if sub == "." else sub
                key, title = group_key(item, self.group_by, self.week_start)
                groups.setdefault(key, (title, []))[1].append(item)
            if self.every_day and self.group_by == "day":
                for day in self.month_days():
                    key = (0, day.year, day.month, day.day)
                    groups.setdefault(key, (f"{day:%A, %B} {day.day}, {day.year}", []))
            ordered: list[Item] = []
            placed: set[int] = set()
            keys = sorted(groups)
            if self.reverse:  # (groups too; "No date taken" stays last)
                keys = [k for k in reversed(keys) if k != (1,) or self.group_by not in DATE_GROUPS] + \
                       [k for k in keys if k == (1,) and self.group_by in DATE_GROUPS]
            years = self.group_by == "yearmonth"
            for key in keys:
                title, members = groups[key]
                year = str(key[1]) if years and key[0] == 0 else ""
                if years and key[0] == 0 and not any(isinstance(r, GroupHeader) and r.year and r.title == year
                                                     for r in rows):
                    in_year = [i.path for k in keys if k[0] == 0 and k[1] == key[1] for i in groups[k][1]]
                    rows.append(GroupHeader(year, in_year, year in self.collapsed, year=True))
                header = GroupHeader(title, [m.path for m in members], title in self.collapsed, not members)
                if years and year:
                    header.parent, header.shown = year, title.rsplit(" ", 1)[0]
                rows.append(header)
                row_groups.append("")
                for m in members:
                    if custom:  # (in several groups: the first is its own; all kept for is_hidden)
                        if id(m) in placed:
                            m.extra["groups"].append(title)
                            continue
                        placed.add(id(m))
                        m.extra["groups"] = [title]
                    else:
                        m.extra.pop("groups", None)
                    m.extra["group"] = title
                    if years:
                        m.extra["year"] = year
                    else:
                        m.extra.pop("year", None)
                rows.extend(members)
                row_groups.extend([title] * len(members))
                ordered.extend(members)
            if custom:
                seen_ids: set[int] = set()
                ordered = [i for i in ordered if not (id(i) in seen_ids or seen_ids.add(id(i)))]
            self.items = ordered
        else:
            rows = list(self.items)
            row_groups = [""] * len(rows)
            for item in self.items:
                item.extra.pop("group", None)
                item.extra.pop("groups", None)
        self.rows = rows
        self.row_groups = row_groups
        self._rows_of = {}
        for n, r in enumerate(rows):
            if isinstance(r, Item):
                self._rows_of.setdefault(os.path.normcase(r.path), []).append(n)
        self._row_of = {k: v[0] for k, v in self._rows_of.items()}
        self.endResetModel()

    def month_days(self) -> list[date]:
        """Media Manager: every day of the every_day month, in the year most of its photos are from (else this year)."""
        month = self.every_day or 12
        years = Counter(i.meta.date_taken.year for i in self.all_items
                        if i.meta and i.meta.date_taken and i.meta.date_taken.month == month)
        year = years.most_common(1)[0][0] if years else date.today().year
        self.every_day_year = year
        first = date(year, month, 1)
        days = []
        while first.month == month:
            days.append(first)
            first += timedelta(days=1)
        return days

    @property
    def grouped(self) -> bool:
        return self.group_by != "none"

    def needs_regroup_for_meta(self) -> bool:
        return self.sort_by == "date" or self.group_by not in ("none",) or self.filter_fn is not None

    @property
    def filtered(self) -> bool:
        return self.filter_fn is not None

    def _sort_items(self) -> None:
        if self.sort_by == "date":
            # Media Manager (Bug 45): the dates themselves, not .timestamp() — Windows can't make a timestamp of a date
            # before 1970 (OSError: [Errno 22] Invalid argument), and the Library has every old photo in Pictures.
            self.items.sort(key=lambda i: (
                (0, i.meta.date_taken.replace(tzinfo=None)) if i.meta and i.meta.date_taken else (1,),
                _natural_key(i.name)))
        elif self.sort_by == "modified":
            self.items.sort(key=lambda i: (i.mtime, _natural_key(i.name)))
        elif self.sort_by == "size":
            self.items.sort(key=lambda i: (i.size, _natural_key(i.name)))
        elif self.sort_fn is not None and self.sort_by not in ("name", "date", "modified", "size"):
            self.items.sort(key=lambda i: (self.sort_fn(i, self.sort_by), _natural_key(i.name)))
        else:
            self.items.sort(key=lambda i: _natural_key(i.name))
        if self.reverse:  # Media Manager: reversed, but photos with no date taken stay at the end
            undated = [i for i in self.items if self.sort_by == "date" and not (i.meta and i.meta.date_taken)]
            gone = {id(i) for i in undated}
            self.items = [i for i in reversed(self.items) if id(i) not in gone] + undated

    # -- Qt model API -------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if index.isValid() and isinstance(self.rows[index.row()], GroupHeader):
            return Qt.ItemFlag.NoItemFlags
        return super().flags(index) | Qt.ItemFlag.ItemIsDragEnabled

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # type: ignore[override]
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row = self.rows[index.row()]
        if isinstance(row, GroupHeader):
            if role == ItemRole:
                return row
            if role == Qt.ItemDataRole.DisplayRole:
                return row.title
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return row.name
        if role == Qt.ItemDataRole.ToolTipRole:
            return row.path
        if role == ItemRole:
            if row.thumb_state == "none":
                self._request_thumb(row)
            return row
        return None

    # -- lookups -----------------------------------------------------------

    def row_of(self, path: str) -> int:
        return self._row_of.get(os.path.normcase(path), -1)

    def item(self, path: str) -> Item | None:
        """The photo with this path (also when the filter hides it)."""
        return self._by_path.get(os.path.normcase(path))

    def item_at(self, row: int) -> Item | None:
        if 0 <= row < len(self.rows):
            r = self.rows[row]
            return r if isinstance(r, Item) else None
        return None

    def header_at(self, row: int) -> GroupHeader | None:
        if 0 <= row < len(self.rows):
            r = self.rows[row]
            return r if isinstance(r, GroupHeader) else None
        return None

    def rows_of(self, path: str) -> list[int]:
        """Media Manager: every row showing this file (Card library's groupings show a card in each of its groups)."""
        return self._rows_of.get(os.path.normcase(path), [])

    def row_hidden(self, row: int) -> bool:
        """Media Manager: this row is inside a collapsed group (by the row's own group)."""
        r = self.rows[row] if 0 <= row < len(self.rows) else None
        if not isinstance(r, Item):
            return False
        group = self.row_groups[row] if row < len(self.row_groups) else ""
        if group and "groups" in r.extra:
            return self.grouped and group in self.collapsed
        return self.is_hidden(r)

    def is_hidden(self, item: Item) -> bool:
        """True when the item is inside a collapsed group."""
        if "groups" in item.extra:  # (Media Manager: in several groups: hidden when all of them are collapsed)
            return self.grouped and all(g in self.collapsed for g in item.extra["groups"])
        return self.grouped and (item.extra.get("group") in self.collapsed or
                                 (self.group_by == "yearmonth" and item.extra.get("year") in self.collapsed))

    def visible_items(self) -> list[Item]:
        return [i for i in self.items if not self.is_hidden(i)]

    def first_item_row(self) -> int:
        visible = self.visible_items()
        return self.row_of(visible[0].path) if visible else -1

    def neighbour(self, path: str, delta: int) -> Item | None:
        """The photo delta steps away in display order (skipping headers and collapsed groups)."""
        items = self.visible_items()
        keys = [os.path.normcase(i.path) for i in items]
        try:
            pos = keys.index(os.path.normcase(path))
        except ValueError:
            return None
        target = pos + delta
        return items[target] if 0 <= target < len(items) else None

    def set_collapsed(self, title: str, collapsed: bool) -> None:
        if collapsed:
            self.collapsed.add(title)
        else:
            self.collapsed.discard(title)
        for row, r in enumerate(self.rows):
            if isinstance(r, GroupHeader) and r.title == title:
                r.collapsed = collapsed
                self._changed(row)

    def group_titles(self) -> list[str]:
        return [r.title for r in self.rows if isinstance(r, GroupHeader)]

    # -- updates -----------------------------------------------------------

    def _changed(self, row: int) -> None:
        idx = self.index(row)
        self.dataChanged.emit(idx, idx)

    def _request_thumb(self, item: Item) -> None:
        if self.skip_reading is not None and self.skip_reading(item.path):  # (reading it would download it)
            item.thumb_state = "failed"
            return
        item.thumb_state = "pending"
        self._pool.start(_ThumbTask(self._signals, item.path, self.generation, self.cache_dir))

    def _on_thumb(self, path: str, generation: int, image: QImage | None) -> None:
        if generation != self.generation:
            return
        item = self.item(path)
        if item is None:
            return
        if image is None or image.isNull():
            item.thumb_state = "failed"
        else:
            item.thumb = QPixmap.fromImage(image)
            item.thumb_state = "done"
        for row in self.rows_of(path):
            self._changed(row)

    def set_meta(self, metas: dict[str, Meta]) -> bool:
        """Store metadata. Callers should regroup() afterwards if needs_regroup_for_meta().
        Media Manager: returns whether any photo's metadata is different from what it had (e.g. from meta_cache)."""
        changed = False
        for path, meta in metas.items():
            item = self.item(path)
            if item is not None:
                if meta.date_source not in NOT_KEPT:  # Media Manager: a stand-in (not read from the file): not kept
                    self.meta_cache.put(item.path, item.size, item.mtime, meta)
                if item.meta == meta:
                    continue
                changed = True
                item.meta = meta
                for row in self.rows_of(path):
                    self._changed(row)
        if self.meta_cache.dirty:
            self._save_timer.start()
        return changed

    def refresh_file(self, path: str) -> None:
        item = self.item(path)
        if not item:
            return
        try:
            st = os.stat(path)
            item.size, item.mtime = st.st_size, st.st_mtime
        except OSError:
            pass

    def shutdown(self, timeout_ms: int = 5000) -> None:
        """Drop queued thumbnails and wait for the ones being made (called when closing)."""
        self.generation += 1  # results that still arrive are ignored
        self._pool.clear()
        self.meta_cache.save()
        self._pool.waitForDone(timeout_ms)

    def add_path(self, path: str) -> Item | None:
        """Add a new file (e.g. a cropped copy). Callers regroup() afterwards."""
        k = kind(path)
        if not k or self.item(path):
            return None
        try:
            st = os.stat(path)
        except OSError:
            return None
        item = Item(path, k, st.st_size, st.st_mtime)
        self.all_items.append(item)
        self._by_path[os.path.normcase(path)] = item
        return item

    def reload_thumb(self, path: str) -> None:
        """The image itself changed (e.g. cropped): drop the thumbnail so it's remade."""
        item = self.item(path)
        if item:
            item.thumb, item.thumb_state = None, "none"
            for row in self.rows_of(path):
                self._changed(row)

    def remove_paths(self, paths: list[str]) -> None:
        gone = {os.path.normcase(p) for p in paths}
        self.all_items = [i for i in self.all_items if os.path.normcase(i.path) not in gone]
        self.regroup()

    def rename_paths(self, renames: dict[str, str]) -> None:
        for old, new in renames.items():
            item = self.item(old)
            if item:
                item.path = new
        self.regroup()


TYPE_COLORS = {
    "JPG": "#3b82f6", "JPEG": "#3b82f6", "JPE": "#3b82f6",
    "PNG": "#16a34a",
    "HEIC": "#ea580c", "HEIF": "#ea580c",
    "WEBP": "#8b5cf6",
    "AVIF": "#db2777",
    "GIF": "#0d9488",
    "TIF": "#64748b", "TIFF": "#64748b", "BMP": "#64748b",
}
VIDEO_TYPE_COLOR = "#dc2626"
MISNAMED_COLOR = QColor("#f59e0b")


def type_label(path: str) -> str:
    ext = os.path.splitext(path)[1].lstrip(".").upper()
    return {"JPEG": "JPG", "JPE": "JPG", "TIFF": "TIF", "HEIF": "HEIC"}.get(ext, ext)


def paint_label_frame(painter: QPainter, target: QRect, meta: Meta | None, scale: float = 1.0) -> None:
    """Colored frame around the image for its color label."""
    color = LABEL_COLORS.get(meta.label if meta else "")
    if color is None:
        return
    painter.save()
    pad = round(2 * scale)
    painter.setPen(QPen(color, 4 * scale))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(target.adjusted(-pad, -pad, pad, pad), 3 * scale, 3 * scale)
    painter.restore()


EMOJI_FAMILIES = ["Segoe UI Emoji", "Noto Color Emoji", "Apple Color Emoji"]


def emoji_font(pixel_size: int) -> QFont:
    font = QFont()
    font.setFamilies(EMOJI_FAMILIES)
    font.setPixelSize(max(8, pixel_size))
    return font


MISSING_COLOR = QColor("#f59e0b")  # Media Manager: the "!" on a photo missing data


# Media Manager: folders whose photos are never marked as missing data (the print folder: Print size copies,
# not the "real" photos). A function, so a changed print folder counts at once.
MISSING_SKIP = lambda: []  # noqa: E731


def missing_data(item: "Item", name_regex) -> list[str]:  # type: ignore[no-untyped-def]
    """Media Manager: what a photo is missing — its name in the rename format, keywords, a location
    (City / State / Country). Only photos whose details are known (read) are checked."""
    if item.kind != "image" or item.meta is None:
        return []
    path = os.path.normcase(os.path.abspath(item.path))
    for folder in MISSING_SKIP():
        if folder and path.startswith(os.path.normcase(os.path.abspath(folder)) + os.sep):
            return []
    out = []
    if name_regex is not None and not follows_pattern(item.name, name_regex):
        out.append("Name not in your rename format")
    if not item.meta.keywords:
        out.append("Keywords: none")
    if not (getattr(item.meta, "city", "") or getattr(item.meta, "state", "") or getattr(item.meta, "country", "")):
        out.append("Location: no City, State or Country")
    return out


def draw_basket(painter: QPainter, c) -> None:  # type: ignore[no-untyped-def]
    """Media Manager: the Print sheet basket's mark (approved mock-up): a white line basket in circle c."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainterPath

    painter.save()
    pen = QPen(QColor("white"))
    pen.setWidthF(max(1.2, c.width() * 0.075))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    x, y, w, h = c.x(), c.y(), c.width(), c.height()
    from PySide6.QtCore import QRectF

    painter.drawArc(QRectF(x + w * 0.30, y + h * 0.20, w * 0.40, h * 0.42), 0, 180 * 16)  # handle
    painter.drawLine(QPointF(x + w * 0.20, y + h * 0.44), QPointF(x + w * 0.80, y + h * 0.44))  # rim
    body = QPainterPath()
    body.moveTo(x + w * 0.24, y + h * 0.44)
    body.lineTo(x + w * 0.32, y + h * 0.76)
    body.lineTo(x + w * 0.68, y + h * 0.76)
    body.lineTo(x + w * 0.76, y + h * 0.44)
    painter.drawPath(body)
    painter.drawLine(QPointF(x + w * 0.27, y + h * 0.59), QPointF(x + w * 0.73, y + h * 0.59))  # weave
    for fx in (0.43, 0.57):
        painter.drawLine(QPointF(x + w * fx, y + h * 0.46), QPointF(x + w * fx, y + h * 0.74))
    painter.restore()


def draw_album(painter: QPainter, c) -> None:  # type: ignore[no-untyped-def]
    """Media Manager: "a copy is in Project Life" (approved mock-up, option B): a white open album in circle c."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainterPath

    painter.save()
    pen = QPen(QColor("white"))
    pen.setWidthF(max(1.2, c.width() * 0.075))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    x, y, w, h = c.x(), c.y(), c.width(), c.height()
    for side in (-1, 1):
        path = QPainterPath()
        path.moveTo(x + w * 0.5, y + h * 0.36)
        path.quadTo(x + w * (0.5 + side * 0.14), y + h * 0.28, x + w * (0.5 + side * 0.28), y + h * 0.32)
        path.lineTo(x + w * (0.5 + side * 0.28), y + h * 0.70)
        path.quadTo(x + w * (0.5 + side * 0.14), y + h * 0.66, x + w * 0.5, y + h * 0.74)
        painter.drawPath(path)
    painter.drawLine(QPointF(x + w * 0.5, y + h * 0.36), QPointF(x + w * 0.5, y + h * 0.74))
    painter.restore()


ALBUM_COLOR = QColor("#4a9e98")


def paint_flags(painter: QPainter, target: QRect, meta: Meta | None, scale: float = 1.0,
                missing: bool = False, basket: bool = False, in_album: bool = False) -> None:
    """⭐ for Star and 🔖 for Bookmark (the same emoji as the Labels buttons), top-left;
    ✨ bottom-right on a photo saved from Media Manager's Edit window. Media Manager: basket = in the Print sheet
    basket (drawn after the !); in_album = a print copy of it is in the Project Life folder (blue, after the basket)."""
    if meta is None and not basket and not in_album:
        return
    from PySide6.QtCore import QRectF

    s = scale
    size = 18 * s
    pad = 3 * s
    # Bottom-right, right to left: ✨ (edited), 🖨 (printed from Media Manager's Print sheet).
    marks = (["✨"] if getattr(meta, "edited", False) else []) + (["🖨"] if getattr(meta, "printed", False) else [])
    marks += ["!"] if missing else []  # Media Manager: missing data (an orange !)
    marks += ["basket"] if basket else []  # Media Manager: in the Print sheet basket
    marks += ["album"] if in_album else []  # Media Manager: a copy saved to Project Life
    for n, mark in enumerate(marks):
        step = n * (size + 2 * pad + 3 * s)
        circle = QRectF(target.right() - 4 * s - size - 2 * pad - step, target.bottom() - 4 * s - size - 2 * pad,
                        size + 2 * pad, size + 2 * pad)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(MISSING_COLOR if mark == "!" else ALBUM_COLOR if mark == "album" else QColor(0, 0, 0, 140))
        painter.drawEllipse(circle)
        if mark == "album":
            draw_album(painter, circle)
            painter.restore()
            continue
        if mark == "basket":
            draw_basket(painter, circle)
            painter.restore()
            continue
        if mark == "!":
            bold = QFont()
            bold.setPixelSize(round(size * 0.85))
            bold.setBold(True)
            painter.setFont(bold)
            painter.setPen(QColor("#1e1e1e"))
        else:
            painter.setFont(emoji_font(round(size * 0.8)))
            painter.setPen(QColor("white"))
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, mark)
        painter.restore()
    if meta is None or not (meta.starred or meta.bookmarked):
        return
    icons = (["⭐"] if meta.starred else []) + (["🔖"] if meta.bookmarked else [])
    width = len(icons) * size + (len(icons) + 1) * pad
    pill = QRectF(target.left() + 4 * s, target.top() + 4 * s, width, size + 2 * pad)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 140))  # dark backing so they show on any photo
    painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
    painter.setFont(emoji_font(round(size * 0.85)))
    painter.setPen(QColor("white"))
    x = pill.left() + pad
    for icon in icons:
        painter.drawText(QRectF(x, pill.top() + pad, size, size), Qt.AlignmentFlag.AlignCenter, icon)
        x += size + pad
    painter.restore()


def paint_type_badge(painter: QPainter, target: QRect, path: str, kind: str, base_font: QFont,
                     scale: float = 1.0) -> None:
    """Colored file-type label (JPG, PNG, HEIC, MP4…) in the top-right corner of the image."""
    label = type_label(path)
    if not label:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont(base_font)
    font.setBold(True)
    font.setPointSizeF(max(6.5, base_font.pointSizeF() - 2) * scale)
    painter.setFont(font)
    width = painter.fontMetrics().horizontalAdvance(label) + round(10 * scale)
    height = round(16 * scale)
    badge = QRect(target.right() - width - round(3 * scale), target.top() + round(4 * scale), width, height)
    color = QColor(VIDEO_TYPE_COLOR if kind == "video" else TYPE_COLORS.get(label, "#475569"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(badge, 3 * scale, 3 * scale)
    painter.setPen(QColor("white"))
    painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)
    painter.restore()


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, view: "ThumbGrid"):
        super().__init__(view)
        self.view = view
        self.thumb_size = 160
        self.info_fields: list[str] = ["date"]
        self.show_name = True  # Media Manager (0.7.153): the name line can be off (under_photos.py)
        self.display_format = dates.DEFAULT_DISPLAY_FORMAT
        self.show_type_badges = True
        self.name_regex = None  # files whose names don't match get highlighted
        self.in_basket = None  # Media Manager: path -> in the Print sheet basket (basket.py)
        self.in_album = None  # Media Manager: path -> a print copy of it is in Project Life (album_copies.py)

    def helpEvent(self, event, view, option, index) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        """Media Manager: hovering over a photo missing data says what's missing."""
        item = index.data(ItemRole)
        if isinstance(item, Item) and self.name_regex is not None:
            missing = missing_data(item, self.name_regex)
            if missing:
                from PySide6.QtWidgets import QToolTip

                QToolTip.showText(event.globalPos(), "Missing:\n• " + "\n• ".join(missing) + "\n\n" + item.path, view)
                return True
        return super().helpEvent(event, view, option, index)

    def is_misnamed(self, item: Item) -> bool:
        return self.name_regex is not None and not follows_pattern(item.name, self.name_regex)

    def sizeHint(self, option, index) -> QSize:  # type: ignore[override]
        # Media Manager (Bug 48): not index.data(ItemRole), which asks for the thumbnail: a whole layout (32,000 photos)
        # then asked for every one at once
        rows = self.view.photo_model().rows
        row = rows[index.row()] if 0 <= index.row() < len(rows) else None
        if isinstance(row, GroupHeader):
            width = self.view.viewport().width() - 2 * self.view.spacing() - 2
            return QSize(max(width, 100), HEADER_HEIGHT + (YEAR_EXTRA if row.year else 0))
        return QSize(self.thumb_size + 16, self.text_height())

    def text_height(self) -> int:
        """The tile's height: the picture, the name (unless off) and the lines under it."""
        return self.thumb_size + (38 if self.show_name else 18) + INFO_LINE * len(self.info_fields)

    def _info_lines(self, item: Item) -> list[str]:
        meta = item.meta
        lines = []
        for f in self.info_fields:
            if f == "date":
                if meta is None:
                    lines.append("…")
                else:
                    lines.append(dates.format_display(meta.date_taken, self.display_format) or "no date taken")
            elif f == "size":
                lines.append(meta.image_size if meta and meta.image_size else "")
            elif f == "filesize":
                mb = item.size / 1_048_576
                lines.append(f"{mb:.1f} MB" if mb >= 0.1 else f"{item.size // 1024} KB")
            elif f == "keywords":
                lines.append(", ".join(meta.keywords) if meta else "")
            elif f == "location":
                lines.append(", ".join(p for p in (getattr(meta, "city", ""), getattr(meta, "state", ""),
                                                   getattr(meta, "country", "")) if p) if meta else "")
            elif f == "label":
                lines.append(meta.label if meta else "")
        return lines

    def paint(self, painter: QPainter, option, index) -> None:  # type: ignore[override]
        row = index.data(ItemRole)
        if isinstance(row, GroupHeader):
            self._paint_header(painter, option, row)
            return
        item: Item = row
        if item is None:
            return
        view = option.widget
        if isinstance(view, QListView) and view.isRowHidden(index.row()):
            # Media Manager: a photo in a collapsed group. Qt still repaints it when its thumbnail arrives, at the
            # top-left corner (where a hidden row "is"), which left it piled up over the group headings.
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect: QRect = option.rect.adjusted(3, 3, -3, -3)
        palette = option.palette
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(palette.highlight().color())
            painter.drawRoundedRect(rect, 6, 6)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(palette.alternateBase().color())
            painter.drawRoundedRect(rect, 6, 6)

        size = self.thumb_size
        box = QRect(rect.x() + (rect.width() - size) // 2, rect.y() + 5, size, size)
        if item.thumb is not None:
            scaled = item.thumb.size().scaled(box.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, scaled.width(), scaled.height())
            target.moveCenter(box.center())
            painter.drawPixmap(target, item.thumb)
        else:
            painter.setPen(palette.mid().color())
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(8, 8, -8, -8), 4, 4)
            painter.setPen(palette.text().color())
            text = {"pending": "…", "failed": "no preview"}.get(item.thumb_state, "")
            if item.kind == "video" and item.thumb_state == "failed":
                text = "video"
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            target = box

        paint_label_frame(painter, target, item.meta)

        if item.kind == "video":
            badge = QRect(target.left() + 4, target.bottom() - 22, 26, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 170))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor("white"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "▶")
            length = format_duration(item.meta.duration if item.meta else None)
            if length:  # how long the video is, opposite the ▶
                width = option.fontMetrics.horizontalAdvance(length) + 12
                chip = QRect(target.right() - width - 4, target.bottom() - 22, width, 18)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 170))
                painter.drawRoundedRect(chip, 4, 4)
                painter.setPen(QColor("white"))
                painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, length)

        missing = bool(missing_data(item, self.name_regex)) if self.name_regex is not None else False
        basket = self.in_basket is not None and self.in_basket(item.path)  # Media Manager: Print sheet basket
        in_album = self.in_album is not None and self.in_album(item.path)  # Media Manager: copy in Project Life
        paint_flags(painter, target, item.meta, missing=missing, basket=basket, in_album=in_album)

        if self.show_type_badges:
            paint_type_badge(painter, target, item.path, item.kind, option.font)

        text_color = palette.highlightedText().color() if selected else palette.text().color()
        text_rect = QRect(rect.x() + 4, box.bottom() + 6, rect.width() - 8, 20)
        # (Media Manager: a misnamed photo gets the ! in its corner, not an orange "⚠ name")
        painter.setPen(text_color)
        painter.setFont(QFont(option.font))
        if self.show_name:
            name = option.fontMetrics.elidedText(item.name, Qt.TextElideMode.ElideMiddle, text_rect.width())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)

        lines = self._info_lines(item)
        if lines:
            small = QFont(option.font)
            small.setPointSizeF(max(7.0, option.font.pointSizeF() - 1))
            painter.setFont(small)
            dim = QColor(text_color)
            dim.setAlphaF(0.72)
            painter.setPen(dim)
            y = text_rect.top() + (19 if self.show_name else 0)
            metrics = painter.fontMetrics()
            for line in lines:
                r = QRect(text_rect.x(), y, text_rect.width(), INFO_LINE)
                painter.drawText(r, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                                 metrics.elidedText(line, Qt.TextElideMode.ElideRight, r.width()))
                y += INFO_LINE
        painter.restore()

    def _paint_header(self, painter: QPainter, option, header: GroupHeader) -> None:
        painter.save()
        rect = option.rect.adjusted(4, 2, -4, -2)
        # Headers are "disabled" items (not selectable); draw them in normal colours.
        text_color = option.palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Text)
        mid_color = option.palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Mid)
        font = QFont(option.font)
        font.setBold(True)
        font.setPointSizeF(option.font.pointSizeF() + (YEAR_BIGGER if header.year else 1))
        painter.setFont(font)
        if header.parent:  # (a month under its year: a little in)
            rect = rect.adjusted(MONTH_INDENT, 0, 0, 0)
        own = EMPTY_DAY if header.empty else STARTED_DAY if header.started else None
        painter.setPen(own or text_color)
        title = ("▸  " if header.collapsed else "▾  ") + (header.shown or header.title)
        n = len(header.paths)
        count = "  ·  " + (header.note or ("nothing yet" if header.empty else
                                          (f"{n:,} photos and videos" if n != 1 else "1 photo or video") if header.year else str(n)))
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        width = painter.fontMetrics().horizontalAdvance(title)
        painter.setFont(QFont(option.font))
        dim = QColor(own or text_color)
        if own is None:
            dim.setAlphaF(0.6)
        painter.setPen(dim)
        painter.drawText(rect.adjusted(width, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, count)
        painter.setPen(QPen(mid_color, 1))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.restore()


class ThumbGrid(QListView):
    drag_finished = Signal(list)  # paths that were dragged

    def __init__(self, model: PhotoModel, parent=None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.setModel(model)
        self.delegate = ThumbDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        # Must come AFTER setMovement(Static): Qt switches dragging off when movement is Static,
        # which turned a drag into a rubber-band selection.
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setUniformItemSizes(False)  # group headers are full width
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setLayoutMode(QListView.LayoutMode.Batched)
        self.setBatchSize(300)
        self.setSpacing(4)
        self.setMouseTracking(True)
        self.setWordWrap(False)
        # Smooth scrolling: the default (a whole row per wheel step) jumps too far.
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._update_scroll_step()
        model.modelReset.connect(self.apply_hidden)

    def apply_hidden(self) -> None:
        """Hide the photos of collapsed groups."""
        model = self.photo_model()
        sel = self.selectionModel()
        for row, r in enumerate(model.rows):
            hidden = (isinstance(r, Item) and model.row_hidden(row)) or \
                (isinstance(r, GroupHeader) and bool(r.parent) and r.parent in model.collapsed)  # (its year folded)
            if self.isRowHidden(row) != hidden:
                self.setRowHidden(row, hidden)
            if hidden and sel.isRowSelected(row):
                sel.select(model.index(row), sel.SelectionFlag.Deselect)
        current = model.item_at(self.currentIndex().row())
        if current and model.is_hidden(current):
            sel.setCurrentIndex(model.index(-1), sel.SelectionFlag.NoUpdate)

    def toggle_group(self, title: str) -> None:
        model = self.photo_model()
        model.set_collapsed(title, title not in model.collapsed)
        self.apply_hidden()
        self.relayout()

    def set_all_groups(self, collapsed: bool) -> None:
        model = self.photo_model()
        for title in model.group_titles():
            model.set_collapsed(title, collapsed)
        self.apply_hidden()
        self.relayout()

    def startDrag(self, supported_actions) -> None:  # type: ignore[no-untyped-def]
        """Drag the selected files (onto a folder in the app, or out to Explorer)."""
        from PySide6.QtCore import QMimeData, QUrl
        from PySide6.QtGui import QDrag

        paths = self.selected_paths()
        if not paths:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        drag = QDrag(self)
        drag.setMimeData(mime)
        item = self.photo_model().item(self.current_path() or paths[0])
        if item and item.thumb is not None:
            drag.setPixmap(item.thumb.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))
        drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, Qt.DropAction.MoveAction)
        self.drag_finished.emit(paths)

    def selectAll(self) -> None:
        """Ctrl+A selects only what you can see (not photos in collapsed groups)."""
        self.select_paths([i.path for i in self.photo_model().visible_items()],
                          current=self.current_path())

    def updateGeometries(self) -> None:
        super().updateGeometries()  # Qt resets the step here; put ours back
        self._update_scroll_step()

    def _update_scroll_step(self) -> None:
        # One wheel notch scrolls 3 steps; make that about a third of a row.
        row = self.delegate.text_height()
        self.verticalScrollBar().setSingleStep(max(10, row // 9))

    def photo_model(self) -> PhotoModel:
        return self.model()  # type: ignore[return-value]

    def set_thumb_size(self, size: int) -> None:
        self.delegate.thumb_size = size
        self._update_scroll_step()
        self.relayout()

    def set_info_fields(self, fields: list[str]) -> None:
        self.delegate.info_fields = [f for f in INFO_FIELDS if f in fields]
        self._update_scroll_step()
        self.relayout()

    def relayout(self) -> None:
        self.scheduleDelayedItemsLayout()
        self.viewport().update()

    def photo_at(self, pos) -> QModelIndex:  # type: ignore[no-untyped-def]
        """Media Manager (Bug 35): the shown photo under pos, by the tiles as drawn. Qt's own hit test sometimes
        missed the first photo of a group (a click did nothing until something else was done)."""
        model = self.photo_model()
        index = self.indexAt(pos)
        if index.isValid() and isinstance(model.item_at(index.row()), Item) and not self.isRowHidden(index.row()) \
                and self.visualRect(index).contains(pos):
            return index
        for row, r in enumerate(model.rows):
            if isinstance(r, Item) and not self.isRowHidden(row):
                found = model.index(row)
                if self.visualRect(found).contains(pos):
                    return found
        return QModelIndex()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        photo = self.photo_at(pos)
        index = photo if photo.isValid() else self.indexAt(pos)
        header = self.photo_model().header_at(index.row()) if index.isValid() else None
        if header is not None and event.button() == Qt.MouseButton.LeftButton:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.select_paths(header.paths, add=True)  # Ctrl+click: select the group
            else:
                self.toggle_group(header.title)  # click: collapse / expand
            return
        if header is not None:
            return  # right-click on a header: handled by the context menu
        super().mousePressEvent(event)
        self._make_sure(event, photo)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self._make_sure(event, self.photo_at(event.position().toPoint()))

    def _make_sure(self, event: QMouseEvent, photo: QModelIndex) -> None:
        """Media Manager (Bug 35): a plain click always selects the photo it's on."""
        plain = not event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        sel = self.selectionModel()
        if photo.isValid() and plain and event.button() == Qt.MouseButton.LeftButton and not sel.isSelected(photo):
            sel.setCurrentIndex(photo, sel.SelectionFlag.ClearAndSelect)

    def select_paths(self, paths: list[str], add: bool = False, current: str | None = None) -> None:
        model = self.photo_model()
        sel = self.selectionModel()
        if not add:
            sel.clearSelection()
        first = None
        for path in paths:  # (Media Manager: the first shown row of a file that's in several groups)
            row = next((r for r in model.rows_of(path) if not self.isRowHidden(r)), -1)
            if row >= 0 and not self.isRowHidden(row):
                sel.select(model.index(row), sel.SelectionFlag.Select)
                first = first if first is not None else row
        target = next((r for r in model.rows_of(current) if not self.isRowHidden(r)), -1) if current else first
        if target is not None and target >= 0 and self.isRowHidden(target):
            target = first
        if target is not None and target >= 0:
            sel.setCurrentIndex(model.index(target), sel.SelectionFlag.NoUpdate)

    def selected_paths(self) -> list[str]:
        model = self.photo_model()
        rows = sorted(i.row() for i in self.selectionModel().selectedIndexes())
        return list(dict.fromkeys(item.path for item in (model.item_at(r) for r in rows) if item))  # (Media Manager:
        # a card shown in two groups is one file)

    def current_path(self) -> str | None:
        item = self.photo_model().item_at(self.currentIndex().row())
        return item.path if item else None
