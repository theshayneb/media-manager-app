"""Folders list › right-click › Pop out (0.7.168, the user's request and approved mock-up): a Photos folder, the
Library, a label folder, a saved filter or Card library in a window of its own, to look at while the main window shows
something else. It stays above Media Manager and closes with it; several can be open.

Only for looking: thumbnails, a search box, double-click for a larger view, and dragging a picture onto a card in Edit
or Fill. Nothing is tagged, renamed, moved or deleted from it: its drags carry VIEW_ONLY, which folders refuse
(photo_manager.ui.folders.dropped_files), as a photo dropped on a folder is moved there.

What it lists is what the entry shows in the main window (Project Life without its labelled photos; a saved filter's own
Filter and search words), from what Photos already knows of each file; looked at again every REFRESH_MS while shown.
Card library: every card, whatever its Filter says now.

With pick (0.7.169: Edit's Photo ▾ › From Media Manager) a click hands the picture over instead: photos only, and it
closes with Edit."""

from __future__ import annotations

import os
from types import SimpleNamespace

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget

from photo_manager.ui.folders import VIEW_ONLY

from . import card_library, card_notes, photo_library, photo_views
from .card_picker import _Cards, card_grid

REFRESH_MS = 60_000
Entry = tuple[card_notes.Card, str, str]  # what's shown, its kind (photo, video…), the words searched


class _Pictures(_Cards):
    """card_picker's grid model: a photo is a Card whose title is the file's name."""

    def mimeTypes(self) -> list[str]:  # noqa: N802
        return [*super().mimeTypes(), VIEW_ONLY]

    def mimeData(self, indexes):  # type: ignore[no-untyped-def]  # noqa: N802
        data = super().mimeData(indexes)
        data.setData(VIEW_ONLY, b"1")
        return data


def _words(text: str) -> list[str]:
    return text.casefold().split()


def list_entry(shell, key: str) -> tuple[list[Entry], dict]:  # type: ignore[no-untyped-def]
    """An entry's pictures in its own order, and each file's stat (normcase path → stat). Run in the background."""
    from photo_manager.ui.grid import Item, PhotoModel
    from photo_manager.ui.main_window import MainWindow

    photos, media, views = shell.photos, shell.media, shell.photo_views
    if key in card_library.KEYS:
        from photo_manager.core.media import kind

        lib = shell.card_library
        cards = sorted((c for c in list(lib.cards) if c.path), key=lambda c: c.title.casefold())
        return [(c, kind(c.path) or "photo", lib.search_text(c)) for c in cards], lib.index.stats
    sort, reverse, keep = photos.settings.sort_by, media.sort_reverse, None
    if key == photo_library.KEY:
        view = photo_library.view(media)
        sort, reverse = view["sort"], view["reverse"]
        found = photo_library.listing(photo_library.root(media), set())
    elif key.startswith(photo_views.KEY):
        view = views.find(key)
        if view is None:
            return [], {}
        sort, reverse = view.get("sort") or sort, view.get("reverse", reverse)
        if photo_views.is_filter(view):
            found = photo_library.listing(photo_library.root(media), set()) if view.get("library") \
                else _scan(shell, view.get("folder", ""))
            own = SimpleNamespace(filters=photo_views.filters_from(view.get("filters")), settings=photos.settings)
            words = _words(view.get("search", ""))

            def keep(item) -> bool:  # type: ignore[no-untyped-def]
                # (the class's own test, with this filter: photos._passes_filter is the main window's, with its search)
                return MainWindow._passes_filter(own, item) and all(w in _text(item) for w in words)
        else:
            seen = {os.path.normcase(f[0]): f for f in views.index.found(view["label"])}
            for f in photos.labelled_cards(view["label"]):
                seen.setdefault(os.path.normcase(f[0]), f)
            found = list(seen.values())
    else:
        folder = key.removeprefix("fav:")
        found = _scan(shell, folder)
        from .layouts import is_inside

        if is_inside(folder, media.print_folder):  # (Project Life: a labelled photo is for its label's album)
            def keep(item) -> bool:  # type: ignore[no-untyped-def]  # noqa: F811
                return not (item.meta and views.hides(item.meta.label))
    lib, items = shell.card_library, []
    for path, kind_, st in found:
        card = lib.by_path.get(os.path.normcase(path))
        meta = lib._meta(card) if card else photos.model.meta_cache.get(path, st.st_size, st.st_mtime)
        items.append(Item(path, kind_, st.st_size, st.st_mtime, meta))
    if keep is not None:
        items = [i for i in items if keep(i)]
    order = SimpleNamespace(items=items, sort_by=sort, reverse=reverse, sort_fn=None)
    PhotoModel._sort_items(order)  # (the grid's own sorting)
    return ([(card_notes.Card(note=i.path, path=i.path), i.kind, _text(i)) for i in order.items],
            {os.path.normcase(p): st for p, _k, st in found})


