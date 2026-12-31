"""Movies & TV: the videos in a Movies or TV Shows folder, a player, and Plex-style renaming,
moving and deleting (subtitles and .nfo files go along)."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QRect, Qt, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.model import fmt_time
from music_manager.ui.workers import Background

from ..columns import Columns
from ..settings import MediaSettings
from . import files
from .naming import plex_name
from .poster_view import LABEL_ROLE, PosterLoader, PosterView

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink

    HAVE_VIDEO = True
except ImportError:  # pragma: no cover
    HAVE_VIDEO = False

KINDS = {"movies": "Movies", "tv": "TV Shows"}
COLUMNS = ["Name", "Folder", "Size", "Plex name"]


def size_text(n: int) -> str:
    return f"{n / 1024 ** 3:.2f} GB" if n >= 1024 ** 3 else f"{n / 1024 ** 2:.0f} MB"


class VideoScreen(QWidget):
    """Draws the video frames itself, as Photo Manager's preview does. (Qt's QVideoWidget puts a separate
    native window inside the app, which on Windows stopped clicks and redraws in the rest of the window.)"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.image = QImage()
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def set_frame(self, image: QImage) -> None:
        self.image = image
        self.update()

    def clear(self) -> None:
        self.image = QImage()
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("black"))
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(0, 0, size.width(), size.height())
        target.moveCenter(self.rect().center())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self.image)


