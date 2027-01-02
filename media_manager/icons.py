"""The line icons (the phone app's drawings: thin strokes, round ends), used on every section's top bar, in
right-click menus and in Edit (the user's approved mock-up, "Option B"). Drawn in the theme's text colour, and
drawn again when the theme changes.

    icons.put(item, "delete")   # an action, button or label gets the icon (and keeps it through theme changes)
    icons.Watcher(app)           # theme changes + right-click menus get icons by their item's name
"""

from __future__ import annotations

import re
import weakref

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QMenu

PATHS: dict[str, list[str]] = {
    "view": ["M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z", "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0"],
    "convert": ["M4 8h13M14 4l4 4-4 4M20 16H7M10 12l-4 4 4 4"],
    "edit": ["M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4"],
    "print": ["M7 9V3h10v6M6 17H4v-7h16v7h-2M7 14h10v7H7z"],
    "import": ["M12 4v11M7 10l5 5 5-5M5 20h14"],
    "people": ["M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0", "M4 21a8 8 0 0 1 16 0"],
    "open": ["M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"],
    "rename": ["M4 20h4L19 9l-4-4L4 16z"],
    "note": ["M6 3h9l4 4v14H6z", "M15 3v4h4", "M9 12h7M9 16h7"],
    "move": ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", "M8 13h8M13 10l3 3-3 3"],
    "delete": ["M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"],
    "folder": ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
    "refresh": ["M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"],
    "settings": ["M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
                 "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1 .1a2 2 0 1 1 -2.8 2.8l-.1 -.1a1.7 1.7 0 0 0 -1.8 -.3a1.7 1.7 0 0 0"
                 " -1 1.5V21a2 2 0 1 1 -4 0v-.1a1.7 1.7 0 0 0 -1.1 -1.5a1.7 1.7 0 0 0 -1.8 .3l-.1 .1a2 2 0 1 1 -2.8"
                 " -2.8l.1 -.1a1.7 1.7 0 0 0 .3 -1.8a1.7 1.7 0 0 0 -1.5 -1H3a2 2 0 1 1 0 -4h.1a1.7 1.7 0 0 0 1.5"
                 " -1.1a1.7 1.7 0 0 0 -.3 -1.8l-.1 -.1a2 2 0 1 1 2.8 -2.8l.1 .1a1.7 1.7 0 0 0 1.8 .3H9a1.7 1.7 0 0 0 1"
                 " -1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5a1.7 1.7 0 0 0 1.8 -.3l.1 -.1a2 2 0 1 1 2.8 2.8l-.1 .1"
                 "a1.7 1.7 0 0 0 -.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0 -1.5 1z"],
    "search": ["M4 11a7 7 0 1 0 14 0a7 7 0 1 0 -14 0", "M20 20l-4-4"],
    "star_on": ["M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"],
    "star": ["M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"],
    "play": ["M7 4l13 8-13 8z"],
    "keep": ["M5 12l5 5 9-10"],
    "gain": ["M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"],
    "plex": ["M4 6h10M9 6v13M15 12h5M17.5 12v7"],
    "crop": ["M6 2v14a2 2 0 0 0 2 2h14M18 22V8a2 2 0 0 0-2-2H2"],
    "rotate": ["M21 12a9 9 0 1 1-3-6.7M21 3v6h-6"],
    "flip": ["M12 3v18M8 7l-5 5 5 5V7zM16 7l5 5-5 5V7z"],
    "compare": ["M3 6h8v12H3zM13 6h8v12h-8z"],
    "trim": ["M3 6a3 3 0 1 0 6 0a3 3 0 1 0 -6 0", "M3 18a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
             "M8.1 8.1L20 20M8.1 15.9L20 4"],
    "qr": ["M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2"],
    "tag": ["M3 12V4h8l9 9-8 8z", "M7 8a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"],
    "image": ["M4 5h16v14H4z", "M4 16l5-5 4 4 3-3 4 4", "M14.5 9a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0 -3 0"],
    "pick": ["M15 4l5 5-2 2-5-5zM13 6l-8 8v5h5l8-8"],
    "fill": ["M5 11l6-6 8 8-6 6a2 2 0 0 1-2.8 0L5 13.8a2 2 0 0 1 0-2.8z", "M5 12h14",
             "M20.5 16s1.5 2 1.5 3a1.5 1.5 0 0 1-3 0c0-1 1.5-3 1.5-3z"],
    "sort": ["M7 20V4", "M3 8l4-4 4 4", "M17 4v16", "M13 16l4 4 4-4"],  # (Photos' reverse-the-sort button)
    "blur": ["M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0", "M5 5h.01", "M12 4h.01", "M19 5h.01", "M4 12h.01",
             "M20 12h.01", "M5 19h.01", "M12 20h.01", "M19 19h.01"],  # (Edit's Blur background: sharp in a haze)
    "eraser": ["M20 20H9l-5-5a1.5 1.5 0 0 1 0-2.1L13 4a1.5 1.5 0 0 1 2.1 0l5 5a1.5 1.5 0 0 1 0 2.1L12 20",
               "M8.5 9.5l6 6"],
    "up": ["M12 19V5M6 11l6-6 6 6"],
    "repair": ["M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3"
               "l6.9-6.9a6 6 0 0 1 7.9-7.9z"],
    # Edit's rows (the user's approved mock-up, 0.7.84): the flips show which way (solid = where it is now)
    "flip_h": ["M12 3v18", "M9 7l-6 5 6 5z", "M15 7l6 5-6 5z"],
    "flip_v": ["M3 12h18", "M7 9l5-6 5 6z", "M7 15l5 6 5-6z"],
    "text": ["M5 6V4h14v2", "M12 4v16", "M9 20h6"],
    "undo": ["M4 4v6h6", "M4.5 10A8 8 0 1 1 6 17"],
    "cancel": ["M6 6l12 12M18 6L6 18"],
    "copy": ["M9 9h10v11H9z", "M5 15V5a1 1 0 0 1 1-1h9"],
    "paste": ["M9 4h6v3H9z", "M9 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-3"],
    "save_on": ["M5 4h11l3 3v13H5z", "M8 4v5h7V4", "M12 13l3 3-3 3", "M8 16h7"],
    "save_close": ["M5 4h11l3 3v13H5z", "M8 4v5h7V4", "M8.5 15l2.5 2.5 4.5-5"],
    "small": ["M8 8h3v3H8zM13 8h3v3h-3zM8 13h3v3H8zM13 13h3v3h-3z"],
    "large": ["M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"],
    "list": ["M9 6h11M9 12h11M9 18h11", "M4 6h1M4 12h1M4 18h1"],
    "posters": ["M4 4h7v16H4zM13 4h7v16h-7z"],
}

