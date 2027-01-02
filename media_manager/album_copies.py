"""Which photos have a print copy in the Project Life folder (the user's approved mock-up, option B: a blue open-album
mark on the photo in the grid). Print size names a copy "<photo> - <size> Border.jpg" / "… No.jpg", so the copies'
names say which photo they came from; a copy of a copy ("… - 3x4 Border - 4x4 Border.jpg") counts for both. The
folder (and its folders, one level down, like the panels look) is read in the background at start, when it changes
(a watcher) and every 30 s; the photos in the Project Life folder itself aren't marked (they are the copies).
"""

from __future__ import annotations

import os
import re

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer

_COPY = re.compile(r"^(.*) - \d{1,2}(?:\.\d{1,2})?\s*[x×]\s*\d{1,2}(?:\.\d{1,2})? (?:Border|No)$", re.IGNORECASE)


def originals(name: str) -> set[str]:
    """The photo names (stems, casefolded) a print copy's file name came from: "IMG_1 - 3x4 Border.jpg" → {"img_1"};
    a copy of a copy names both."""
    stem, found = os.path.splitext(name)[0].strip(), set()
    while (m := _COPY.match(stem)) is not None:
        stem = m.group(1).strip()
        found.add(stem.casefold())
    return found


def copies_in(folder: str) -> set[str]:
    """Every photo name with a print copy in folder (and its folders, one level down)."""
    found: set[str] = set()
    if not folder or not os.path.isdir(folder):
        return found
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
        for f in files:
            if f.lower().endswith((".jpg", ".jpeg")):
                found |= originals(f)
        if os.path.relpath(root, folder) != ".":
            dirs[:] = []
    return found


def _inside(path: str, folder: str) -> bool:
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


class AlbumCopies(QObject):
    def __init__(self, photos, media) -> None:  # type: ignore[no-untyped-def]
        super().__init__(photos)
        from music_manager.ui.workers import Background

        self.photos, self.media = photos, media
        self.names: set[str] = set()
        self.folder = ""
        self.bg = Background(1)
        self._busy = False
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _d: self._soon.start())
        self._soon = QTimer(self, singleShot=True, interval=1000)  # (a burst of changes: one look)
        self._soon.timeout.connect(self.look)
        self._timer = QTimer(self, interval=30_000)
        self._timer.timeout.connect(self.look)
        self._timer.start()
        photos.grid.delegate.in_album = self.has
        QTimer.singleShot(0, self.look)

    def has(self, path: str) -> bool:
        if not self.names or (self.folder and _inside(path, self.folder)):
            return False
        return os.path.splitext(os.path.basename(path))[0].strip().casefold() in self.names

    def look(self) -> None:
        if self._busy:
            return
        folder = self.media.print_folder or ""
        self._busy = True
        self.bg.run(lambda: copies_in(folder), lambda names, error: self._found(folder, names, error))

    def _found(self, folder: str, names, error) -> None:  # type: ignore[no-untyped-def]
        self._busy = False
        if error or names is None:
            return
        if folder != self.folder:
            watched = self.watcher.directories()
            if watched:
                self.watcher.removePaths(watched)
            if os.path.isdir(folder):
                subs = [os.path.join(folder, d) for d in os.listdir(folder)
                        if os.path.isdir(os.path.join(folder, d)) and not d.startswith((".", "$"))]
                self.watcher.addPaths([folder, *subs])
        changed = names != self.names or folder != self.folder
        self.names, self.folder = names, folder
        if changed:
            self.photos.grid.viewport().update()
