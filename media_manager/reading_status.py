"""Photos' status bar, bottom right (the user's request, 0.7.109): how far the tag reading of the open folder (or the
Library) has got — "Reading tags… 12,400 of 32,104" — then "All tags read", with how many online-only photos weren't
read (reading them would download them). Photo Manager is not changed: its _load_meta and _meta_loaded are wrapped."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel


class ReadingStatus:
    def __init__(self, photos) -> None:  # type: ignore[no-untyped-def]
        self.photos = photos
        self.generation = None
        self.total = 0
        self.done = 0
        self.label = QLabel()
        self.label.setObjectName("readingStatus")
        self.label.setStyleSheet("color: gray; padding: 0 6px;")
        self.label.setToolTip("Media Manager reads each photo's tags (dates, keywords, labels…) in the background.\n"
                              "Online-only photos aren't read: that would download them from OneDrive.")
        photos.statusBar().addPermanentWidget(self.label)
        self._load_meta = photos._load_meta
        self._meta_loaded = photos._meta_loaded
        photos._load_meta = self.load_meta
        photos._meta_loaded = self.meta_loaded

    def load_meta(self, paths: list[str]) -> None:
        generation = self.photos.model.generation
        if generation != self.generation:  # another folder: counted again
            self.generation, self.total, self.done = generation, 0, 0
        self.total += len(paths)
        self.show()
        self._load_meta(paths)

    def meta_loaded(self, metas, error) -> None:  # type: ignore[no-untyped-def]
        self._meta_loaded(metas, error)
        if self.photos.model.generation == self.generation:
            self.done = min(self.total, self.done + len(metas or {}))
        self.show()

    def online_only(self) -> int:
        skip = getattr(self.photos.model, "skip_reading", None)
        if skip is None:
            return 0
        return sum(1 for item in self.photos.model.all_items if skip(item.path))

    def text(self) -> str:
        if not self.total:
            return ""
        if self.done < self.total:
            return f"Reading tags… {self.done:,} of {self.total:,}"
        online = self.online_only()
        return "All tags read" + (f" · {online:,} online-only not read" if online else "")

    def show(self) -> None:
        self.label.setText(self.text())
