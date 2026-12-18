"""The Layouts panel: a tab with Photos' Details (click Layouts, it covers Details; click Details, it's back).
Each layout's picture, its pockets, and whether they're filled by:
- in the Project Life folder (or a folder in it): the group of the Photos grid that the selected picture is in
  (a subfolder like Week 1, a week, "No date taken"…), dated or not;
- anywhere else: the print copies in the Project Life folder from the selected photo's week (else this week).
Weeks are the scrapbook's (photo_manager.ui.grid.album_week). Above the list: the week's spread (layouts.Plan):
the left page (the back of last week's right page, locked) and the right page you choose (double-click a
layout, or right-click it)."""

from __future__ import annotations

import html
import os
import time
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.workers import Background
from photo_manager.ui.grid import album_week

from . import day_plan, layouts, template_fill

FIT_COLOUR, SHORT_COLOUR = "#7cc47c", "#d8a050"


_ICONS: dict[tuple[str, float], QIcon] = {}


def layout_icon(path: str) -> QIcon | None:
    """A layout's picture for the list (PSDs too), made once per version of the file."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return None
    if key not in _ICONS:
        image = layouts.template_image(path, 192)
        if image is None:
            return None
        from photo_manager.ui.grid import pil_to_qimage

        _ICONS[key] = QIcon(QPixmap.fromImage(pil_to_qimage(image)))
    return _ICONS[key]


def pocket_picture(layout: layouts.Layout | None, mirrored: bool = False, w: int = 45, h: int = 60) -> QPixmap:
    """A small drawing of the layout's pockets (mirrored: the back of the sheet, as the next left page)."""
    pix = QPixmap(w, h)
    pix.fill(QColor("#f4f4f4"))
    p = QPainter(pix)
    p.setPen(QPen(QColor("#9aa0a8"), 1))
    p.drawRect(0, 0, w - 1, h - 1)
    if layout is None:
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "?")
    else:
        for pocket in layout.pockets:
            x = (1 - pocket.x - pocket.w) if mirrored else pocket.x
            r = QRectF(2 + x * (w - 4), 2 + pocket.y * (h - 4), pocket.w * (w - 4) - 2, pocket.h * (h - 4) - 2)
            p.fillRect(r, QColor("#ffffff"))
            p.drawRect(r)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, {"tall": "▯", "wide": "▭"}.get(pocket.shape, "□"))
    p.end()
    return pix


STRIP_HEIGHT = 56  # the thumbnails' height in the spread box


def small_pictures(paths) -> list[tuple[str, QImage]]:  # type: ignore[no-untyped-def]
    """(path, small picture) for the strip, read in the background (QImage, not QPixmap: that's for the GUI)."""
    from photo_manager.core import thumbs
    from photo_manager.ui.grid import pil_to_qimage

    out = []
    for path in paths:
        im = thumbs.thumbnail(path, STRIP_HEIGHT * 4)
        if im is not None:
            out.append((path, pil_to_qimage(im)))
    return out


SHORT = 34  # characters of a file name shown in the panels' lists (Bug 38)


def short(name: str, most: int = SHORT) -> str:
    """A long name cut in the middle with "…": one long word (MV5BMTE2MzRhYTkt…) can't wrap, and it held the whole
    panel at its width so it couldn't be made narrower (Bug 38)."""
    return name if len(name) <= most else name[: most - 12].rstrip() + "…" + name[-11:].lstrip()


