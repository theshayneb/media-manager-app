"""Bug 38: a long file name in Photo Templates' December Daily pockets held the panel wide, not resizable."""
from types import SimpleNamespace

from PySide6.QtWidgets import QApplication, QLabel

from media_manager import day_plan
from media_manager.layouts_panel import LayoutsPanel, LayoutsTab, TemplatesPanel, short
from media_manager.settings import MediaSettings
from media_manager.shell import scrolled

LONG = "C:/P/MV5BMTE2MzRhYTktMTFhNi00ZjU3LTg1NTItZmQ3ZTk1ODQ1YWUxXkEyXkFqcGc@._V1_FMjpg_UX1000_ - 4x4 Border.jpg"


def test_short_keeps_the_ends():
    assert short("Beach day") == "Beach day"
    cut = short("MV5BMTE2MzRhYTktMTFhNi00ZjU3LTg1NTItZmQ3ZTk1ODQ1YWUx - 4x4 Border")
    assert len(cut) <= 34 and cut.startswith("MV5BMTE2") and cut.endswith("4x4 Border") and "…" in cut


def test_long_name_keeps_the_layouts_tab_narrow():
    """Since 0.7.84 the day's pockets are drawn in the spread (a print's name on hover); the tab scrolls."""
    QApplication.instance() or QApplication([])
    media = MediaSettings.load()
    pages, cards = LayoutsPanel(media, SimpleNamespace()), TemplatesPanel(media)
    tab = LayoutsTab(pages, cards)
    tab.resize(320, 800)
    tab.show()
    QApplication.processEvents()
    before = tab.minimumSizeHint().width()
    pages.right_pic.show_page(day_plan.by_name("6x4", day_plan.day_pages("6x4")[0].name), "6x4", paths=[LONG])
    cards.chosen.setText(LONG.replace(" ", "_"))
    pages.heading.setText(LONG.replace(" ", "_"))
    QApplication.processEvents()
    assert tab.minimumSizeHint().width() <= max(before, 300)
    assert pages.right_pic._path(0) == LONG
    tab.close()


def test_scrolled_panel_can_be_narrower_than_its_contents():
    QApplication.instance() or QApplication([])
    label = QLabel("short")
    area = scrolled(label)
    start = area.minimumSizeHint().width()
    label.setText("x" * 300)  # later: a line that can't wrap
    assert label.minimumSizeHint().width() > 1000 and area.minimumSizeHint().width() <= start + 30
