"""Customize top bar (0.7.153, the user's approved mock-up): each part's bar (Photos, Music, Movies & TV, Books) can be
set up its own way: what's on it, in what order, separators and spaces, and each item as icon and text, icon only or
text only (a plain action's text can be changed too). ⚙ › Customize top bar…, or right-click the bar.

Kept in media.top_bars[part] = a list of "|" (separator), "~" (space: pushes the rest right) and
{"id", "style", "text"} (id = the item's name, `name_of`). The bar as the app lays it out (bars.py) is "the usual":
Reset goes back to it. An item off the bar keeps its keyboard shortcut. Settings (⚙) can't be taken off.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

SEP, SPACE = "|", "~"
STYLES = {"both": "Icon and text", "icon": "Icon only", "text": "Text only"}
SHORT = {"both": "icon + text", "icon": "icon", "text": "text"}
TOOL_STYLE = {"both": Qt.ToolButtonStyle.ToolButtonTextBesideIcon, "icon": Qt.ToolButtonStyle.ToolButtonIconOnly,
              "text": Qt.ToolButtonStyle.ToolButtonTextOnly}
KEEP = "Settings"  # (can be moved, never taken off: the way back in here)
TITLE = "Customize top bar…"


def _is_space(w: QWidget | None) -> bool:
    return w is not None and type(w) is QWidget and w.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding


class Item:
    """One thing that can be on a bar: an action (with its button) or a widget, its name and how it looked."""

    def __init__(self, name: str, action: QAction, bar: QToolBar) -> None:
        self.name = name
        self.action = action
        w = bar.widgetForAction(action)
        self.widget_item = isinstance(action, QWidgetAction)
        self.text = action.iconText() if not self.widget_item else ""
        self.style = "both"
        if isinstance(w, QToolButton):
            self.style = {Qt.ToolButtonStyle.ToolButtonIconOnly: "icon",
                          Qt.ToolButtonStyle.ToolButtonTextOnly: "text"}.get(w.toolButtonStyle(), "both")
        elif not self.widget_item and action.property("mm_icon_only"):
            self.style = "icon"
        self.button_like = not self.widget_item or isinstance(w, QToolButton)

    @property
    def icon(self):  # type: ignore[no-untyped-def]
        w = self.action.defaultWidget() if self.widget_item else None
        return w.icon() if isinstance(w, QToolButton) else self.action.icon()


def _words(text: str) -> str:
    """A name from a button's text: no & and no symbols in front ("⟳ Refresh" → "Refresh"; "☆" → "")."""
    text = (text or "").replace("&", "").replace("▾", "").strip()
    while text and not text[0].isalnum():
        text = text[1:].lstrip()
    return text


def name_of(action: QAction, bar: QToolBar, before: str = "") -> str:
    """A bar item's name (what the dialog shows, and its id in the settings)."""
    from .bars import GEAR, FolderButton

    named = action.property("mm_name") or (action.defaultWidget().property("mm_name")
                                           if isinstance(action, QWidgetAction) else None)
    if named:  # (a button whose words change: its name is set where it's made)
        return str(named)
    if not isinstance(action, QWidgetAction):
        return _words(action.text() or action.iconText()) or _words(action.toolTip().split(":")[0]) or "Button"
    w = action.defaultWidget()
    if isinstance(w, FolderButton):
        return "Folder"
    if isinstance(w, QToolButton):
        if w.text() == GEAR:
            return KEEP
        return _words(w.text()) or _words(w.toolTip().split(":")[0]) or "Button"
    if isinstance(w, QLineEdit):
        return "Search box"
    if isinstance(w, QComboBox):
        return f"{before} box" if before else (w.toolTip() or "Box")
    if isinstance(w, QSlider):
        return "Size slider"
    if isinstance(w, QLabel):
        text = w.text().strip().rstrip(":")
        return f"{text} (words)" if text else (w.toolTip() or "Picture")
    return type(w).__name__