FILLED = {"star_on"}  # (this folder is in the Folders list)
FILLED_PARTS = {"flip_h": {1}, "flip_v": {1}}  # only these paths of the icon filled

# Right-click menu items that get an icon, by their name (without "…", a leading emoji or a "(shortcut)").
MENU_ICONS = {
    "view": "view", "edit": "edit", "print sheet": "print", "qr code for print": "qr", "steam import": "import",
    "rename": "rename", "move to": "move", "delete": "delete", "show in explorer": "folder",
    "open": "open", "open in default app": "open", "play": "play", "keep": "keep", "convert": "convert",
    "convert to mp3": "convert", "rename from tags": "tag", "trim": "trim", "measure volume": "gain",
    "look up online": "search", "find lyrics": "search", "rename for plex": "plex", "refresh": "refresh",
    "pop out": "open", "show this folder in explorer": "folder", "people": "people",
    "up": "up", "repair file": "repair", "combine": "compare",
}
_LEADING = re.compile(r"^[^\w(]+\s+")  # "🗑 Delete", "▶ Play", "✔ Keep (K)"
_SHORTCUT = re.compile(r"\s+\(((?:Ctrl|Shift|Alt|F\d|Del|Enter|[A-Z])[^)]*)\)$")  # "Rename… (F2)"


def colour() -> str:
    app = QGuiApplication.instance()
    if app is None:
        return "#d8dadd"
    return QGuiApplication.palette().color(QPalette.ColorRole.WindowText).name()


