"""Details' content fits the panel: nothing is pushed out past its right edge (many saved places used to)."""

from PySide6.QtWidgets import QApplication


def test_details_fit_the_panel(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    win = build_window()
    win.resize(1400, 900)
    win.show()
    photos = win.photos
    photos.settings.location_places = [{"city": c, "state": "", "country": ""} for c in
                                       ("Manhattan", "Brooklyn", "Cincinnati", "Louisville", "Lexington", "Chicago")]
    photos.sidebar.location._fill_places()
    QApplication.processEvents()
    scroll = photos.details_dock.widget()
    print("viewport", scroll.viewport().width(), "min", photos.sidebar.minimumSizeHint().width())
    print("location min", photos.sidebar.location.minimumSizeHint().width())
    assert photos.sidebar.minimumSizeHint().width() <= scroll.viewport().width()
    win.close()
