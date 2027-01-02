"""Media Manager's window: one Folders list for every kind of media, and the matching part of the
app next to it. Photos & Videos is Photo Manager, Music is Music Manager (both exactly as they
are, with their own settings), Movies & TV is new.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QMimeData, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QDrag,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from music_manager.ui.main_window import MainWindow as MusicWindow
from photo_manager.ui.folders import dropped_files, wants_copy
from photo_manager.ui.main_window import MainWindow as PhotoWindow

from . import (
    __version__,
    bars,
    card_library,
    cards,
    icons,
    meta_batch,
    photo_library,
    photo_views,
    scrub,
    song_notes_window,
    trim,
)
from .books.window import BooksWindow
from .cards import Segmented
from .movies import watch
from .movies.window import KINDS, MoviesWindow
from .settings import MediaSettings

GROUPS = [("photos", "Photos & Videos"), ("music", "Music"), ("movies", "Movies & TV"),
          ("books", "Books")]  # (B, 0.7.116: the cards' own title style, was small grey capitals with icons)
KIND_ROLE = Qt.ItemDataRole.UserRole
FIXED = {"photo-open", "movie-add", "book-add"}  # the "＋ Add…" entries stay where they are
NEW_COLOUR = "#f0a830"   # a Movies & TV folder with new videos in it
WATCH_EVERY_MS = 60_000  # how often the Movies & TV folders are checked for new videos
KEY_ROLE = Qt.ItemDataRole.UserRole + 1
BAR_ROLE = Qt.ItemDataRole.UserRole + 7  # a label view's colour: a bar down its left side
COUNT_ROLE = Qt.ItemDataRole.UserRole + 8  # how many items are in the folder (drawn small after its name)
COUNT_COLOUR = "#8a9099"


ORDER_MIME = "application/x-media-manager-folder"
DIVIDER = "divider:"  # a line in the Folders list (the user's approved mock-up): kept in folder_order only
DIVIDER_HEIGHT = 13
DIVIDER_COLOUR = "#4a4d54"
DROP_COLOUR = QColor(74, 158, 152, 150)  # the folder a photo will be dropped in


SECTION_GAP = 30  # px above each section heading after the first (was 14; more, the user's request 0.7.100)
# Cards (0.7.107, the user's approved mock-up): each section is a card; these replace the big gap.
CARD_TOP = 8      # inside a card, above its heading
CARD_BOTTOM = 6   # inside a card, under its last folder
CARD_GAP = 10     # between two cards
CARD_INSET = 8    # a card's left and right edges from the list's (A, 0.7.116: as Details' cards; was 4)
ITEM_MARGIN = 14  # a folder's left and right margin in the list: 6 px inside its card (the list's style sheet)
SIDE_PAGES = ("details", "layouts", "story")  # the right-hand panel's switch, as kept in settings.details_page
DETAILS_KEY = "media-details"  # ONE width for Photos' and Music's Details (the user's request, 0.7.122)
DETAILS_SLACK = 34  # Details: its scroll area's frame and scroll bar beside its contents
COUNT_ROOM = 36   # room on a folder's right for its count (drawn there, small and grey)
TITLE_STYLE = "font-weight: bold; font-size: 10pt; padding: 6px 10px 4px 10px;"  # every panel's title (C)


def titled(dock: QDockWidget) -> QLabel:
    """C (0.7.116): every panel's title the same: bold, one size and padding (it's still dragged by it)."""
    label = QLabel(dock.windowTitle())
    label.setStyleSheet(TITLE_STYLE)
    dock.setTitleBarWidget(label)
    dock.windowTitleChanged.connect(label.setText)
    return label


class _KeepWidth(QObject):
    """D (0.7.116, the user's approved mock-up): Folders keeps ONE width in every section. Its width is noted
    when the user drags it (a mouse button down), not when Qt squeezes it to make room; the shell puts it back
    after each switch."""

    def __init__(self, shell: "MediaWindow"):
        super().__init__(shell)
        self.shell = shell
        self.holding = False

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        shell = self.shell
        if event.type() == QEvent.Type.Resize and not self.holding and obj.isVisible() and shell._side(obj) \
                and not obj.isFloating() and QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            shell.media.dock_sizes[shell._width_key(obj)] = obj.width()
        return False


class FolderList(QListWidget):
    """The Folders list. Photos can be dropped on a photo folder to move them there (Ctrl to copy),
    as on Photo Manager's favorites; that folder lights up while you hold them over it. A folder can be
    dragged up or down within its own section to put the list in your order (settings.folder_order)."""

    def __init__(self, shell: "MediaWindow"):
        super().__init__()
        self.shell = shell
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self._press: tuple[QPoint, QListWidgetItem] | None = None
        self._lit: QListWidgetItem | None = None
        self._line_y: int | None = None  # where a dragged folder will go
        self._dragging: tuple[str, str] | None = None  # (kind, key) of a folder being dragged

    # -- dragging a folder to another place in its section
    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        item = self.itemAt(event.position().toPoint())
        movable = item is not None and item.data(KIND_ROLE) and str(item.data(KEY_ROLE)) not in FIXED
        self._press = (event.position().toPoint(), item) if movable and \
            event.button() == Qt.MouseButton.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._press and event.buttons() & Qt.MouseButton.LeftButton and \
                (event.position().toPoint() - self._press[0]).manhattanLength() >= QApplication.startDragDistance():
            item = self._press[1]
            self._press = None
            mime = QMimeData()
            mime.setData(ORDER_MIME, f"{item.data(KIND_ROLE)}\n{item.data(KEY_ROLE)}".encode())
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
            return
        super().mouseMoveEvent(event)

    def _order_target(self, pos) -> tuple[QListWidgetItem, bool] | None:  # type: ignore[no-untyped-def]
        """(the entry it goes next to, before it?) for a dragged folder: only within its own section."""
        item = self.itemAt(pos)
        source = self._dragging
        if item is None or source is None or item.data(KIND_ROLE) != source[0] or str(item.data(KEY_ROLE)) in FIXED:
            return None
        rect = self.visualItemRect(item)
        return item, pos.y() < rect.center().y()

    def _light(self, item: QListWidgetItem | None, line_y: int | None = None) -> None:
        if self._lit is not None and self._lit is not item:
            self._lit.setBackground(QBrush())
        self._lit = item
        if item is not None:
            item.setBackground(QBrush(DROP_COLOUR))
        if line_y != self._line_y:
            self._line_y = line_y
            self.viewport().update()

    def dragLeaveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._light(None)
        self._dragging = None
        super().dragLeaveEvent(event)

    def cards(self) -> list[QRect]:
        """Each section's card: from its heading to its last folder (the user's approved mock-up)."""
        rects, top, bottom = [], None, None
        for row in range(self.count()):
            item = self.item(row)
            rect = self.visualItemRect(item)
            if item.data(KEY_ROLE) == "end":
                continue
            if item.flags() == Qt.ItemFlag.NoItemFlags and not item.data(KIND_ROLE):  # a heading
                if top is not None:
                    rects.append(QRect(CARD_INSET, top, self.viewport().width() - 2 * CARD_INSET,
                                       bottom + CARD_BOTTOM - top))
                top = rect.top() + (CARD_BOTTOM + CARD_GAP if row else 0)
            bottom = rect.bottom()
        if top is not None:
            rects.append(QRect(CARD_INSET, top, self.viewport().width() - 2 * CARD_INSET, bottom + CARD_BOTTOM - top))
        return rects

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.palette().color(QPalette.ColorRole.Mid), 1))
        p.setBrush(self.palette().color(QPalette.ColorRole.AlternateBase))
        for card in self.cards():
            if card.intersects(event.rect()):
                p.drawRoundedRect(QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        p.end()
        super().paintEvent(event)
        self._paint_counts(event.rect())
        bars = [(self.visualItemRect(self.item(r)), self.item(r).data(BAR_ROLE)) for r in range(self.count())
                if self.item(r).data(BAR_ROLE)]
        if bars:  # label views: a bar in the label's colour, so they read as "label folders"
            p = QPainter(self.viewport())
            for rect, colour in bars:
                if rect.intersects(event.rect()):
                    p.fillRect(rect.left() + ITEM_MARGIN + 2, rect.top() + 4, 4, rect.height() - 8, QColor(colour))
            p.end()
        dividers = [self.visualItemRect(self.item(r)) for r in range(self.count())
                    if str(self.item(r).data(KEY_ROLE) or "").startswith(DIVIDER)]
        if dividers:
            p = QPainter(self.viewport())
            p.setPen(QPen(QColor(DIVIDER_COLOUR), 1))
            for rect in dividers:
                if rect.intersects(event.rect()):
                    y = rect.center().y()
                    p.drawLine(rect.left() + 22, y, rect.right() - 10, y)
            p.end()
        if self._line_y is not None:
            p = QPainter(self.viewport())
            p.setPen(QPen(QColor("#4a9e98"), 3))
            p.drawLine(4, self._line_y, self.viewport().width() - 4, self._line_y)
            p.end()

    def _paint_counts(self, area) -> None:  # type: ignore[no-untyped-def]
        """Each folder's item count: a small grey number after its name (the user's approved mock-up)."""
        p = None
        for row in range(self.count()):
            item = self.item(row)
            n = item.data(COUNT_ROLE)
            rect = self.visualItemRect(item)
            if n is None or not rect.intersects(area):
                continue
            if p is None:
                p = QPainter(self.viewport())
                small = QFont(self.font())
                if small.pixelSize() > 0:
                    small.setPixelSize(max(7, round(small.pixelSize() * 0.6)))
                else:
                    small.setPointSizeF(max(5.0, small.pointSizeF() * 0.6))
                p.setFont(small)
            right = rect.right() - ITEM_MARGIN - 8  # (B, 0.7.116: on the right, was after the name)
            p.setPen(QColor("#dfe6f0") if item.isSelected() else QColor(COUNT_COLOUR))
            p.drawText(QRect(right - COUNT_ROOM, rect.top(), COUNT_ROOM, rect.height()),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{n:,}")
        if p is not None:
            p.end()

    def _photo_folder_at(self, pos) -> str:  # type: ignore[no-untyped-def]
        item = self.itemAt(pos)
        if item is None or item.data(KIND_ROLE) != "photos":
            return ""
        key = str(item.data(KEY_ROLE) or "")
        return key[4:] if key.startswith("fav:") and os.path.isdir(key[4:]) else ""

    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._dragging = None
        if event.mimeData().hasFormat(ORDER_MIME):
            kind, key = bytes(event.mimeData().data(ORDER_MIME)).decode().split("\n", 1)
            self._dragging = (kind, key)
            event.acceptProposedAction()
        elif dropped_files(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        pos = event.position().toPoint()
        if self._dragging is not None:
            target = self._order_target(pos)
            if target:
                rect = self.visualItemRect(target[0])
                self._light(None, rect.top() if target[1] else rect.bottom())
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
            else:
                self._light(None)
                event.ignore()
            return
        if self._photo_folder_at(pos):
            self._light(self.itemAt(pos))  # this folder lights up: the photos go here
            event.setDropAction(Qt.DropAction.CopyAction if wants_copy(event) else Qt.DropAction.MoveAction)
            event.accept()
        else:
            self._light(None)
            event.ignore()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        pos = event.position().toPoint()
        self._light(None)
        if self._dragging is not None:
            target = self._order_target(pos)
            kind, key = self._dragging
            self._dragging = None
            if target:
                self.shell.move_entry(kind, key, str(target[0].data(KEY_ROLE)), before=target[1])
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        folder = self._photo_folder_at(pos)
        paths = dropped_files(event)
        if folder and paths:
            self.shell.photos.move_paths(paths, folder, copy=wants_copy(event))
            event.acceptProposedAction()
        else:
            event.ignore()


def scrolled(panel: QWidget) -> QWidget:
    """A panel that may be made narrower than its contents want (they scroll then): a line that can't wrap held
    the whole Details/Layouts/Photo Templates group at its width, and it couldn't be resized (Bug 38)."""
    from PySide6.QtWidgets import QFrame, QScrollArea

    area = QScrollArea()
    area.setWidget(panel)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    # As narrow as the panel is when it opens (Details beside it needs that room; it was what held it before),
    # but nothing shown in it later can make it wider.
    area.setMinimumWidth(panel.minimumSizeHint().width())
    return area


