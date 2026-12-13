"""December Daily (the user's approved mock-up): a label view named "December Daily" is grouped by day with every day of
December shown, the ones with nothing yet in orange (grid.PhotoModel.every_day), and this strip above the grid:
"December Daily · 3 of 31 days done · 28 to go" and a box per day (green = has a card, orange = still to do; a click
jumps to that day).
"""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PySide6.QtWidgets import QAbstractItemView, QWidget

from photo_manager.ui.grid import EMPTY_DAY, GroupHeader

DONE = QColor("#3e8e5e")
TOP = 42  # the title line
PAD = 12
BOX, GAP = 26, 6


def is_december_daily(name: str) -> bool:
    return "december daily" in (name or "").casefold()


class DayStrip(QWidget):
    """Sits at the top of Photos' grid (in its viewport margin) while a December Daily view is shown."""

    def __init__(self, photos) -> None:  # type: ignore[no-untyped-def]
        super().__init__(photos.grid)
        self.photos = photos
        self.grid = photos.grid
        self.model = photos.model
        self.days: list[tuple[int, bool]] = []  # (day, has a card)
        self._boxes: list[QRectF] = []
        self.setVisible(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model.modelReset.connect(self.refresh)
        self.grid.installEventFilter(self)

    # ---------------------------------------------------------------- shown or not
    def wanted(self) -> bool:
        return bool(self.model.every_day) and self.model.group_by == "day"

    def refresh(self) -> None:
        on = self.wanted()
        if on:
            filled = {h.title for h in self.model.rows if isinstance(h, GroupHeader) and not h.empty}
            self.days = [(d.day, _title(d) in filled) for d in self.model.month_days()]
        if on != self.isVisible():
            self.setVisible(on)
        if on:
            self._place()
            self.update()
        else:
            self.grid.setViewportMargins(0, 0, 0, 0)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self.grid and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    def _columns(self, width: int) -> int:
        """Boxes per row: all on one row when they fit, else in even rows (1–16 and 17–31)."""
        days = max(1, len(self.days))
        fit = max(1, int((width - 2 * PAD + GAP) // (BOX + GAP)))
        rows = -(-days // fit)
        return -(-days // rows)

    def _place(self) -> None:
        r = self.grid.contentsRect()
        rows = -(-max(1, len(self.days)) // self._columns(r.width()))
        height = TOP + rows * (BOX + GAP) + 8
        if self.grid.viewportMargins().top() != height:
            self.grid.setViewportMargins(0, height, 0, 0)
        self.setGeometry(r.left(), r.top(), r.width(), height)
        self.raise_()

    # ---------------------------------------------------------------- drawing
    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        p.fillRect(self.rect(), pal.color(QPalette.ColorRole.Base))
        text = pal.color(QPalette.ColorRole.Text)
        dim = QColor(text)
        dim.setAlphaF(0.6)
        done = sum(1 for _d, ok in self.days if ok)
        x = PAD
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSizeF(self.font().pointSizeF() + 1)
        top = QRectF(x, 8, self.width(), 26)
        for words, colour, bold in (("December Daily", text, True),
                                    (f"   ·   {done} of {len(self.days)} days done   ·   ", dim, False),
                                    (f"{len(self.days) - done} to go", EMPTY_DAY, False)):
            p.setFont(font if bold else self.font())
            p.setPen(colour)
            p.drawText(top.adjusted(x - PAD, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, words)
            x += p.fontMetrics().horizontalAdvance(words)
        size = BOX
        cols = self._columns(self.width())
        small = QFont(self.font())
        small.setBold(True)
        small.setPixelSize(12)
        p.setFont(small)
        self._boxes = []
        for n, (day, ok) in enumerate(self.days):
            box = QRectF(PAD + n % cols * (size + GAP), TOP + n // cols * (size + GAP), size, size)
            self._boxes.append(box)
            if ok:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(DONE)
                p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor("white"))
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(EMPTY_DAY, 1.4))
                p.drawRoundedRect(box.adjusted(0.7, 0.7, -0.7, -0.7), 5, 5)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(day))
        p.end()

    # ---------------------------------------------------------------- a click: that day
    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        for n, box in enumerate(self._boxes):
            if box.contains(event.position()):
                self.jump(self.days[n][0])
                return

    def jump(self, day: int) -> None:
        title = _title(date(self.model.every_day_year, self.model.every_day or 12, day))
        for row, r in enumerate(self.model.rows):
            if isinstance(r, GroupHeader) and r.title == title:
                self.grid.scrollTo(self.model.index(row), QAbstractItemView.ScrollHint.PositionAtTop)
                return


def _title(day: date) -> str:
    return f"{day:%A, %B} {day.day}, {day.year}"  # as grid.group_key writes a day's header
