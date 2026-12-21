"""Music's Details (0.7.116, the user's approved mock-up "uniform" E–H): Music's Tags panel renamed Details and
laid out in Photos' cards — Tags (Standard / Extra / Other as a switch at the card's top), Rating, Lyrics — with
Undo changes / Save at the bottom right; and the album art under Folders in a card of its own.

Nothing in Music's TagEditor changes how it works: its own widgets are moved into the cards."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import icons
from .cards import CARDS_STYLE, Card, Cards, Segmented

TABS = ["Standard", "Extra", "Other"]
ART_ICONS = (("art_file", "folder"), ("art_copy", "copy"), ("art_paste", "paste"), ("art_remove", "cancel"),
             ("art_save", "import"))


def _rating_words(value: int, mixed: bool) -> str:
    if mixed:
        return "mixed"
    return "" if not value else ("loved" if value == 5 else f"{value} star{'s' if value > 1 else ''}")


class MusicDetails:
    """Lays Music's editor (TagEditor) out in cards, inside its own panel."""

    def __init__(self, editor, dock) -> None:  # type: ignore[no-untyped-def]
        self.editor = editor
        dock.setWindowTitle("Details")  # (E: it was "Tags")
        outer = editor.layout()
        for label in editor.findChildren(QLabel):  # (its "Lyrics" line: the card's title says it now)
            if label.text() == "Lyrics" and label.parent() is editor:
                label.hide()
                outer.removeWidget(label)
                label.deleteLater()
        self.panel = Cards()
        box = self.panel.box
        top = QVBoxLayout()
        top.setContentsMargins(2, 0, 2, 0)
        top.setSpacing(4)
        # No song name line at the top (the user's request, 0.7.122): kept, out of sight, for Music's own code
        editor.heading.setParent(self.panel)
        editor.heading.hide()
        editor.heading.setVisible = lambda _on: None  # type: ignore[method-assign]
        editor.heading.show = lambda: None  # type: ignore[method-assign]
        top.addWidget(editor.problem)
        top.addWidget(editor.repair_btn)
        box.addLayout(top)

        # Tags: the three pages under a switch (F); Qt's tab bar is kept (hidden) so Music's own code works as before
        tabs: QTabWidget = editor.tag_tabs
        self.tags = Card("Tags")
        self.switch = Segmented(TABS)
        self.switch.changed.connect(tabs.setCurrentIndex)
        tabs.currentChanged.connect(self.switch.set_current)
        tabs.tabBar().hide()
        tabs.setDocumentMode(True)
        tabs.setStyleSheet("QTabWidget::pane { border: none; }")
        tabs._extra = lambda: 0  # (TabPages: as tall as the open page; there's no tab bar to add)
        set_tab_text = tabs.setTabText

        def tab_text(index: int, text: str) -> None:  # ("Other (3)"): on the switch too
            set_tab_text(index, text)
            self.switch.set_text(index, text)

        tabs.setTabText = tab_text
        for i in range(tabs.count()):
            self.switch.set_text(i, tabs.tabText(i))
        for i in range(tabs.count()):
            page = tabs.widget(i)
            if page.layout() is not None:
                page.layout().setContentsMargins(0, 4, 0, 0)
        self.tags.add(self.switch)
        self.tags.add(tabs)
        box.addWidget(self.tags)

        # Rating: its own card (it was the Standard page's last rows)
        rating = editor.rating
        form = rating.parentWidget().layout()
        row, _role = form.getWidgetPosition(rating)
        if row >= 0:
            form.takeRow(row)  # (the stars: kept, put in the card below)
            label = form.itemAt(row - 1, form.ItemRole.SpanningRole) if row > 0 else None
            if label is not None and isinstance(label.widget(), QLabel) and label.widget().text() == "Rating":
                form.removeRow(row - 1)
        self.rating = Card("Rating")
        self.rating.add(rating)
        box.addWidget(self.rating)
        set_value = rating.set_value

        def rated(value: int, mixed: bool = False) -> None:
            set_value(value, mixed)
            self.rating.set_summary(_rating_words(value, mixed))

        rating.set_value = rated
        rating.changed.connect(lambda v: self.rating.set_summary(_rating_words(v, False)))
        self.rating.set_summary(_rating_words(rating.value, rating.mixed))

        # Lyrics: Look up online / Find lyrics as plain grey buttons (G), then the lyrics
        self.lyrics = Card("Lyrics")
        self.lyrics.set_summary("in the file + .txt")
        self.lyrics.setToolTip("Saved in the file and as a .txt next to it")
        lookups = QHBoxLayout()
        lookups.setSpacing(6)
        for b in (editor.lookup_btn, editor.find_lyrics_btn):
            b.setText(b.text().replace("🔎", "").strip())
            lookups.addWidget(b)
        lookups.addStretch(1)
        self.lyrics.add(layout=lookups)
        self.lyrics.add(editor.lyrics, stretch=1)
        box.addWidget(self.lyrics, 1)

        # The foot: what's going on, Undo changes (grey) and Save (blue), bottom right (G)
        foot = QHBoxLayout()
        foot.setContentsMargins(10, 4, 8, 8)
        foot.addWidget(editor.status, 1)
        foot.addWidget(editor.revert_btn)
        editor.save_btn.setText("Save")
        editor.save_btn.setToolTip("Save the changes into the file (Ctrl+S)")
        editor.save_btn.setProperty("primary", True)
        foot.addWidget(editor.save_btn)
        foot_box = QWidget()
        foot_box.setObjectName("detailsFoot")
        foot_box.setStyleSheet(CARDS_STYLE)
        foot_box.setLayout(foot)
        while outer.count():  # (what's left of the old layout: emptied boxes)
            item = outer.takeAt(0)
            if item.layout() is not None:
                item.layout().setParent(None)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.panel, 1)
        outer.addWidget(foot_box)
        scroll = dock.widget()
        if isinstance(scroll, QScrollArea):
            scroll.setMinimumWidth(260)


def art_card(editor, now_card) -> Card:  # type: ignore[no-untyped-def]
    """H: the album art and its buttons under Folders, in a card; line icons in the same grey buttons."""
    card = Card("Album art")
    now_card.box.setContentsMargins(0, 0, 0, 0)
    card.add(now_card)  # (its art_slot holds the editor's art_panel: the picture and its buttons)
    _fit_cover(editor.cover)
    for name, icon in ART_ICONS:
        button: QToolButton = getattr(editor, name)
        button.setText("")
        icons.put(button, icon, 15)
    return card


class _Square(QObject):
    """The cover stays square and as wide as the card (up to Music's 200 px), so it never holds Folders wider
    than in the other sections (D)."""

    def __init__(self, cover: QLabel):
        super().__init__(cover)
        self.cover = cover
        self.picture = QPixmap()
        self.set_pixmap = cover.setPixmap
        cover.setPixmap = self.put  # type: ignore[method-assign]
        cover.installEventFilter(self)

    def put(self, picture: QPixmap) -> None:
        self.picture = QPixmap(picture)
        self.show()

    def show(self) -> None:
        side = min(self.cover.width(), self.cover.height())
        pic = self.picture
        if not pic.isNull() and side > 0 and max(pic.width(), pic.height()) > side:
            pic = pic.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.set_pixmap(pic)

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            w = self.cover.width()
            if self.cover.height() != w:
                self.cover.setFixedHeight(w)
            self.show()
        return False


def _fit_cover(cover: QLabel) -> None:
    size = cover.maximumWidth()  # (Music's COVER_SIZE)
    cover.setMinimumSize(120, 120)
    cover.setMaximumSize(size, size)
    cover.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    cover._square = _Square(cover)
