"""The top bars, laid out the same way in every section (the user's "Option A"):

    [section's own buttons] | Rename · Move to · Delete · Show in Explorer | Search [filters]
                                                        ... folder ▾ [view ▾] Refresh ⚙ ▾

Line icons (the user's "Option B", icons.py): a section's own actions are icon + word, the shared ones
(Rename, Move to, Delete, Show in Explorer, Refresh) icon only; menus are words with ▾. The folder button is a
folder icon + ▾: the whole path is on hover and at the top of its menu.

Photos and Music keep their own buttons, search boxes and shortcuts: they are only put in this order
(and a few are added). Movies & TV builds its bar this way itself.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractButton,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSlider,
    QToolBar,
    QToolButton,
    QWidget,
    QWidgetAction,
)

from . import icons

GEAR = "▾"  # after the settings icon
# The buttons every section shares: icons only (their names show on hover).
ICONS = {"Rename": "rename", "Move to": "move", "Delete": "delete", "Show in Explorer": "folder",
         "Refresh": "refresh"}


def label_as(item, name: str, icon: str | None = None, word: str | None = None) -> None:  # type: ignore[no-untyped-def]
    """A toolbar action/button: its line icon and word (word "" = icon only), keeping its menu text and a
    tooltip that names it. For an action only its icon text changes, so menus using the same action still
    show its full name."""
    shown = name if word is None else word
    tip = item.toolTip() or ""
    if not tip.casefold().startswith(name.casefold()):
        tip = f"{name}: {tip}" if tip and tip != item.text() else name
    if icon:
        icons.put(item, icon)
    if isinstance(item, QAction):
        item.setIconText(shown or name)
        item.setProperty("mm_icon_only", shown == "")
    else:
        item.setText(shown)
        if isinstance(item, QToolButton):
            item.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if shown == "" else
                                    Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    item.setToolTip(tip)


def shared_icons(rename, move, delete, explorer, refresh) -> None:  # type: ignore[no-untyped-def]
    for item, name in ((rename, "Rename"), (move, "Move to"), (delete, "Delete"), (explorer, "Show in Explorer"),
                       (refresh, "Refresh")):
        if item is not None:
            label_as(item, name, ICONS[name], "")


class FolderButton(QToolButton):
    """Folder icon ▾: the folder being shown (its whole path on hover and at the top of the menu); its menu
    opens, adds or shows folders."""

    def __init__(self, menu: QMenu, parent: QWidget | None = None):
        super().__init__(parent)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        icons.put(self, "folder")
        self.setText("▾")
        self.setMenu(menu)
        self.header = QWidgetAction(self)
        self.header_label = QLabel()
        self.header_label.setContentsMargins(10, 5, 10, 5)
        self.header_label.setStyleSheet("font-weight: bold;")
        self.header_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.header.setDefaultWidget(self.header_label)
        self.header_line = QAction(self)
        self.header_line.setSeparator(True)
        menu.aboutToShow.connect(self._put_header)  # after the menu's own filling (connected before this)
        self.path = ""
        self.set_path("")

    def set_path(self, path: str) -> None:
        self.path = path
        self.setToolTip(path or "Choose a folder")
        self.header_label.setText(path or "No folder")

    def _put_header(self) -> None:
        menu = self.menu()
        for a in (self.header, self.header_line):
            if a in menu.actions():
                menu.removeAction(a)
        first = menu.actions()[0] if menu.actions() else None
        menu.insertAction(first, self.header)
        menu.insertAction(first, self.header_line)


def menu_button(text: str, menu: QMenu, tip: str = "", icon: str | None = None) -> QToolButton:
    b = QToolButton()
    if icon:
        icons.put(b, icon)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    b.setText(text)
    b.setToolTip(tip)
    b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    b.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")
    b.setMenu(menu)
    return b


def spacer() -> QWidget:
    w = QWidget()
    w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    return w


# Qt's style draws a light line along a toolbar's top edge, which the panel titles beside it don't have.
FLAT_BAR = ("QToolBar { border: none; border-bottom: 1px solid #737476; spacing: 1px; }"
            # small icons, close together (the user's request)
            " QToolBar QToolButton { padding: 2px 3px; margin: 0px; }"
            # the dividers between groups (a stylesheet on the bar left them blank; the user's request)
            " QToolBar::separator { background: #737476; width: 1px; margin: 7px 6px; }")


def flatten(bar: QToolBar) -> None:
    """No line along the bar's top edge (it kept its bottom one), at the height it had before."""
    height = bar.sizeHint().height()
    bar.setStyleSheet(FLAT_BAR)
    bar.setMinimumHeight(height)


