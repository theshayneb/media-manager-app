"""The Folders list's item counts (the user's approved mock-up: a small grey number after each folder's name).

Counted the way each part lists its files: Photos' photos and videos (with subfolders when that folder is grouped
by Subfolder), Music's songs (with subfolders when that folder includes them), Movies & TV's videos (with their
season folders). A label view (Photos' "Mini album"…) counts its folder's photos with that label, as far as Photos
remembers them (its meta cache: every photo it has read; one it never read isn't counted until it's opened).
Looked at in the background: a moment after the list changes, and every minute."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QTimer, Signal

EVERY_MS = 60_000

# (key, kind, folder, subfolders, label) of one entry of the Folders list (label: a label view's)
Job = tuple[str, str, str, bool, str]


def count(kind: str, folder: str, subfolders: bool, label: str = "", known: dict | None = None) -> int | None:
    """How many items the part would list in folder; None when the folder isn't there. A label view: the photos
    with that label, by known (Photos' meta cache entries: normcase path -> [size, mtime, meta])."""
    import os

    if not folder or not os.path.isdir(folder):
        return None
    if kind == "photos":
        from photo_manager.ui.grid import scan_media

        found = scan_media(folder, subfolders)
        if not label:
            return len(found)
        n = 0
        for path, _kind, st in found:
            entry = (known or {}).get(os.path.normcase(path))  # (only read here; replaced, never changed, there)
            if entry and entry[0] == st.st_size and entry[1] == st.st_mtime and \
                    isinstance(entry[2], dict) and entry[2].get("label") == label:
                n += 1
        return n
    if kind == "music":
        from music_manager.core.library import list_songs

        return len(list_songs(folder, subfolders))
    if kind == "movies":
        from .movies.files import list_videos

        return len(list_videos(folder))
    if kind == "books":
        from .books.files import book_paths

        return len(book_paths(folder))
    return None


class _Relay(QObject):
    counted = Signal(object)  # {key: count}


class FolderCounts(QObject):
    changed = Signal()

    def __init__(self, jobs, parent: QObject | None = None, known=None) -> None:  # type: ignore[no-untyped-def]
        """jobs(): the entries to count now (a list of Job); known(): Photos' meta cache entries (label views)."""
        super().__init__(parent)
        self.jobs = jobs
        self.known = known or dict
        self.counts: dict[str, int] = {}
        self._busy = False
        self._again = False
        self._relay = _Relay()
        self._relay.counted.connect(self._counted)
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(1500)
        self.soon.timeout.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(EVERY_MS)

    def refresh(self) -> None:
        if self._busy:
            self._again = True
            return
        jobs = list(self.jobs())
        known = self.known()
        self._busy = True
        relay = self._relay

        def work() -> None:
            out: dict[str, int] = {}
            for key, kind, folder, subfolders, label in jobs:
                try:
                    n = count(kind, folder, subfolders, label, known)
                except Exception:  # noqa: BLE001 - a folder that can't be read: no number
                    n = None
                if n is not None:
                    out[key] = n
            try:
                relay.counted.emit(out)
            except RuntimeError:  # closed meanwhile
                pass

        threading.Thread(target=work, daemon=True).start()

    def _counted(self, counts: dict) -> None:
        self._busy = False
        if counts != self.counts:
            self.counts = counts
            self.changed.emit()
        if self._again:
            self._again = False
            self.refresh()