def _scan(shell, folder: str) -> list:  # type: ignore[no-untyped-def]
    from photo_manager.ui.grid import scan_media

    settings = shell.photos.settings
    return scan_media(folder, photo_library.in_camera_roll(folder)
                      or settings.folder_groups.get(os.path.normcase(folder), settings.group_by) == "folder")


def _text(item) -> str:  # type: ignore[no-untyped-def]
    """What a search looks in: the name and the keywords (as the Photos bar's search)."""
    return " ".join([item.name, *(item.meta.keywords if item.meta else [])]).casefold()


class PopOut(QWidget):
    def __init__(self, shell, key: str, pick=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(shell, Qt.WindowType.Window)  # (a child window: above Media Manager, not other programs)
        from music_manager.ui.workers import Background

        self.shell, self.key, self.pick = shell, key, pick  # pick(path) -> could it be opened
        self.entries: list[Entry] = []
        self.shown: list[Entry] = []
        self.index = SimpleNamespace(stats={})  # (what _Cards asks: is the file only in OneDrive?)
        self.photos = shell.photos
        self.viewer = None
        self._busy = False
        self.bg = Background(1)
        self.resize(560, 620)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.refill())
        self.model = _Pictures(self)
        self.model.ratio = self.devicePixelRatioF()
        self.grid = card_grid(self.model, self)
        self.grid.activated.connect(lambda _i: self.open_viewer() if self.pick is None else self._picked())
        self.grid.clicked.connect(lambda _i: self._picked())  # (activated: double-click or Enter)
        self.count = QLabel("")
        self.count.setStyleSheet("color: palette(placeholder-text);")
        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.grid, 1)
        layout.addWidget(self.count)
        self.timer = QTimer(self, interval=REFRESH_MS)
        self.timer.timeout.connect(self.look)

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().showEvent(event)
        self.look()
        self.timer.start()

    def hideEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def look(self) -> None:
        """List the folder (again), in the background."""
        if self._busy:
            return
        self._busy = True
        if not self.entries:
            self.count.setText("Looking…")
        if self.key in card_library.KEYS and not self.shell.card_library.read_once:
            self.shell.card_library.read()
            QTimer.singleShot(1000, self._look_soon)  # (its notes are still being read)
        self.bg.run(lambda: list_entry(self.shell, self.key), self._listed)

    def _look_soon(self) -> None:
        if self.isVisible():
            self.look()

    def _listed(self, result, error) -> None:  # type: ignore[no-untyped-def]
        self._busy = False
        if error or result is None:
            self.count.setText("Couldn't read this folder")
            return
        entries, stats = result
        before, self.index.stats = self.index.stats, stats
        for path in list(self.model.asked):  # (a file changed since: its picture is made again)
            old, new = before.get(os.path.normcase(path)), stats.get(os.path.normcase(path))
            if old and new and old.st_mtime != new.st_mtime:
                self.model.asked.discard(path)
                self.model.images.pop(path, None)
        self.entries = entries
        self.refill()
        if self.key in card_library.KEYS and not self.shell.card_library.read_once:
            self.count.setText("Reading your card notes…")

    def refill(self) -> None:
        words = _words(self.search.text())
        shown = [e for e in self.entries if all(w in e[2] for w in words) and (self.pick is None or e[1] == "image")]
        if [e[0].path for e in shown] != [e[0].path for e in self.shown]:
            current, at = self.path(), self.grid.verticalScrollBar().value()
            self.shown = shown
            self.model.set_cards([e[0] for e in shown])
            self._select(next((n for n, e in enumerate(shown) if e[0].path == current), -1))
            self.grid.verticalScrollBar().setValue(at)
        else:
            self.shown = shown
            self.grid.viewport().update()
        n = len(shown)
        self.count.setText(f"{n:,} picture{'' if n == 1 else 's'}  ·  " + (
            "click one to take colours from it" if self.pick else
            "double-click to see one larger  ·  drag one onto a card"))

    def _picked(self) -> None:
        if self.pick is not None and self.path() and not self.pick(self.path()):
            self.count.setText(f"Couldn't open {os.path.basename(self.path())}")

    def path(self) -> str:
        row = self.grid.currentIndex().row()
        return self.shown[row][0].path if 0 <= row < len(self.shown) else ""

    def _select(self, row: int) -> None:
        if 0 <= row < len(self.shown):
            self.grid.setCurrentIndex(self.model.index(row))

    # ------------------------------------------------------------ larger
    def open_viewer(self) -> None:
        if not self.path():
            return
        if self.viewer is None:
            from photo_manager.ui.viewer import Viewer

            self.viewer = Viewer(self)  # (its Delete is not connected: this window only shows)
            self.viewer.navigate.connect(self._step)
        self.viewer.showMaximized()
        self._show_current()

    def _step(self, by: int) -> None:
        self._select(self.grid.currentIndex().row() + by)
        self._show_current()

    def _show_current(self) -> None:
        row = self.grid.currentIndex().row()
        if 0 <= row < len(self.shown):
            card, kind, _text = self.shown[row]
            self.viewer.show_path(card.path, f"{row + 1} / {len(self.shown)}   ·   {os.path.basename(card.path)}", kind,
                                  self.photos.open_external)


