"""December Daily (the user's approved mock-ups): a label view named "December Daily" is grouped by day with every day
of December shown, the ones with nothing yet in orange (grid.PhotoModel.every_day), and this strip above the grid:
"December Daily · 4 of 31 days done · 1 started · 26 to go" and a box per day: green = every pocket of the day's spread
filled (day_plan), half green = started, orange = nothing yet; hover = "3 of 5 pockets"; a click jumps to that day
and shows it in the Layouts and Photo Templates tabs. The day headers say "3 of 5 pockets" too.
"""

from __future__ import annotations

import os
from collections import Counter
from datetime import date

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QAbstractItemView, QWidget

from photo_manager.ui.grid import EMPTY_DAY, STARTED_DAY, GroupHeader

from . import day_plan, layouts

_SHAPES: dict[tuple, str | None] = {}


def photo_shape(path: str) -> str | None:
    """A photo's shape as it's seen (turned by its EXIF orientation), read from its header once per version of the
    file; None when it can't be read or is only in OneDrive (nothing is downloaded)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (os.path.normcase(path), st.st_size, st.st_mtime)
    if key in _SHAPES:
        return _SHAPES[key]
    from .faces.engine import online_only

    found = None
    if not online_only(path):
        try:
            from PIL import Image

            with Image.open(path) as im:
                w, h = im.size
                if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):
                    w, h = h, w
            found = day_plan.shape(w, h)
        except Exception:  # noqa: BLE001 - not a picture it can read: no pocket by shape
            found = None
    _SHAPES[key] = found
    return found

DONE = QColor("#3e8e5e")
TOP = 42  # the title line
PAD = 12
BOX, GAP = 26, 6


def is_december_daily(name: str) -> bool:
    return "december daily" in (name or "").casefold()


class DayStrip(QWidget):
    """Sits at the top of Photos' grid (in its viewport margin) while a December Daily view is shown. Each day's
    pockets (day_plan: its spread's pages, from layouts.Plan) are counted against the day's prints and cards."""

    changed = Signal()  # counted again, or another day chosen (the Layouts and Templates tabs follow)

    def __init__(self, photos, media=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(photos.grid)
        self.photos = photos
        self.media = media
        self.grid = photos.grid
        self.model = photos.model
        self.page = day_plan.DEFAULT_PAGE  # the album's page size (the label view's "page")
        self.days: list[tuple[date, day_plan.DayFill]] = []
        self.day: date | None = None  # the day the tabs show (a click on a box, or the selected photo's)
        self._boxes: list[QRectF] = []
        self.setVisible(False)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model.modelReset.connect(self.refresh)
        self.grid.installEventFilter(self)
        self.grid.selectionModel().currentChanged.connect(lambda *_a: self._picked_photo())

    # ---------------------------------------------------------------- shown or not
    def wanted(self) -> bool:
        return bool(self.model.every_day) and self.model.group_by == "day"

    def plan(self) -> layouts.Plan:
        folder = getattr(self.media, "print_folder", "") or ""
        return layouts.Plan(folder if os.path.isdir(folder) else "")

    def spread(self, day: date, plan: layouts.Plan | None = None) -> tuple[layouts.Layout | None, bool,
                                                                          layouts.Layout | None]:
        """(left page, locked, right page) of a day: None = not chosen."""
        plan = plan or self.plan()
        left_name, locked = plan.day_left(day)
        return (day_plan.by_name(self.page, left_name), locked,
                day_plan.by_name(self.page, plan.day_right(day)))

    def refresh(self) -> None:
        on = self.wanted()
        if on:
            plan = self.plan()
            headers = {h.title: h for h in self.model.rows if isinstance(h, GroupHeader)}
            self.days = []
            for d in self.model.month_days():
                header = headers.get(_title(d))
                left, _locked, right = self.spread(d, plan)
                fill = day_plan.fill_day(left, right, self.page, header.paths if header else [], photo_shape)
                self.days.append((d, fill))
                if header is not None and not header.empty:
                    header.note = f"{fill.filled} of {fill.total} pocket{'' if fill.total == 1 else 's'}"
                    header.started = fill.state == "started"
            self.grid.viewport().update()
        if on != self.isVisible():
            self.setVisible(on)
        if on:
            self._place()
            self.update()
        else:
            self.grid.setViewportMargins(0, 0, 0, 0)
        self.changed.emit()

    def fill_of(self, day: date) -> day_plan.DayFill | None:
        return next((f for d, f in self.days if d == day), None)

    def current_day(self) -> date | None:
        """The day the tabs show: the one chosen, else today (in December), else the first."""
        if not self.days:
            return None
        days = [d for d, _f in self.days]
        if self.day in days:
            return self.day
        return date.today() if date.today() in days else days[0]

    def _picked_photo(self) -> None:
        if not self.isVisible():
            return
        path = self.grid.current_path()
        item = self.model.item(path) if path else None
        meta = getattr(item, "meta", None)
        taken = meta.date_taken.date() if meta is not None and meta.date_taken is not None else None
        if taken is not None and taken != self.day and any(d == taken for d, _f in self.days):
            self.day = taken
            self.update()
            self.changed.emit()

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
        states = Counter(f.state for _d, f in self.days)
        done, started = states["full"], states["started"]
        x = PAD
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSizeF(self.font().pointSizeF() + 1)
        top = QRectF(x, 8, self.width(), 26)
        words = [("December Daily", text, True), (f"   ·   {done} of {len(self.days)} days done", dim, False)]
        if started:
            words += [("   ·   ", dim, False), (f"{started} started", STARTED_DAY, False)]
        words += [("   ·   ", dim, False), (f"{len(self.days) - done - started} to go", EMPTY_DAY, False)]
        for said, colour, bold in words:
            p.setFont(font if bold else self.font())
            p.setPen(colour)
            p.drawText(top.adjusted(x - PAD, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, said)
            x += p.fontMetrics().horizontalAdvance(said)
        size = BOX
        cols = self._columns(self.width())
        small = QFont(self.font())
        small.setBold(True)
        small.setPixelSize(12)
        p.setFont(small)
        self._boxes = []
        for n, (day, fill) in enumerate(self.days):
            box = QRectF(PAD + n % cols * (size + GAP), TOP + n // cols * (size + GAP), size, size)
            self._boxes.append(box)
            state = fill.state
            if state == "full":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(DONE)
                p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor("white"))
            elif state == "started":  # the bottom half green
                path = QPainterPath()
                path.addRoundedRect(box, 5, 5)
                p.save()
                p.setClipRect(QRectF(box.left(), box.center().y(), box.width(), box.height() / 2))
                p.fillPath(path, DONE)
                p.restore()
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(DONE, 1.6))
                p.drawRoundedRect(box.adjusted(0.8, 0.8, -0.8, -0.8), 5, 5)
                p.setPen(text)
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(EMPTY_DAY, 1.4))
                p.drawRoundedRect(box.adjusted(0.7, 0.7, -0.7, -0.7), 5, 5)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(day.day))
        p.end()

    # ---------------------------------------------------------------- a click: that day
    def _box_at(self, pos) -> int:  # type: ignore[no-untyped-def]
        return next((n for n, box in enumerate(self._boxes) if box.contains(pos)), -1)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self._box_at(event.position())
        if n >= 0:
            self.jump(self.days[n][0].day)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self._box_at(event.position())
        if n < 0:
            self.setToolTip("")
            return
        day, fill = self.days[n]
        tip = f"{day:%B} {day.day}: {fill.filled} of {fill.total} pocket{'' if fill.total == 1 else 's'}"
        if fill.extra:
            tip += f" · {len(fill.extra)} more not in a pocket"
        self.setToolTip(tip)

    def jump(self, day: int) -> None:
        """Show that day: its header at the top of the grid, and in the Layouts and Templates tabs."""
        chosen = date(self.model.every_day_year, self.model.every_day or 12, day)
        self.day = chosen
        self.update()
        self.changed.emit()
        title = _title(chosen)
        for row, r in enumerate(self.model.rows):
            if isinstance(r, GroupHeader) and r.title == title:
                self.grid.scrollTo(self.model.index(row), QAbstractItemView.ScrollHint.PositionAtTop)
                return


def _title(day: date) -> str:
    return f"{day:%A, %B} {day.day}, {day.year}"  # as grid.group_key writes a day's header
