"""One look for every side panel (0.7.116, the user's approved mock-ups "uniform" A–L): the cards Photos'
Details has (photo_manager's panels.Section, styled by its main_window STYLE), a Segmented switch (Details |
Layouts, Music's Standard / Extra / Other), and a panel class whose buttons look like Details' ones."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from photo_manager.ui.main_window import STYLE

INSET = 8   # a card's edges from its panel's (A)
GAP = 10    # between two cards (A)
# Photo Manager's styles, for a panel that isn't its Sidebar (its "Sidebar QPushButton" rules → "Cards …")
CARDS_STYLE = STYLE.replace("Sidebar ", "Cards ")
SEGMENT_STYLE = """
QFrame[segmented="true"] { background-color: palette(button); border: 1px solid palette(mid); border-radius: 4px; }
QFrame[segmented="true"] QPushButton { background: transparent; border: none; border-radius: 4px;
    padding: 4px 6px; min-height: 16px; min-width: 0px; }
QFrame[segmented="true"] QPushButton:hover { color: palette(highlight); }
QFrame[segmented="true"] QPushButton:checked { background-color: palette(highlight);
    color: palette(highlighted-text); }
"""


class Cards(QWidget):
    """A panel of cards (Music's Details, Layouts): its buttons styled like Photos' Details (CARDS_STYLE)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setStyleSheet(CARDS_STYLE)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(INSET, INSET, INSET, INSET)
        self.box.setSpacing(GAP)


class Card(QFrame):
    """A card like Details' (panels.Section): a bold title, a grey summary (or any widget) on the right, then
    its body. `title` may be empty: then the header line isn't shown."""

    def __init__(self, title: str = "", summary: QWidget | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)
        self.header = QLabel(title)
        self.header.setProperty("cardTitle", True)
        self.header.setTextFormat(Qt.TextFormat.RichText)
        self.header.setWordWrap(True)
        self.summary = summary if summary is not None else QLabel()
        if isinstance(self.summary, QLabel):
            self.summary.setProperty("hint", True)
            self.summary.setWordWrap(True)
            self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if summary is None:
                self.summary.setVisible(False)  # (shown once it has words: set_summary)
        self.top = QWidget()
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(self.header, 1, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.summary, 0)
        self.top.setVisible(bool(title))
        layout.addWidget(self.top)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(6)
        layout.addLayout(self.body)

    def set_title(self, title: str) -> None:
        self.header.setText(title)
        self.top.setVisible(bool(title))

    def set_summary(self, text: str) -> None:
        if isinstance(self.summary, QLabel):
            self.summary.setText(text)
            self.summary.setVisible(bool(text))

    def add(self, widget: QWidget | None = None, layout=None, stretch: int = 0) -> None:  # type: ignore[no-untyped-def]
        if widget is not None:
            self.body.addWidget(widget, stretch)
        if layout is not None:
            self.body.addLayout(layout, stretch)


class FollowShown(QObject):
    """A card shows only while one of the widgets in it does (the widget itself is shown or hidden by its own
    code, as before)."""

    def __init__(self, card: QWidget, widgets: list[QWidget]):
        super().__init__(card)
        self.card, self.widgets = card, widgets
        for w in widgets:
            w.installEventFilter(self)
        self.update()

    def update(self) -> None:
        self.card.setVisible(any(not w.isHidden() for w in self.widgets))

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent):
            self.update()
        return False


class Segmented(QFrame):
    """A switch of a few words, one lit (K/F: Details | Layouts, Standard / Extra / Other)."""

    changed = Signal(int)

    def __init__(self, items: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("segmented", True)
        self.setStyleSheet(SEGMENT_STYLE)
        row = QHBoxLayout(self)
        row.setContentsMargins(1, 1, 1, 1)
        row.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QPushButton] = []
        for i, text in enumerate(items):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.group.addButton(b, i)
            row.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setChecked(True)
        self.group.idClicked.connect(self.changed)

    def current(self) -> int:
        return self.group.checkedId()

    def set_current(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)

    def set_text(self, index: int, text: str) -> None:
        self.buttons[index].setText(text)
