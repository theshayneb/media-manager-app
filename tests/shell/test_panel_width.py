"""Bug 38: a long file name in Photo Templates' December Daily pockets held the panel wide, not resizable."""
from datetime import date

from PySide6.QtWidgets import QApplication, QLabel

from media_manager.day_plan import DayFill
from media_manager.layouts_panel import TemplatesPanel, short
from media_manager.settings import MediaSettings
from media_manager.shell import scrolled

LONG = "C:/P/MV5BMTE2MzRhYTktMTFhNi00ZjU3LTg1NTItZmQ3ZTk1ODQ1YWUxXkEyXkFqcGc@._V1_FMjpg_UX1000_ - 4x4 Border.jpg"


def test_short_keeps_the_ends():
    assert short("Beach day") == "Beach day"
    cut = short("MV5BMTE2MzRhYTktMTFhNi00ZjU3LTg1NTItZmQ3ZTk1ODQ1YWUx - 4x4 Border")
    assert len(cut) <= 34 and cut.startswith("MV5BMTE2") and cut.endswith("4x4 Border") and "…" in cut


def test_long_name_in_a_pocket_keeps_the_panel_narrow():
    QApplication.instance() or QApplication([])
    t = TemplatesPanel(MediaSettings.load())
    t.resize(320, 800)
    t.show()
    QApplication.processEvents()
    before = t.minimumSizeHint().width()
    t.set_day(date(2026, 12, 15), DayFill([("left", "4x4", None), ("right", "4x4", LONG), ("right", "2x2", None)]))
    QApplication.processEvents()
    assert t.minimumSizeHint().width() <= before + 20
    assert "MV5BMTE2MzRhYTktMTFhNi00ZjU3LTg1NTItZmQ3ZTk1ODQ1YWUxXkEyXkFqcGc@._V1_FMjpg_UX1000_" in t.pockets.toolTip()
    t.close()


def test_scrolled_panel_can_be_narrower_than_its_contents():
    QApplication.instance() or QApplication([])
    label = QLabel("short")
    area = scrolled(label)
    start = area.minimumSizeHint().width()
    label.setText("x" * 300)  # later: a line that can't wrap
    assert label.minimumSizeHint().width() > 1000 and area.minimumSizeHint().width() <= start + 30