def rearrange(window: QMainWindow, bar: QToolBar, items: list) -> None:
    """Put bar's contents in this order. items: QAction (one of the bar's or a new one), QWidget (one of
    the bar's or a new one), or "|" for a separator. Anything of the bar's not listed is taken off it, its
    shortcut still working (it's added to the window)."""
    old = list(bar.actions())
    by_widget = {id(bar.widgetForAction(a)): a for a in old if bar.widgetForAction(a) is not None}
    widget_actions = {id(a) for a in by_widget.values()}
    for a in old:
        bar.removeAction(a)
    used = set()
    for item in items:
        if item == "|":
            bar.addSeparator()
        elif isinstance(item, QAction):
            bar.addAction(item)
            used.add(id(item))
        elif id(item) in by_widget:
            action = by_widget[id(item)]
            bar.addAction(action)
            used.add(id(action))
        else:
            bar.addWidget(item)
    for a in old:
        if id(a) not in used and not a.isSeparator() and id(a) not in widget_actions:
            window.addAction(a)  # keeps its shortcut
            SPARE.setdefault(id(bar), []).append(a)  # (Customize top bar can put it back: bar_custom)
    line_icons(bar)


SPARE: dict[int, list[QAction]] = {}  # a bar's actions rearrange took off it (by id(bar))


def line_icons(bar: QToolBar) -> None:
    """Icon + word for the bar's actions; icon only for those label_as made icon-only."""
    bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    bar.setIconSize(QSize(16, 16))
    for a in bar.actions():
        w = bar.widgetForAction(a)
        if a.property("mm_icon_only") and isinstance(w, QAbstractButton) and hasattr(w, "setToolButtonStyle"):
            w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
    flatten(bar)


def _all_actions(menu: QMenu) -> list[QAction]:
    out = []
    for a in menu.actions():
        out.append(a)
        if a.menu() is not None:
            out += _all_actions(a.menu())
    return out


def _find(actions: list[QAction], text: str) -> QAction | None:
    return next((a for a in actions if a.text() == text), None)


# ------------------------------------------------------------------ Music
def _music_columns(music, menu: QMenu) -> None:  # type: ignore[no-untyped-def]
    """⚙ › Columns in Music: a tick for each column of the list on screen (songs or albums)."""
    menu.clear()
    view = music.active()
    header, model = view.horizontalHeader(), view.model()
    for col in range(model.columnCount()):
        title = model.headerData(col, Qt.Orientation.Horizontal)
        if not title:
            continue
        action = menu.addAction(str(title))
        action.setCheckable(True)
        action.setChecked(not header.isSectionHidden(col))
        action.toggled.connect(lambda on, col=col, view=view: music._show_column(view, col, on))


