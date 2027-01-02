"""Photos' label views (the user's approved mock-up): a label saved as its own Folders-list entry, e.g. "Mini album"
= the Red photos in Project Life. Clicking it shows only those photos, grouped and sorted its own way, with its own
Filter; the folder's own view (its Filter, grouping and sort) is left as it was and comes back when you leave.
Since 0.7.65 (the user's request) a view shows its label's photos from more than one folder; since 0.7.68 those are
Camera Roll and the print folder (Project Life) only (label_index: looked through in the background when a view is
shown and every 30 minutes).

A view: {"id", "name", "folder", "label", "group", "sort"} in MediaSettings.photo_views.
A saved filter (0.7.117, the user's request: like Music's saved searches) is a view too: {"id", "name", "kind":
"filter", "folder" (or "library": True), "filters", "search", "group", "sort", "reverse"} = that folder with that
Filter and those search words, shown with its own grouping and sort.
"""

from __future__ import annotations

import copy
import os
import threading
import uuid

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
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

from . import day_plan, photo_library
from .december_daily import DayStrip, is_december_daily
from .label_index import LabelIndex, common_folder, roots_of

LABELS = ["Red", "Yellow", "Green", "Blue", "Purple"]
KEY = "view:"
LOOK_AGAIN_MS = 30 * 60_000
LOOK_WHILE_SHOWN_MS = 60_000


class _Relay(QObject):
    progress = Signal(int, int)
    finished = Signal(bool)


def _same(a: str, b: str) -> bool:
    return bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


