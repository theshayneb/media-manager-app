"""0.7.107 (the user's approved mock-up): Details' sections and the Folders list's sections are cards."""
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication

from tests.shell.test_window import _music_folders


def test_card_summaries():
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.panels import _few, _summaries

    one = [SimpleNamespace(meta=Meta(keywords=["me", "queens"], label="Red", city="Queens"))]
    words = _summaries(one)
    assert words == {"labels": "Red", "keywords": "2 on this photo", "location": "Queens"}
    two = one + [SimpleNamespace(meta=Meta())]
    words = _summaries(two)
    assert words["keywords"] == "2 on the selection" and words["location"] == "different"
    assert _summaries([SimpleNamespace(meta=Meta())]) == {"labels": "none", "keywords": "none",
                                                         "location": "not set"}
    assert _summaries([SimpleNamespace(meta=None)]) == {}  # still reading
    assert _few(["a", "b", "c", "d", "e"], 7) == "a\nb\nc\nand 4 more"


def test_folders_list_cards(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window

    _music_folders(tmp_path)
    win = build_window()
    win.show()
    cards = win.list.cards()
    assert len(cards) == 4  # Photos & Videos, Music, Movies & TV, Books
    for upper, lower in zip(cards, cards[1:], strict=False):
        assert upper.bottom() < lower.top()  # a gap between cards
    win.close()