class PopOuts(QObject):
    """The shell's pop-out windows, by Folders-list key. Kept when closed (opened again = shown again)."""

    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        super().__init__(shell)
        self.shell = shell
        self.windows: dict[tuple[str, bool], PopOut] = {}  # (key, to pick from)
        self._with_shell: list[PopOut] = []  # hidden with the main window (the tray), shown with it again
        shell.installEventFilter(self)

    def entries(self) -> list[tuple[str, str, object]]:
        """What can be popped out, as in the Folders list: key, name, a label folder's colour (or None)."""
        from .shell import BAR_ROLE, DIVIDER, FIXED, KEY_ROLE, KIND_ROLE

        items = [self.shell.list.item(n) for n in range(self.shell.list.count())]
        return [(str(i.data(KEY_ROLE)), i.text().strip(), i.data(BAR_ROLE)) for i in items
                if i.data(KIND_ROLE) == "photos" and i.data(KEY_ROLE) not in FIXED
                and not str(i.data(KEY_ROLE)).startswith(DIVIDER)]

    def close_picking(self) -> None:
        for w in self.windows.values():
            if w.pick is not None:
                w.close()

    def open(self, key: str, name: str, pick=None) -> PopOut:  # type: ignore[no-untyped-def]
        if pick is not None:
            self.close_picking()  # (one at a time)
        window = self.windows.get((key, pick is not None))
        if window is None:
            window = self.windows[key, pick is not None] = PopOut(self.shell, key, pick)
        window.pick = pick
        window.setWindowTitle(name)
        window.showNormal() if window.isMinimized() else window.show()
        window.raise_()
        window.activateWindow()
        return window

    def eventFilter(self, watched, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if watched is self.shell and not event.spontaneous():
            if event.type() == QEvent.Type.Hide:
                self._with_shell = [w for w in self.windows.values() if w.isVisible()]
                for w in self._with_shell:
                    w.hide()
            elif event.type() == QEvent.Type.Show:
                for w in self._with_shell:
                    w.show()
                self._with_shell = []
        return False

    def stop(self) -> None:
        """Media Manager closes."""
        for w in self.windows.values():
            w.close()
            for bg in (w.bg, w.model.bg):
                bg.pool.clear()
                bg.shutdown(300)
        self._with_shell = []
