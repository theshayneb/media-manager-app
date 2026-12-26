"""December Daily (the user's approved mock-ups): a label view named "December Daily" is grouped by day with every day
of December shown, the ones with nothing yet in orange (grid.PhotoModel.every_day), and this strip above the grid:
a box per day (no title line since 0.7.72, the user's request): green = every pocket of the day's spread
filled (day_plan), half green = started, orange = nothing yet; hover = "3 of 5 pockets"; a click jumps to that day
and shows it in the Layouts and Photo Templates tabs. The day headers say "3 of 5 pockets" too.
"""

from __future__ import annotations

import os
from datetime import date

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QAbstractItemView, QMenu, QWidget

from photo_manager.ui.grid import EMPTY_DAY, GroupHeader, album_week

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
TOP = 8  # above the boxes (no title line: the user's request, 0.7.72)
PAD = 12
BOX, GAP = 26, 6
WEEK_GAP = 18  # a little more room after each album week (the user's choice B, 0.7.128)


Place = tuple[float, float, float]  # a day box: x, row, width


def box_layout(days: list[date], width: float, week_start: str = "sunday") -> tuple[int, list[Place]]:
    """The day boxes across the whole width (the user's choice B): (rows, [(x, row, box width)]). One row when its
    boxes come out at least BOX wide, else as few even rows as make them so (squares then at worst). Boxes are BOX
    high; the gap after a day is WEEK_GAP where the scrapbook week ends (album_week: right for every year)."""
    n = len(days)
    if not n:
        return 1, []
    ends = [i < n - 1 and album_week(days[i], week_start)[1] != album_week(days[i + 1], week_start)[1]
            for i in range(n)]
    for rows in range(1, n + 1):
        per = -(-n // rows)
        out: list[Place] = []
        ok = True
        for r in range(rows):
            chunk = range(r * per, min(n, (r + 1) * per))
            if not chunk:
                continue
            gaps = sum(WEEK_GAP if ends[i] else GAP for i in chunk[:-1])
            w = (width - 2 * PAD - gaps) / len(chunk)
            if w < BOX:
                if rows < n:
                    ok = False
                    break
                w = BOX
            x = PAD
            for i in chunk:
                out.append((x, r, w))
                x += w + (WEEK_GAP if ends[i] else GAP)
        if ok:
            return rows, out
    return n, out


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
        self.view: dict | None = None  # the label view shown (its "done_days": days the user marked done)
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
                if header is not None and self.marked(d):  # (done by hand: a physical card the app can't see)
                    header.empty, header.started = False, False
                    header.note = "marked done"
                elif header is not None and not header.empty:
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

    def marked(self, day: date) -> bool:
        """The user marked this day done (right-click on its box): physical cards the app can't count."""
        return self.view is not None and day.isoformat() in (self.view.get("done_days") or [])

    def mark(self, day: date, done: bool) -> None:
        if self.view is None:
            return
        days = set(self.view.get("done_days") or [])
        days.add(day.isoformat()) if done else days.discard(day.isoformat())
        self.view["done_days"] = sorted(days)
        if self.media is not None:
            self.media.save()
        self._fold(day, done)
        self.refresh()

    def _fold(self, day: date, done: bool) -> None:
        """A day marked done folds its group away; marked not done, it opens again (the user's request)."""
        title = _title(day)
        if title not in self.model.group_titles() or (title in self.model.collapsed) == done:
            return
        self.model.set_collapsed(title, done)  # (the shell's wrapper remembers it)
        self.grid.apply_hidden()
        self.grid.relayout()

    def state_of(self, day: date, fill: day_plan.DayFill) -> str:
        return "full" if self.marked(day) else fill.state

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

    def week_start(self) -> str:
        return getattr(getattr(self.photos, "settings", None), "week_start", "sunday") or "sunday"

    def _layout(self, width: float) -> tuple[int, list[Place]]:
        return box_layout([d for d, _f in self.days], width, self.week_start())

    def _place(self) -> None:
        r = self.grid.contentsRect()
        width = r.width() - self.scrollbar_room()
        rows, _boxes = self._layout(width)
        height = TOP + rows * (BOX + GAP) + 8
        if self.grid.viewportMargins().top() != height:
            self.grid.setViewportMargins(0, height, 0, 0)
        self.setGeometry(r.left(), r.top(), width, height)
        self.raise_()

    def scrollbar_room(self) -> int:
        """The grid's scrollbar's width, always left free on the right (0.7.151: it covered day 31's box), so the
        boxes don't jump as it comes and goes."""
        from PySide6.QtWidgets import QStyle

        if self.grid.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
            return 0
        bar = self.grid.verticalScrollBar()
        return max(bar.sizeHint().width(), self.grid.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent))

    # ---------------------------------------------------------------- drawing
    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        p.fillRect(self.rect(), pal.color(QPalette.ColorRole.Base))
        text = pal.color(QPalette.ColorRole.Text)
        _rows, places = self._layout(self.width())
        small = QFont(self.font())
        small.setBold(True)
        small.setPixelSize(12)
        p.setFont(small)
        self._boxes = []
        for (day, fill), (x, row, w) in zip(self.days, places, strict=False):
            box = QRectF(x, TOP + row * (BOX + GAP), w, BOX)
            self._boxes.append(box)
            state = self.state_of(day, fill)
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
        if n >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self.jump(self.days[n][0].day)

    def contextMenuEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        """Right-click on a day: mark it done (the user's physical cards), or count its pockets again."""
        n = self._box_at(QPointF(event.pos()))
        if n < 0 or self.view is None:
            return
        day = self.days[n][0]
        menu = QMenu(self)
        if self.marked(day):
            menu.addAction(f"Not done: count {day:%B} {day.day}'s pockets again", lambda: self.mark(day, False))
        else:
            menu.addAction(f"Mark {day:%B} {day.day} done", lambda: self.mark(day, True))
        menu.exec(event.globalPos())

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        n = self._box_at(event.position())
        if n < 0:
            self.setToolTip("")
            return
        day, fill = self.days[n]
        tip = f"{day:%B} {day.day}: {fill.filled} of {fill.total} pocket{'' if fill.total == 1 else 's'}"
        if fill.extra:
            tip += f" · {len(fill.extra)} more not in a pocket"
        if self.marked(day):
            tip += " · marked done by you"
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
