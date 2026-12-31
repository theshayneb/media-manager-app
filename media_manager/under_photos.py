"""What shows under the photos in Photos' grid, chosen for each folder and view (0.7.153, the user's approved mock-up).

⚙ › Show under photos: ticks for the folder or view shown (Camera Roll, Project Life, a label view, Card library, a
saved filter, the Library…), kept in media.under_photos by key. A folder never set uses the usual
(media.under_usual, else the name + Photos' own thumb_info). "Use these in every folder" makes them the usual and
forgets every folder's own; "Back to the usual" forgets this one's.
"""

from __future__ import annotations

import os

from PySide6.QtWidgets import QMenu

from photo_manager.ui.grid import INFO_FIELDS

FIELDS = {"name": "Name", **INFO_FIELDS}  # (in this order under a photo)


def key_of(view: dict | None, folder: str) -> str:
    """The folder or view shown, as kept in media.under_photos."""
    if view:
        return ("cards:" if view.get("cards") else "view:") + str(view.get("id", ""))
    return "folder:" + os.path.normcase(os.path.normpath(folder)) if folder else ""


class UnderPhotos:
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        self.shell = shell
        self.photos = shell.photos
        self.media = shell.media
        opening = self.photos.open_folder

        def open_folder(*args, **kwargs):  # type: ignore[no-untyped-def]
            result = opening(*args, **kwargs)
            self.apply()
            return result

        self.photos.open_folder = open_folder
        self.menu = QMenu("Show under photos", self.photos)
        self.menu.aboutToShow.connect(self._fill)
        self._place_menu()
        self.apply()

    # ---------------------------------------------------------------- which folder, which lines
    def key(self) -> str:
        views = getattr(self.shell, "photo_views", None)
        return key_of(getattr(views, "active", None), self.photos.model.folder or "")

    def where(self) -> str:
        view = getattr(getattr(self.shell, "photo_views", None), "active", None)
        if view:
            return str(view.get("name") or "this view")
        folder = self.photos.model.folder or ""
        return os.path.basename(os.path.normpath(folder)) or folder or "this folder"

    def usual(self) -> list[str]:
        if isinstance(self.media.under_usual, list):
            return [f for f in FIELDS if f in self.media.under_usual]
        return ["name"] + [f for f in INFO_FIELDS if f in self.photos.settings.thumb_info]

    def fields(self) -> list[str]:
        own = self.media.under_photos.get(self.key())
        return [f for f in FIELDS if f in own] if isinstance(own, list) else self.usual()

    def apply(self) -> None:
        fields = self.fields()
        grid = self.photos.grid
        grid.delegate.show_name = "name" in fields
        grid.set_info_fields([f for f in fields if f != "name"])

    # ---------------------------------------------------------------- changing them
    def set_field(self, field: str, on: bool) -> None:
        key = self.key()
        if not key:
            return
        fields = [f for f in self.fields() if f != field] + ([field] if on else [])
        self.media.under_photos[key] = [f for f in FIELDS if f in fields]
        self.apply()

    def everywhere(self) -> None:
        """These for every folder: the usual from now on, and no folder keeps its own."""
        self.media.under_usual = self.fields()
        self.media.under_photos.clear()
        self.apply()

    def back_to_usual(self) -> None:
        self.media.under_photos.pop(self.key(), None)
        self.apply()

    # ---------------------------------------------------------------- ⚙ › Show under photos
    def _place_menu(self) -> None:
        bar = self.photos.menuBar()
        menus = {a.text().replace("&", ""): a.menu() for a in bar.actions() if a.menu() is not None}
        for m in menus.values():  # Photo Manager's own View › Show under thumbnails: one for every folder
            for a in m.actions():
                if a.menu() is not None and a.text() == "Show under thumbnails":
                    a.setVisible(False)
        tools = menus.get("Tools")
        if tools is not None:
            first = tools.actions()[0] if tools.actions() else None
            tools.insertMenu(first, self.menu)

    def _fill(self) -> None:
        m = self.menu
        m.clear()
        head = m.addAction(f"Under the photos in {self.where()}")
        head.setEnabled(False)
        shown = self.fields()
        for f, title in FIELDS.items():
            a = m.addAction(title)
            a.setCheckable(True)
            a.setChecked(f in shown)
            a.toggled.connect(lambda on, f=f: self.set_field(f, on))
        m.addSeparator()
        m.addAction("Use these in every folder", self.everywhere)
        back = m.addAction("Back to the usual (as every folder)", self.back_to_usual)
        back.setEnabled(self.key() in self.media.under_photos)
