"""Print size's Week list: its last item "Choose a date…" opens a calendar (today chosen) and the day picked becomes
the print copy's date taken (the user's request, 0.7.74). The combo's data for it is "date:YYYY-MM-DD"."""

from __future__ import annotations

from datetime import date, datetime, time

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QCalendarWidget, QComboBox, QDialog, QDialogButtonBox, QVBoxLayout, QWidget

PICK = "pick"
PREFIX = "date:"


def chosen_day(data: str) -> date | None:
    """ "date:2026-03-03" → that day; a week ("2026-10") or nothing → None."""
    if not data or not data.startswith(PREFIX):
        return None
    try:
        return date.fromisoformat(data[len(PREFIX):])
    except ValueError:
        return None


def on_day(taken: datetime | None, day: date) -> datetime:
    """The print's date taken on the day chosen: the photo's own time of day kept, else noon."""
    return datetime.combine(day, taken.time() if taken is not None else time(12, 0))


def label(day: date) -> str:
    return f"{day:%a} {day:%b} {day.day}, {day.year}  (chosen)"


def pick_day(parent: QWidget | None, start: date | None = None, week_start: str = "sunday") -> date | None:
    """A calendar, today (or start) chosen, weeks starting as the album's do; None when cancelled."""
    box = QDialog(parent)
    box.setWindowTitle("Choose the print's date")
    cal = QCalendarWidget(box)
    cal.setGridVisible(True)
    cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)  # (not the album's weeks)
    cal.setFirstDayOfWeek(Qt.DayOfWeek.Monday if week_start == "monday" else Qt.DayOfWeek.Sunday)
    day = start or date.today()
    cal.setSelectedDate(QDate(day.year, day.month, day.day))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, box)
    buttons.accepted.connect(box.accept)
    buttons.rejected.connect(box.reject)
    cal.activated.connect(lambda _d: box.accept())  # (a double-click picks it)
    lay = QVBoxLayout(box)
    lay.addWidget(cal)
    lay.addWidget(buttons)
    box.calendar = cal  # type: ignore[attr-defined]  # (tests)
    if box.exec() != QDialog.DialogCode.Accepted:
        return None
    q = cal.selectedDate()
    return date(q.year(), q.month(), q.day())


def add_choose(combo: QComboBox, week_start: str = "sunday", pick=pick_day) -> None:  # type: ignore[no-untyped-def]
    """After the weeks are filled in: the "Choose a date…" item at the end."""
    combo.addItem("Choose a date…", PICK)
    combo.setProperty("before_pick", combo.currentIndex())
    combo.setProperty("week_start", week_start)
    if not combo.property("pick_hooked"):
        combo.setProperty("pick_hooked", True)
        combo.activated.connect(lambda i: _activated(combo, i, pick))


def _activated(combo: QComboBox, index: int, pick) -> None:  # type: ignore[no-untyped-def]
    if combo.itemData(index) != PICK:
        combo.setProperty("before_pick", index)
        return
    current = chosen_day(combo.itemData(combo.property("before_pick") or 0) or "")
    day = pick(combo, current, combo.property("week_start") or "sunday")
    if day is None:  # cancelled: back to what was chosen
        combo.setCurrentIndex(combo.property("before_pick") or 0)
        return
    data = PREFIX + day.isoformat()
    at = next((n for n in range(combo.count()) if (combo.itemData(n) or "").startswith(PREFIX)), -1)
    if at < 0:
        at = combo.count() - 1  # just above "Choose a date…"
        combo.insertItem(at, label(day), data)
    else:
        combo.setItemText(at, label(day))
        combo.setItemData(at, data)
    combo.setCurrentIndex(at)
    combo.setProperty("before_pick", at)