class PlanDialog(QDialog):
    def __init__(self, rows: list, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Rename for Plex")
        self.resize(900, 420)
        layout = QVBoxLayout(self)
        intro = QLabel("Movies become “Title (Year)”, episodes “Show - S01E02 - Title”. Subtitles and .nfo files "
                       "named like a video are renamed with it.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(["Now", "Becomes", "Note"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for c, mode in enumerate((QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.Stretch,
                                  QHeaderView.ResizeMode.ResizeToContents)):
            table.horizontalHeader().setSectionResizeMode(c, mode)
        changes = 0
        for r, (video, dest, note) in enumerate(rows):
            table.setItem(r, 0, QTableWidgetItem(video.name))
            table.setItem(r, 1, QTableWidgetItem(os.path.basename(dest) if dest else "—"))
            table.setItem(r, 2, QTableWidgetItem(note))
            changes += bool(dest)
        layout.addWidget(table, 1)
        layout.addWidget(QLabel(f"{changes} of {len(rows)} will be renamed."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Rename")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(changes > 0)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class MoviesWindow(QMainWindow):
    folders_changed = Signal()
    seen = Signal(str, list)   # a folder was opened: (folder, every video in it) are no longer new
    placed = Signal(list)      # videos moved by Move to (not new where they landed)

    def __init__(self, settings: MediaSettings):
        super().__init__()
        self.settings = settings
        self.entry: dict = {}
        self.videos: list[files.Video] = []
        self.bg = Background(1)
        self._gen = 0
        self.playing = ""

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        # Every column drag-resizes (0.7.112: Name was Stretch, which can't be resized); the last one fills the rest
        for col in range(len(COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        header.resizeSection(0, 320)
        header.resizeSection(1, 160)
        header.resizeSection(2, 80)
        header.resizeSection(3, 260)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)  # A–Z to start with
        header.sortIndicatorChanged.connect(lambda col, order: self._sorted(col, order))
        self.columns = Columns(self.table, COLUMNS, lambda: self.settings.movie_hidden, self._save_hidden)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.doubleClicked.connect(lambda _i: self.play_selected())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda pos: self._menu(pos, self.table))

        # Posters (the user's approved mock-up): the same model and selection as the table
        self.loader = PosterLoader(self)
        self.poster_view = PosterView(self.loader)
        self.poster_view.setModel(self.table.model())
        self.poster_view.setSelectionModel(self.table.selectionModel())
        self.poster_view.doubleClicked.connect(lambda _i: self.play_selected())
        self.poster_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.poster_view.customContextMenuRequested.connect(lambda pos: self._menu(pos, self.poster_view))
        self.mode = "list"

        self.right = right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        self.screen = VideoScreen() if HAVE_VIDEO else QLabel("Video playback isn't available")
        self.screen.setMinimumSize(320, 180)
        self.screen.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        rv.addWidget(self.screen, 1)
        controls = QHBoxLayout()
        controls.setContentsMargins(8, 4, 8, 4)
        # I (0.7.116, the user's approved mock-up): Music's controls — ⏮ ▶ ⏭ at Music's sizes, then the timeline
        self.prev_btn = QToolButton(text="⏮")
        self.play_btn = QToolButton(text="▶")
        self.next_btn = QToolButton(text="⏭")
        for b, tip in ((self.prev_btn, "Previous video"), (self.play_btn, "Play / pause"),
                       (self.next_btn, "Next video")):
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setMinimumSize(56, 48)
            font = b.font()
            font.setPointSizeF(font.pointSizeF() * (2.6 if b is self.play_btn else 2.0))
            b.setFont(font)
        self.play_btn.clicked.connect(self.toggle)
        self.prev_btn.clicked.connect(lambda: self.step(-1))
        self.next_btn.clicked.connect(lambda: self.step(1))
        self.pos = QLabel("0:00")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.sliderMoved.connect(lambda v: self.player.setPosition(v) if HAVE_VIDEO else None)
        self.length = QLabel("0:00")
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(settings.movie_volume)
        self.volume.setFixedWidth(90)
        for w in (self.prev_btn, self.play_btn, self.next_btn, self.pos):
            controls.addWidget(w)
        controls.addWidget(self.slider, 1)
        controls.addWidget(self.length)
        controls.addWidget(QLabel("🔊"))
        controls.addWidget(self.volume)
        rv.addLayout(controls)
        self.now = QLabel("")
        self.now.setStyleSheet("color: palette(placeholder-text);")
        rv.addWidget(self.now)

        self.split = split = QSplitter()
        split.addWidget(self.table)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)

        # Shift+P: the player as a page of its own, like Photos' Preview (the user's request)
        self.page = QWidget()
        self.page.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        pv = QVBoxLayout(self.page)
        top = QHBoxLayout()
        self.page_title = QLabel("")
        title_font = self.page_title.font()
        title_font.setBold(True)
        title_font.setPointSizeF(title_font.pointSizeF() * 1.3)
        self.page_title.setFont(title_font)
        hint = QLabel("← → previous / next    Shift+P or Esc: back")
        hint.setStyleSheet("color: palette(placeholder-text);")
        top.addWidget(self.page_title, 1)
        top.addWidget(hint)
        pv.addLayout(top)
        self.page_layout = pv
        self.on_page = False
        self._back_to = "list"
        for keys, slot in (("Esc", self.close_page), ("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1))):
            QShortcut(QKeySequence(keys), self.page, slot, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.stack = QStackedWidget()
        for w in (split, self.poster_view, self.page):
            self.stack.addWidget(w)
        self.setCentralWidget(self.stack)
        # J (0.7.116, the user's approved mock-up): the status bar like the other parts': what's selected and how
        # many on the left (summary), anything being done on the right (status: the window's messages).
        self.summary = QLabel("")
        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for label in (self.summary, self.status):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            label.setStyleSheet("color: palette(placeholder-text);")
        self.statusBar().addWidget(self.summary, 1)
        self.statusBar().addPermanentWidget(self.status, 1)
        self.table.itemSelectionChanged.connect(self._summarise)

        if HAVE_VIDEO:
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.sink = QVideoSink(self)
            self.sink.videoFrameChanged.connect(self._frame)
            self.player.setVideoSink(self.sink)
            self.audio.setVolume((self.volume.value() / 100) ** 3)
            self.volume.valueChanged.connect(lambda v: self.audio.setVolume((v / 100) ** 3))
            self.player.positionChanged.connect(self._position)
            self.player.durationChanged.connect(lambda ms: (self.slider.setRange(0, ms),
                                                            self.length.setText(fmt_time(ms / 1000))))
            self.player.playbackStateChanged.connect(
                lambda s: self.play_btn.setText("⏸" if s == QMediaPlayer.PlaybackState.PlayingState else "▶"))
        self._build_toolbar()

    # ------------------------------------------------------------ toolbar
    def _build_toolbar(self) -> None:
        bar = QToolBar("Movies")
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(bar)

        def act(text: str, slot, keys: str | None = None, tip: str = "") -> QAction:  # type: ignore[no-untyped-def]
            a = QAction(text, self)
            a.triggered.connect(lambda _=False: slot())
            if keys:
                a.setShortcut(QKeySequence(keys))
                a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            a.setToolTip(f"{tip or text}{f' ({keys})' if keys else ''}")
            self.addAction(a)
            bar.addAction(a)
            return a

        from .. import icons
        from ..bars import GEAR, FolderButton, label_as, line_icons, menu_button, shared_icons

        # The user's order (0.7.110): Rename for Plex | Play, then the rest over on the right
        plex = act("Rename for Plex", self.rename_plex, None,
            "“Title (Year)” for movies, “Show - S01E02 - Title” for episodes")
        bar.addSeparator()
        play = act("Play", self.play_selected, "Return")
        # The view menu (the user's request: on the far right, like Music's): List / Posters and the sort,
        # remembered for each folder
        self.view_menu = QMenu(self)
        self.view_menu.addSection("Show")
        views = QActionGroup(self)
        self.list_act = QAction("List (columns, the player on the right)", self, checkable=True, checked=True)
        self.posters_act = QAction("Posters (Shift+P opens the player)", self, checkable=True)
        for a, mode in ((self.list_act, "list"), (self.posters_act, "posters")):
            views.addAction(a)
            a.triggered.connect(lambda _=False, m=mode: self.show_mode(m))
            self.view_menu.addAction(a)
        self.view_menu.addSection("Sort by")
        sorts = QActionGroup(self)
        self.sort_acts: list[QAction] = []
        for col, name in enumerate(COLUMNS):
            a = QAction(name, self, checkable=True)
            sorts.addAction(a)
            a.triggered.connect(lambda _=False, c=col: self.sort_by(c, self._sort_desc()))
            self.view_menu.addAction(a)
            self.sort_acts.append(a)
        self.view_menu.addSeparator()
        self.desc_act = QAction("Reverse order (Z–A, biggest first)", self, checkable=True)
        self.desc_act.triggered.connect(lambda on: self.sort_by(self.table.horizontalHeader().sortIndicatorSection(),
                                                                on))
        self.view_menu.addAction(self.desc_act)
        self.view_menu.aboutToShow.connect(self._tick_sort)
        self.view_btn = QToolButton()
        self.view_btn.setProperty("mm_name", "View")  # (its words change: List/Posters; bar_custom)
        self.view_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.view_btn.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")
        self.view_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.view_btn.setToolTip("View: List or Posters, and the sort (kept for each folder)")
        self.view_btn.setMenu(self.view_menu)
        self.view_btn.setText("List ▾")
        icons.put(self.view_btn, "list")
        player = QAction("Player", self)
        player.setShortcut(QKeySequence("Shift+P"))
        player.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        player.triggered.connect(lambda _=False: self.toggle_page())
        self.addAction(player)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        rename = act("Rename", self.rename_one, "F2", "Rename one video")
        move = act("Move to", self.move_selected, "Ctrl+M")
        delete = act("Delete", self.delete_selected, "Delete", "Send to the Recycle Bin (with its subtitles)")
        explorer = act("Show in Explorer", self.show_in_explorer, "Ctrl+E")
        bar.addSeparator()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(260)
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search)
        menu = QMenu(self)
        menu.addAction("Add a Movies folder to the Folders list…", lambda: self.add_folder("movies"))
        menu.addAction("Add a TV Shows folder to the Folders list…", lambda: self.add_folder("tv"))
        menu.addSeparator()
        menu.addAction("Show this folder in Explorer", self.show_folder_in_explorer)
        self.where = FolderButton(menu)
        bar.addWidget(self.where)
        bar.addWidget(self.view_btn)
        refresh = act("Refresh", self.reload, "F5")
        shared_icons(rename, move, delete, explorer, refresh)
        label_as(play, "Play", "play")
        label_as(plex, "Rename for Plex", "plex")
        icons.search_box(self.search)
        gear_menu = QMenu(self)
        self.columns.add_to(gear_menu)
        gear_menu.addSeparator()
        gear_menu.addAction("Remove this folder from the Folders list",
                            lambda: self.remove_folder(self.entry.get("path", "")) if self.entry else None)
        bar.addWidget(menu_button(GEAR, gear_menu, "Settings: folder options", "settings"))
        line_icons(bar)

    def _save_hidden(self, hidden: list[str]) -> None:
        self.settings.movie_hidden = hidden
        self.settings.save()

    # ------------------------------------------------------------ folders
    def add_folder(self, kind: str) -> None:
        folder = QFileDialog.getExistingDirectory(self, f"Add a {KINDS[kind]} folder")
        if not folder:
            return
        folder = os.path.normpath(folder)
        if not any(os.path.normcase(f["path"]) == os.path.normcase(folder) for f in self.settings.movie_folders):
            label = os.path.basename(folder) or folder
            self.settings.movie_folders.append({"path": folder, "label": label, "kind": kind})
            self.settings.save()
        self.folders_changed.emit()

    def remove_folder(self, path: str) -> None:
        self.settings.movie_folders = [f for f in self.settings.movie_folders
                                       if os.path.normcase(f["path"]) != os.path.normcase(path)]
        self.settings.save()
        self.folders_changed.emit()

    def open_entry(self, entry: dict) -> None:
        self.entry = entry
        self.where.set_path(entry.get("path", ""))
        view = self._view()
        self.show_mode(view.get("mode", "list"), save=False)
        self._restoring = True
        self.table.horizontalHeader().setSortIndicator(
            int(view.get("sort", 0)) if 0 <= int(view.get("sort", 0)) < len(COLUMNS) else 0,
            Qt.SortOrder.DescendingOrder if view.get("desc") else Qt.SortOrder.AscendingOrder)
        self._restoring = False
        self.reload()

    # ------------------------------------------------------------ views
    def _view(self) -> dict:
        """This folder's view settings: {"mode": "list" | "posters", "sort": column, "desc": bool}."""
        kept = self.settings.movie_views.get(self.entry.get("path", ""), {})
        return {"mode": kept} if isinstance(kept, str) else dict(kept)  # 0.7.113 kept only "posters"

    def _keep(self, **changes) -> None:  # type: ignore[no-untyped-def]
        folder = self.entry.get("path", "")
        if not folder or getattr(self, "_restoring", False):
            return
        view = self._view()
        view.update(changes)
        self.settings.movie_views[folder] = view
        self.settings.save()

    def show_mode(self, mode: str, save: bool = True) -> None:
        """List (the default) or Posters, remembered for each folder."""
        self.close_page()
        self.mode = "posters" if mode == "posters" else "list"
        (self.posters_act if self.mode == "posters" else self.list_act).setChecked(True)
        self.stack.setCurrentWidget(self.poster_view if self.mode == "posters" else self.split)
        self.view_btn.setText(("Posters" if self.mode == "posters" else "List") + " ▾")
        from .. import icons

        icons.put(self.view_btn, "posters" if self.mode == "posters" else "list")
        if save:
            self._keep(mode=self.mode)

    def _sort_desc(self) -> bool:
        return self.table.horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.DescendingOrder

    def sort_by(self, col: int, desc: bool) -> None:
        self.table.sortItems(col, Qt.SortOrder.DescendingOrder if desc else Qt.SortOrder.AscendingOrder)

    def _sorted(self, col: int, order) -> None:  # type: ignore[no-untyped-def]
        desc = order == Qt.SortOrder.DescendingOrder
        view = self._view()
        if int(view.get("sort", 0)) != col or bool(view.get("desc")) != desc:  # (a reload sorts again: no change)
            self._keep(sort=col, desc=desc)

    def _tick_sort(self) -> None:
        header = self.table.horizontalHeader()
        for col, a in enumerate(self.sort_acts):
            a.setChecked(col == header.sortIndicatorSection())
        self.desc_act.setChecked(self._sort_desc())

    def toggle_page(self) -> None:
        if self.on_page:
            self.close_page()
        else:
            self.open_page()

    def open_page(self) -> None:
        """The player as its own page; the selected video starts if it isn't the one playing."""
        if not self.on_page:
            self.on_page = True
            self.page_layout.addWidget(self.right, 1)
            self.stack.setCurrentWidget(self.page)
        paths = self.selected_paths()
        if paths and os.path.normcase(paths[0]) != os.path.normcase(self.playing):
            self._play(paths[0])
        self._title()
        self.page.setFocus()

    def close_page(self) -> None:
        if not self.on_page:
            return
        self.on_page = False
        self.split.insertWidget(1, self.right)
        view = self.poster_view if self.mode == "posters" else self.split
        self.stack.setCurrentWidget(view)
        (self.poster_view if self.mode == "posters" else self.table).setFocus()

    def _title(self) -> None:
        row = self._row_of(self.playing)
        item = self.table.item(row, 0) if row >= 0 else None
        self.page_title.setText((item.data(LABEL_ROLE) if item else "") or os.path.basename(self.playing))

    def _row_of(self, path: str) -> int:
        key = os.path.normcase(path)
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and path and os.path.normcase(item.data(Qt.ItemDataRole.UserRole)) == key:
                return r
        return -1

    def step(self, by: int) -> None:
        """The previous / next video in the shown order (search-hidden ones skipped), played."""
        rows = [r for r in range(self.table.rowCount()) if not self.table.isRowHidden(r)]
        if not rows:
            return
        now = self._row_of(self.playing)
        if now in rows:
            pick = rows[max(0, min(len(rows) - 1, rows.index(now) + by))]
        else:
            pick = rows[0]
        self.table.selectRow(pick)
        self._play(self.table.item(pick, 0).data(Qt.ItemDataRole.UserRole))
        self._title()

    def reload(self) -> None:
        folder = self.entry.get("path", "")
        self._gen += 1
        gen = self._gen
        self.table.setRowCount(0)
        self.summary.setText("")
        if not folder:
            self.status.setText("Add a Movies or TV Shows folder with 📁 Add Folder.")
            return
        if not os.path.isdir(folder):
            self.status.setText(f"Can't open {folder} (is the drive connected?)")
            return
        self.status.setText(f"Reading {folder}…")
        self.videos = []
        self._summarise()

        def done(videos, error) -> None:  # type: ignore[no-untyped-def]
            if gen != self._gen:
                return
            self.videos = videos or []
            if not error:
                self.seen.emit(folder, [v.path for v in self.videos])
            self._fill()
            self.status.setText(error or "")
            self._summarise()

        self.bg.run(lambda: files.list_videos(folder), done)

    def _fill(self) -> None:
        kind = self.entry.get("kind", "movies")
        base = self.entry.get("path", "")
        self.loader.reset(kind, [v.path for v in self.videos])
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.videos))
        for r, v in enumerate(self.videos):
            name = QTableWidgetItem(v.name)
            name.setData(Qt.ItemDataRole.UserRole, v.path)
            name.setToolTip(v.path)
            rel = os.path.relpath(v.folder, base) if base else v.folder
            size = QTableWidgetItem(size_text(v.size))
            size.setData(Qt.ItemDataRole.UserRole + 1, v.size)
            size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            plex = plex_name(v.name, kind)
            plex_item = QTableWidgetItem("✓ already" if plex == v.name else (plex or "—"))
            name.setData(LABEL_ROLE, os.path.splitext(plex if kind == "movies" and plex else v.name)[0])
            for c, item in enumerate((name, QTableWidgetItem("" if rel == "." else rel), size, plex_item)):
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        words = text.casefold().split()
        for r in range(self.table.rowCount()):
            name = self.table.item(r, 0).text().casefold() + " " + self.table.item(r, 1).text().casefold()
            hidden = not all(w in name for w in words)
            self.table.setRowHidden(r, hidden)
            self.poster_view.setRowHidden(r, hidden)

    def selected_paths(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]

    # ------------------------------------------------------------ playing
    def play_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        if self.mode == "posters" and not self.on_page:  # the player is hidden behind the posters
            self.open_page()
            return
        self._play(paths[0])
        if self.on_page:
            self._title()

    def _play(self, path: str) -> None:
        if HAVE_VIDEO:
            self.playing = path
            self.now.setText(os.path.basename(path))
            self.player.setSource(QUrl.fromLocalFile(path))
            self.player.play()

    def _frame(self, frame) -> None:  # type: ignore[no-untyped-def]
        if self.playing and frame.isValid():
            self.screen.set_frame(frame.toImage())

    def toggle(self) -> None:
        if not HAVE_VIDEO:
            return
        if not self.playing:
            self.play_selected()
        elif self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _position(self, ms: int) -> None:
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.pos.setText(fmt_time(ms / 1000))

    def _release(self, paths: list[str]) -> None:
        if HAVE_VIDEO and self.playing and any(os.path.normcase(p) == os.path.normcase(self.playing) for p in paths):
            self.player.stop()
            self.player.setSource(QUrl())
            self.playing = ""
            self.now.setText("")
            self.screen.clear()

    def stop(self) -> None:
        if HAVE_VIDEO:
            self.player.stop()

    # ------------------------------------------------------------ files
    def _report(self, verb: str, count: int, failures) -> None:  # type: ignore[no-untyped-def]
        if failures:
            QMessageBox.warning(self, "Some videos couldn't be changed",
                                "\n".join(f"• {os.path.basename(p)}: {e}" for p, e in failures[:12]))
        self.status.setText(f"{verb} {count} video{'s' if count != 1 else ''}.")
        self.reload()

    def rename_plex(self) -> None:
        paths = set(self.selected_paths())
        videos = [v for v in self.videos if v.path in paths] or self.videos
        rows = files.rename_plan(videos, self.entry.get("kind", "movies"))
        if PlanDialog(rows, self).exec() != QDialog.DialogCode.Accepted:
            return
        plan = {v.path: dest for v, dest, _n in rows if dest}
        self._release(list(plan))
        self.bg.run(lambda: files.rename(plan), lambda res, err: self._report("Renamed", len((res or ({}, []))[0]),
                                                                          (res or ({}, []))[1]))

    def rename_one(self) -> None:
        paths = self.selected_paths()
        if len(paths) != 1:
            return
        from music_manager.core.fileops import check_new_name
        from music_manager.ui.dialogs import ask_text

        old = os.path.basename(paths[0])
        name = ask_text(self, "Rename", "New name:", old)
        if not name or name == old:
            return
        problem = check_new_name(paths[0], name)
        if problem:
            QMessageBox.warning(self, "Rename", problem)
            return
        plan = {paths[0]: os.path.join(os.path.dirname(paths[0]), name.strip())}
        self._release(list(plan))
        self.bg.run(lambda: files.rename(plan), lambda res, err: self._report("Renamed", len((res or ({}, []))[0]),
                                                                          (res or ({}, []))[1]))

    def move_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        last = self.settings.last_movie_move  # starts in the folder used last
        start = last if last and os.path.isdir(last) else self.entry.get("path", "")
        folder = QFileDialog.getExistingDirectory(self, "Move to", start)
        if not folder:
            return
        self.settings.last_movie_move = os.path.normpath(folder)
        self.settings.save()
        self._release(paths)
        def done(res, err) -> None:  # type: ignore[no-untyped-def]
            moved, failures = res or ({}, [])
            self.placed.emit(list(moved.values()))
            self._report("Moved", len(moved), failures)

        self.bg.run(lambda: files.move(paths, folder), done)

    def delete_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        what = os.path.basename(paths[0]) if len(paths) == 1 else f"these {len(paths)} videos"
        if QMessageBox.question(self, "Delete", f"Send {what} (and its subtitles) to the Recycle Bin?") \
                != QMessageBox.StandardButton.Yes:
            return
        self._release(paths)
        self.bg.run(lambda: files.recycle(paths),
                    lambda res, err: self._report("Deleted", len(paths) - len(res or []), res or []))

    def show_folder_in_explorer(self) -> None:
        folder = self.entry.get("path", "")
        if folder and os.path.isdir(folder) and sys.platform == "win32":
            os.startfile(folder)  # type: ignore[attr-defined]

    def show_in_explorer(self) -> None:
        paths = self.selected_paths()
        if not paths:
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(paths[0])])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(paths[0])))

    def _menu(self, pos, view) -> None:  # type: ignore[no-untyped-def]
        paths = self.selected_paths()
        if not paths:
            return
        menu = QMenu(self)
        menu.addAction("▶ Play", self.play_selected)
        menu.addAction("Rename for Plex…", self.rename_plex)
        if len(paths) == 1:
            menu.addAction("Rename… (F2)", self.rename_one)
        menu.addAction("Move to…", self.move_selected)
        menu.addAction("🗑 Delete", self.delete_selected)
        menu.addSeparator()
        menu.addAction("Show in Explorer", self.show_in_explorer)
        menu.addAction("Copy path", lambda: QGuiApplication.clipboard().setText("\n".join(paths)))
        menu.exec(view.viewport().mapToGlobal(pos))


    def _summarise(self) -> None:
        """J: "1 selected · 214 videos" on the left of the status bar."""
        count = len(getattr(self, "videos", []) or [])
        what = f"{count:,} video{'' if count == 1 else 's'}"
        rows = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        self.summary.setText(f"{rows} selected · {what}" if rows else what if count else "")
    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.stop()
        self.settings.movie_volume = self.volume.value()
        self.bg.shutdown()
        self.loader.shutdown()
        super().closeEvent(event)
