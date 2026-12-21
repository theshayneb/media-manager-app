"""Music's Review list (table layout): an empty tag cell is shaded in the alert yellow, so missing tags show at a
glance (the user's request, 0.7.122). Only the tag columns; plays, length, bitrate, type, gain and the file name
aren't tags you fill in."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from music_manager.ui.model import COLUMN_KEYS

TAG_KEYS = {"rating", "title", "artist", "album", "album_artist", "year", "genre", "language", "tempo", "track",
            "lyrics", "cover"}
COLOUR = QColor(240, 168, 48, 70)  # shell.NEW_COLOUR (#f0a830), see-through


class MissingDelegate(QStyledItemDelegate):
    def __init__(self, music) -> None:  # type: ignore[no-untyped-def]
        super().__init__(music.table)
        self.music = music

    def in_review(self) -> bool:
        view = self.music.view_def(self.music.view) or {}
        return view.get("kind") == "review"

    def missing(self, index: QModelIndex) -> bool:
        if not (0 <= index.column() < len(COLUMN_KEYS)) or COLUMN_KEYS[index.column()] not in TAG_KEYS:
            return False
        return not str(index.data(Qt.ItemDataRole.DisplayRole) or "").strip()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if self.in_review() and self.missing(index):
            painter.fillRect(option.rect, COLOUR)
        super().paint(painter, option, index)


def install(music) -> MissingDelegate:  # type: ignore[no-untyped-def]
    delegate = MissingDelegate(music)
    music.table.setItemDelegate(delegate)
    return delegate