def music_bar(music, shell) -> FolderButton:  # type: ignore[no-untyped-def]
    bar = next(b for b in music.findChildren(QToolBar) if b.objectName() == "main")
    acts = list(bar.actions()) + list(music.actions())
    explorer = _find(acts, "Show in Explorer")
    settings = _find(acts, "⚙ Settings")
    refresh = _find(acts, "⟳ Refresh")
    rename = music.rename_action
    rename.setText("Rename")

    music.media_settings = shell.media  # Move to remembers its last folder there
    move_menu = QMenu(music)
    move_menu.aboutToShow.connect(lambda: _fill_music_move(music, move_menu))
    move_btn = menu_button("Move to", move_menu, "Move the selected songs (and their lyrics files) to another folder")

    folder_menu = QMenu(music)
    folder_menu.addAction("Add a folder to the Folders list…", music.add_folder_view)
    folder_menu.addAction("Save the current search and Show filter…", music.save_search_view)
    folder_menu.addSeparator()
    folder_menu.addAction("Show this folder in Explorer", lambda: _explore(music.folder()))
    folder = FolderButton(folder_menu)
    hint, set_text = music.view_hint, music.view_hint.setText

    def follow(text: str) -> None:
        set_text(text)
        folder.set_path(music.folder() or "")

    hint.setText = follow
    folder.set_path(music.folder() or "")

    gear_menu = QMenu(music)
    if settings is not None:
        settings.setText("Settings…")
        gear_menu.addAction(settings)
    columns = gear_menu.addMenu("Columns")  # (Music's own right-click on the column titles, here too)
    columns.aboutToShow.connect(lambda: _music_columns(music, columns))
    from .song_notes_window import open_dialog

    gear_menu.addAction("Obsidian song notes…", lambda: open_dialog(shell))
    gear = menu_button(GEAR, gear_menu, "Settings", "settings")

    label_as(music.keep_action, "Keep", "keep")
    label_as(music.convert_action, "Convert", "convert")
    label_as(music.gain_action, "Measure volume", "gain", "Volume")
    trim_action = getattr(music, "trim_action", None)
    if trim_action is not None:
        label_as(trim_action, "Trim", "trim", "Trim")
    icons.search_box(music.search)
    shared_icons(rename, move_btn, music.delete_action, explorer, refresh)
    layout_set_text = music.layout_btn.setText
    music.layout_btn.setText = lambda text: layout_set_text(text.lstrip("▦☰ "))  # words only
    music.layout_btn.setText(music.layout_btn.text())
    music.layout_btn.setProperty("mm_name", "Layout")  # (its words change; bar_custom)

    music.search.setMaximumWidth(220)
    music.show_filter.setMaximumWidth(170)
    show_label = next((bar.widgetForAction(a) for a in bar.actions()
                       if isinstance(bar.widgetForAction(a), QLabel) and "Show" in bar.widgetForAction(a).text()),
                      None)
    # The user's order (0.7.110): Convert, Volume, Trim | Keep; the shared icons and the rest over on the right
    rearrange(music, bar, [
        music.convert_action, music.gain_action, *([trim_action] if trim_action else []), "|", music.keep_action,
        spacer(), rename, move_btn, music.delete_action, *([explorer] if explorer else []), "|",
        music.search, *([show_label] if show_label else []), music.show_filter,
        folder, music.layout_btn, *([refresh] if refresh else []), gear,
    ])
    return folder


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _fill_music_move(music, menu: QMenu) -> None:  # type: ignore[no-untyped-def]
    """The Folders list's folders, the last "moved to" folder at the top."""
    menu.clear()
    here = music.folder() or ""
    entries = []
    for d in music.view_defs():
        path = music.folder(d["key"]) if d.get("kind") != "search" else ""
        if path and not _same(path, here):
            entries.append((d["label"], path))
    media = getattr(music, "media_settings", None)
    last = getattr(media, "last_music_move", "") if media else ""
    if last and not _same(last, here) and os.path.isdir(last):
        label = next((lab for lab, p in entries if _same(p, last)), os.path.basename(os.path.normpath(last)) or last)
        entries = [(label, last), *[(lab, p) for lab, p in entries if not _same(p, last)]]
    for label, path in entries:
        menu.addAction(label, lambda p=path: move_music(music, p))
    if menu.actions():
        menu.addSeparator()
    menu.addAction("Choose a folder…", lambda: _choose_music_folder(music))


def _choose_music_folder(music) -> None:  # type: ignore[no-untyped-def]
    folder = QFileDialog.getExistingDirectory(music, "Move the songs to", music.folder() or "")
    if folder:
        move_music(music, folder)


def move_music(music, folder: str) -> None:  # type: ignore[no-untyped-def]
    """Move the selected songs (with their lyrics .txt) to folder, like Delete takes them out of the list."""
    from music_manager.core import fileops

    if music._busy:
        return
    paths = music.selected_paths()
    if not paths:
        return
    media = getattr(music, "media_settings", None)
    if media is not None:
        media.last_music_move = os.path.normpath(folder)
        media.save()
    music.editor.changed = {}
    playing = music.player.is_playing() and any(fileops.same_path(music.player.path, p) for p in paths)
    next_row = music._row_after(paths)
    if music._release(paths) is None and music.player.is_playing():
        playing = False

    def done(result, error) -> None:  # type: ignore[no-untyped-def]
        moved, failures = result or ({}, [])
        for p in moved:
            music.cache.forget(p)
        music.model.remove(list(moved))
        music._mark_others_stale()
        music._update_checkup()
        music._report("Moved", len(moved), failures, error)
        music._after_removal(next_row, playing)

    music.bg.run(lambda: fileops.move(paths, folder), done)


