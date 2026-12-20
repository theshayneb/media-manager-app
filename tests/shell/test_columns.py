from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMenu

from media_manager.settings import MediaSettings


def _ticks(menu):
    return {a.text(): a.isChecked() for a in menu.actions()}


def test_books_columns_hide_show_and_are_remembered(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.books.window import COLUMNS, BooksWindow

    w = BooksWindow(MediaSettings.load())
    menu = w.columns.menu()
    assert _ticks(menu) == {name: True for name in COLUMNS[1:]}  # Name always shows: not in the list
    next(a for a in menu.actions() if a.text() == "Series").setChecked(False)
    assert w.table.isColumnHidden(COLUMNS.index("Series")) and not w.table.isColumnHidden(0)
    w.close()
    again = BooksWindow(MediaSettings.load())  # remembered
    assert again.settings.book_hidden == ["Series"] and again.table.isColumnHidden(COLUMNS.index("Series"))
    gear = QMenu()
    again.columns.add_to(gear)
    columns = gear.actions()[0].menu()
    columns.aboutToShow.emit()
    assert _ticks(columns)["Series"] is False
    next(a for a in columns.actions() if a.text() == "Series").setChecked(True)
    assert not again.table.isColumnHidden(COLUMNS.index("Series")) and again.settings.book_hidden == []
    again.close()


def test_movie_columns(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.movies.window import COLUMNS, MoviesWindow

    w = MoviesWindow(MediaSettings.load())
    next(a for a in w.columns.menu().actions() if a.text() == "Folder").setChecked(False)
    assert w.table.isColumnHidden(COLUMNS.index("Folder"))
    assert MediaSettings.load().movie_hidden == ["Folder"]
    w.close()


def test_movie_name_column_drag_resizes(tmp_path):
    """Name was Stretch, which Qt won't let you drag; now every column is Interactive (the last fills the rest)."""
    QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QHeaderView

    from media_manager.movies.window import COLUMNS, MoviesWindow

    w = MoviesWindow(MediaSettings.load())
    header = w.table.horizontalHeader()
    assert all(header.sectionResizeMode(c) == QHeaderView.ResizeMode.Interactive for c in range(len(COLUMNS)))
    header.resizeSection(0, 200)
    assert header.sectionSize(0) == 200
    w.close()


def test_music_columns_in_the_gear_menu(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.bars import _music_columns

    from .test_window import _music_folders

    _music_folders(tmp_path)
    win = build_window()
    menu = QMenu()
    _music_columns(win.music, menu)
    ticks = _ticks(menu)
    assert "Title" in ticks and "Artist" in ticks
    view = win.music.active()
    col = next(c for c in range(view.model().columnCount())
               if view.model().headerData(c, Qt.Orientation.Horizontal) == "Artist")
    next(a for a in menu.actions() if a.text() == "Artist").setChecked(False)
    assert view.horizontalHeader().isSectionHidden(col)
    win.close()
