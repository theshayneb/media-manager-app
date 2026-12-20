"""Movies & TV's poster view: where posters come from, the List / Posters switch and the Shift+P player page."""

import os
import subprocess

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from media_manager.movies import posters
from media_manager.settings import MediaSettings
from music_manager.core.ffmpeg import find_ffmpeg


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_poster_beside_the_video_first(tmp_path):
    movie = _touch(tmp_path / "Movies" / "Arrival (2016).mkv")
    assert posters.poster_for(str(movie)) is None
    folder_pic = _touch(tmp_path / "Movies" / "folder.jpg")
    assert posters.poster_for(str(movie), alone=False) is None  # a shared folder's picture isn't this movie's
    assert posters.poster_for(str(movie), alone=True) == str(folder_pic)
    own = _touch(tmp_path / "Movies" / "Arrival (2016).JPG")
    assert posters.poster_for(str(movie), alone=False) == str(own)
    best = _touch(tmp_path / "Movies" / "Arrival (2016)-poster.png")
    assert posters.poster_for(str(movie)) == str(best)


def test_tv_uses_the_season_or_show_poster_not_the_episode_still(tmp_path):
    ep = _touch(tmp_path / "Bluey" / "Season 01" / "Bluey - S01E01 - Magic Xylophone.mkv")
    _touch(ep.with_suffix(".jpg"))  # an episode's still (landscape)
    show = _touch(tmp_path / "Bluey" / "poster.jpg")
    assert posters.poster_for(str(ep), "tv") == str(show)
    season = _touch(tmp_path / "Bluey" / "Season 01" / "poster.jpg")
    assert posters.poster_for(str(ep), "tv") == str(season)


FFMPEG = find_ffmpeg()


@pytest.mark.skipif(not FFMPEG, reason="needs ffmpeg")
def test_a_frame_when_there_is_no_poster(tmp_path):
    video = tmp_path / "Home Movie.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x180:rate=10",
                    str(video)], check=True)
    frame = posters.frame_for(str(video), tmp_path / "cache", FFMPEG)
    assert frame and os.path.isfile(frame)
    assert posters.frame_for(str(video), tmp_path / "cache", None) == frame  # kept: no ffmpeg needed again
    QApplication.instance() or QApplication([])
    from media_manager.movies.poster_view import cover

    assert cover(QImage(frame), 300, 450).size().toTuple() == (300, 450)


