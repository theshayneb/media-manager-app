"""Column widths remembered in every table, and no sideways scroll bar caused by the last column (the user's request,
0.7.122: Music's Plays column, the last, came back huge after a restart).

Qt's "stretch the last column" fills the table's width with the last column, and saves that stretched width with
the others; started at another window size (or hidden in the tray) the last column came back wider than the table.
`FitLast` keeps the last shown column from reaching past the table's right edge (it only ever shrinks it, never
below LAST_MIN, and only when the columns are wider than the table).

`Keep` remembers a table's widths by column name in media.column_widths[name] as soon as a column is dragged (Movies
& TV and Books never saved them); Music saves its own (its header state and album columns) through `save` straight
away instead of only when it closes (closing by a Windows shutdown, from the tray, never saved them)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QAbstractItemView, QHeaderView

LAST_MIN = 60


def last_shown(header: QHeaderView) -> int:
    """The logical index of the right-most shown column, or -1."""
    for visual in range(header.count() - 1, -1, -1):
        logical = header.logicalIndex(visual)
        if not header.isSectionHidden(logical):
            return logical
    return -1


class FitLast(QObject):
    def __init__(self, view: QAbstractItemView):
        super().__init__(view)
        self.view = view
        self.header: QHeaderView = view.horizontalHeader()
        self.busy = False
        view.viewport().installEventFilter(self)
        self.header.sectionResized.connect(lambda *_: self.later())
        self.header.sectionCountChanged.connect(lambda *_: self.later())
        model = view.model()  # (Music's album list puts its saved widths back with the header's signals off)
        for signal in (model.modelReset, model.layoutChanged, model.columnsInserted, model.rowsInserted):
            signal.connect(lambda *_: self.later())
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self.fit)
        self.later()

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.later()
        return False

    def later(self) -> None:
        from shiboken6 import isValid

        if not self.busy and isValid(self) and isValid(self.timer):  # (a model can outlive its closed table)
            self.timer.start()

    def fit(self) -> None:
        header = self.header
        last = last_shown(header)
        room = self.view.viewport().width()
        if last < 0 or room <= 0 or not self.view.isVisible():
            return
        extra = header.length() - room
        size = header.sectionSize(last)
        if extra > 0 and size > LAST_MIN:
            self.busy = True
            try:
                stretch = header.stretchLastSection()
                header.setStretchLastSection(False)  # (Qt keeps a stretched section's own size otherwise)
                header.resizeSection(last, max(LAST_MIN, size - extra))
                header.setStretchLastSection(stretch)
            finally:
                self.busy = False


def _titles(view: QAbstractItemView) -> list[str]:
    model = view.model()
    return [str(model.headerData(c, Qt.Orientation.Horizontal) or "") for c in range(model.columnCount())]


class Keep(QObject):
    """Widths by column name: restored now, saved (a second after the last change) when a column is dragged."""

    def __init__(self, view: QAbstractItemView, name: str, media, save: Callable[[], None] | None = None):  # type: ignore[no-untyped-def]
        super().__init__(view)
        self.view, self.name, self.media = view, name, media
        self.save = save or self._save
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(lambda: self.save())
        self.restore()
        view.horizontalHeader().sectionResized.connect(self._resized)

    def restore(self) -> None:
        if self.save != self._save:
            return  # (Music restores its own)
        widths = (getattr(self.media, "column_widths", {}) or {}).get(self.name) or {}
        header = self.view.horizontalHeader()
        last = last_shown(header)
        header.blockSignals(True)
        for col, title in enumerate(_titles(self.view)):
            if title in widths and col != last:
                header.resizeSection(col, int(widths[title]))
        header.blockSignals(False)

    def _resized(self, _col: int, _old: int, _new: int) -> None:
        from PySide6.QtWidgets import QApplication

        if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:  # (dragged; not Qt fitting the last one)
            self.timer.start()

    def _save(self) -> None:
        header = self.view.horizontalHeader()
        last = last_shown(header)
        widths = {t: header.sectionSize(c) for c, t in enumerate(_titles(self.view)) if t and c != last}
        self.media.column_widths[self.name] = widths
        try:
            self.media.save()
        except OSError:
            pass


def install(shell) -> None:  # type: ignore[no-untyped-def]
    """Every table in Media Manager: Music's list and album list, Movies & TV, Books."""
    music, media = shell.music, shell.media
    for view in (music.table, music.albums, shell.movies.table, shell.books.table):
        view._fit_last = FitLast(view)

    def save_music() -> None:
        from music_manager.ui.main_window import COLUMNS_STATE_KEY

        header_state = music.table.horizontalHeader().saveState().toBase64()
        music.settings.column_state[COLUMNS_STATE_KEY] = bytes(header_state).decode()
        music.settings.album_columns = list(music._album_columns_now().values())
        try:
            music.settings.save()
        except OSError:
            pass

    shell.column_keepers = [Keep(music.table, "music", media, save_music), Keep(music.albums, "albums", media,
                                                                                 save_music),
                            Keep(shell.movies.table, "movies", media), Keep(shell.books.table, "books", media)]