def _explore(path: str) -> None:
    if path and os.path.isdir(path) and os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]


# ------------------------------------------------------------------ Photos
def _is_video(path: str) -> bool:
    from photo_manager.core.media import kind

    return kind(path) == "video"


def photo_bar(photos) -> tuple[FolderButton, QLineEdit]:  # type: ignore[no-untyped-def]
    bar = next(b for b in photos.findChildren(QToolBar) if b.objectName() == "main-toolbar")
    acts = list(bar.actions())
    texts = {a.text(): a for a in acts}
    widgets = {a: bar.widgetForAction(a) for a in acts}

    def label(text: str):  # type: ignore[no-untyped-def]
        return next((w for w in widgets.values() if isinstance(w, QLabel) and w.text().strip() == text), None)

    slider = next((w for w in widgets.values() if isinstance(w, QSlider)), None)
    if slider is not None:
        slider.setFixedWidth(80)
    up, refresh = texts.get("⬆ Up"), texts.get("⟳")
    for old, new in (("Move to…", "Move to"), ("Convert…", "Convert")):
        if old in texts:
            texts[old].setText(new)
            texts[new] = texts[old]
    if refresh is not None:
        refresh.setText("⟳ Refresh")
    rename = QAction("Rename", photos)
    rename.setToolTip("Rename the selected file (F2). The Rename panel renames many at once.")
    rename.triggered.connect(photos.rename_current)

    # The menu row (Tools, View) goes: View ▾ and ⚙ ▾ hold its menus.
    menus = {a.text().replace("&", ""): a.menu() for a in photos.menuBar().actions() if a.menu() is not None}
    for m in menus.values():
        for a in _all_actions(m):
            photos.addAction(a)  # shortcuts keep working with the menu row hidden
    photos.menuBar().hide()
    gear = menu_button(GEAR, menus["Tools"], "Settings: view, Steam and video imports", "settings") \
        if "Tools" in menus else None
    if gear is not None and "View" in menus:  # View's choices live in ⚙ (the user's request), at the top
        tools = menus["Tools"]
        view = menus["View"]
        view.setTitle("View")
        first = tools.actions()[0] if tools.actions() else None
        tools.insertMenu(first, view)
        tools.insertSeparator(first)

    folder_menu = QMenu(photos)
    folder_menu.aboutToShow.connect(lambda: _fill_photo_folder_menu(photos, folder_menu, up))
    folder = FolderButton(folder_menu)
    photos.address.textChanged.connect(folder.set_path)
    folder.set_path(photos.address.text())

    from .photo_edit import can_edit, edit_selected

    edit = QAction("Edit", photos)
    edit.setShortcut(QKeySequence("Shift+E"))
    edit.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
    edit.setToolTip("Edit: colour balance, contrast, shadows and highlights (Shift+E)")
    edit.triggered.connect(lambda: edit_selected(photos))
    from .combine_mode import combinable

    combine = QAction("Combine", photos)  # 2–4 photos into one, in the order selected (the shell sets combine_photos)
    combine.setToolTip("Combine: put 2 to 4 selected photos together into one new photo, side by side, stacked or "
                       "in a grid, in the order you selected them")
    combine.triggered.connect(lambda: getattr(photos, "combine_photos", lambda: None)())
    photos.grid.selectionModel().selectionChanged.connect(
        lambda *_: combine.setEnabled(combinable(photos.grid.selected_paths())))
    combine.setEnabled(False)
    photos.combine_action = combine
    sheet = QAction("Print sheet", photos)  # print copies on 8.5 × 11 paper (the shell sets open_print_sheet)
    sheet.setShortcuts([QKeySequence("Ctrl+P"), QKeySequence("Shift+S")])
    sheet.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
    sheet.setToolTip("Print the basket's photos (* puts the selected ones in) and the selected print copies on "
                     "8.5 × 11 paper, laid out to waste the least (Ctrl+P)")
    photos.print_action = sheet  # (basket.py shows how many wait: "Print (5)")
    sheet.triggered.connect(lambda: getattr(photos, "open_print_sheet", lambda: None)())
    photos.extra_menu_items = lambda paths: [
        ("Edit…", lambda: edit_selected(photos), "Shift+E", len(paths) == 1 and can_edit(paths[0])),
        ("Combine…", lambda: getattr(photos, "combine_photos", lambda: None)(), "", combinable(paths)),
        ("Print sheet…", lambda: getattr(photos, "open_print_sheet", lambda: None)(), "Ctrl+P", bool(paths))] + (
        # one video: its OneDrive link as a 2 × 2 in QR print (the shell sets make_qr); not shown for photos
        [("QR code for print…", lambda: getattr(photos, "make_qr", lambda _p: None)(paths[0]), "", True)]
        if len(paths) == 1 and _is_video(paths[0]) else [])

    search = QLineEdit()
    search.setPlaceholderText("Search…")  # names and keywords (the user's wording, 0.7.105)
    search.setClearButtonEnabled(True)
    search.setMaximumWidth(170)
    search.setMinimumWidth(120)
    _add_photo_search(photos, search)
    photos.search_box = search  # (saved filters keep its words: photo_views)

    icons.search_box(search)
    shared_icons(rename, texts.get("Move to"), texts.get("Delete"), texts.get("Show in Explorer"), refresh)
    people = QAction("People", photos)  # face suggestions (the shell sets open_people and the count)
    people.setToolTip("People: photos that look like someone you tag, for you to say yes or no")
    people.triggered.connect(lambda: getattr(photos, "open_people", lambda: None)())
    photos.people_action = people
    steam = texts.get("Steam import…")
    if steam is not None:
        label_as(steam, "Steam import", "import", "Steam")  # its button, between Convert and Open (the user's request)
    for action, name, icon, word in ((texts.get("View"), "View", "view", None),
                                     (texts.get("Convert"), "Convert", "convert", None), (edit, "Edit", "edit", None),
                                     (combine, "Combine", "compare", None),
                                     (sheet, "Print sheet", "print", "Print"), (people, "People", "people", None),
                                     (texts.get("Open"), "Open", "open", None)):
        if action is not None:
            label_as(action, name, icon, word)
    qr = QAction("QR code for print", photos)  # also a button: no right-click needed (user)
    qr.setToolTip("QR code for print: the selected video's OneDrive link as a 2 × 2 in print (select one video)")
    label_as(qr, "QR code for print", "qr", "QR code")

    def one_video() -> str:
        paths = photos.grid.selected_paths()
        return paths[0] if len(paths) == 1 and _is_video(paths[0]) else ""

    qr.triggered.connect(lambda: one_video() and getattr(photos, "make_qr", lambda _p: None)(one_video()))
    photos.grid.selectionModel().selectionChanged.connect(lambda *_: qr.setEnabled(bool(one_video())))
    qr.setEnabled(False)
    photos.qr_action = qr
    # A card's (or its copy's) note in Obsidian (0.7.150; in every folder since 0.7.168, the user's requests)
    note = QAction("Open note in Obsidian", photos)
    note.setToolTip("Open the selected card's note (the .md file, not the picture) in Obsidian. Works on a card's "
                    "copies too, while their names still start with the card's")
    label_as(note, "Open note in Obsidian", "note", "Note")
    note.triggered.connect(lambda: getattr(photos, "open_card_note", lambda: None)())
    note.setEnabled(False)  # (CardLibrary: on while the selected picture has a note)
    photos.note_action = note
    fav = photos.fav_action  # ☆/★ → a line star, filled when this folder is in the Folders list
    label_as(fav, "Folders list", "star", "")

    def fav_icon() -> None:
        name = "star_on" if "★" in fav.text() else "star"
        if fav.property("mm_star") != name:
            fav.setProperty("mm_star", name)
            icons.put(fav, name)

    fav.changed.connect(fav_icon)
    fav.setProperty("mm_name", "Favourite")  # (☆/★; bar_custom)
    fav_icon()
    size, large = label("Size:"), None
    if size is not None and slider is not None:
        size.setToolTip("Thumbnail size")
        icons.put(size, "small", 12)
        large = QLabel()
        large.setToolTip("Thumbnail size")
        icons.put(large, "large", 16)
    # The user's order (0.7.110): View, Edit, Convert, Open (+ Note in Card library, 0.7.150) |
    # Combine, QR code, Steam | People | Print; the shared
    # icons and everything after them over on the right, up against the folder button
    items = [texts.get("View"), edit, texts.get("Convert"), texts.get("Open"), note, "|", combine, qr, steam, "|",
             people,
             "|", sheet, spacer(), rename, texts.get("Move to"), texts.get("Delete"), texts.get("Show in Explorer"),
             "|", search, label("Sort:"), photos.sort_combo,
             getattr(photos, "reverse_button", None), label("Group:"), photos.group_combo, photos.filter_btn,
             size, slider, large, folder, photos.fav_action, refresh, gear]
    rearrange(photos, bar, [i for i in items if i is not None])
    return folder, search