class ThumbStrip(QWidget):
    """The week's print copies as small pictures, the same height, wrapping onto more rows; hover = the name,
    double-click = select it in the grid."""

    GAP = 5

    def __init__(self, opened, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.opened = opened
        self.pictures: list[tuple[str, QPixmap]] = []
        self.setMouseTracking(True)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_pictures(self, pictures: list[tuple[str, QImage]]) -> None:
        dpr = self.devicePixelRatioF()
        self.pictures = []
        for path, image in pictures:
            pixmap = QPixmap.fromImage(image).scaledToHeight(round(STRIP_HEIGHT * dpr),
                                                             Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(dpr)
            self.pictures.append((path, pixmap))
        self.updateGeometry()
        self.update()

    def _rects(self, width: int) -> list[QRect]:
        rects, x, y = [], 0, 0
        for _path, pixmap in self.pictures:
            w = round(pixmap.width() / pixmap.devicePixelRatio())
            if x and x + w > width:
                x, y = 0, y + STRIP_HEIGHT + self.GAP
            rects.append(QRect(x, y, w, STRIP_HEIGHT))
            x += w + self.GAP
        return rects

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        rects = self._rects(width)
        return rects[-1].bottom() + 1 if rects else 0

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, self.heightForWidth(max(200, self.width())))

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        painter = QPainter(self)
        for rect, (_path, pixmap) in zip(self._rects(self.width()), self.pictures, strict=True):
            painter.drawPixmap(rect, pixmap)
            painter.setPen(QPen(QColor(0, 0, 0, 160), 1))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))

    def _at(self, pos) -> str | None:  # type: ignore[no-untyped-def]
        for rect, (path, _pixmap) in zip(self._rects(self.width()), self.pictures, strict=True):
            if rect.contains(pos):
                return path
        return None

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        path = self._at(event.position().toPoint())
        self.setToolTip(os.path.basename(path) if path else "")
        self.setCursor(Qt.CursorShape.PointingHandCursor if path else Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        path = self._at(event.position().toPoint())
        if path:
            self.opened(path)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().resizeEvent(event)
        if self.heightForWidth(self.width()) != self.height():
            self.updateGeometry()


def labelled(photos, path: str) -> bool:  # type: ignore[no-untyped-def]
    """The photo has a label (as far as Photos and the label views know): it's for that label's album, not regular
    Project Life (the user's rule, 0.7.68)."""
    label_of = getattr(photos, "label_of", None)
    return bool(label_of(path)) if label_of is not None else False


class LayoutsPanel(QWidget):
    def __init__(self, media, photos, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.media, self.photos = media, photos
        self.bg = Background(1)
        self.layouts: list[layouts.Layout] = []
        self.week: layouts.Week | None = None
        self._loaded_from: str | None = None
        self._scanned: tuple[object, float] | None = None
        self._busy = False
        self._again: tuple[bool, bool] | None = None  # a refresh asked for while reading: done after it
        self.album: tuple[int, int, date, date] | None = None  # the scrapbook week shown (year, number, …)
        self.day: date | None = None  # December Daily: the day shown (its spread instead of a week's)
        self._day_pictures: tuple = ()

        # This week's spread: the left page (locked: the back of last week's right page) and the right page.
        self.spread = QFrame()
        self.spread.setFrameShape(QFrame.Shape.StyledPanel)
        grid = QGridLayout(self.spread)
        grid.setContentsMargins(6, 4, 6, 4)
        self.left_pic, self.left_text = QLabel(), QLabel("")
        self.right_pic, self.right_text = QLabel(), QLabel("")
        self.left_clear, self.right_clear = QToolButton(text="✕"), QToolButton(text="✕")
        for row, (pic, text, clear, side) in enumerate(((self.left_pic, self.left_text, self.left_clear, "left"),
                                                        (self.right_pic, self.right_text, self.right_clear,
                                                         "right")), start=0):
            text.setWordWrap(True)
            clear.setAutoRaise(True)
            clear.setToolTip(f"Clear this week's {side} page")
            clear.clicked.connect(lambda _c=False, s=side: self.choose(s, None))
            grid.addWidget(pic, row, 0)
            grid.addWidget(text, row, 1)
            grid.addWidget(clear, row, 2, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(1, 1)
        self.spread_verdict = QLabel("")  # Planned (green) ·· Missing (orange)
        self.spread_verdict.setWordWrap(True)
        self.spread_verdict.setTextFormat(Qt.TextFormat.RichText)
        grid.addWidget(self.spread_verdict, 2, 0, 1, 3)
        # The week's print copies, any size: what's already waiting to fill the spread
        self.waiting = QLabel("")
        self.waiting.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        grid.addWidget(self.waiting, 3, 0, 1, 3)
        self.strip = ThumbStrip(self.show_in_grid)
        grid.addWidget(self.strip, 4, 0, 1, 3)

        self.heading = QLabel("")
        self.heading.setWordWrap(True)
        self.pages_title = QLabel("")  # December Daily: "Pages for a 6 × 4 album"
        font = self.pages_title.font()
        font.setBold(True)
        self.pages_title.setFont(font)
        self.pages_title.setVisible(False)
        self.only_fit = QCheckBox("Only layouts that fit")
        self.only_fit.toggled.connect(lambda _on: self._fill())
        self.list = QListWidget()
        self.list.setIconSize(QSize(72, 96))
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.itemDoubleClicked.connect(lambda item: self.choose("right", item.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        folder_btn = QPushButton("📂 Layouts folder")
        folder_btn.setToolTip("Open the Digital Templates folder (add a picture of a layout there)")
        folder_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.media.layouts_folder)))
        prints_btn = QPushButton("📂 Print copies")
        prints_btn.setToolTip("Open the Project Life folder (where Print size saves)")
        prints_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.media.print_folder)))
        again = QPushButton("↻")
        again.setToolTip("Look again (layouts and print copies)")
        again.setFixedWidth(34)
        again.clicked.connect(lambda: self.refresh(force=True, layouts_too=True))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.heading)
        layout.addWidget(self.spread)  # (no "Next…"/"Double-click…" wording: it took room, the user said)
        layout.addWidget(self.only_fit)
        layout.addWidget(self.pages_title)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        buttons.addWidget(folder_btn)
        buttons.addWidget(prints_btn)
        buttons.addWidget(again)
        layout.addLayout(buttons)

    # ---------------------------------------------------------------- which week
    def week_start(self) -> str:
        return getattr(self.photos.settings, "week_start", "sunday")

    def album_week(self, inside: bool) -> tuple[int, int, date, date] | None:
        """The scrapbook week of the selected picture (elsewhere than Project Life, else this week)."""
        path = self.photos.grid.current_path()
        item = self.photos.model.item(path) if path else None
        meta = getattr(item, "meta", None)
        if meta is not None and meta.date_taken is not None:
            return album_week(meta.date_taken.date(), self.week_start())
        return None if inside else album_week(date.today(), self.week_start())

    def selected_group(self) -> tuple[str, list[str]] | None:
        """In the Project Life folder: (title, pictures) of the grid group the selected picture is in (the whole
        folder when it isn't grouped). Elsewhere None (the week's print copies count instead)."""
        model = self.photos.model
        folder = getattr(model, "folder", "")
        view = getattr(self.photos, "view_passes", None) is not None  # a label view: its own photos (a mini album)
        if not view and not layouts.is_inside(folder, self.media.print_folder):
            return None
        # (a labelled photo is for its label's album, not regular Project Life: the user's rule, 0.7.68)
        pictures = [i for i in model.items if i.kind == "image" and (view or not (i.meta and i.meta.label))]
        path = self.photos.grid.current_path()
        item = model.item(path) if path else None
        title = item.extra.get("group") if item is not None and model.grouped else None
        if title is None:
            return os.path.basename(folder), [i.path for i in pictures]
        return title, [i.path for i in pictures if i.extra.get("group") == title]

    def day_strip(self):  # type: ignore[no-untyped-def]
        """December Daily's strip while its view is shown (then the day's spread is shown, not a week's)."""
        strip = getattr(self.photos, "day_strip", None)
        return strip if strip is not None and strip.wanted() else None

    def refresh(self, force: bool = False, layouts_too: bool = False) -> None:
        """Look at the week's print copies (and read the layouts the first time, or when asked)."""
        strip = self.day_strip()
        if strip is not None:
            self._fill_day(strip)
            return
        if self.day is not None:  # back from December Daily: the week again
            self.day, self._scanned = None, None
            force = True
        if self._busy:
            was = self._again or (False, False)
            self._again = (force or was[0], layouts_too or was[1])
            return
        group = self.selected_group()
        self.album = self.album_week(inside=group is not None)
        start, last = (self.album[2], self.album[3]) if self.album else (date.today(), date.today())
        what: object = start if group is None else (group[0], tuple(group[1]))
        recent = self._scanned and self._scanned[0] == what and time.time() - self._scanned[1] < 15
        reload_layouts = layouts_too or self._loaded_from != self.media.layouts_folder
        if recent and not force and not reload_layouts:
            return
        self._busy = True
        prints, templates = self.media.print_folder, self.media.layouts_folder

        def work():  # type: ignore[no-untyped-def]
            found = layouts.load_layouts(templates) if reload_layouts else None
            week = layouts.group_prints(group[1], group[0]) if group is not None else \
                layouts.week_prints(prints, start, last, skip=lambda p: labelled(self.photos, p))
            return found, week, small_pictures(week.paths)

        def done(result, error) -> None:  # type: ignore[no-untyped-def]
            self._busy = False
            again, self._again = self._again, None
            self._read(result, error, what, templates)
            if again is not None:  # the selection changed while reading (Bug 37)
                self.refresh(*again)

        self.bg.run(work, done)

    def _read(self, result, error, what, templates) -> None:  # type: ignore[no-untyped-def]
        if error or result is None:
            self.note.setText(f"Couldn't read: {error}")
            return
        found, week, pictures = result
        if found is not None:
            self.layouts, self._loaded_from = found, templates
        if self.day_strip() is not None:  # December Daily opened meanwhile: its day's pictures, not the week's
            return
        self.strip.set_pictures(pictures)
        self._day_pictures = ()
        self.week, self._scanned = week, (what, time.time())
        self._fill()

    # ---------------------------------------------------------------- showing it
    def _fill(self) -> None:
        week = self.week
        if week is None or self.day is not None:
            return
        self.only_fit.setVisible(True)
        self.pages_title.setVisible(False)
        self.list.setIconSize(QSize(72, 96))
        total = week.tall + week.wide + week.square
        counts = f"{week.tall} tall, {week.wide} wide" + (f", {week.square} square" if week.square else "")
        if week.start is None:  # a group of the grid, in the Project Life folder
            self.heading.setText(f"<b>{week.title}</b><br>{total} picture{'' if total == 1 else 's'}: {counts}")
        else:
            year, number, first, last = self.album or album_week(week.start, self.week_start())
            self.heading.setText(f"<b>Week {number}</b> · {first:%a, %b} {first.day} – {last:%b} {last.day}")
        left, right = self._spread()
        self.heading.setToolTip("\n".join(week.names) or "No print copies from this week yet")
        self.list.clear()
        for layout in self.layouts:
            fits, verdict = layouts.fit([left, layout] if left else layout, week)
            if left:
                verdict = "with the left page: " + verdict
            if self.only_fit.isChecked() and not fits:
                continue
            item = QListWidgetItem(f"{layout.name}\n{layout.summary()}\n{verdict}")
            icon = layout_icon(layout.path)
            if icon is not None:
                item.setIcon(icon)
            item.setForeground(QColor(FIT_COLOUR if fits else SHORT_COLOUR))
            item.setToolTip(layout.path + ("  (built in)" if layout.built_in else ""))
            item.setData(Qt.ItemDataRole.UserRole, layout.name)
            if layout is right:
                item.setText("✓ this week's right page\n" + item.text())
            self.list.addItem(item)
        notes = []
        if not os.path.isdir(self.media.layouts_folder):
            notes.append(f"Layouts folder not found: {self.media.layouts_folder}")
        if not os.path.isdir(self.media.print_folder):
            notes.append(f"Print copies folder not found: {self.media.print_folder}")
        elif week.undated and week.start is not None:
            notes.append(f"{week.undated} print cop{'y has' if week.undated == 1 else 'ies have'} no date taken "
                         "(not counted)")
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))

    # ---------------------------------------------------------------- December Daily: a day's spread
    def _fill_day(self, strip) -> None:  # type: ignore[no-untyped-def]
        """The day's spread (the user's approved mock-up): the left page (the back of the day before's right
        page, locked), the right page you choose, Planned/Missing by pocket size, the day's prints and cards,
        and the album's page protectors to choose from (day_plan)."""
        day = strip.current_day()
        if day is None:
            return
        self.day, self.album = day, None
        page = strip.page
        plan = strip.plan()
        left, locked, right = strip.spread(day, plan)
        left_name, _locked = plan.day_left(day)
        right_name = plan.day_right(day)
        fill = strip.fill_of(day) or day_plan.fill_day(left, right, page, [])
        when = f"{day:%B} {day.day}"
        self.heading.setText(f"<b>{when}</b> · December Daily<br>"
                             f'<span style="color: palette(placeholder-text)">A spread of two '
                             f"{day_plan.shown(page)} pages</span>")
        self.heading.setToolTip("")
        self.spread.setVisible(True)
        self.left_pic.setPixmap(pocket_picture(left, mirrored=locked, w=96, h=64))
        if locked:
            before = day - timedelta(days=1)
            self.left_text.setText(f"Left page 🔒\n{left_name}\nthe back of {before:%B} {before.day}'s right page")
        else:
            self.left_text.setText("Left page:\n" + (left_name if left else "not chosen (right-click a page)"))
        self.left_text.setToolTip(left.about if left else "")
        self.left_clear.setVisible(bool(left_name) and not locked)
        self.right_pic.setPixmap(pocket_picture(right, w=96, h=64))
        self.right_text.setText("Right page:\n" + (right_name if right else "not chosen (double-click a page)"))
        self.right_text.setToolTip(right.about if right else "")
        self.right_clear.setVisible(bool(right_name))
        planned, missing = fill.planned(), fill.missing()
        line = f'<span style="color: {FIT_COLOUR}">Planned: {planned or "nothing yet"}</span>'
        if missing:
            line += f' ·· <span style="color: {SHORT_COLOUR}">Missing: {missing}</span>'
        self.spread_verdict.setText(line)
        paths = tuple(p for _s, _z, p in fill.pockets if p) + tuple(fill.extra)
        self.waiting.setText(f"{when}'s prints and cards ({len(paths)})")
        self.waiting.setVisible(bool(paths))
        self.strip.setVisible(bool(paths))
        if paths != self._day_pictures:
            self._day_pictures = paths
            self.strip.set_pictures([])
            self.bg.run(lambda: small_pictures(paths),
                        lambda found, _e: self.strip.set_pictures(found) if found is not None
                        and self._day_pictures == paths else None)
        self.only_fit.setVisible(False)
        self.pages_title.setText(f"Pages for a {day_plan.shown(page)} album")
        self.pages_title.setVisible(True)
        self.list.setIconSize(QSize(96, 64))
        self.list.clear()
        for lay in day_plan.day_pages(page):
            chosen = lay.name == right_name
            item = QListWidgetItem((f"✓ {when}'s right page · " if chosen else "") + f"{lay.name}\n{lay.about}\n"
                                   "built in")
            item.setIcon(QIcon(pocket_picture(lay, w=96, h=64)))
            item.setData(Qt.ItemDataRole.UserRole, lay.name)
            self.list.addItem(item)
        notes = []
        if fill.extra:
            names = ", ".join(os.path.basename(p) for p in fill.extra[:3]) + ("…" if len(fill.extra) > 3 else "")
            notes.append(f"Not in a pocket ({len(fill.extra)}): {names}")
        if not os.path.isdir(self.media.print_folder):
            notes.append(f"Print copies folder not found (the plan is kept there): {self.media.print_folder}")
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))

    # ---------------------------------------------------------------- the spread (page plan)
    def plan(self) -> layouts.Plan:
        return layouts.Plan(self.media.print_folder if os.path.isdir(self.media.print_folder) else "")

    def by_name(self, name: str | None) -> layouts.Layout | None:
        return next((lay for lay in self.layouts if lay.name == name), None) if name else None

    def _spread(self) -> tuple[layouts.Layout | None, layouts.Layout | None]:
        """Show this week's spread; returns its (left, right) layouts."""
        self.spread.setVisible(self.album is not None)
        if self.album is None:
            return None, None
        year, number, _first, _last = self.album
        plan = self.plan()
        left_name, locked = plan.left(year, number)
        right_name = plan.right(year, number)
        left, right = self.by_name(left_name), self.by_name(right_name)
        self.left_pic.setPixmap(pocket_picture(left, mirrored=locked))
        self.left_text.setToolTip("")
        self.right_text.setToolTip("")
        if locked:
            self.left_text.setText(f"Left page 🔒 {left_name}\nfrom Week {number - 1}\n"
                                   + (left.summary() if left else "not in your layouts"))
        else:
            self.left_text.setText("Left page: " + (f"{left_name}\n{left.summary()}" if left else
                                                    "not chosen (right-click a layout)"))
        self.left_clear.setVisible(bool(left_name) and not locked)
        self.right_pic.setPixmap(pocket_picture(right))
        self.right_text.setText("Right page: " + (f"{right_name}\n{right.summary()}" if right else
                                                  "not chosen (double-click a layout)"))
        self.right_clear.setVisible(bool(right_name))
        pages = [p for p in (left, right) if p]
        if self.week is not None:
            planned, missing = layouts.planned_missing(pages, self.week)
            line = f'<span style="color: {FIT_COLOUR}">Planned: {planned}</span>'
            if missing:
                line += f' ·· <span style="color: {SHORT_COLOUR}">Missing: {missing}</span>'
            self.spread_verdict.setText(line)
        else:
            self.spread_verdict.setText("")
        count = len(self.strip.pictures)
        self.waiting.setText(f"Waiting in Project Life ({count})")
        self.waiting.setVisible(bool(count))
        self.strip.setVisible(bool(count))
        return left, right

    def show_in_grid(self, path: str) -> None:
        """A thumbnail was double-clicked: that print copy, selected in the Photos grid."""
        photos = self.photos
        folder = os.path.dirname(path)
        if not layouts.is_inside(photos.model.folder or "", folder) or photos.model.row_of(path) < 0:
            photos.open_folder(folder)
        photos.grid.select_paths([path], current=path)
        row = photos.model.row_of(path)
        if row >= 0:
            photos.grid.scrollTo(photos.model.index(row))

    def choose(self, side: str, name: str | None) -> None:
        """Put a layout on this week's left or right page (None: clear it)."""
        strip = self.day_strip()
        if strip is not None and self.day is not None:  # December Daily: that day's page
            try:
                strip.plan().choose_day(self.day, side, name)
            except OSError as exc:
                QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
                return
            strip.refresh()  # counted again
            self._fill_day(strip)
            return
        if self.album is None:
            return
        try:
            self.plan().choose(self.album[0], self.album[1], side, name)
        except OSError as exc:
            QMessageBox.warning(self, "Layouts", f"Couldn't save the plan in the Project Life folder:\n{exc}")
            return
        self._fill()

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        strip = self.day_strip()
        if item is not None and strip is not None and self.day is not None:
            name, when = item.data(Qt.ItemDataRole.UserRole), f"{self.day:%B} {self.day.day}"
            _left, locked = strip.plan().day_left(self.day)
            menu = QMenu(self)
            menu.addAction(f"Use for {when}'s right page", lambda: self.choose("right", name))
            if not locked:
                menu.addAction(f"Use for {when}'s left page", lambda: self.choose("left", name))
            menu.exec(self.list.viewport().mapToGlobal(pos))
            return
        if item is None or self.album is None:
            return
        name, number = item.data(Qt.ItemDataRole.UserRole), self.album[1]
        _left, locked = self.plan().left(self.album[0], number)
        menu = QMenu(self)
        menu.addAction(f"Use for Week {number}'s right page", lambda: self.choose("right", name))
        if not locked:
            menu.addAction(f"Use for Week {number}'s left page", lambda: self.choose("left", name))
        menu.exec(self.list.viewport().mapToGlobal(pos))


