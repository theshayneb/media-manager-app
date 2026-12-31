"""The Print sheet basket (the user's approved mock-up): select photos in any folder or label view and press * to put
them in (or take them out); each shows a basket mark, and Print shows how many wait ("Print (5)"). Print sheet opens
with the basket's photos (and whatever is selected). Only the photos that go on a sheet that's printed or saved
leave the basket; the rest stay for the next sheet (the user's rule). Kept in MediaSettings.print_basket.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QObject, Qt, Signal

_LISTENERS: list = []  # every Basket's moved signal (fileops.move is wrapped once)


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


class Basket(QObject):
    moved = Signal(object)  # {old: new}, from Photos' file thread

    def __init__(self, photos, media, action=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(photos)
        self.photos, self.media, self.action = photos, media, action
        self._keys = {_key(p) for p in media.print_basket}
        photos.grid.delegate.in_basket = self.has
        photos.basket = self
        photos.grid.installEventFilter(self)
        self.moved.connect(self._follow)
        self._follow_moves_and_renames()
        self.show_count()

    def _follow_moves_and_renames(self) -> None:
        """A photo in the basket that's moved (Move to…, dragged to a folder) or renamed stays in it."""
        from photo_manager.core import fileops

        _LISTENERS.append(self.moved)
        if not getattr(fileops.move, "basket_follows", False):
            move = fileops.move

            def moving(paths, folder):  # type: ignore[no-untyped-def]
                changed, failures = move(paths, folder)
                for relay in list(_LISTENERS):
                    try:
                        relay.emit(dict(changed))
                    except RuntimeError:  # (that window closed)
                        _LISTENERS.remove(relay)
                return changed, failures

            moving.basket_follows = True  # type: ignore[attr-defined]
            fileops.move = moving
        rename_paths = self.photos.model.rename_paths

        def renaming(renames: dict[str, str]) -> None:
            rename_paths(renames)
            self._follow(renames)

        self.photos.model.rename_paths = renaming

    def _follow(self, changed: dict) -> None:
        new = {_key(o): n for o, n in changed.items()}
        if self._keys & set(new):
            self._set([new.get(_key(p), p) for p in self.media.print_basket])

    # ------------------------------------------------------------------ what's in it
    def paths(self) -> list[str]:
        """The basket's photos that are still there (one moved or deleted elsewhere is let go)."""
        here = [p for p in self.media.print_basket if os.path.isfile(p)]
        if len(here) != len(self.media.print_basket):
            self._set(here)
        return list(here)

    def has(self, path: str) -> bool:
        return _key(path) in self._keys

    def _set(self, paths: list[str]) -> None:
        seen: set[str] = set()
        kept = []
        for p in paths:
            if _key(p) not in seen:
                seen.add(_key(p))
                kept.append(p)
        self.media.print_basket = kept
        self._keys = seen
        try:
            self.media.save()
        except OSError:
            pass
        self.show_count()
        self.photos.grid.viewport().update()

    def toggle(self, paths: list[str]) -> None:
        """*: the selected photos go in; if they're all in already, they come out."""
        pictures = [p for p in paths if (item := self.photos.model.item(p)) is not None and item.kind == "image"]
        if not pictures:
            return
        if all(self.has(p) for p in pictures):
            gone = {_key(p) for p in pictures}
            self._set([p for p in self.media.print_basket if _key(p) not in gone])
            what = f"Took {len(pictures)} out of"
        else:
            self._set(self.media.print_basket + [p for p in pictures if not self.has(p)])
            what = f"Put {len(pictures)} in"
        n = len(self.media.print_basket)
        self.photos.status.setText(f"{what} the Print sheet basket ({n} photo{'s' if n != 1 else ''} waiting)"
                                   "  ·  * again takes them out")

    def add(self, paths: list[str]) -> None:
        """Put these in (new pictures in Project Life: new_prints)."""
        fresh = [p for p in paths if not self.has(p)]
        if fresh:
            self._set(self.media.print_basket + fresh)

    def printed(self, paths: list[str]) -> None:
        """These went on a sheet that was printed or saved: out of the basket (the rest stay)."""
        done = {_key(p) for p in paths}
        if done & self._keys:
            self._set([p for p in self.media.print_basket if _key(p) not in done])

    def show_count(self) -> None:
        if self.action is None:
            return
        n = len(self.media.print_basket)
        self.action.setIconText(f"Print ({n})" if n else "Print")

    # ------------------------------------------------------------------ the * key
    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Asterisk:
            self.toggle(self.photos.grid.selected_paths())
            return True
        return False
