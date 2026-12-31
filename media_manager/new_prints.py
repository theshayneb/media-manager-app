"""New pictures in Project Life go into the Print sheet basket by themselves (0.7.154, the user's request: "I can
manually un-mark them if necessary"; new ones only, the user's choice).

The print folder (settings.print_folder) and its folders one level down are looked at every 30 s and when Windows
says they changed. The pictures seen there are kept in cache_dir()/print-seen.json (this PC's own); the first look at
a folder only notes what's there. A picture seen for the first time after that is put in the basket. Saved sheets
are left out.
"""

from __future__ import annotations

import json
import os
import threading

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from photo_manager.core.media import kind

from .print_sheet import is_sheet
from .settings import cache_dir

LOOK_MS = 30_000
FIRST_MS = 8_000  # (not while the app is starting)


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def pictures_in(folder: str) -> list[str]:
    """The pictures in folder and its folders one level down (not hidden ones), saved sheets left out."""
    found: list[str] = []

    def scan(where: str, deeper: bool) -> None:
        try:
            with os.scandir(where) as entries:
                for e in entries:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if deeper and not e.name.startswith((".", "$", "@", "#")):
                                scan(e.path, False)
                        elif e.is_file() and kind(e.name) == "image" and not is_sheet(e.path):
                            found.append(e.path)
                    except OSError:
                        continue
        except OSError:
            pass

    scan(folder, True)
    return found


def new_ones(folder: str, seen: dict, found: list[str]) -> list[str]:
    """The pictures in found not seen before in folder (none the first time: only noted). seen is updated."""
    key = _key(folder)
    keys = {_key(p) for p in found}
    if key not in seen:
        seen[key] = sorted(keys)
        return []
    before = set(seen[key])
    seen[key] = sorted(keys)
    return [p for p in found if _key(p) not in before]


class NewPrints(QObject):
    found = Signal(object, object)  # (folder, pictures) from the looking thread

    def __init__(self, basket, media, file=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(basket)
        self.basket, self.media = basket, media
        self.file = file or (cache_dir() / "print-seen.json")
        try:
            self.seen = json.loads(self.file.read_text(encoding="utf-8"))
            if not isinstance(self.seen, dict):
                self.seen = {}
        except (OSError, ValueError):
            self.seen = {}
        self.looking = False
        self.found.connect(self._found)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _p: self.soon.start())
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(1500)
        self.soon.timeout.connect(self.look)
        self.timer = QTimer(self)
        self.timer.setInterval(LOOK_MS)
        self.timer.timeout.connect(self.look)
        self.timer.start()
        QTimer.singleShot(FIRST_MS, self.look)

    def folder(self) -> str:
        folder = getattr(self.media, "print_folder", "") or ""
        return folder if folder and os.path.isdir(folder) else ""

    def look(self) -> None:
        folder = self.folder()
        if not folder or self.looking:
            return
        if folder not in self.watcher.directories():
            if self.watcher.directories():
                self.watcher.removePaths(self.watcher.directories())
            self.watcher.addPath(folder)
        self.looking = True
        relay = self.found

        def work() -> None:
            pictures = pictures_in(folder)
            try:
                relay.emit(folder, pictures)
            except RuntimeError:  # (closed meanwhile)
                pass

        threading.Thread(target=work, daemon=True).start()

    def _found(self, folder: str, pictures: list[str]) -> None:
        self.looking = False
        added = new_ones(folder, self.seen, pictures)
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(self.seen), encoding="utf-8")
        except OSError:
            pass
        if added:
            self.basket.add(added)
            n = len(added)
            self.basket.photos.status.setText(
                f"Put {n} new Project Life picture{'s' if n != 1 else ''} in the Print sheet basket"
                "  ·  * takes one out")