def _fill_photo_folder_menu(photos, menu: QMenu, up: QAction | None) -> None:  # type: ignore[no-untyped-def]
    menu.clear()
    folder = photos.model.folder or ""
    menu.addAction("Open a folder…", lambda: _open_photo_folder(photos))
    menu.addAction("Type a folder path…", lambda: _type_photo_folder(photos))
    if up is not None:
        menu.addAction(up)
    recent = [f for f in getattr(photos.settings, "recent_move_folders", []) if os.path.isdir(f)][:8]
    if recent:
        sub = menu.addMenu("Recent folders")
        for f in recent:
            sub.addAction(f, lambda f=f: photos.open_folder(f))
    if folder:
        menu.addSeparator()
        fav = photos.is_favorite(folder)
        menu.addAction("Remove from the Folders list" if fav else "Add to the Folders list",
                       lambda: photos.toggle_favorite(folder))
        if getattr(photos, "save_label_view", None) is not None:  # (photo_views)
            menu.addAction("Save a label as a Folders-list entry…", photos.save_label_view)
        menu.addAction("Show this folder in Explorer", lambda: _explore(folder))


def _open_photo_folder(photos) -> None:  # type: ignore[no-untyped-def]
    folder = QFileDialog.getExistingDirectory(photos, "Open a folder", photos.model.folder or "")
    if folder:
        photos.open_folder(os.path.normpath(folder))