class TemplatesPanel(QWidget):
    """Photo Templates: the cards and pages that go inside a pocket (the PSDs in Digital Templates that aren't
    Layouts), grouped by the size their names start with (3x4, 6x4, 3x8, 4x4, 6x8, 6x12…, Other). Click a
    heading to fold it. The photos selected in the grid are checked against each template's photo spots (the user's
    approved mock-up); double-click (Enter, or Fill…) fills one with them (template_fill_window); right-click opens
    it in its program (Windows' choice for it). Below: this week's cards. The shell fills it."""

    HEADING = Qt.ItemDataRole.UserRole + 1
    fill_requested = Signal(object)  # a layouts.Template

    def __init__(self, media, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.media = media
        self.cache_dir = None  # the shell sets Photos' thumbnail cache folder
        self.photos = None  # the shell sets Photos (labels: a labelled card isn't regular Project Life's)
        self.bg = Background(2)
        self.groups: dict[str, list[layouts.Template]] = {}
        self._icons: dict[tuple[str, float], QIcon] = {}
        self.list = QListWidget()
        self.list.setIconSize(QSize(72, 96))
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.itemActivated.connect(self._activated)
        self.list.itemClicked.connect(self._fold)
        self.list.currentItemChanged.connect(lambda *_a: self._can_fill())
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        # The photos selected in the grid (the user's approved mock-up)
        self.selected: list[tuple[str, str | None]] = []  # (path, shape)
        self._chosen_key: tuple = ()
        self.chosen = QLabel("")
        self.chosen.setStyleSheet("color: palette(placeholder-text);")
        self.chosen.setVisible(False)
        self.chosen_strip = ThumbStrip(lambda _path: None)
        self.chosen_strip.setVisible(False)
        self.only_fit = QCheckBox("Only templates that fit")
        self.only_fit.setVisible(False)
        self.only_fit.toggled.connect(lambda _on: self._fill())
        self.fill_btn = QPushButton("Fill with the selected photos…   (or double-click)")
        self.fill_btn.setStyleSheet("QPushButton { background: #3b6fc4; color: white; font-weight: bold;"
                                    " padding: 4px; border-radius: 4px; }"
                                    " QPushButton:disabled { background: palette(button); color: palette(mid); }")
        self.fill_btn.clicked.connect(lambda: self._activated(self.list.currentItem()))
        self.fill_btn.setEnabled(False)
        self.cards = QLabel("")  # This week's cards
        self.cards.setTextFormat(Qt.TextFormat.RichText)
        self.cards.setWordWrap(True)
        self.cards.setVisible(False)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        # December Daily (the user's approved mock-up): the day's pockets, and only the sizes still to fill
        self.fill: day_plan.DayFill | None = None
        self.pockets = QLabel("")
        self.pockets.setTextFormat(Qt.TextFormat.RichText)
        self.pockets.setWordWrap(True)
        self.pockets.setVisible(False)
        self.only_empty = QCheckBox("Only sizes with an empty pocket")
        self.only_empty.setChecked(True)
        self.only_empty.setVisible(False)
        self.only_empty.toggled.connect(lambda _on: self._fill())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.pockets)
        layout.addWidget(self.chosen)
        layout.addWidget(self.chosen_strip)
        layout.addWidget(self.only_empty)
        layout.addWidget(self.only_fit)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.fill_btn)
        layout.addWidget(self.note)
        layout.addWidget(self.cards)

    def set_templates(self, groups: dict[str, list[layouts.Template]]) -> None:
        self.groups = groups
        self._fill()

    def template(self, path: str | None) -> layouts.Template | None:
        return next((t for ts in self.groups.values() for t in ts if t.path == path), None) if path else None

    # ---------------------------------------------------------------- the photos selected in the grid
    def set_selection(self, paths: list[str], day: date | None = None, week_start: str = "sunday") -> None:
        """The photos selected (pictures only), photo 1's day: what fits, and this week's cards."""
        from photo_manager.core.media import kind

        paths = [p for p in paths if kind(p) == "image"][:12]
        self.selected = [(p, layouts.shape_of(p)) for p in paths]
        n = len(paths)
        shapes = [shape for _p, shape in self.selected if shape]
        self.chosen.setText(f"{n} photo{'' if n == 1 else 's'} selected: {template_fill.describe_shapes(shapes)}"
                            if n else "")
        self.chosen.setVisible(bool(n))
        self.chosen_strip.setVisible(bool(n))
        self.only_fit.setVisible(bool(n))
        key = tuple(paths)
        self._chosen_key = key
        self.chosen_strip.set_pictures([])
        if n:
            self.bg.run(lambda: small_pictures(paths),
                        lambda found, _e: self.chosen_strip.set_pictures(found) if found is not None
                        and self._chosen_key == key else None)
        self._show_cards(day, week_start)
        self._fill()

    def _show_cards(self, day: date | None, week_start: str) -> None:
        """This week's cards: in the Project Life folder, named "<template> - MM-DD-YYYY" in photo 1's week."""
        if self.fill is not None or day is None:  # (December Daily shows the day's pockets instead)
            self.cards.setVisible(False)
            return
        _year, number, first, last = album_week(day, week_start)
        found = []
        view = getattr(self.photos, "view_passes", None)
        for path in self._print_paths():
            if view is None and self.labelled(path):  # a mini album's card: not this week's regular one
                continue
            name = os.path.basename(path)
            card = layouts.card_of(name, self.groups)
            if card is not None and first <= card[1] <= last:
                found.append(card)
        lines = "".join(f'<br><span style="color: {FIT_COLOUR}">✓ {d:%b} {d.day} — {html.escape(short(t))}</span>'
                        for t, d in sorted(found, key=lambda c: c[1]))
        self.cards.setText(f"<b>Week {number}'s cards</b>" + (lines or '<br><span style="color: '
                                                                 'palette(placeholder-text)">None yet</span>'))
        self.cards.setVisible(True)

    def _print_paths(self) -> list[str]:
        folder = self.media.print_folder
        paths: list[str] = []
        if folder and os.path.isdir(folder):
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith((".", "$"))]
                paths.extend(os.path.join(root, f) for f in files if f.lower().endswith(".jpg"))
                if root.count(os.sep) - folder.count(os.sep) >= 1:
                    dirs[:] = []
        return paths

    def labelled(self, path: str) -> bool:
        return labelled(self.photos, path)

    def _can_fill(self) -> None:
        item = self.list.currentItem()
        t = self.template(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None
        self.fill_btn.setEnabled(bool(t is not None and t.spots))

    def _activated(self, item: QListWidgetItem | None) -> None:
        """Double-click or Enter (or Fill…): fill a template that has photo spots; open any other one."""
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            return
        t = self.template(item.data(Qt.ItemDataRole.UserRole))
        if t is not None and t.spots:
            self.fill_requested.emit(t)
        else:
            self._open(item)

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        t = self.template(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None
        if t is None:
            return
        menu = QMenu(self)
        fill = menu.addAction("Fill with the selected photos…", lambda: self.fill_requested.emit(t))
        fill.setEnabled(bool(t.spots))
        from .open_with import open_label, open_with

        path = item.data(Qt.ItemDataRole.UserRole)
        menu.addAction(open_label(path), lambda: self._open(item))
        menu.addAction("Open with…", lambda: open_with(path))
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def set_day(self, day: date | None, fill: day_plan.DayFill | None) -> None:
        """December Daily's day (None: not in December Daily): its pockets above the list."""
        self.fill = fill if day is not None else None
        on = self.fill is not None
        self.pockets.setVisible(on)
        self.only_empty.setVisible(on)
        if on:
            rows = []
            for side, size, path in fill.pockets:  # type: ignore[union-attr]
                if path:
                    what = f'<span style="color: {FIT_COLOUR}"><b>✓ {html.escape(short(Path(path).stem))}</b></span>'
                else:
                    what = f'<span style="color: {SHORT_COLOUR}">empty</span>'
                rows.append(f'<tr><td style="color: palette(placeholder-text); padding-right: 10px">{side} · '
                            f"{size}</td><td>{what}</td></tr>")
            extra = ""
            if fill.extra:  # type: ignore[union-attr]
                extra = (f'<br><span style="color: palette(placeholder-text)">Not in a pocket: '
                         f"{len(fill.extra)}</span>")  # type: ignore[union-attr]
            self.pockets.setToolTip("\n".join(f"{side} · {size}: {Path(path).name}"  # (the full names)
                                               for side, size, path in fill.pockets if path))  # type: ignore[union-attr]
            self.pockets.setText(f"<b>{day:%B} {day.day} · the pockets</b>"  # type: ignore[union-attr]
                                 f"<table>{''.join(rows)}</table>{extra}")
        self._fill()

    def _fill(self) -> None:
        top = self.list.verticalScrollBar().value()
        self.list.clear()
        folded = set(self.media.template_folded)
        empty = self.fill.empty_sizes() if self.fill is not None and self.only_empty.isChecked() else None
        hidden = []
        for group, templates in self.groups.items():
            if empty is not None and group not in empty:  # no empty pocket that size today
                hidden.append(f"▸  {group} · {len(templates)}")
                continue
            shut = group in folded
            head = QListWidgetItem(f"{'▸' if shut else '▾'}  {group} · {len(templates)}")
            head.setData(self.HEADING, group)
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = head.font()
            font.setBold(True)
            head.setFont(font)
            head.setForeground(QColor("#9aa0a8"))
            self.list.addItem(head)
            if shut:
                continue
            for t in templates:
                text = f"{t.name}\n{t.summary()}"
                colour = None
                if self.selected and t.spots is not None:
                    ok, verdict = template_fill.fits(t.spots, [shape or "" for _p, shape in self.selected])
                    if self.only_fit.isChecked() and not ok:
                        continue
                    text += "\n" + verdict
                    colour = FIT_COLOUR if ok else SHORT_COLOUR
                elif self.selected and self.only_fit.isChecked():
                    continue
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, t.path)
                item.setToolTip(t.path)
                if colour:
                    item.setForeground(QColor(colour))
                self.list.addItem(item)
                self._icon(item, t.path)
        if hidden:
            rest = QListWidgetItem("    ".join(hidden) + "   (no empty pocket that size)")
            rest.setFlags(Qt.ItemFlag.NoItemFlags)
            rest.setForeground(QColor("#9aa0a8"))
            self.list.addItem(rest)
        self.list.verticalScrollBar().setValue(top)
        self.note.setText("" if self.groups else "No templates in the Digital Templates folder yet (their names "
                          "start with the size, e.g. \"3x4 - …\").")
        self.note.setVisible(not self.groups)
        self._can_fill()

    def _fold(self, item: QListWidgetItem) -> None:
        group = item.data(self.HEADING)
        if not group:
            return
        folded = list(self.media.template_folded)
        if group in folded:
            folded.remove(group)
        else:
            folded.append(group)
        self.media.template_folded = folded
        self._fill()

    def _icon(self, item: QListWidgetItem, path: str) -> None:
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            return
        if key in self._icons:
            item.setIcon(self._icons[key])
            return

        def make():  # type: ignore[no-untyped-def]
            from photo_manager.core.thumbs import thumbnail

            # Photos' thumbnail cache on disk: a template is read (and, online-only, downloaded) once.
            return thumbnail(path, 192, self.cache_dir) or layouts.template_image(path, 192)

        def done(image, _error) -> None:  # type: ignore[no-untyped-def]
            if image is None:
                return
            from photo_manager.ui.grid import pil_to_qimage

            icon = QIcon(QPixmap.fromImage(pil_to_qimage(image)))
            self._icons[key] = icon
            for row in range(self.list.count()):  # (the list may have been filled again meanwhile)
                if self.list.item(row).data(Qt.ItemDataRole.UserRole) == path:
                    self.list.item(row).setIcon(icon)

        self.bg.run(make, done)

    def _open(self, item: QListWidgetItem) -> None:
        if not item.data(Qt.ItemDataRole.UserRole):
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)))