def icon(name: str, size: int = 16, tint: str | None = None) -> QIcon:
    """The line icon called name, in the theme's text colour or tint (sharp at 100–200 % scaling)."""
    c = tint or colour()
    filled = FILLED_PARTS.get(name, set())
    paths = "".join(f'<path d="{d}"' + (f' fill="{c}"' if i in filled else "") + "/>"
                    for i, d in enumerate(PATHS[name]))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{f}" stroke="{c}" '
           'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{p}</svg>').format(
        c=c, f=c if name in FILLED else "none", p=paths)
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    out = QIcon()
    for scale in (1, 2):
        pixmap = QPixmap(size * scale, size * scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        out.addPixmap(pixmap)
    return out


_GIVEN: list[tuple[weakref.ref, str, int, str | None]] = []


def put(item, name: str, size: int = 16, tint: str | None = None) -> None:  # type: ignore[no-untyped-def]
    """Give an action, button or label its icon (tint: a fixed colour, e.g. white on a blue button); it's drawn
    again when the theme changes."""
    _set(item, name, size, tint)
    _GIVEN[:] = [g for g in _GIVEN if g[0]() is not item]
    _GIVEN.append((weakref.ref(item), name, size, tint))


def _set(item, name: str, size: int, tint: str | None = None) -> None:  # type: ignore[no-untyped-def]
    if isinstance(item, QLabel):
        item.setPixmap(icon(name, size, tint).pixmap(size, size))
    else:
        item.setIcon(icon(name, size, tint))


def redraw() -> None:
    alive = []
    for ref, name, size, tint in _GIVEN:
        item = ref()
        if item is None:
            continue
        try:
            _set(item, name, size, tint)
        except RuntimeError:  # its Qt object is gone
            continue
        alive.append((ref, name, size, tint))
    _GIVEN[:] = alive


def menu_name(text: str) -> tuple[str, str, str]:
    """("🗑 Delete", "Rename… (F2)") → (key, text to show, shortcut)."""
    shown = _LEADING.sub("", text).strip()
    shortcut = ""
    m = _SHORTCUT.search(shown)
    if m:
        shortcut, shown = m.group(1), shown[:m.start()]
    key = shown.replace("…", "").replace("...", "").strip().casefold()
    return key, shown, shortcut


def dress_menu(menu: QMenu) -> None:
    """Right-click menus: the same icons as the top bars, a shortcut on the right instead of "(F2)"."""
    for a in menu.actions():
        if a.isSeparator() or a.property("mm_icon") is not None:
            continue
        a.setProperty("mm_icon", "")
        text = a.text()
        if "\t" in text:
            text, shortcut = text.split("\t", 1)
        else:
            shortcut = ""
        key, shown, from_text = menu_name(text)
        name = MENU_ICONS.get(key)
        if name is None:
            continue
        a.setProperty("mm_icon", name)
        if a.icon().isNull():
            a.setIcon(icon(name, 16))
        shortcut = shortcut or from_text
        if shown != text or from_text:
            a.setText(shown + (f"\t{shortcut}" if shortcut and a.shortcut().isEmpty() else ""))


class Watcher(QObject):
    """App-wide: redraws the icons when the theme changes; gives right-click menus their icons."""

    def __init__(self, app: QApplication):
        super().__init__(app)
        app.installEventFilter(self)

    @classmethod
    def start(cls) -> None:
        """Once per app (every window calls it)."""
        app = QApplication.instance()
        if app is not None and app.property("mm_icons") is None:
            app.setProperty("mm_icons", True)
            cls(app)

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]
        t = event.type()
        if t == QEvent.Type.ApplicationPaletteChange and obj is QApplication.instance():
            redraw()
        elif t == QEvent.Type.Show and isinstance(obj, QMenu):
            dress_menu(obj)
        return False


def search_box(edit) -> None:  # type: ignore[no-untyped-def]
    """A magnifying glass inside a search box (left)."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QLineEdit

    a = QAction(edit)
    put(a, "search", 16)
    edit.addAction(a, QLineEdit.ActionPosition.LeadingPosition)


__all__ = ["PATHS", "Watcher", "dress_menu", "icon", "put", "search_box", "redraw"]