def _type_photo_folder(photos) -> None:  # type: ignore[no-untyped-def]
    text, ok = QInputDialog.getText(photos, "Open a folder", "Folder path:", text=photos.model.folder or "")
    text = text.strip().strip('"')
    if not ok or not text:
        return
    if os.path.isdir(text):
        photos.open_folder(os.path.normpath(text))
    else:
        QMessageBox.information(photos, "Open a folder", f"Can't find the folder\n{text}")


def _add_photo_search(photos, search: QLineEdit) -> None:  # type: ignore[no-untyped-def]
    """Search by name and keyword (0.7.105), on top of Photo Manager's own filters: every word is in the name or in
    one of the keywords."""
    passes, active, apply = photos._passes_filter, photos._filter_active, photos.apply_filter

    def words() -> list[str]:
        return search.text().casefold().split()

    def passes_with_search(item) -> bool:  # type: ignore[no-untyped-def]
        name = item.name.casefold()
        more = getattr(photos, "search_text", None)  # (cards: their notes' values too, card_library)
        if more is not None:
            name += " " + more(item)
        keywords = [k.casefold() for k in (item.meta.keywords if item.meta else [])]
        view = getattr(photos, "view_passes", None)  # a label view (photo_views): only its label's photos
        plain = getattr(photos, "hide_labelled", None)  # the Project Life folder: no labelled photos (photo_views)
        return (all(w in name or any(w in k for k in keywords) for w in words()) and (view is None or view(item))
                and (plain is None or plain(item)) and (not active() or passes(item)))

    def apply_with_search() -> None:
        photos._filter_active = lambda: (active() or bool(words())
                                         or getattr(photos, "view_passes", None) is not None
                                         or getattr(photos, "hide_labelled", None) is not None)
        photos._passes_filter = passes_with_search
        try:
            apply()
        finally:
            photos._filter_active = active
        if not active():  # the Filter button counts only its own filters
            photos.filter_btn.setText("Filter")
            photos.filter_btn.setStyleSheet("")

    photos.apply_filter = apply_with_search
    search.textChanged.connect(lambda _t: apply_with_search())


def add_actions(menu: QMenu, entries: list[tuple[str, Callable]]) -> None:
    for text, slot in entries:
        menu.addAction(text, slot)
