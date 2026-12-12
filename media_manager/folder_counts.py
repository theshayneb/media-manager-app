"""The Folders list's item counts (the user's approved mock-up: a small grey number after each folder's name).

Counted the way each part lists its files: Photos' photos and videos (with subfolders when that folder is grouped
by Subfolder), Music's songs (with subfolders when that folder includes them), Movies & TV's videos (with their
season folders). Looked at in the background: a moment after the list changes, and every minute."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, QTimer, Signal

EVERY_MS = 60_000

# (key, kind, folder, subfolders) of one entry of the Folders list
Job = tuple[str, str, str, bool]


def count(kind: str, folder: str, subfolders: bool) -> int | None:
    """How many items the part would list in folder; None when the folder isn't there."""
    import os

    if not folder or not os.path.isdir(folder):
        return None
    if kind == "photos":
        from photo_manager.ui.grid import scan_media

        return len(scan_media(folder, subfolders))
    if kind == "music":
        from music_manager.core.library import list_songs

        return len(list_songs(folder, subfolders))
    if kind == "movies":
        from .movies.files import list_videos

        return len(list_videos(folder))
    return None


class _Relay(QObject):
    counted = Signal(object)  # {key: count}


class FolderCounts(QObject):
    changed = Signal()

    def __init__(self, jobs, parent: QObject | None = None) -> None:  # type: ignore[no-untyped-def]
        """jobs(): the entries to count now (a list of Job)."""
        super().__init__(parent)
        self.jobs = jobs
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
        self._busy = True
        relay = self._relay

        def work() -> None:
            out: dict[str, int] = {}
            for key, kind, folder, subfolders in jobs:
                try:
                    n = count(kind, folder, subfolders)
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