def read_bar(bar: QToolBar, extra: list[QAction] | None = None) -> tuple[list, dict[str, Item]]:
    """The bar as it is now: its layout (as kept in the settings) and every item by name (+ extra ones off it)."""
    layout: list = []
    items: dict[str, Item] = {}
    before = ""

    def add(action: QAction) -> str:
        nonlocal before
        name = name_of(action, bar, before)
        base, n = name, 2
        while name in items:
            name, n = f"{base} ({n})", n + 1
        items[name] = Item(name, action, bar)
        w = action.defaultWidget() if isinstance(action, QWidgetAction) else None
        before = w.text().strip().rstrip(":") if isinstance(w, QLabel) else ""
        return name

    for a in bar.actions():
        if a.isSeparator():
            layout.append(SEP)
        elif isinstance(a, QWidgetAction) and _is_space(a.defaultWidget()):
            layout.append(SPACE)
        else:
            name = add(a)
            layout.append({"id": name, "style": items[name].style, "text": items[name].text})
    for a in extra or []:
        if a not in [i.action for i in items.values()] and (a.text() or a.iconText()):
            add(a)
    return layout, items


def apply(window, bar: QToolBar, items: dict[str, Item], layout: list) -> None:  # type: ignore[no-untyped-def]
    """Lay the bar out so (unknown names left out; Settings put back at the end if missing)."""
    from .bars import spacer

    names = [e["id"] for e in layout if isinstance(e, dict)]
    if KEEP in items and KEEP not in names:
        layout = [*layout, {"id": KEEP, "style": items[KEEP].style, "text": ""}]
    for a in list(bar.actions()):
        bar.removeAction(a)
        if isinstance(a, QWidgetAction) and _is_space(a.defaultWidget()):
            a.deleteLater()
    used = set()
    for e in layout:
        if e == SEP:
            bar.addSeparator()
        elif e == SPACE:
            bar.addWidget(spacer())
        elif isinstance(e, dict) and e.get("id") in items and e["id"] not in used:
            item = items[e["id"]]
            used.add(e["id"])
            bar.addAction(item.action)
            style = e.get("style") or item.style
            if not item.widget_item:
                item.action.setIconText(e.get("text") or item.text)
            w = bar.widgetForAction(item.action)
            if isinstance(w, QToolButton) and style in TOOL_STYLE:
                w.setToolButtonStyle(TOOL_STYLE[style])
                w.show()
            elif w is not None:
                w.show()
    for name, item in items.items():
        if name not in used and not item.widget_item:
            window.addAction(item.action)  # off the bar: its shortcut still works


class BarSetup:
    """One part's bar: the usual layout (as bars.py made it), the items it can hold, the kept one applied."""

    def __init__(self, part: str, title: str, window, bar: QToolBar, media, extra=None) -> None:  # type: ignore[no-untyped-def]
        self.part, self.title, self.window, self.bar, self.media = part, title, window, bar, media
        self.usual, self.items = read_bar(bar, extra)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self._right_click)
        if self.kept():
            apply(window, bar, self.items, self.kept())

    def kept(self) -> list:
        kept = (getattr(self.media, "top_bars", None) or {}).get(self.part)
        return kept if isinstance(kept, list) else []

    def current(self) -> list:
        return self.kept() or self.usual

    def save(self, layout: list | None) -> None:
        bars = self.media.top_bars
        if layout is None or layout == self.usual:
            bars.pop(self.part, None)
        else:
            bars[self.part] = layout
        apply(self.window, self.bar, self.items, self.current())

    def customize(self) -> None:
        CustomizeDialog(self).exec()

    def add_to_menu(self, menu: QMenu) -> None:
        if not any(a.text() == TITLE for a in menu.actions()):
            menu.addSeparator()
            menu.addAction(TITLE, self.customize)

    def _right_click(self, pos) -> None:  # type: ignore[no-untyped-def]
        menu = QMenu(self.bar)
        menu.addAction(TITLE, self.customize)
        menu.exec(self.bar.mapToGlobal(pos))


# ------------------------------------------------------------------ the dialog
ROLE = Qt.ItemDataRole.UserRole


class _List(QListWidget):
    def __init__(self, dialog: CustomizeDialog) -> None:
        super().__init__()
        self.dialog = dialog
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setIconSize(QSize(18, 18))
        self.model().rowsInserted.connect(self._moved)
        self.model().rowsRemoved.connect(self._moved)

    def _moved(self, *_args) -> None:  # (a method, not a lambda: let go of with the list)
        self.dialog.soon()


