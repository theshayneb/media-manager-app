"""0.7.122 (the user's requests): one accent colour, Review's empty tag cells in yellow, column widths kept and the
last column never wider than the table, no song name atop Music's Details."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


def _wait(seconds: float) -> None:
    import time

    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()


def test_last_column_never_wider_than_the_table(tmp_path):
    from media_manager.column_widths import last_shown
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    win.show_kind("music")
    _wait(0.3)
    table = win.music.table if win.music.table.isVisible() else win.music.albums  # (the list or the album list)
    header = table.horizontalHeader()
    last = last_shown(header)
    header.resizeSection(last, 3000)  # (as Qt saved a stretched Plays column)
    _wait(0.3)
    assert header.length() <= table.viewport().width() + 1
    assert table.horizontalScrollBar().maximum() == 0
    header.blockSignals(True)  # (as Music's album list puts saved widths back)
    header.resizeSection(last, 3000)
    header.blockSignals(False)
    table.model().layoutChanged.emit()
    _wait(0.3)
    assert header.length() <= table.viewport().width() + 1
    win.close()


def test_movies_widths_remembered_by_name(tmp_path, monkeypatch):
    from media_manager import column_widths
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    table = win.movies.table
    header = table.horizontalHeader()
    monkeypatch.setattr(QApplication, "mouseButtons", staticmethod(lambda: Qt.MouseButton.LeftButton))
    header.resizeSection(1, 211)
    keeper = next(k for k in win.column_keepers if k.name == "movies")
    keeper.timer.timeout.emit()
    title = str(table.model().headerData(1, Qt.Orientation.Horizontal))
    assert win.media.column_widths["movies"][title] == 211
    header.resizeSection(1, 90)
    column_widths.Keep(table, "movies", win.media)  # (as at the next start)
    assert header.sectionSize(1) == 211
    win.close()


def test_review_empty_tags_in_yellow(tmp_path):
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    delegate = win.missing_tags
    assert win.music.table.itemDelegate() is delegate
    win.music.view = "review"
    assert delegate.in_review()
    model = win.music.table.model()
    from music_manager.ui.model import COLUMN_KEYS

    class Fake:
        def __init__(self, col, text):
            self.c, self.t = col, text

        def column(self):
            return self.c

        def data(self, role):
            return self.t

    assert delegate.missing(Fake(COLUMN_KEYS.index("album"), ""))
    assert not delegate.missing(Fake(COLUMN_KEYS.index("album"), "Blue"))
    assert not delegate.missing(Fake(COLUMN_KEYS.index("plays"), ""))  # (not a tag)
    assert model is not None
    win.close()


def test_no_song_name_atop_details_and_the_accent(tmp_path):
    from photo_manager.ui import theme
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    heading = win.music.editor.heading
    heading.show()
    heading.setVisible(True)
    assert heading.isHidden()
    assert theme.DARK["highlight"] == "#4a9e98"
    win.close()