class PhotoViews:
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        self.shell = shell
        self.photos = shell.photos
        self.media = shell.media
        self.active: dict | None = None
        self._main: dict = {}  # the folder's own Filter and sort, while a view is shown
        self.where = ""  # the folder a view is shown as (what its roots have in common)
        from .settings import cache_dir

        self.index = LabelIndex(cache_dir() / "photo-labels.json")
        self.looking = False
        self._relay = _Relay()
        self._relay.progress.connect(self._progress)
        self._relay.finished.connect(self._looked)
        self.timer = QTimer(shell.photos)
        self.timer.timeout.connect(self.look)
        self.timer.start(LOOK_AGAIN_MS)
        self.soon = QTimer(shell.photos)  # while a view is shown: new files in its folders come in within a minute
        self.soon.timeout.connect(lambda: self.look() if self.active and not self.active.get("library") else None)
        self.soon.start(LOOK_WHILE_SHOWN_MS)
        QTimer.singleShot(60_000, self.look)  # (not while the app is starting)
        photos = self.photos
        photos.view_passes = None  # bars' search filter asks this too
        photos.hide_labelled = None  # the Project Life folder itself: its labelled photos are hidden (see _plain)
        photos.save_label_view = self.new
        photos.label_of = self.label_of  # (the Layouts tab: a labelled photo isn't regular Project Life)
        photos.hides_label = self.hides  # (0.7.166: which labels Project Life leaves out)
        open_folder, set_group = photos.open_folder, photos.set_group

        def opening(folder: str) -> None:
            if self.active and not _same(folder, self.where):
                self.leave()  # somewhere else: the view ends
            open_folder(folder)
            if self.active:
                self._apply_group()
            elif self._plain(folder) or photos.hide_labelled is not None:
                photos.apply_filter()

        def grouping(key: str) -> None:
            if not self.active:
                set_group(key)
                return
            self.active["group"] = key
            self.media.save()
            if (key == "folder") != (photos.model.group_by == "folder"):  # subfolders' files in or out
                photos.open_folder(self.where)
            else:
                self._apply_group()

        photos.open_folder, photos.set_group = opening, grouping
        self.online: set[str] = set()  # the Library's files only in OneDrive (not read: photo_library)
        read = photos._read_meta

        def read_meta(paths: list[str], generation: int | None = None) -> dict:
            skip = photos.model.skip_reading
            if skip is None or not any(skip(p) for p in paths):
                return read(paths, generation)
            if generation is not None and generation != photos.model.generation:
                return {}
            from photo_manager.core.metadata import Meta

            result = read([p for p in paths if not skip(p)], generation)
            for p in paths:
                if skip(p):
                    result[p] = Meta(date_taken=photo_library.date_of(p), date_source="name")
            return result

        photos._read_meta = read_meta
        self.strip = DayStrip(photos, self.media)  # December Daily
        photos.day_strip = self.strip  # (the Layouts and Templates tabs read the day from it)
        photos.sort_combo.currentIndexChanged.connect(self._sorted)

    # -------------------------------------------------------------- the Folders list
    def entries(self) -> list[tuple[str, str, str]]:
        return [(KEY + v["id"], v["name"],
                 filter_tip(v) if is_filter(v) else f"The {v['label']} photos in every folder")
                for v in self.media.photo_views]

    def find(self, key: str) -> dict | None:
        return next((v for v in self.media.photo_views if KEY + v["id"] == key), None)

    # -------------------------------------------------------------- showing one
    # -------------------------------------------------------------- where the photos are
    def roots(self) -> list[str]:
        """Where views look (the user's choice, 0.7.68: all of Pictures took too long): Camera Roll and the print
        folder (Project Life). Camera Roll = a Photos favourite of that name, else OneDrive's Pictures › Camera Roll."""
        from .faces.scan import pictures_folder

        camera = next((f for f in self.photos.settings.favorites
                       if os.path.basename(os.path.normpath(f)).casefold() == "camera roll"), "")
        if not camera and (pictures := pictures_folder()):
            camera = os.path.join(pictures, "Camera Roll")
        return roots_of([camera, self.media.print_folder])

    def copied(self, dest: str, label: str) -> None:
        """Print size or Fill saved a copy that has label (copied from its photo): known at once, and shown now in
        the view for that label (the user's request: it didn't show until a refresh)."""
        if not label:
            return
        try:
            st = os.stat(dest)
        except OSError:
            return
        self.index.note(dest, st.st_size, st.st_mtime, label)
        self.index.save()
        if self.active and self.active.get("label") == label:
            self.photos.sync_folder()
        if getattr(self.shell, "folder_counts", None) is not None:
            self.shell._show_counts()

    def hides(self, label: str) -> bool:
        """Project Life leaves out this label's photos (the user's rule, 0.7.68) unless its label view's "Hide these
        photos in Project Life" is off (0.7.166). A label with no view, or any view that hides: hidden."""
        if not label:
            return False
        views = [v for v in self.media.photo_views if not is_filter(v) and v.get("label") == label]
        return not views or any(v.get("hide_in_pl", True) for v in views)

    def label_of(self, path: str) -> str:
        """A photo's label as far as Photos (its meta cache) or the label index knows it ("" = none or not known).
        Safe from a background thread (only reads)."""
        try:
            st = os.stat(path)
        except OSError:
            return ""
        key = os.path.normcase(path)
        e = self.photos.model.meta_cache.entries.get(key)
        if e and e[0] == st.st_size and e[1] == st.st_mtime and isinstance(e[2], dict):
            return str(e[2].get("label") or "")
        e = self.index.entries.get(key)
        if e and e[1] == st.st_size and e[2] == st.st_mtime:
            return str(e[3] or "")
        return ""

    def look(self) -> None:
        """Look through the roots again (in the background); the view showing is brought up to date after."""
        if self.looking:
            return
        roots = self.roots()
        if not roots:
            return
        self.looking = True
        entries = self.photos.model.meta_cache.entries  # (only read there; replaced, never changed, in place)
        settings, index, relay = self.photos.settings, self.index, self._relay

        def known(path: str, size: int, mtime: float) -> str | None:
            e = entries.get(os.path.normcase(path))
            if e and e[0] == size and e[1] == mtime and isinstance(e[2], dict):
                return str(e[2].get("label") or "")
            return None

        def work() -> None:
            from photo_manager.app import start_exiftool

            from .faces.engine import online_only

            et, changed = None, False
            try:
                et = start_exiftool(settings)
                changed = index.refresh(roots, known, et, online_only, lambda d, t: relay.progress.emit(d, t))
            except Exception:  # noqa: BLE001 - looked at again next time
                pass
            finally:
                if et is not None:
                    et.close()
            try:
                relay.finished.emit(changed)
            except RuntimeError:  # closed meanwhile
                pass

        threading.Thread(target=work, daemon=True).start()

    def stop(self) -> None:
        self.index.stopped = True

    def _progress(self, done: int, total: int) -> None:
        if self.active and total:
            self.photos.status.setText(f"Looking for labelled photos in every folder: {done:,} of {total:,}…")

    def _looked(self, changed: bool) -> None:
        self.looking = False
        try:
            if self.active and not self.active.get("library"):
                self.photos.sync_folder()  # (photos labelled elsewhere since come in)
                self.photos._show_count()
            if getattr(self.shell, "folder_counts", None) is not None:
                self.shell._show_counts()
        except RuntimeError:  # (the window closed meanwhile)
            pass

    def show_library(self) -> None:
        """Photos' Library: every photo in its folder and all its folders, by year then month (photo_library)."""
        photos = self.photos
        folder = photo_library.root(self.media)
        if not folder:
            photos.status.setText("No Library folder: choose one with ⚙ › Library folder…")
            return
        view = photo_library.view(self.media)
        self._start(view)
        photos.model.every_day = None
        photos.view_passes = None
        self._show_sort(view.get("sort") or "date")
        self._show_reverse(view.get("reverse", True))
        online = self.online
        photos.model.listing = lambda: photo_library.listing(folder, online)
        photos.model.skip_reading = lambda path: os.path.normcase(path) in online
        photos.hide_labelled = None
        self.where = folder
        photos.open_folder(folder)
        photos.apply_filter()

    def _start(self, view: dict) -> None:
        photos = self.photos
        if self.active is None:
            self._main = {"filters": copy.deepcopy(photos.filters), "sort": photos.settings.sort_by,
                          "reverse": self.media.sort_reverse}
        self.active = view
        photos.filters = {"types": set(), "labels": set(), "needs_rename": False, "no_keywords": False,
                          "printed": False, "not_printed": False, "missing": False}  # its own Filter

    def show(self, view: dict) -> None:
        if is_filter(view):
            self.show_filter(view)
            return
        photos = self.photos
        roots = self.roots()
        if not roots:
            photos.status.setText("No folders to look in (OneDrive's Pictures or the print folder)")
            return
        self._start(view)
        photos.model.skip_reading = None
        label = view["label"]
        if is_december_daily(view.get("name", "")):  # every day of December, by day (approved mock-up)
            photos.model.every_day = 12
            self.strip.view = view
            view["group"] = "day"
            self.strip.page = view.get("page") or day_plan.DEFAULT_PAGE
        else:
            photos.model.every_day = None
        photos.view_passes = lambda item: bool(item.meta and item.meta.label == label)
        self._show_sort(view.get("sort") or self._main["sort"])
        self._show_reverse(view.get("reverse", self._main["reverse"]))
        index = self.index

        def listing() -> list:  # the photos with the label, from every folder (and the open one's, known now)
            found = {os.path.normcase(p): (p, k, st) for p, k, st in index.found(label)}
            for p, k, st in getattr(photos, "labelled_cards", lambda _label: [])(label):  # (Card library's, 0.7.151)
                found.setdefault(os.path.normcase(p), (p, k, st))
            for item in photos.model.all_items:
                if item.meta and item.meta.label == label and os.path.normcase(item.path) not in found:
                    try:
                        found[os.path.normcase(item.path)] = (item.path, item.kind, os.stat(item.path))
                    except OSError:
                        pass
            return list(found.values())

        photos.model.listing = listing
        photos.hide_labelled = None
        self.where = common_folder(roots)
        photos.open_folder(self.where)
        photos.apply_filter()
        self.look()  # (anything labelled since comes in when it's done)

    def show_filter(self, view: dict) -> None:
        """A saved filter: its folder (or the Library) with its Filter and search words."""
        photos = self.photos
        if view.get("library"):
            folder = photo_library.root(self.media)
        else:
            folder = view.get("folder", "")
        if not folder or not os.path.isdir(folder):
            photos.status.setText(f"Can't open {folder or 'the Library folder'} (is the drive connected?)")
            return
        self._start(view)
        photos.model.every_day = None
        photos.view_passes = None
        photos.hide_labelled = None
        if view.get("library"):
            online = self.online
            photos.model.listing = lambda: photo_library.listing(folder, online)
            photos.model.skip_reading = lambda path: os.path.normcase(path) in online
        else:
            photos.model.listing = None
            photos.model.skip_reading = None
        photos.filters = filters_from(view.get("filters"))
        self._show_sort(view.get("sort") or self._main["sort"])
        self._show_reverse(view.get("reverse", self._main["reverse"]))
        self.where = folder
        search = getattr(photos, "search_box", None)
        if search is not None:
            search.blockSignals(True)
            search.setText(view.get("search", ""))
            search.blockSignals(False)
        photos.open_folder(folder)
        photos.apply_filter()

    def save_filter(self) -> None:
        """Photos' Filter › Save as a folder… / the Folders list's right-click: what's shown now (the folder, its
        Filter and the search words) as its own Folders-list entry (like Music's Save the current music search)."""
        from PySide6.QtWidgets import QInputDialog, QMessageBox

        photos = self.photos
        search = getattr(photos, "search_box", None)
        words = search.text().strip() if search is not None else ""
        active = self.active
        if active is not None and not active.get("library") and not is_filter(active):
            QMessageBox.information(photos, "Save as a folder", "Open a folder or the Library first (a label view "
                                    "can't be saved with a filter).")
            return
        if not has_filter(photos.filters) and not words:
            QMessageBox.information(photos, "Save as a folder", "Choose something in Filter, or type in the search "
                                    "box, then save it here.")
            return
        library = bool(active and (active.get("library") or (is_filter(active) and active.get("library"))))
        folder = "" if library else (self.where if active else photos.model.folder)
        if not library and not folder:
            return
        name, ok = QInputDialog.getText(photos, "Save as a folder", "Name in the Folders list:",
                                        text=describe(photos.filters, words))
        if not ok or not name.strip():
            return
        view = {"id": uuid.uuid4().hex[:8], "name": name.strip(), "kind": "filter", "folder": folder,
                "library": library, "filters": filters_to(photos.filters), "search": words,
                "group": photos.model.group_by, "sort": photos.sort_combo.currentData() or photos.settings.sort_by,
                "reverse": bool(getattr(photos.model, "reverse", False))}
        # The filter now lives in its own entry: where it came from goes back to showing everything (as Music).
        if active is None:
            photos.filters = filters_from(None)
        if search is not None:
            search.blockSignals(True)
            search.clear()
            search.blockSignals(False)
        self.media.photo_views.append(view)
        self.media.save()
        self.shell.fill()
        item = self.shell._item("photos", KEY + view["id"])
        if item is not None:
            self.shell.list.setCurrentItem(item)
            self.shell._clicked(item)

    def update_filter(self, key: str) -> None:
        """Right-click › Use the current filter: the saved filter becomes what Filter and the search box say now."""
        view = self.find(key)
        if view is None or not is_filter(view):
            return
        search = getattr(self.photos, "search_box", None)
        view["filters"] = filters_to(self.photos.filters)
        view["search"] = search.text().strip() if search is not None else ""
        self.media.save()
        self.shell.fill()

    def _plain(self, folder: str) -> bool:
        """The user's rule: a labelled photo is for its label's album, not regular Project Life, so the Project Life
        folder (and its folders) doesn't show them (0.7.69); their label views do. Returns whether it hides any."""
        from .layouts import is_inside

        hide = self.active is None and bool(folder) and is_inside(folder, self.media.print_folder)
        self.photos.hide_labelled = (lambda item: not (item.meta and self.hides(item.meta.label))) if hide else None
        return hide

    def leave(self) -> None:
        if self.active is None:
            return
        photos = self.photos
        was = self.active
        self.active = None
        search = getattr(photos, "search_box", None)
        if is_filter(was) and search is not None:  # (its search words were its own)
            search.blockSignals(True)
            search.clear()
            search.blockSignals(False)
        photos.model.listing = None
        photos.model.skip_reading = None
        photos.model.every_day = None
        photos.view_passes = None
        photos.filters = self._main.get("filters", photos.filters)
        self._show_sort(self._main.get("sort", photos.settings.sort_by))
        self._show_reverse(self.media.sort_reverse)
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

    def _show_reverse(self, on: bool) -> None:
        reverse = getattr(self.photos, "reverse_sort", None)
        if reverse is not None:
            reverse.show(bool(on))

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
        restore = getattr(photos, "restore_collapsed", None)  # the view's own collapsed groups (shell)
        if restore is not None:
            restore()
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
        where = QLabel("Every folder:\n" + "\n".join(self.roots()))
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
        hide = QCheckBox("Hide these photos in Project Life")
        hide.setChecked(view.get("hide_in_pl", True))
        form.addRow("Project Life", hide)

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
        view["hide_in_pl"] = hide.isChecked()
        if is_december_daily(view["name"]):
            view["page"] = page.currentData()
        return True

    def change(self, key: str) -> None:
        view = self.find(key)
        if view and is_filter(view):
            from PySide6.QtWidgets import QInputDialog

            name, ok = QInputDialog.getText(self.photos, "Rename", "Name in the Folders list:", text=view["name"])
            if ok and name.strip():
                view["name"] = name.strip()
                self.media.save()
                self.shell.fill()
            return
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