def _window(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.movies.window import MoviesWindow

    folder = tmp_path / "Movies"
    for name in ("Arrival 2016.mkv", "Coco 2017.mkv", "Up 2009.mkv"):
        _touch(folder / name)
    w = MoviesWindow(MediaSettings.load())
    w.resize(1200, 700)
    w.show()
    w.open_entry({"path": str(folder), "label": "Movies", "kind": "movies"})
    w.bg.wait(5000)
    QApplication.processEvents()
    assert w.table.rowCount() == 3
    return w, str(folder)


def _row(w, name):
    return next(r for r in range(w.table.rowCount()) if w.table.item(r, 0).text() == name)


def _labels(w):
    from media_manager.movies.poster_view import LABEL_ROLE

    return [w.table.item(r, 0).data(LABEL_ROLE) for r in range(w.table.rowCount())]


def test_posters_share_the_tables_rows_and_selection(tmp_path):
    from media_manager.movies.poster_view import LABEL_ROLE

    w, folder = _window(tmp_path)
    assert w.mode == "list" and w.stack.currentWidget() is w.split  # List is the default
    w.posters_act.trigger()
    assert w.stack.currentWidget() is w.poster_view
    assert MediaSettings.load().movie_views == {folder: {"mode": "posters"}}  # remembered for this folder
    assert w.view_btn.text() == "Posters ▾"
    assert w.table.item(_row(w, "Arrival 2016.mkv"), 0).data(LABEL_ROLE) == "Arrival (2016)"
    w.poster_view.setCurrentIndex(w.table.model().index(_row(w, "Coco 2017.mkv"), 0))
    assert [os.path.basename(p) for p in w.selected_paths()] == ["Coco 2017.mkv"]
    w.search.setText("up")
    assert w.poster_view.isRowHidden(_row(w, "Coco 2017.mkv")) and not w.poster_view.isRowHidden(_row(w, "Up 2009.mkv"))
    w.search.setText("")
    w.list_act.trigger()
    assert w.stack.currentWidget() is w.split and MediaSettings.load().movie_views == {folder: {"mode": "list"}}
    w.close()


def test_shift_p_opens_the_player_as_a_page(tmp_path):
    w, folder = _window(tmp_path)
    w.posters_act.trigger()
    order = _labels(w)  # the table's sort, which the posters follow
    w.table.selectRow(0)
    w.toggle_page()  # what Shift+P does
    assert w.on_page and w.stack.currentWidget() is w.page and w.right.parent() is w.page
    assert w.page_title.text() == order[0]
    w.step(1)
    assert w.page_title.text() == order[1] and w.selected_paths() == [w.table.item(1, 0).data(Qt.ItemDataRole.UserRole)]
    w.step(5)
    assert w.page_title.text() == order[2]  # stops at the last one
    w.step(-9)
    assert w.page_title.text() == order[0]
    w.close_page()
    assert not w.on_page and w.stack.currentWidget() is w.poster_view and w.right.parent() is w.split
    w.close()
    w2, _ = _window(tmp_path / "again")  # a folder never switched starts as List
    assert w2.mode == "list"
    w2.close()


def test_double_click_in_posters_opens_the_page(tmp_path):
    w, _folder = _window(tmp_path)
    w.posters_act.trigger()
    w.table.selectRow(_row(w, "Up 2009.mkv"))
    w.play_selected()
    assert w.on_page and w.page_title.text() == "Up (2009)"
    w.list_act.trigger()  # switching views leaves the page
    assert not w.on_page and w.stack.currentWidget() is w.split
    w.close()


def test_each_folder_keeps_its_own_view_and_sort(tmp_path):
    w, folder = _window(tmp_path)
    assert [w.table.item(r, 0).text() for r in range(3)] == ["Arrival 2016.mkv", "Coco 2017.mkv", "Up 2009.mkv"]
    w.posters_act.trigger()
    w.sort_by(0, True)  # Name, Z–A
    other = tmp_path / "Other"
    _touch(other / "Zoo 2001.mkv")
    _touch(other / "Ant 2002.mkv")
    w.open_entry({"path": str(other), "label": "Other", "kind": "movies"})
    w.bg.wait(5000)
    QApplication.processEvents()
    assert w.mode == "list" and w.table.item(0, 0).text() == "Ant 2002.mkv"  # the other folder: its own (default)
    w.open_entry({"path": folder, "label": "Movies", "kind": "movies"})
    w.bg.wait(5000)
    QApplication.processEvents()
    assert w.mode == "posters" and w.table.item(0, 0).text() == "Up 2009.mkv"  # this folder's came back
    assert MediaSettings.load().movie_views[folder] == {"mode": "posters", "sort": 0, "desc": True}
    w.view_menu.aboutToShow.emit()
    assert w.sort_acts[0].isChecked() and w.desc_act.isChecked()
    w.close()


def test_old_setting_still_read(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.movies.window import MoviesWindow

    media = MediaSettings.load()
    media.movie_views = {str(tmp_path): "posters"}  # how 0.7.113 kept it
    w = MoviesWindow(media)
    w.open_entry({"path": str(tmp_path), "label": "M", "kind": "movies"})
    assert w.mode == "posters"
    w.close()


def test_top_bar_dividers_are_drawn():
    from media_manager.bars import FLAT_BAR

    assert "QToolBar::separator" in FLAT_BAR
