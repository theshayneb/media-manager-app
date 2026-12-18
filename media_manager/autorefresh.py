"""New files show up by themselves, no F5 (the user's request): the open folder of Photos, Music, Movies & TV and Books
is watched (Windows says when something in it changes) and also looked at every 30 seconds (for what Windows
doesn't say: e.g. a new subfolder). Only a real change of files reloads a list, keeping the selection and scroll;
Music never reloads while tags are being edited or a job is running."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

EVERY_MS = 30_000


def _norm(paths) -> set[str]:  # type: ignore[no-untyped-def]
    return {os.path.normcase(os.path.normpath(p)) for p in paths}


class _Relay(QObject):
    listed = Signal(str, object)  # which ("music" / "movies"), the files now


class AutoRefresh(QObject):
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        super().__init__(shell)
        self.shell = shell
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _p: self.soon.start())
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(2000)  # (copies settle)
        self.soon.timeout.connect(self.check)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(EVERY_MS)
        self._relay = _Relay()
        self._relay.listed.connect(self._listed)
        self._looking: set[str] = set()

    def _watch(self, folders: list[str]) -> None:
        folders = [f for f in folders if f and os.path.isdir(f)]
        if sorted(self.watcher.directories()) != sorted(folders):
            if self.watcher.directories():
                self.watcher.removePaths(self.watcher.directories())
            if folders:
                self.watcher.addPaths(folders)

    def check(self) -> None:
        """Look at the section on screen now."""
        shell = self.shell
        part = shell.stack.currentWidget()
        if part is shell.photos:
            self._watch([])  # (Photos watches its own folder)
            shell.photos.sync_folder()  # cheap: only changes are applied
        elif part is shell.music:
            music = shell.music
            folder = music.folder()
            self._watch([folder])
            self._list("music", lambda: __import__("music_manager.core.library", fromlist=["x"])
                       .list_songs(folder, music.subfolders()))
        elif part is shell.movies:
            folder = shell.movies.entry.get("path", "")
            self._watch([folder])
            from .movies import files

            self._list("movies", lambda: [v.path for v in files.list_videos(folder)])
        elif part is shell.books:
            folder = shell.books.entry.get("path", "")
            self._watch([folder])
            from .books.files import book_paths

            self._list("books", lambda: book_paths(folder))

    def _list(self, which: str, fn) -> None:  # type: ignore[no-untyped-def]
        if which in self._looking:
            return
        self._looking.add(which)
        relay = self._relay

        def work() -> None:
            try:
                paths = fn()
            except Exception:  # noqa: BLE001 - look again next time
                paths = None
            try:
                relay.listed.emit(which, paths)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _listed(self, which: str, paths) -> None:  # type: ignore[no-untyped-def]
        self._looking.discard(which)
        if paths is None:
            return
        shell = self.shell
        if which == "music":
            music = shell.music
            busy = getattr(music, "_busy", False) or music.editor.has_unsaved() or \
                music.status.text().startswith("Reading")
            if busy or shell.stack.currentWidget() is not music:
                return
            if _norm(paths) != _norm(t.path for t in music.model.tracks):
                music._save_state()  # (its selection and scroll come back)
                music._stale.add(music.view)
                music.reload(use_remembered=True)
        elif which == "movies":
            movies = shell.movies
            if shell.stack.currentWidget() is not movies or movies.status.text().startswith("Reading"):
                return
            if _norm(paths) != _norm(v.path for v in movies.videos):
                movies.reload()
        elif which == "books":
            books = shell.books
            if shell.stack.currentWidget() is not books or books.status.text().startswith("Reading"):
                return
            if _norm(paths) != _norm(b.path for b in books.books):
                books.reload()