class CustomizeDialog(QDialog):
    def __init__(self, setup: BarSetup) -> None:
        super().__init__(setup.window)
        self.setup = setup
        self.before = list(setup.current())
        self.setWindowTitle(f"Customize top bar — {setup.title}")
        self.resize(980, 620)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Preview (changes show here at once):"))
        self.preview = QLabel()
        self.preview.setMinimumHeight(36)
        self.preview.setStyleSheet("QLabel { border: 1px solid #3a3b40; border-radius: 6px; padding: 2px; }")
        v.addWidget(self.preview)
        row = QHBoxLayout()
        v.addLayout(row, 1)
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Not on the bar</b>"))
        self.off = _List(self)
        left.addWidget(self.off)
        row.addLayout(left, 1)
        mid = QVBoxLayout()
        mid.addStretch()
        add, take = QPushButton("Add  →"), QPushButton("←  Take off")
        add.clicked.connect(self._add)
        take.clicked.connect(self._take)
        mid.addWidget(add)
        mid.addWidget(take)
        mid.addStretch()
        row.addLayout(mid)
        right = QVBoxLayout()
        right.addWidget(QLabel("<b>On the bar, in order (drag to move)</b>"))
        self.on = _List(self)
        right.addWidget(self.on)
        row.addLayout(right, 1)
        side = QVBoxLayout()
        self.side_title = QLabel("")
        side.addWidget(self.side_title)
        self.styles = QButtonGroup(self)
        self.radios: dict[str, QRadioButton] = {}
        for key, title in STYLES.items():
            r = QRadioButton(title)
            self.radios[key] = r
            self.styles.addButton(r)
            r.toggled.connect(lambda on, k=key: on and self._set("style", k))
            side.addWidget(r)
        side.addSpacing(10)
        self.text_label = QLabel("Text:")
        side.addWidget(self.text_label)
        self.text = QLineEdit()
        self.text.textEdited.connect(lambda t: self._set("text", t))
        side.addWidget(self.text)
        note = QLabel("Its keyboard shortcut stays whatever you do here, even off the bar.")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        side.addWidget(note)
        side.addStretch()
        box = QWidget()
        box.setLayout(side)
        box.setFixedWidth(220)
        row.addWidget(box)
        foot = QHBoxLayout()
        reset = QPushButton("Reset to the usual bar")
        reset.clicked.connect(self._reset)
        foot.addWidget(reset)
        foot.addStretch()
        cancel, save = QPushButton("Cancel"), QPushButton("Save")
        save.setProperty("primary", True)
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.accept)
        foot.addWidget(cancel)
        foot.addWidget(save)
        v.addLayout(foot)
        hint = QLabel("Drag items in either list, or between them. Separators and Space can be added as often as you "
                      "like. Settings can be moved but not taken off.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(placeholder-text);")
        v.addWidget(hint)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._changed)
        self.on.currentItemChanged.connect(lambda *_: self._show_side())
        self._fill(self.before)

    # ---------------------------------------------------------------- the lists
    def _row(self, entry) -> QListWidgetItem:  # type: ignore[no-untyped-def]
        items = self.setup.items
        if entry == SEP:
            it = QListWidgetItem("──────  Separator  ──────")
        elif entry == SPACE:
            it = QListWidgetItem("⇿  Space (pushes the rest right)")
        else:
            item = items[entry["id"]]
            it = QListWidgetItem(item.icon, entry["id"])
        it.setData(ROLE, json.dumps(entry))
        self._label(it)
        return it

    def _label(self, it: QListWidgetItem) -> None:
        entry = json.loads(it.data(ROLE))
        if isinstance(entry, dict):
            item = self.setup.items[entry["id"]]
            words = entry.get("text") or item.text
            shown = entry["id"] if not words or words == entry["id"] else f"{entry['id']}  “{words}”"
            it.setText(f"{shown}    · {SHORT[entry.get('style') or item.style]}" if item.button_like else shown)

    def _fill(self, layout: list) -> None:
        self.filling = True  # (no soon() for each row put in)
        for lw in (self.on, self.off):
            lw.clear()
        names = set()
        for e in layout:
            if isinstance(e, dict) and e.get("id") in self.setup.items:
                names.add(e["id"])
                self.on.addItem(self._row(e))
            elif e in (SEP, SPACE):
                self.on.addItem(self._row(e))
        for name, item in self.setup.items.items():
            if name not in names:
                self.off.addItem(self._row({"id": name, "style": item.style, "text": item.text}))
        self.off.addItem(self._row(SEP))
        self.off.addItem(self._row(SPACE))
        self.filling = False
        self._changed()

    def layout_now(self) -> list:
        return [json.loads(self.on.item(i).data(ROLE)) for i in range(self.on.count())]

    def soon(self) -> None:
        if not getattr(self, "filling", False):
            self._timer.start()

    def _changed(self) -> None:
        """After any change: the "Not on the bar" list keeps one Separator and one Space at its end; Settings stays on
        the bar; the bar shows it at once."""
        off = [json.loads(self.off.item(i).data(ROLE)) for i in range(self.off.count())]
        layout = self.layout_now()
        if any(e in (SEP, SPACE) for e in off[:-2]) or off[-2:] != [SEP, SPACE] or \
                any(isinstance(e, dict) and e["id"] == KEEP for e in off):
            keep = [e for e in off if isinstance(e, dict) and e["id"] == KEEP]
            if keep:
                layout.append(keep[0])
            self._fill(layout)
            return
        apply(self.setup.window, self.setup.bar, self.setup.items, layout)
        self._show_preview()
        self._show_side()

    def _show_preview(self) -> None:
        """The bar as it is now (smaller if it's wider than the window)."""
        from PySide6.QtCore import Qt as _Qt

        picture = self.setup.bar.grab()
        room = max(200, self.width() - 40)
        if picture.width() / max(1.0, picture.devicePixelRatio()) > room:
            picture = picture.scaledToWidth(int(room * picture.devicePixelRatio()),
                                            _Qt.TransformationMode.SmoothTransformation)
        self.preview.setPixmap(picture)

    def _add(self) -> None:
        it = self.off.currentItem()
        if it is None:
            return
        entry = json.loads(it.data(ROLE))
        if entry not in (SEP, SPACE):
            self.off.takeItem(self.off.row(it))
        row = self.on.currentRow() + 1 if self.on.currentRow() >= 0 else self.on.count()
        self.on.insertItem(row, self._row(entry))
        self.on.setCurrentRow(row)

    def _take(self) -> None:
        it = self.on.currentItem()
        if it is None:
            return
        entry = json.loads(it.data(ROLE))
        if isinstance(entry, dict) and entry["id"] == KEEP:
            return
        self.on.takeItem(self.on.row(it))
        if isinstance(entry, dict):
            self.off.insertItem(max(0, self.off.count() - 2), self._row(entry))

    # ---------------------------------------------------------------- one item's look
    def _show_side(self) -> None:
        it = self.on.currentItem()
        entry = json.loads(it.data(ROLE)) if it is not None else None
        item = self.setup.items.get(entry["id"]) if isinstance(entry, dict) else None
        for r in self.radios.values():
            r.blockSignals(True)
        if item is None:
            self.side_title.setText("Pick something on the bar")
        else:
            self.side_title.setText(f"<b>{entry['id']}</b> shows as")
            self.radios[entry.get("style") or item.style].setChecked(True)
            if self.text.text() != (entry.get("text") or item.text):
                self.text.setText(entry.get("text") or item.text)
        for r in self.radios.values():
            r.setEnabled(item is not None and item.button_like)
            r.blockSignals(False)
        plain = item is not None and not item.widget_item
        self.text.setEnabled(plain)
        self.text_label.setEnabled(plain)

    def _set(self, key: str, value: str) -> None:
        it = self.on.currentItem()
        if it is None:
            return
        entry = json.loads(it.data(ROLE))
        if not isinstance(entry, dict):
            return
        entry[key] = value
        it.setData(ROLE, json.dumps(entry))
        self._label(it)
        apply(self.setup.window, self.setup.bar, self.setup.items, self.layout_now())
        self._show_preview()

    # ---------------------------------------------------------------- the end
    def _reset(self) -> None:
        self._fill(self.setup.usual)

    def done(self, result: int) -> None:  # noqa: D401
        """Let go of the lists' signals and the timer before the dialog goes (it crashed Qt later otherwise)."""
        self._timer.stop()
        self.filling = True
        for lw in (self.on, self.off):
            for signal in (lw.model().rowsInserted, lw.model().rowsRemoved):
                try:
                    signal.disconnect(lw._moved)
                except (RuntimeError, TypeError):
                    pass
        super().done(result)

    def accept(self) -> None:
        self.setup.save(self.layout_now())
        super().accept()

    def reject(self) -> None:
        apply(self.setup.window, self.setup.bar, self.setup.items, self.before)
        super().reject()
