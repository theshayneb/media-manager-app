"""0.7.116 (the user's approved mock-ups "uniform" A–L) and display names in the Folders list."""
from PySide6.QtWidgets import QApplication


def _window(tmp_path):  # type: ignore[no-untyped-def]
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    win = build_window()
    win.resize(1900, 1000)
    win.show()
    return win


def _labels(win):  # type: ignore[no-untyped-def]
    return [win.list.item(r).text().strip() for r in range(win.list.count())]


def test_a_folder_can_be_given_another_name(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from media_manager import photo_library

    win = _window(tmp_path)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("My photos", True))
    win.rename_entry(photo_library.KEY, "Library")
    assert win.media.folder_names == {photo_library.KEY: "My photos"} and "My photos" in _labels(win)
    review = next(k for k, label, _t in win.entries()["music"] if label == "Review")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Downloads", True))
    win.rename_entry(review, win._default_name("music", review))
    assert "Downloads" in _labels(win) and "Review" not in _labels(win)
    assert win._default_name("music", review) == "Review"  # (its own name, for going back)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("", True))  # empty: its own name again
    win.rename_entry(review, "Review")
    assert "Review" in _labels(win) and review not in win.media.folder_names
    win.close()


def test_one_look(tmp_path):
    win = _window(tmp_path)
    labels = _labels(win)
    assert "Photos & Videos" in labels and "Books" in labels  # B: the cards' own title style
    assert win.folders_dock.titleBarWidget().text() == "Folders"  # C
    # E–G: Music's Tags panel is Details, in cards; the switch drives Music's own pages
    win.show_kind("music")
    details = win.music_details
    assert win.tags_dock.windowTitle() == "Details" and win.tags_dock.titleBarWidget().text() == "Details"
    tabs = win.music.editor.tag_tabs
    details.switch.buttons[2].click()
    assert tabs.currentIndex() == 2
    tabs.setTabText(2, "Other (3)")
    assert details.switch.buttons[2].text() == "Other (3)"
    win.music.editor.rating.set_value(5)
    assert details.rating.summary.text() == "loved"
    assert win.music.editor.save_btn.text() == "Save" and win.music.editor.save_btn.property("primary")
    assert "🔎" not in win.music.editor.lookup_btn.text()
    # I: Movies' controls are Music's
    movies = win.movies
    assert movies.prev_btn.text() == "⏮" and movies.next_btn.text() == "⏭"
    assert movies.play_btn.minimumWidth() == win.music.player.play_btn.minimumWidth()
    win.close()


def test_layouts_cards_follow_their_parts(tmp_path):
    win = _window(tmp_path)
    tab, pages = win.layouts_tab, win.layouts
    pages.heading.setText('<b>Week 47</b><br><span style="color: grey">Sun, Nov 22 – Sat, Nov 28</span>')
    assert tab.week_card.header.text() == "Week 47" and "Nov 22" in tab.week_line.text()
    pages.waiting.setText("Waiting in Project Life (7)")
    assert tab.waiting_card.header.text() == "Waiting" and tab.waiting_card.summary.text() == "7 in Project Life"
    pages.waiting.setText("December 3's prints and cards (4) · not in a pocket: 1")
    assert tab.waiting_card.header.text() == "December 3's prints and cards"
    assert tab.waiting_card.summary.text() == "4 · 1 not in a pocket"
    win.templates.cards.setText('<b>Week 47\'s cards</b><br><span style="color: x">None yet</span>')
    assert tab.cards_card.summary.text() == "None yet" and tab.cards_lines.isHidden()
    win.close()


def test_spread_planned_line_is_one_line(tmp_path):
    win = _window(tmp_path)
    verdict = win.layouts_tab.spread_card.summary
    assert not verdict.wordWrap() and verdict.minimumWidth() <= 1
    win.close()