class MediaWindow(QMainWindow):
    def __init__(self, media: MediaSettings, photos: PhotoWindow, music: MusicWindow):
        super().__init__()
        self.media = media
        self.setWindowTitle(f"Media Manager {__version__}")
        self.resize(1500, 920)
        self.photos, self.music = photos, music
        # Music's first-run Settings box at start blocked the whole app until filled in (the user, 0.7.121, a new PC
        # whose settings come from another PC): no box; Music says where to choose its folders instead.
        open_settings = music.open_settings

        def music_settings(first_run: bool = False) -> None:
            if first_run:
                music.statusBar().showMessage("Choose the Review and Library folders in ⚙ › Settings… (or use another "
                                              "PC's settings: tray menu)")
                return
            open_settings()

        music.open_settings = music_settings
        self.movies = MoviesWindow(media)
        self.books = BooksWindow(media)
        self.kind = ""
        self._filling = False

        # The three parts sit inside this window (each keeps its own toolbar, panels and status bar).
        self.stack = QStackedWidget()
        for part in (self.photos, self.music, self.movies, self.books):
            part.setWindowFlags(Qt.WindowType.Widget)
            self.stack.addWidget(part)

        # Music's own Folders panel is replaced by this one; its album art and check-up move here.
        self.music.folders_dock.hide()
        self.music.folders_dock.toggleViewAction().setVisible(False)
        self.photo_tree = next((d for d in self.photos.findChildren(QDockWidget) if d.windowTitle() == "Folders"),
                               None)
        if self.photo_tree is not None:  # folders are opened from the 📂 folder button instead
            self.photo_tree.hide()
            self.photo_tree.toggleViewAction().setVisible(False)

        scrub.install(self.music, self.movies)  # drag along any timeline to scrub
        from . import missing_tags

        song_notes_window.install(self)  # Keep → an Obsidian note (0.7.129)
        self.missing_tags = missing_tags.install(self.music)  # Review's empty tag cells in yellow (0.7.122)
        from . import column_widths

        column_widths.install(self)  # every table's widths kept, and no last column wider than the table
        self.photos.quiet_steam_import = True  # no pop-up after a Steam import (the status bar says it)
        # Music › Trim (its top bar, the user's request; was in the right-click menu; Ctrl+T): cut a song's start/end,
        # with fades (media_manager.trim)
        trim_action = QAction("Trim", self.music)
        trim_action.setShortcut(QKeySequence("Ctrl+T"))
        trim_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        trim_action.setToolTip("Cut the selected song's start or end, with fades (Ctrl+T)")
        trim_action.triggered.connect(self.trim_song)
        self.music.addAction(trim_action)
        self.music.trim_action = trim_action  # (bars.music_bar puts it after Volume)
        self._build_tray()
        # The same top-bar layout in every section.
        self.music_folder = bars.music_bar(self.music, self)
        from .reverse_sort import ReverseSort

        self.reverse_sort = ReverseSort(self.photos, media)  # ↑↓ next to Sort (bars puts it there)
        self.photo_folder, self.photo_search = bars.photo_bar(self.photos)
        tools = next((x.menu() for x in self.photos.menuBar().actions()
                      if x.menu() is not None and x.text().replace("&", "") == "Tools"), None)
        if tools is not None:  # ⚙ › Library folder… (the Photos Library's folder; approved mock-up)
            tools.addSeparator()
            tools.addAction("Library folder…", self.choose_library_folder)
        self.photos.model.with_subfolders = photo_library.in_camera_roll  # (0.7.152: always its subfolders too)
        self.photo_views = photo_views.PhotoViews(self)  # label views in the Folders list (Mini album…)
        # Filter › Save as a folder… (0.7.117, the user's request: like Music's saved searches); after Photo
        # Manager's own items (its menu is built each time it opens)
        self.photos.filter_menu.aboutToShow.connect(self._filter_menu_save)
        self.meta_batch = meta_batch.MetaBatch(self.photos)  # Bug 46: fewer grid rebuilds while tags are read
        from .reading_status import ReadingStatus

        self.reading_status = ReadingStatus(self.photos)  # bottom right of Photos' status bar (0.7.109)
        # Bug 47: Qt's batched layout stops part way (or leaves headings on top of each other) when most rows are hidden
        # (32,000 photos, years folded); one pass lays every row out.
        from PySide6.QtWidgets import QListView

        self.photos.grid.setLayoutMode(QListView.LayoutMode.SinglePass)
        self.reverse_sort.views = self.photo_views
        from .basket import Basket

        self.basket = Basket(self.photos, media, getattr(self.photos, "print_action", None))  # * → Print sheet
        from .new_prints import NewPrints

        self.new_prints = NewPrints(self.basket, media)  # new pictures in Project Life → the basket (0.7.154)
        from .album_copies import AlbumCopies

        self.album_copies = AlbumCopies(self.photos, media)  # the blue album mark: a copy is in Project Life

        # The panels: Folders and Selected (album art + check-up) here, and Music's Tags panel moved out
        # of Music so all three can be dragged by their titles to any edge of the window.
        self.list = FolderList(self)
        self.list.setStyleSheet(
            f"QListWidget {{ font-size: 14px; }} QListWidget::item {{ padding: 4px {COUNT_ROOM}px 4px 6px;"
            f" margin: 0px {ITEM_MARGIN}px; }}"
            " QListWidget::item:selected { background-color: palette(highlight); color: palette(highlighted-text);"
            " border-radius: 4px; }")
        self.list.itemClicked.connect(self._clicked)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.setMinimumWidth(190)
        self.folders_dock = self._dock("Folders", "media-folders", self.list)
        self.keep_width = _KeepWidth(self)

        from .music_details import MusicDetails, art_card

        self.music_extras = cards.Cards()  # H (0.7.116): the album art in a card, like Details'
        mv = self.music_extras.box
        self.music.now_card.heading.hide()  # the panel's title says it
        mv.addWidget(art_card(self.music.editor, self.music.now_card))
        # No Library check-up (the user's request, 0.7.115): kept out of sight, and Music can't show it again
        self.music.checkup.setParent(self.music_extras)
        self.music.checkup.hide()
        self.music.checkup.show = lambda: None  # type: ignore[method-assign]
        mv.addStretch(1)
        self.selected_dock = self._dock("Selected", "media-selected", self.music_extras)
        card, show_track = self.music.now_card, self.music.now_card.show_track

        def titled_show_track(track, playing):  # type: ignore[no-untyped-def]
            show_track(track, playing)
            self.selected_dock.setWindowTitle(card.heading.text().title())  # "Selected" / "Now Playing"

        card.show_track = titled_show_track

        self.tags_dock = self.music.editor_dock
        self.music.removeDockWidget(self.tags_dock)
        self.music_details = MusicDetails(self.music.editor, self.tags_dock)  # E–G: "Details", in cards
        titled(self.tags_dock)
        self.details_dock = self.photos.details_dock  # Photo Manager's panel, unchanged, now movable here
        self.photos.removeDockWidget(self.details_dock)
        # Photo Manager styles its chips and label buttons on its window; the panel keeps those styles here.
        # The cards' titles (Labels, Keywords, Date taken, Rename…) are 10pt (the user's request, was 11pt).
        self.details_dock.setStyleSheet(self.photos.styleSheet())
        # (No "Move to…" in Details since 0.7.111: the top bar's Move does the same, the user's request.)
        # Labels' "None" (remove all labels): a line eraser instead of the tiny ⊘ (the user's request)
        clear = self.photos.sidebar.labels.clear
        clear.setText("")
        icons.put(clear, "eraser", 15)
        clear.setToolTip(clear.toolTip() or "None: remove all labels (color, star and bookmark)")
        # Right-click a keyword › "Rename “X” everywhere…" (0.7.108, the user's approved mock-up)
        self.photos.sidebar.keywords.rename_keyword = self.rename_keyword
        self._remember_collapsed()
        # Layouts (scrapbook pages): a tab with Details, so it slides over it and back.
        # One tab for the page protectors (Pages) and the cards that go inside a pocket (Photo Templates), grouped
        # by size (the user's approved mock-up, 0.7.84).
        from .layouts_panel import LayoutsPanel, LayoutsTab, TemplatesPanel
        from .print_sheet_window import open_print_sheet

        self.layouts = LayoutsPanel(media, self.photos)
        self.photos.open_print_sheet = lambda: open_print_sheet(self.photos, media)  # 🖨 Print sheet (Shift+S)
        self.templates = TemplatesPanel(media)
        self.templates.photos = self.photos
        self.templates.cache_dir = getattr(self.photos.model, "cache_dir", None)  # thumbnails kept on disk
        self.layouts_tab = LayoutsTab(self.layouts, self.templates)
        # K (0.7.116, the user's approved mock-up): Details and Layouts are one panel with a switch at its top,
        # like Music's Standard / Extra / Other (they were two tabs at the panel's bottom). The switch is the
        # panel's title: it's dragged by its edges.
        self.details_scroll = self.details_dock.widget()
        self.side = QStackedWidget()
        self.side.addWidget(self.details_scroll)
        self.side.addWidget(self.layouts_tab)
        self.details_dock.setWidget(self.side)
        # never narrower than Details' contents need (they'd be cut off; + its scroll bar)
        self.side.setMinimumWidth(max(220, self.photos.sidebar.minimumSizeHint().width() + DETAILS_SLACK))
        self.side_switch = Segmented(["Details", "Layouts", "Story"])
        self.side_switch.setToolTip("")
        bar = QWidget()
        bar.setToolTip("Drag this panel by its edges here to move it to another edge of the window")
        row = QVBoxLayout(bar)
        row.setContentsMargins(cards.INSET, 6, cards.INSET, 2)
        row.addWidget(self.side_switch)
        self.details_dock.setTitleBarWidget(bar)
        self.side_switch.changed.connect(self.show_side)
        self._watch_templates()
        self._layouts_timer = QTimer(self)  # another photo selected: perhaps another week
        self._layouts_timer.setSingleShot(True)
        self._layouts_timer.setInterval(300)
        self._layouts_timer.timeout.connect(self._refresh_layouts)
        self.photos.grid.selectionModel().currentChanged.connect(lambda *_a: self._layouts_timer.start())
        # December Daily: another day, or counted again → that day in the Layouts and Templates tabs
        self.photo_views.strip.changed.connect(self._day_changed)

        from .edit_mode import EditMode

        self.edit = EditMode(self)  # Photos' Edit view: its sliders go where the Folders panel is
        from .combine_mode import CombineMode

        self.combine = CombineMode(self)  # Photos › Combine: 2–4 photos into one (then on into Edit)
        self.photos.combine_photos = self.combine.start
        from .template_fill_window import FillMode

        self.fill_mode = FillMode(self)  # a Photo Template filled with photos (in Photos' photo area, like Edit)
        self.templates.fill_requested.connect(self.fill_mode.start)
        # Cards from Obsidian (0.7.133): Card library in the Folders list
        self.card_library = card_library.CardLibrary(self)
        from . import card_picker
        from .pop_out import PopOuts

        self.pop_outs = PopOuts(self)  # (right-click › Pop out, 0.7.168)
        card_picker.install(self)  # (Insert › From Card library, 0.7.162)
        self.side.addWidget(self.card_library.panel)  # (page 2: Card library's Filter, in the Layouts tab's place)
        from .story import StoryPanel

        self.story = StoryPanel(self)  # the week from the daily notes (0.7.156); the switch's third, the stack's page 3
        self.side.addWidget(self.story)
        from .open_log import OpenLog

        self.open_log = OpenLog(self.photos)  # Bug 53: what happens when a folder opens, in cache_dir()/open.log
        from .under_photos import UnderPhotos

        self.under_photos = UnderPhotos(self)  # what shows under the photos, per folder or view (0.7.153)
        self._custom_bars()  # Customize top bar (0.7.153)
        self._chosen_timer = QTimer(self)  # the photos selected → the Photo Templates tab (what fits)
        self._chosen_timer.setSingleShot(True)
        self._chosen_timer.setInterval(300)
        self._chosen_timer.timeout.connect(self._chosen_photos)
        self.photos.grid.selectionModel().selectionChanged.connect(lambda *_a: self._chosen_timer.start())
        self.photos.stack.currentChanged.connect(lambda _i: self._photo_page())
        self.setCentralWidget(self.stack)
        self.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowNestedDocks)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.folders_dock)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.selected_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.tags_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.details_dock)
        self.tags_dock.show()
        self.details_dock.show()
        self.resizeDocks([self.folders_dock, self.tags_dock], [240, 270], Qt.Orientation.Horizontal)
        if media.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(media.window_geometry.encode()))
        if media.window_state:
            self.restoreState(QByteArray.fromBase64(media.window_state.encode()))
        # Bug 55 (0.7.147): a layout saved while editing (closed, or restarted for an update, in Edit) brought the Edit
        # panel back at start, under Folders. Edit's and Combine's panels show only while they're in use.
        for dock in (self.edit.dock, self.combine.dock):
            dock.hide()
        self.folders_dock.show()
        self.folders_dock.installEventFilter(self.keep_width)
        media.dock_sizes.setdefault(self.folders_dock.objectName(), 240)  # (D: its one width, till it's dragged)
        for dock in (self.details_dock, self.tags_dock):  # Details: one width in Photos and Music too
            dock.installEventFilter(self.keep_width)
        media.dock_sizes.setdefault(DETAILS_KEY, max(media.dock_sizes.get(self.details_dock.objectName(), 0),
                                                     media.dock_sizes.get(self.tags_dock.objectName(), 0), 300))
        self.show_side(self._kept_side())

        # Keep the list up to date when folders are added, renamed or removed in any part.
        self._wrap(self.music, "_fill_views")
        self._wrap(self.photos, "_fill_favorites")
        self.movies.folders_changed.connect(self.fill)
        self.books.folders_changed.connect(self.fill)
        self._watch_new_videos()
        self.fill()
        QTimer.singleShot(50, self._restore)
        QTimer.singleShot(2000, self._write_companion)  # for the Android app, through OneDrive

    def _dock(self, title: str, name: str, widget: QWidget) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        dock.setToolTip("Drag this panel by its title to move it to another edge of the window")
        titled(dock)
        return dock

    def _wrap(self, part, name: str) -> None:  # type: ignore[no-untyped-def]
        original = getattr(part, name)

        def wrapped(*args, **kwargs):  # type: ignore[no-untyped-def]
            result = original(*args, **kwargs)
            QTimer.singleShot(0, self.fill)
            return result

        setattr(part, name, wrapped)

    # ------------------------------------------------------------ the Folders list
    def entries(self) -> dict[str, list[tuple[str, str, str]]]:
        """{kind: [(key, label, tooltip)]}."""
        library = photo_library.root(self.media)
        name = self.display_name
        where = library or "(choose a folder: ⚙ › Library folder…)"
        photos = [(photo_library.KEY, name(photo_library.KEY, "Library"),
                   f"Every photo and video in {where} and all its folders, by year, then month")]
        photos += self.card_library.entries() if getattr(self, "card_library", None) is not None else []
        photos += [("fav:" + f, name("fav:" + f, os.path.basename(os.path.normpath(f)) or f), f)
                   for f in self.photos.settings.favorites]
        photos += self.photo_views.entries()  # label views (Mini album…)
        if len(photos) == 1:  # (only the Library)
            photos.append(("photo-open", "＋ Open a folder…", "Open a photo folder (📂 in the top bar adds it here)"))
        music = [(d["key"], name(d["key"], d["label"]), self.music.folder(d["key"])) for d in self.music.view_defs()]
        movies = []
        for f in self.media.movie_folders:
            # (no film/TV icon, like every other entry; the tooltip says which)
            label = name("movie:" + f["path"], f.get("label") or f["path"])
            tip = f"{KINDS.get(f.get('kind', 'movies'))}: {f['path']}"
            new = self.new_videos.get(f["path"], [])
            if new:  # dropped in since you last looked (cleared when the folder is opened)
                label += f"   ● {len(new)} new"
                tip += "\n\nNew:\n" + "\n".join(os.path.basename(p) for p in new[:15]) + \
                       (f"\n…and {len(new) - 15} more" if len(new) > 15 else "")
            movies.append(("movie:" + f["path"], label, tip))
        if not movies:
            movies = [("movie-add", "＋ Add a folder…", "Add a Movies or TV Shows folder")]
        books = []
        for f in self.media.book_folders:
            label, tip = name("book:" + f["path"], f.get("label") or f["path"]), f"Books: {f['path']}"
            new = self.new_books.get(f["path"], [])
            if new:  # (as Movies & TV)
                label += f"   ● {len(new)} new"
                tip += "\n\nNew:\n" + "\n".join(os.path.basename(p) for p in new[:15]) + \
                       (f"\n…and {len(new) - 15} more" if len(new) > 15 else "")
            books.append(("book:" + f["path"], label, tip))
        if not books:
            books = [("book-add", "＋ Add a folder…", "Add a Books folder (EPUB and PDF)")]
        out = {"photos": photos, "music": music, "movies": movies, "books": books}
        for kind, entries in out.items():  # in the user's order (dragged), the rest after as they come
            order = self.media.folder_order.get(kind, [])
            entries += [(k, "", "") for k in order if k.startswith(DIVIDER)]  # (lines: only in the order)
            entries.sort(key=lambda e: order.index(e[0]) if e[0] in order else len(order))
        return out

    def _filter_menu_save(self) -> None:
        menu = self.photos.filter_menu
        menu.addSeparator()
        menu.addAction("Save as a folder…", self.photo_views.save_filter)

    def _custom_bars(self) -> None:
        """Each part's top bar as the user set it up (bar_custom); ⚙ › Customize top bar… / right-click the bar."""
        from PySide6.QtWidgets import QToolBar

        from . import bar_custom
        from .bars import SPARE

        self.bar_setups = {}
        for part, title, window in (("photos", "Photos", self.photos), ("music", "Music", self.music),
                                    ("movies", "Movies & TV", self.movies), ("books", "Books", self.books)):
            bars = window.findChildren(QToolBar)
            if not bars:
                continue
            bar = bars[0]
            setup = bar_custom.BarSetup(part, title, window, bar, self.media, SPARE.get(id(bar)))
            self.bar_setups[part] = setup
            gear = setup.items.get(bar_custom.KEEP)
            widget = gear.action.defaultWidget() if gear is not None and gear.widget_item else None
            if widget is not None and widget.menu() is not None:
                setup.add_to_menu(widget.menu())

    def display_name(self, key: str, default: str) -> str:
        """The name a folder shows in the Folders list: the one you gave it (right-click › Rename…), else its own."""
        return self.media.folder_names.get(key) or default

    def rename_entry(self, key: str, default: str) -> None:
        """Right-click › Rename…: only the name shown in the Folders list (the folder itself isn't renamed)."""
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(self, "Rename", "Name in the Folders list (empty: its own name):",
                                        text=self.display_name(key, default))
        if not ok:
            return
        text = text.strip()
        if text and text != default:
            self.media.folder_names[key] = text
        else:
            self.media.folder_names.pop(key, None)
        self._save_media()
        self.fill()

    def _own_rename(self, kind: str, key: str) -> object | None:
        if kind == "music":
            d = self.music.view_def(key)
            return d if d and d["kind"] in ("folder", "search") else None
        if kind == "photos" and key.startswith(photo_views.KEY):
            return key
        return None

    def _default_name(self, kind: str, key: str) -> str:
        """A folder's name in the list before you renamed it."""
        saved = self.media.folder_names.pop(key, None)
        try:
            return next((label for k, label, _tip in self.entries()[kind] if k == key), key)
        finally:
            if saved is not None:
                self.media.folder_names[key] = saved

    def move_entry(self, kind: str, key: str, target: str, before: bool) -> None:
        """A folder dragged within its section: remember the new order."""
        keys = [k for k, _label, _tip in self.entries()[kind] if k not in FIXED]
        if key not in keys or target not in keys or key == target:
            return
        keys.remove(key)
        keys.insert(keys.index(target) + (0 if before else 1), key)
        self.media.folder_order[kind] = keys
        self.fill()

    def add_divider(self, kind: str, below: str) -> None:
        """A divider under that entry (right-click › Add a divider below)."""
        import uuid

        keys = [k for k, _label, _tip in self.entries()[kind] if k not in FIXED]
        at = keys.index(below) + 1 if below in keys else len(keys)
        keys.insert(at, DIVIDER + uuid.uuid4().hex[:8])
        self.media.folder_order[kind] = keys
        self._save_media()
        self.fill()

    def remove_divider(self, kind: str, key: str) -> None:
        order = self.media.folder_order.get(kind, [])
        if key in order:
            order.remove(key)
            self._save_media()
            self.fill()

    def _save_media(self) -> None:
        try:
            self.media.save()
        except OSError:
            pass

    def choose_library_folder(self) -> None:
        """⚙ › Library folder…: the folder the Photos Library shows (with all its folders)."""
        from PySide6.QtWidgets import QFileDialog

        folder = QFileDialog.getExistingDirectory(self, "Library folder: every photo in it and its folders",
                                                  photo_library.root(self.media))
        if not folder:
            return
        self.media.photo_library_folder = os.path.normpath(folder)
        self._save_media()
        self.fill()
        if (self.photo_views.active or {}).get("library"):
            self.photo_views.show_library()

    def fill(self) -> None:
        current = self.list.currentItem()
        keep = (current.data(KIND_ROLE), current.data(KEY_ROLE)) if current else (self.kind, self.media.last_key)
        self._filling = True
        self.list.clear()
        for kind, heading in GROUPS:
            head = QListWidgetItem(heading)
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            font = QFont()
            font.setBold(True)
            font.setPointSizeF(10)  # (as a Details card's title, main_window STYLE cardTitle)
            head.setFont(font)
            head.setForeground(self.list.palette().color(QPalette.ColorRole.Text))  # (not greyed: B)
            self.list.addItem(head)
            for key, label, tip in self.entries()[kind]:
                if key.startswith(DIVIDER):  # just a line: not opened, not selected, arrow keys skip it
                    line = QListWidgetItem("")
                    line.setData(KIND_ROLE, kind)
                    line.setData(KEY_ROLE, key)
                    line.setFlags(Qt.ItemFlag.NoItemFlags)
                    line.setSizeHint(QSize(0, DIVIDER_HEIGHT))
                    line.setToolTip("A divider: drag it up or down; right-click to remove it")
                    self.list.addItem(line)
                    continue
                item = QListWidgetItem("   " + label)
                item.setData(KIND_ROLE, kind)
                item.setData(KEY_ROLE, key)
                item.setToolTip(tip)
                if key.startswith(photo_views.KEY) and (view := self.photo_views.find(key)):
                    from photo_manager.ui.grid import LABEL_COLORS

                    colour = LABEL_COLORS.get(view.get("label", ""))
                    item.setData(BAR_ROLE, colour.name() if colour else None)
                counts = getattr(self, "folder_counts", None)
                if counts is not None and key in counts.counts:
                    item.setData(COUNT_ROLE, counts.counts[key])
                if (kind == "movies" and self.new_videos.get(key[6:])) or \
                        (kind == "books" and self.new_books.get(key[5:])):
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setForeground(QColor(NEW_COLOUR))
                self.list.addItem(item)
                if (kind, key) == keep:
                    self.list.setCurrentItem(item)
        for row in range(self.list.count()):  # each section a card (FolderList.cards): room above its heading
            head = self.list.item(row)
            if head.flags() == Qt.ItemFlag.NoItemFlags and not head.data(KIND_ROLE):
                gap = CARD_TOP + (CARD_BOTTOM + CARD_GAP if row else 0)
                head.setSizeHint(QSize(0, self.list.sizeHintForRow(row) + gap))
                head.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
            elif not head.data(KEY_ROLE) == "end" and head.sizeHint().width() <= 0 and \
                    not str(head.data(KEY_ROLE) or "").startswith(DIVIDER):
                # as wide as the list, never wider (a long name is cut short instead of a sideways scroll bar)
                head.setSizeHint(QSize(0, self.list.sizeHintForRow(row)))
        end = QListWidgetItem("")  # room under the last card
        end.setFlags(Qt.ItemFlag.NoItemFlags)
        end.setData(KEY_ROLE, "end")
        end.setSizeHint(QSize(0, CARD_BOTTOM + 4))
        self.list.addItem(end)
        self._filling = False
        if getattr(self, "folder_counts", None) is not None:
            self.folder_counts.soon.start()  # (a folder added, removed or changed: counted again)

    def _count_jobs(self) -> list:
        """What the Folders list's counts are of: (key, kind, folder, with subfolders)."""
        jobs = []
        groups = self.photos.settings.folder_groups
        library = photo_library.root(self.media)
        if library:
            jobs.append((photo_library.KEY, "photos", library, True, ""))
        for f in self.photos.settings.favorites:
            jobs.append(("fav:" + f, "photos", f, photo_library.in_camera_roll(f)
                         or groups.get(os.path.normcase(f), self.photos.settings.group_by) == "folder", ""))
        for d in self.music.view_defs():
            if d.get("kind") != "search":
                jobs.append((d["key"], "music", self.music.folder(d["key"]), self.music.subfolders(d["key"]), ""))
        for f in self.media.movie_folders:
            jobs.append(("movie:" + f["path"], "movies", f["path"], True, ""))
        for f in self.media.book_folders:
            jobs.append(("book:" + f["path"], "books", f["path"], True, ""))
        return jobs

    def _show_counts(self) -> None:
        counts = dict(self.folder_counts.counts)
        for v in self.media.photo_views if self.photo_views.index.entries else ():  # label views: in every folder
            if not photo_views.is_filter(v):  # (a saved filter: not counted)
                counts[photo_views.KEY + v["id"]] = self.photo_views.index.count(v["label"])
        for row in range(self.list.count()):
            item = self.list.item(row)
            key = item.data(KEY_ROLE)
            item.setData(COUNT_ROLE, counts.get(key) if key else None)
        self.list.viewport().update()

    def _item(self, kind: str, key: str) -> QListWidgetItem | None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.data(KIND_ROLE) == kind and item.data(KEY_ROLE) == key:
                return item
        return None

    def _restore(self) -> None:
        item = self._item(self.media.last_kind, self.media.last_key)
        if item is None:  # the Music Library, else the first entry there is
            item = self._item("music", "library") or next(
                (self.list.item(r) for r in range(self.list.count()) if self.list.item(r).data(KIND_ROLE)), None)
        if item is not None:
            self.list.setCurrentItem(item)
            self._clicked(item)

    def _clicked(self, item: QListWidgetItem) -> None:
        kind, key = item.data(KIND_ROLE), str(item.data(KEY_ROLE) or "")
        if not kind:
            return
        if key == "photo-open":
            self.show_kind("photos")
            bars._open_photo_folder(self.photos)
            return
        if key == "movie-add":
            self.show_kind("movies")
            self.movies.add_folder("movies")
            return
        if key == "book-add":
            self.show_kind("books")
            self.books.add_folder()
            return
        if key.startswith(DIVIDER):
            return
        self.show_kind(kind)
        self.media.last_kind, self.media.last_key = kind, key
        if kind == "photos" and key == photo_library.KEY:
            self.photo_views.show_library()
        elif kind == "photos" and key in card_library.KEYS:
            self.card_library.show(key)
        elif kind == "photos" and key.startswith("fav:"):
            self.photo_views.leave()  # (the same folder as a view: its own Filter, grouping and sort again)
            self.photos.open_folder(key[4:])
        elif kind == "photos" and key.startswith(photo_views.KEY):
            view = self.photo_views.find(key)
            if view is not None:
                self.photo_views.show(view)
        elif kind == "music":
            if self.music.view != key or not self.music.model.tracks:
                self.music._select_view_item(key)
        elif kind == "movies" and key.startswith("movie:"):
            path = key[6:]
            entry = next((f for f in self.media.movie_folders if f["path"] == path), {"path": path})
            self.movies.open_entry(entry)
        elif kind == "books" and key.startswith("book:"):
            path = key[5:]
            self.books.open_entry(next((f for f in self.media.book_folders if f["path"] == path), {"path": path}))

    def show_kind(self, kind: str) -> None:
        if kind == self.kind:
            return
        # Only one thing plays at a time.
        if self.kind == "music" and self.music.player.is_playing():
            self.music.player.toggle()
        if self.kind == "movies":
            self.movies.stop()
        self.kind = kind
        part = {"photos": self.photos, "music": self.music, "movies": self.movies, "books": self.books}[kind]
        self._remember_widths()
        self._pin_widths()  # (before anything shows: no frame at another width, 0.7.123)
        self.stack.setCurrentWidget(part)
        if getattr(self, "autorefresh", None) is not None:
            self.autorefresh.soon.start()  # (anything new in the section just opened)
        self.selected_dock.setVisible(kind == "music")
        self.tags_dock.setVisible(kind == "music")
        self.details_dock.setVisible(kind == "photos")
        if self.edit.active:  # editing a photo: its sliders show with Photos only, in the Folders panel's place
            self.edit.dock.setVisible(kind == "photos")
        if self.combine.active:  # (Combine's panel: the same)
            self.combine.dock.setVisible(kind == "photos")
        self._photo_page()
        QTimer.singleShot(0, self._restore_widths)

    def _photo_page(self) -> None:
        """The Folders panel shows only with Photos' list (not in Edit or the big preview)."""
        if self.kind == "photos" and self.photos.stack.currentWidget() is self.photos.grid and hasattr(self, "combine"):
            # Bug 55 (0.7.147): the grid back while Edit (or Combine) still thought it was open left its panel
            # showing under Folders. The grid showing = they're closed.
            if self.edit.active:
                self.edit.leave()
            if self.combine.active:
                self.combine.leave(back_to_grid=False)
            self.edit.dock.hide()
            self.combine.dock.hide()
        if self.kind == "photos":
            self.folders_dock.setVisible(self.photos.stack.currentWidget() is self.photos.grid)
        elif not self.folders_dock.isVisible():
            self.folders_dock.show()

    def show_side(self, index: int) -> None:
        """Details (0), Layouts (1) or Story (2) in the right-hand panel (K): the switch at its top. In Card library
        the second is its Filter instead (cards_side), and there's no Story."""
        self.side_switch.set_current(index)
        if index == 1 and self._cards_side:
            self.side.setCurrentWidget(self.card_library.panel)
            return
        self.side.setCurrentWidget((self.details_scroll, self.layouts_tab, self.story)[index])
        page = SIDE_PAGES[index]
        if page != self.media.details_page:
            self.media.details_page = page
        if index == 1:
            self.layouts.refresh()
        elif index == 2:
            self.story.refresh()

    def _kept_side(self) -> int:
        page = self.media.details_page
        return SIDE_PAGES.index(page) if page in SIDE_PAGES else 0

    _cards_side = False

    def cards_side(self, on: bool) -> None:
        """Card library shown (on) or left: the right-hand panel's Layouts becomes its Filter, and shows (the user's
        request, 0.7.134); back to Layouts, as it was, when it's left."""
        if on == self._cards_side:
            if on:
                self.show_side(1)
            return
        self._cards_side = on
        self.side_switch.set_text(1, "Filter" if on else "Layouts")
        self.side_switch.buttons[2].setVisible(not on)
        if on:
            self.details_dock.show()
            self.show_side(1)
        else:
            self.show_side(self._kept_side())

    def layouts_shown(self) -> bool:
        return self.details_dock.isVisible() and self.side.currentWidget() is self.layouts_tab

    # ------------------------------------------------------------ Digital Templates (all the tabs)
    def _watch_templates(self) -> None:
        """Fill the template tabs, and again when a file in Digital Templates is added, renamed or deleted."""
        from PySide6.QtCore import QFileSystemWatcher

        from music_manager.ui.workers import Background

        self.templates_bg = Background(1)
        self.templates_watcher = QFileSystemWatcher(self)
        self._templates_timer = QTimer(self)
        self._templates_timer.setSingleShot(True)
        self._templates_timer.setInterval(1000)  # a burst of changes (copying several files): look once
        self._templates_timer.timeout.connect(self.load_templates)
        self.templates_watcher.directoryChanged.connect(lambda _d: self._templates_timer.start())
        QTimer.singleShot(1500, self.load_templates)

    def load_templates(self) -> None:
        from . import layouts

        folder = self.media.layouts_folder
        watched = self.templates_watcher.directories()
        if watched:
            self.templates_watcher.removePaths(watched)
        if os.path.isdir(folder):
            dirs = [folder] + [os.path.join(r, d) for r, ds, _f in os.walk(folder) for d in ds
                               if not d.startswith((".", "$", "@", "#"))]
            self.templates_watcher.addPaths(dirs)

        def done(found, error) -> None:  # type: ignore[no-untyped-def]
            if error or found is None:
                return
            self.templates.set_templates(found)
            self.layouts.refresh(force=True, layouts_too=True)  # the 6x8 tab too (a file renamed into it…)

        self.templates_bg.run(lambda: layouts.load_templates(folder), done)

    def _chosen_photos(self) -> None:
        photos = self.photos
        paths = photos.grid.selected_paths()
        item = photos.model.item(paths[0]) if paths else None
        taken = item.meta.date_taken if item is not None and item.meta else None
        self.templates.set_selection(paths, taken.date() if taken else None,
                                     getattr(photos.settings, "week_start", "sunday"))

    def _day_changed(self) -> None:
        strip = self.photo_views.strip
        day = strip.current_day() if strip.wanted() else None
        self.templates.set_day(day, strip.fill_of(day) if day else None)
        self._layouts_timer.start()

    # ------------------------------------------------------------ cards from Obsidian (card_library)
    def choose_card_folder(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        start = str(self.card_library.folder() or "")
        folder = QFileDialog.getExistingDirectory(self, "The folder with your card notes", start)
        if not folder:
            return
        self.media.card_notes_folder = os.path.normpath(folder)
        self.media.save()
        self.fill()
        self.card_library.read()

    def _refresh_layouts(self) -> None:
        if self.layouts_shown():
            self.layouts.refresh()
        elif self.details_dock.isVisible() and self.side.currentWidget() is self.story:
            self.story.refresh()

    # ------------------------------------------------------------ panel widths
    def _docks(self) -> list[QDockWidget]:
        return [self.folders_dock, self.selected_dock, self.tags_dock, self.details_dock,
                self.edit.dock]

    def _side(self, dock: QDockWidget) -> bool:
        return self.dockWidgetArea(dock) in (Qt.DockWidgetArea.LeftDockWidgetArea,
                                             Qt.DockWidgetArea.RightDockWidgetArea)

    def _remember_widths(self) -> None:
        """Showing or hiding a panel makes Qt re-size the others; note each one's size to put it back."""
        for d in self._docks():
            if d in (self.folders_dock, self.details_dock, self.tags_dock):
                continue  # (noted as they change: _KeepWidth)
            if d.isVisible():
                self.media.dock_sizes[d.objectName()] = d.width() if self._side(d) else d.height()

    def _restore_widths(self) -> None:
        self.keep_width.holding = True
        shown = [d for d in self._docks() if d.isVisible() and d.objectName() in self.media.dock_sizes]
        for orientation, docks in ((Qt.Orientation.Horizontal, [d for d in shown if self._side(d)]),
                                   (Qt.Orientation.Vertical, [d for d in shown if not self._side(d)])):
            if docks:
                self.resizeDocks(docks, [self.media.dock_sizes[d.objectName()] for d in docks], orientation)
        self._hold_folders()
        self._fit_details()  # (Details' contents first, if the window has no room for both)
        QTimer.singleShot(100, lambda: self._hold_folders(done=True))  # (after Qt's own late re-sizing)

    def _pin_widths(self) -> None:
        """Folders and Details held at their one width while a section switch is laid out, so Qt never draws them
        at another width first (the user saw Details shrink and jump back, 0.7.123); let go in _hold_folders."""
        self.keep_width.holding = True
        need = self.photos.sidebar.minimumSizeHint().width() + DETAILS_SLACK
        if self.media.dock_sizes.get(DETAILS_KEY, 0) < need:
            self.media.dock_sizes[DETAILS_KEY] = need
        for dock in (self.folders_dock, self.details_dock, self.tags_dock):
            want = self.media.dock_sizes.get(self._width_key(dock))
            if want and self._side(dock) and not dock.isFloating():
                dock.setFixedWidth(want)
        self._pinned = True

    def _unpin_widths(self) -> None:
        if not getattr(self, "_pinned", False):
            return
        self._pinned = False
        for dock in (self.folders_dock, self.details_dock, self.tags_dock):
            dock.setMinimumWidth(0)
            dock.setMaximumWidth(16777215)  # (QWIDGETSIZE_MAX: draggable again)

    def _width_key(self, dock: QDockWidget) -> str:
        return DETAILS_KEY if dock in (self.details_dock, self.tags_dock) else dock.objectName()

    def _hold_folders(self, done: bool = False) -> None:
        """Folders back to its one width (D, 0.7.116), and Details to its one width in Photos and Music (0.7.122):
        never narrower than Photos' Details needs, so switching doesn't shift it."""
        need = self.photos.sidebar.minimumSizeHint().width() + DETAILS_SLACK
        if self.media.dock_sizes.get(DETAILS_KEY, 0) < need:
            self.media.dock_sizes[DETAILS_KEY] = need
        for dock in (self.folders_dock, self.details_dock, self.tags_dock):
            want = self.media.dock_sizes.get(self._width_key(dock))
            if want and dock.isVisible() and self._side(dock) and not dock.isFloating() and dock.width() != want:
                self.resizeDocks([dock], [want], Qt.Orientation.Horizontal)
        if done:
            self._unpin_widths()
            self._fit_details()
            self.keep_width.holding = False

    # ------------------------------------------------------------ photo groups
    def rename_keyword(self, keyword: str) -> None:
        """Details › Keywords, right-click › Rename “X” everywhere…: every photo with it, the sets and People."""
        from .keyword_rename_window import open_rename

        self.keyword_rename = open_rename(self.photos, self.media, keyword, getattr(self, "people", None))

    def _remember_collapsed(self) -> None:
        """Collapsed photo groups are remembered for each folder and grouping (also after a restart); a label view
        (December Daily…) keeps its own: views all open the same folder underneath, and shared one list (0.7.75)."""
        photos, model = self.photos, self.photos.model
        saved = self.media.photo_collapsed  # {"<folder>|<group by>" or "view:<id>|<group by>": [titles]}
        views = getattr(self, "photo_views", None)

        def key(folder: str, group: str) -> str:
            view = views.active if views is not None else None
            if view is not None:
                return f"{photo_views.KEY}{view['id']}|{group}"
            return f"{os.path.normcase(os.path.normpath(folder))}|{group}"

        set_collapsed, load_folder, set_group = model.set_collapsed, model.load_folder, photos.set_group

        def set_collapsed_saved(title: str, collapsed: bool) -> None:
            set_collapsed(title, collapsed)
            if model.folder:
                k = key(model.folder, model.group_by)
                if model.collapsed:
                    saved[k] = sorted(model.collapsed)
                else:
                    saved.pop(k, None)

        def load_folder_saved(folder: str) -> None:
            model.collapsed = set(saved.get(key(folder, model.group_by), []))
            load_folder(folder)

        def set_group_saved(group: str) -> None:
            if model.folder:
                model.collapsed = set(saved.get(key(model.folder, group), []))
            set_group(group)

        def restore() -> None:  # (a view sets its own grouping without set_group: photo_views._apply_group)
            model.collapsed = set(saved.get(key(model.folder or "", model.group_by), []))

        model.set_collapsed, model.load_folder, photos.set_group = set_collapsed_saved, load_folder_saved, \
            set_group_saved
        photos.restore_collapsed = restore

    def _fit_details(self) -> None:
        """Photo Manager's panel never narrower than its contents (they'd be cut off)."""
        need = self.photos.sidebar.minimumSizeHint().width() + DETAILS_SLACK  # + its scroll bar
        if self.details_dock.isVisible() and self.details_dock.width() < need:
            self.resizeDocks([self.details_dock], [need], Qt.Orientation.Horizontal)

    def _menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        menu = QMenu(self)
        kind = item.data(KIND_ROLE) if item else None
        key = str(item.data(KEY_ROLE) or "") if item else ""
        if key.startswith(DIVIDER):
            menu.addAction("Remove divider", lambda: self.remove_divider(kind, key))
            menu.exec(self.list.mapToGlobal(pos))
            return
        if kind == "photos" and key not in FIXED:
            name = item.text().strip()
            menu.addAction("Pop out", lambda: self.pop_outs.open(key, name))
            menu.addSeparator()
        if kind and key not in FIXED:
            own = self._own_rename(kind, key)
            if own is None:  # (Music's folders and searches and label views have their own Rename)
                default = self._default_name(kind, key)
                menu.addAction("Rename…", lambda: self.rename_entry(key, default))
            menu.addAction("Add a divider below", lambda: self.add_divider(kind, key))
            menu.addSeparator()
        if kind == "music":
            d = self.music.view_def(key)
            if d and d["kind"] in ("folder", "search"):
                menu.addAction("Rename…", lambda: self.music._rename_view(d))
                menu.addAction("Remove from the list", lambda: self.music._remove_view(d))
                menu.addSeparator()
            menu.addAction("Add a music folder…", self.music.add_folder_view)
            menu.addAction("Save the current music search…", self.music.save_search_view)
        elif kind == "photos":
            if key == photo_library.KEY:
                menu.addAction("Library folder…", self.choose_library_folder)
                menu.addSeparator()
            if key in card_library.KEYS:
                menu.addAction("Read the card notes again", self.card_library.read)
                menu.addAction("Card notes folder…", self.choose_card_folder)
                menu.addSeparator()
            if key.startswith("fav:"):
                menu.addAction("Remove from Favorites", lambda: self.photos.toggle_favorite(key[4:]))
                menu.addSeparator()
            if key.startswith(photo_views.KEY):
                saved = photo_views.is_filter(self.photo_views.find(key))
                menu.addAction("Rename…" if saved else "Rename or change…", lambda: self.photo_views.change(key))
                if saved and self.photo_views.active is self.photo_views.find(key):
                    menu.addAction("Use the current filter", lambda: self.photo_views.update_filter(key))
                menu.addAction("Remove from the list", lambda: self.photo_views.remove(key))
                menu.addSeparator()
            menu.addAction("Open a folder…", lambda: bars._open_photo_folder(self.photos))
            menu.addAction("Save the current filter as a folder…", self.photo_views.save_filter)
        elif kind == "movies":
            if key.startswith("movie:"):
                menu.addAction("Remove from the list", lambda: self.movies.remove_folder(key[6:]))
                menu.addSeparator()
            menu.addAction("Add a Movies folder…", lambda: self.movies.add_folder("movies"))
            menu.addAction("Add a TV Shows folder…", lambda: self.movies.add_folder("tv"))
        elif kind == "books":
            if key.startswith("book:"):
                menu.addAction("Remove from the list", lambda: self.books.remove_folder(key[5:]))
                menu.addSeparator()
            menu.addAction("Add a Books folder…", self.books.add_folder)
        if not menu.isEmpty():
            menu.exec(self.list.mapToGlobal(pos))

    # ------------------------------------------------------------ new videos in Movies & TV
    def _watch_new_videos(self) -> None:
        """Every minute, look for videos dropped into the Movies & TV folders: the folder shows "● N new"
        in the Folders list (and a note pops up by the clock) until it's opened."""
        from music_manager.ui.workers import Background

        self.new_videos: dict[str, list[str]] = {}
        self.new_books: dict[str, list[str]] = {}  # (Books: the same, in its own folders)
        self.watch = watch.Watch(self.media.movie_seen)
        self.book_watch = watch.Watch(self.media.book_seen)
        self.watch_bg = Background(1)
        self._watching = False
        self.movies.seen.connect(self._videos_seen)
        self.movies.placed.connect(self.watch.add_seen)
        self.movies.folders_changed.connect(lambda: QTimer.singleShot(0, self.check_new_videos))
        self.books.seen.connect(self._books_seen)
        self.books.placed.connect(self.book_watch.add_seen)
        self.books.folders_changed.connect(lambda: QTimer.singleShot(0, self.check_new_videos))
        self.tray.messageClicked.connect(self._open_new_videos)
        self.watch_timer = QTimer(self)
        self.watch_timer.timeout.connect(self.check_new_videos)
        self.watch_timer.start(WATCH_EVERY_MS)
        QTimer.singleShot(3000, self.check_new_videos)
        self._start_people()
        # New files show up by themselves (no F5), in every section
        from .autorefresh import AutoRefresh

        self.autorefresh = AutoRefresh(self)
        # The Folders list's item counts (approved mock-up)
        from .folder_counts import FolderCounts

        self.folder_counts = FolderCounts(self._count_jobs, self, lambda: self.photos.model.meta_cache.entries)
        self.folder_counts.changed.connect(self._show_counts)
        self.folder_counts.soon.start()
        icons.Watcher.start()  # line icons: right-click menus, theme changes
        # No "missing data" marks in the print folder (Print size copies, not the real photos)
        from photo_manager.ui import grid as photo_grid

        photo_grid.MISSING_SKIP = lambda: [self.media.print_folder, self.card_library.images_folder()]
        from .qr_window import make_qr

        self.photos.make_qr = lambda path: make_qr(self, path)  # Photos › right-click a video › QR code for print…
        # The phone's "Import now" for Steam screenshots (a request left in OneDrive): checked every minute.
        self._phone_steam_busy = False
        self.phone_bg = Background(1)
        self.phone_timer = QTimer(self)
        self.phone_timer.timeout.connect(self.check_phone_steam)
        self.phone_timer.timeout.connect(self.check_phone_sets)  # keyword sets made or changed on the phone
        self.phone_timer.start(60_000)
        QTimer.singleShot(5000, self.check_phone_steam)
        QTimer.singleShot(6000, self.check_phone_sets)

    def _start_people(self) -> None:
        """Photos › 👤 People: faces looked for in the background, suggestions to say yes or no to."""
        from .faces.engine import available

        action = getattr(self.photos, "people_action", None)
        self.people = None
        if not available():
            if action is not None:
                action.setVisible(False)  # (no face models: run from the source without vendor/faces)
            return
        from .faces.store import Store
        from .faces.window import People, PeopleWindow
        from .settings import cache_dir

        self.people = People(self.media, self.photos, Store(cache_dir() / "faces.db"))
        self.people_window = None

        def show_count() -> None:
            n = self.people.waiting
            if action is not None:
                action.setIconText(f"People {n:,}" if n else "People")
                # Faces waiting for a yes or no: the button lights up in Movies & TV's "new" yellow (the user's
                # request, 0.7.96)
                from . import icons

                lit = bool(n)
                if action.property("mm_lit") != lit:
                    action.setProperty("mm_lit", lit)
                    icons.put(action, "people", tint=NEW_COLOUR if lit else None)
                for widget in action.associatedObjects():
                    if isinstance(widget, QToolButton):
                        widget.setStyleSheet(f"QToolButton {{ color: {NEW_COLOUR}; font-weight: bold; }}"
                                             if lit else "")
            status = self.people.status()
            if status:
                self.photos.status.setText(status)

        def open_people() -> None:
            if self.people_window is None:
                self.people_window = PeopleWindow(self.people, self)
            self.people_window.show()
            self.people_window.raise_()
            self.people_window.activateWindow()

        self.people.changed.connect(show_count)
        self.photos.open_people = open_people

    def check_phone_sets(self) -> None:
        """The phone's keyword set changes (OneDrive) into Photos' keyword sets; then companion.json, so the phone
        gets the PC's sets (also the PC's own changes, within a minute) and knows which of its changes are done."""
        from photo_manager.ui.panels import KeywordPanel

        from . import companion, phone_sets

        root = companion.onedrive_folder()
        if root is None:
            return

        def got(changes, error) -> None:  # type: ignore[no-untyped-def]
            settings = self.photos.settings
            if not error and changes:
                sets, newest = phone_sets.apply(settings.keyword_sets, changes, settings.phone_sets_applied)
                if newest > settings.phone_sets_applied:
                    settings.keyword_sets = sets
                    if settings.current_keyword_set not in sets:
                        settings.current_keyword_set = next(iter(sets), "")
                    settings.phone_sets_applied = newest  # (with the sets: saved together)
                    settings.save()
                    for panel in self.photos.findChildren(KeywordPanel):
                        panel._reload_sets()
                    self.photos.status.setText("Keyword sets updated from the phone")
            self._write_companion()

        def read():  # type: ignore[no-untyped-def]
            return phone_sets.read_changes(root), phone_sets.read_places(root)

        def got_both(result, error) -> None:  # type: ignore[no-untyped-def]
            changes, places = result if result else ([], None)
            # The phone's saved places, if they changed after the PC's
            settings = self.photos.settings
            if places and places[1] > settings.location_places_changed:
                settings.location_places, settings.location_places_changed = places
                settings.save()
                from photo_manager.ui.location_panel import LocationPanel

                for panel in self.photos.findChildren(LocationPanel):
                    panel._fill_places()
            got(changes, error)

        self.phone_bg.run(read, got_both)

    def trim_song(self) -> None:
        """Music › Trim…: the selected song's start and/or end cut off, with fades; the original to the Recycle Bin."""
        from music_manager.core import loudness, tags

        from .trim_window import TrimWindow

        music = self.music
        tracks = music.selected_tracks()
        if len(tracks) != 1 or not trim.can_trim(tracks[0].path):
            music.status.setText("Choose one MP3 or FLAC song to trim")
            return
        if not music.ffmpeg:
            QMessageBox.warning(self, "Trim", "ffmpeg wasn't found.")
            return
        path = tracks[0].path
        dlg = TrimWindow(music.ffmpeg, path, self, volume=music.player.volume.value())  # Music's volume (0.7.155)
        if not dlg.exec():
            return
        start, end, fade_in, fade_out = dlg.values()
        state = music._release([path])
        music.status.setText(f"Trimming {os.path.basename(path)}…")
        ffmpeg = music.ffmpeg

        def work() -> None:
            trim.trim_in_place(ffmpeg, path, start, end, fade_in, fade_out)
            if tags.can_write(path):
                try:
                    loudness.analyze(ffmpeg, path)  # the new length's ReplayGain
                except Exception:  # noqa: BLE001 - the trim is done; only the volume tag is old
                    pass

        def done(_result, error) -> None:  # type: ignore[no-untyped-def]
            music._resume(state)
            if error:
                music.status.setText("Not trimmed")
                QMessageBox.warning(self, "Trim", f"Couldn't trim {os.path.basename(path)}:\n{error}")
                return
            music.status.setText(f"Trimmed {os.path.basename(path)} (the original is in the Recycle Bin)")
            music._refresh_tracks({path: path})

        music.bg.run(work, done)

    def check_phone_steam(self) -> None:
        from . import companion, phone_steam

        root = companion.onedrive_folder()
        if root is None or self._phone_steam_busy:
            return
        self._phone_steam_busy = True

        def asked(request_id, error) -> None:  # type: ignore[no-untyped-def]
            if error or not request_id:
                self._phone_steam_busy = False
                return
            phone_steam.write_result(root, request_id, "running")
            photos = self.photos
            photos.status.setText("Importing Steam screenshots (asked from the phone)…")

            def done(result, error2) -> None:  # type: ignore[no-untyped-def]
                self._phone_steam_busy = False
                if error2:
                    phone_steam.write_result(root, request_id, "failed", problem=error2)
                    photos.status.setText(f"Steam import (from the phone) failed: {error2}")
                    return
                imported, failures = result
                phone_steam.write_result(root, request_id, "done", **phone_steam.summary(imported, failures))
                here = os.path.normcase(os.path.normpath(photos.model.folder or ""))
                if any(os.path.normcase(os.path.dirname(t)) == here for _, t in imported):
                    photos.sync_folder()
                photos.status.setText(f"Imported {len(imported)} Steam screenshot(s) (asked from the phone)")

            photos.bg.run(lambda: phone_steam.run(photos.settings, photos.et), done)

        self.phone_bg.run(lambda: phone_steam.pending_request(root), asked)

    def check_new_videos(self) -> None:
        if self._watching:
            return
        folders = [f["path"] for f in self.media.movie_folders]
        self.watch.forget(folders)
        book_folders = [f["path"] for f in self.media.book_folders]
        self.book_watch.forget(book_folders)
        self._watching = True
        from .books.files import book_paths

        self.watch_bg.run(lambda: (watch.scan(folders), watch.scan(book_folders, book_paths)), self._scanned)

    def _scanned(self, found, error) -> None:  # type: ignore[no-untyped-def]
        self._watching = False
        videos, books = found or ({}, {})
        self._books_scanned(books)
        found = videos
        if not found:
            return
        before = {k: len(v) for k, v in self.new_videos.items()}  # (highlighted in the Folders list: no note, 0.7.119)
        for folder, current in found.items():
            new = self.watch.new(folder, current)
            if new:
                self.new_videos[folder] = new
            else:
                self.new_videos.pop(folder, None)
        if {k: len(v) for k, v in self.new_videos.items()} != before:
            self.fill()

    def _books_scanned(self, found: dict) -> None:
        """New books in the Books folders: "● N new" in the Folders list (no note by the clock: the user's request)."""
        if not found:
            return
        before = {k: len(v) for k, v in self.new_books.items()}
        for folder, current in found.items():
            new = self.book_watch.new(folder, current)
            if new:
                self.new_books[folder] = new
            else:
                self.new_books.pop(folder, None)
        if {k: len(v) for k, v in self.new_books.items()} != before:
            self.fill()

    def _books_seen(self, folder: str, current: list) -> None:
        """A folder was opened in Books: everything in it has been seen."""
        self.book_watch.mark_seen(folder, current)
        if self.new_books.pop(folder, None):
            self.fill()

    def _videos_seen(self, folder: str, current: list) -> None:
        """A folder was opened in Movies & TV: everything in it has been seen."""
        self.watch.mark_seen(folder, current)
        if self.new_videos.pop(folder, None):
            self.fill()

    def _open_new_videos(self) -> None:
        """The "New videos" (or "New books") note was clicked: show the (first) folder with new ones."""
        if self.tray_note not in ("videos", "books"):
            return
        self.show_from_tray()
        if self.tray_note == "books":
            folder = next(iter(self.new_books), None)
            item = self._item("books", "book:" + folder) if folder else None
        else:
            folder = next(iter(self.new_videos), None)
            item = self._item("movies", "movie:" + folder) if folder else None
        if item is not None:
            self.list.setCurrentItem(item)
            self._clicked(item)

    # ------------------------------------------------------------ the tray
    def _build_tray(self) -> None:
        """The icon by the clock: minimizing hides the window there (click the icon to bring it back)."""
        icon = QIcon(str(Path(__file__).resolve().parent / "assets" / "icon.png"))
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Media Manager")
        menu = QMenu(self)
        show = menu.addAction("Show Media Manager", self.show_from_tray)
        font = show.font()
        font.setBold(True)
        show.setFont(font)
        menu.addSeparator()
        self.tray_toggle = menu.addAction("Minimize to the tray")
        self.tray_toggle.setCheckable(True)
        self.tray_toggle.setChecked(self.media.minimize_to_tray)
        self.tray_toggle.toggled.connect(lambda on: setattr(self.media, "minimize_to_tray", on))
        from . import autostart

        self.autostart_toggle = menu.addAction("Start with Windows")
        self.autostart_toggle.setCheckable(True)
        self.autostart_toggle.setChecked(self.media.start_with_windows)
        self.autostart_toggle.setVisible(autostart.available())  # the installed app only
        self.autostart_toggle.toggled.connect(self._set_autostart)
        autostart.apply(self.media.start_with_windows)  # (kept pointing at this exe, also after an update)
        menu.addSeparator()
        menu.addAction("Quit", self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_clicked)
        self._was_maximized = False
        self.tray_note = ""  # the last note shown by the clock: "videos" or "update"
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        from . import updater

        self.updater = updater.Updater(self)  # in-app updates (only in the installed app)

    def _set_autostart(self, on: bool) -> None:
        from . import autostart

        self.media.start_with_windows = on
        self.media.save()
        autostart.apply(on)

    # -------------------------------------------------------------- settings shared by every PC (settings_sync)
    def start_settings_sync(self, sync) -> None:  # type: ignore[no-untyped-def]
        """This PC's settings sent to OneDrive every minute (when changed) and at close; a note when another PC
        changed something (it's taken at the next start: the note's click restarts)."""
        self.settings_sync = sync
        self.sync_noted: set = set()
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self._sync_settings)
        self.sync_timer.start(60_000)
        self.tray.messageClicked.connect(self._sync_note_clicked)
        menu = self.tray.contextMenu()
        self.sync_action = QAction("Use settings from another PC…", self)
        self.sync_action.triggered.connect(self.use_other_pc)
        menu.insertAction(menu.actions()[-1], self.sync_action)

    def use_other_pc(self) -> None:
        """Tray › Use settings from another PC…: everything (folders, keyword sets, panels…) from that PC, after a
        restart. The window's place and size, volumes and printers stay this PC's."""
        from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

        sync = self.settings_sync
        pcs = sync.others()
        if not pcs:
            QMessageBox.information(self, "Use settings from another PC",
                                    "No other PC's settings are in OneDrive yet. Open Media Manager 0.7.121 or later "
                                    "on the other PC, wait a minute for OneDrive, then try again.")
            return
        pc = pcs[0]
        if len(pcs) > 1:
            pc, ok = QInputDialog.getItem(self, "Use settings from another PC", "Which PC?", pcs, 0, False)
            if not ok:
                return
        answer = QMessageBox.question(self, "Use settings from another PC",
                                      f"Use {pc}'s settings on this PC? Folders, keyword sets, panels and the rest "
                                      "become the same as there (folders this PC doesn't have show empty). Media "
                                      "Manager restarts to do it.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        sync.take_next_start(pc)
        QApplication.instance().setProperty("restart", True)
        self.quit_app()

    def _sync_settings(self) -> None:
        sync = self.settings_sync
        for part in (self.photos, self.music):  # (each part's settings as they are now, on disk)
            try:
                part.settings.save()
            except (OSError, AttributeError):
                pass
        try:
            self.media.save()
        except OSError:
            pass
        sync.send()
        pcs = [pc for pc in sync.pending() if pc not in self.sync_noted]
        if pcs:
            self.sync_noted.update(pcs)
            self.tray_note = "settings"
            self.tray.showMessage("Settings changed on " + " and ".join(pcs),
                                  "Click here to restart Media Manager and use them.",
                                  QSystemTrayIcon.MessageIcon.Information, 15_000)

    def _sync_note_clicked(self) -> None:
        if self.tray_note != "settings":
            return
        from PySide6.QtWidgets import QApplication

        QApplication.instance().setProperty("restart", True)
        self.quit_app()

    def quit_app(self) -> None:
        """Quit, also while hidden in the tray (closing a hidden window doesn't end the app by itself)."""
        from PySide6.QtWidgets import QApplication

        if self.close():
            QApplication.instance().quit()

    def _tray_clicked(self, reason) -> None:  # type: ignore[no-untyped-def]
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_from_tray()

    def show_from_tray(self) -> None:
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            self._was_maximized = bool(event.oldState() & Qt.WindowState.WindowMaximized)
            if self.media.minimize_to_tray and self.tray.isVisible():
                QTimer.singleShot(0, self.hide)  # off the taskbar; the tray icon brings it back

    def _write_companion(self) -> None:
        from . import companion

        companion.write(self.photos.settings, self.media)

    # ------------------------------------------------------------ closing
    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.media.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.media.window_state = bytes(self.saveState().toBase64()).decode()
        self._remember_widths()
        self._write_companion()
        self.watch_timer.stop()
        if getattr(self, "people", None) is not None:
            self.people.stop()  # the looking-through stops (it carries on next time)
        self.pop_outs.stop()
        self.photo_views.stop()  # (label views' looking-through, too)
        self.combine.stop()
        # Only reading (new videos, layouts, templates): don't wait for it to close (a template in OneDrive that
        # is still downloading kept 0.6.12 open, frozen, after its window was closed).
        for bg in (self.watch_bg, self.layouts.bg, self.templates_bg, self.templates.bg, self.album_copies.bg,
                   self.story.background, self.card_library.background):
            bg.pool.clear()
            bg.shutdown(300)
        for part in (self.books, self.movies, self.music, self.photos):
            part.close()  # each saves its own settings and stops its work
        try:
            self.media.save()
        except OSError:
            pass
        from . import backup, companion

        backup.back_up(companion.onedrive_folder())  # every part's settings, a copy in OneDrive (for a new PC)
        sync = getattr(self, "settings_sync", None)
        if sync is not None:
            sync.send()  # (settings_sync: this PC's settings for the other PCs)
        self.tray.hide()
        super().closeEvent(event)
