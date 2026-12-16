"""Print size's Week list: "Choose a date…" (a calendar) sets the print's own date taken."""

from datetime import date, datetime

from PySide6.QtWidgets import QApplication, QComboBox

from media_manager import date_choice, print_size


def test_choose_a_date_in_the_week_list():
    _app = QApplication.instance() or QApplication([])
    combo = QComboBox()
    items, current = print_size.week_choices(datetime(2026, 11, 20, 15), "", "sunday")
    for label, data in items:
        combo.addItem(label, data)
    combo.setCurrentIndex(current)
    answers, asked = [None, date(2026, 12, 16), date(2027, 1, 2)], []

    def pick(_parent, start, week_start):
        asked.append((start, week_start))
        return answers.pop(0)

    date_choice.add_choose(combo, "sunday", pick)
    last = combo.count() - 1
    assert combo.itemText(last) == "Choose a date…"

    combo.setCurrentIndex(last)
    combo.activated.emit(last)  # cancelled: back to the photo's week
    assert combo.currentIndex() == current and asked == [(None, "sunday")]

    combo.setCurrentIndex(last)
    combo.activated.emit(last)
    assert combo.currentData() == "date:2026-12-16" and "Dec 16, 2026" in combo.currentText()
    assert combo.itemText(combo.count() - 1) == "Choose a date…"

    n = combo.count()
    combo.setCurrentIndex(n - 1)
    combo.activated.emit(n - 1)  # another day: the same item changed, not a second one
    assert combo.count() == n and combo.currentData() == "date:2027-01-02"
    assert asked[-1] == (date(2026, 12, 16), "sunday")  # (the calendar opens on the day chosen before)


def test_the_day_chosen_is_the_date_taken():
    assert date_choice.chosen_day("date:2026-03-03") == date(2026, 3, 3)
    assert date_choice.chosen_day("2026-10") is None and date_choice.chosen_day("") is None
    assert date_choice.chosen_day("pick") is None
    assert date_choice.on_day(datetime(2025, 7, 4, 9, 30), date(2026, 3, 3)) == datetime(2026, 3, 3, 9, 30)
    assert date_choice.on_day(None, date(2026, 3, 3)) == datetime(2026, 3, 3, 12, 0)