# ------------------------------------------------------------------ saved filters (0.7.117)
SET_KEYS = ("types", "labels")
FILTER_WORDS = {"needs_rename": "needs rename", "no_keywords": "no keywords", "missing": "missing data",
                "printed": "printed", "not_printed": "not printed"}


def is_filter(view: dict | None) -> bool:
    return bool(view) and view.get("kind") == "filter"


def filters_from(saved: dict | None) -> dict:
    """Photos' Filter settings from a saved filter (lists → sets); nothing chosen when there's none."""
    out = {"types": set(), "labels": set(), "needs_rename": False, "no_keywords": False,
           "printed": False, "not_printed": False, "missing": False}
    for key, value in (saved or {}).items():
        if key in SET_KEYS:
            out[key] = set(value or [])
        elif key in out:
            out[key] = bool(value)
    return out


def filters_to(filters: dict) -> dict:
    return {k: (sorted(v) if isinstance(v, set) else bool(v)) for k, v in filters.items()}


def has_filter(filters: dict) -> bool:
    return any(bool(v) for v in filters.values())


def describe(filters: dict, words: str = "") -> str:
    """A name for a saved filter, from what it shows (e.g. "Red, JPG", "no keywords", "beach")."""
    labels = {"Star": "Starred", "Bookmark": "Bookmarked", "None": "No label"}
    parts = [labels.get(x, x) for x in sorted(filters.get("labels") or [])] + sorted(filters.get("types") or [])
    parts += [text for key, text in FILTER_WORDS.items() if filters.get(key)]
    if words:
        parts.insert(0, words)
    return ", ".join(parts) or "Filter"


def filter_tip(view: dict) -> str:
    where = "the Library" if view.get("library") else view.get("folder", "")
    return f"{describe(filters_from(view.get('filters')), view.get('search', ''))} in {where}"
