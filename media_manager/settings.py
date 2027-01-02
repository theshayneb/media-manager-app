"""Media Manager's own settings (%APPDATA%\\MediaManager\\settings.json): the Movies & TV folders and
where you were. Photos and Music keep using their own settings files, so nothing had to move."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "MediaManager"


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / APP_NAME


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".cache")
    return Path(base) / APP_NAME


@dataclass
class MediaSettings:
    movie_folders: list[dict] = field(default_factory=list)  # [{"path", "label", "kind": "movies" | "tv"}]
    last_kind: str = "music"      # photos | music | movies | books
    last_key: str = ""            # the entry of the Folders list that was open
    movie_volume: int = 70
    movie_hidden: list[str] = field(default_factory=list)  # Movies & TV's columns hidden (by name; Name always shows)
    movie_seen: dict = field(default_factory=dict)  # Movies & TV folder -> the videos seen there (new ones alert)
    movie_views: dict = field(default_factory=dict)  # Movies & TV folder -> {"mode", "sort", "desc"}
    # The scrapbook: where Print size saves its copies, and the page layouts (pictures of pockets).
    print_folder: str = r"C:\Users\talkt\Documents\Dashboard\Hobbies\Digital Craft Supplies\Project Life"
    pl_page: str = "6x8"  # Project Life's album page size (the Layouts tab's Album page box; it changes yearly)
    folder_names: dict = field(default_factory=dict)  # Folders-list key -> the name you gave it (Rename…)
    column_widths: dict = field(default_factory=dict)  # table -> {column name: width} (column_widths.Keep)
    details_page: str = "details"  # the right-hand panel shows "details", "layouts" or "story" (its switch)
    layouts_folder: str = r"C:\Users\talkt\Documents\Dashboard\Hobbies\Digital Craft Supplies\Digital Templates"
    print_grey: str = "D"       # the printer's colour fix (Print sheet's colour check): A cooler … D none … G warmer
    print_brown: str = "D"
    check_colours: list = field(default_factory=list)  # colours picked with Print sheet's eyedropper (and letters)
    printer_profile: str = "auto"  # the printer + paper ICC profile Print sheet converts for ("" none; "auto": find
                                   # the iP8700 series' Matte Photo Paper one the first time)
    printer_name: str = ""   # the printer chosen in the print dialog last time (printer_setup, Bug 39)
    printer_setup: str = ""  # its Preferences then: Windows' DEVMODE, base64
    sort_reverse: bool = False  # Photos' ↑↓ next to Sort: the sort reversed (newest first…; reverse_sort.py)
    print_basket: list = field(default_factory=list)  # photos waiting for a Print sheet (basket.py; * adds/removes)
    last_print_week: str = ""   # Print size's Week chosen last ("2026-46"): where a card without a date goes
    minimize_to_tray: bool = True  # the minimize button hides the window to the tray
    start_with_windows: bool = True  # starts in the tray when you sign in (autostart.py; the user's request)
    # Photos › 👤 People: the keywords that are people (the user's list); their faces are learned from them
    face_people: list = field(default_factory=lambda: ["mom", "me", "josh", "teela", "aunt c", "kandy", "kahner",
                                                        "leikkona", "pharos", "kirothia", "brooklyn", "rowan"])
    face_removed: list = field(default_factory=list)  # taken off People by the user: not added back from Obsidian
    obsidian_vault: str = ""  # the Obsidian vault (obsidian.py; "" = Documents\Dashboard)
    card_notes_folder: str = ""  # the cards' notes (card_notes; "" = <vault>\Hobbies\Digital Craft Supplies)
    card_views: dict = field(default_factory=dict)  # Card library / Planned cards: group, sort, reverse, filters
    card_labels: dict = field(default_factory=dict)  # card picture's name (lower case) → its colour label (0.7.149)
    card_picker: dict = field(default_factory=dict)  # Insert › From Card library: its own filters, week, sort (0.7.162)
    card_shadow: list = field(default_factory=lambda: [35, 45])  # Insert's Shadow: size, darkness used last (0.7.168)
    print_free: list = field(default_factory=lambda: [1.5, 1.5])  # Print size's Free: the inches typed last (0.7.170)
    insert_recent: list = field(default_factory=list)  # the last pictures inserted on a card (newest first)
    under_photos: dict = field(default_factory=dict)  # folder/view key → what shows under its photos (0.7.153)
    under_usual: list | None = None  # the usual (folders never set); None = name + Photos' thumb_info
    top_bars: dict = field(default_factory=dict)  # part → its customized top bar (bar_custom, 0.7.153)
    song_notes_on: bool = False  # Keep → a note for the song in the vault (song_notes.py)
    song_notes_folder: str = ""  # where in the vault ("" = its top folder)
    song_notes_template: str = ""  # the template note, in the vault ("" = song_notes.DEFAULT_TEMPLATE)
    song_notes_name: str = ""  # the note's name ("" = song_notes.DEFAULT_NAME)
    phone_sets_applied: int = 0  # (0.7.14–0.7.24; now in Photos' settings, with the keyword sets)
    last_edit: dict = field(default_factory=dict)  # the sliders of the last photo saved ("Same as last edit")
    window_geometry: str = ""
    template_folded: list = field(default_factory=list)  # Photo Templates' size groups folded shut
    folder_order: dict = field(default_factory=dict)      # Folders list: kind -> its entries' keys, in order
    dock_sizes: dict = field(default_factory=dict)        # panel name -> its width (or height)
    photo_collapsed: dict = field(default_factory=dict)   # "<folder>|<group by>" -> collapsed group titles
    # Photos' label views (photo_views): [{"id", "name", "folder", "label", "group", "sort"}]
    photo_views: list = field(default_factory=list)
    photo_library: dict = field(default_factory=dict)  # Photos' Library: its own group/sort/reverse (photo_library)
    photo_library_folder: str = ""  # … its folder ("" = OneDrive's Pictures)
    last_music_move: str = ""     # Music's Move to: the folder used last (at the top of the menu)
    last_movie_move: str = ""     # Movies & TV's Move to: the folder used last (the folder picker starts there)
    book_folders: list[dict] = field(default_factory=list)  # Books: [{"path", "label"}]
    book_seen: dict = field(default_factory=dict)  # Books folder -> the books seen there (new ones alert)
    last_book_move: str = ""      # Books' Move to: the folder used last
    book_pattern: str = "{author} - {title}"  # Books' new names
    book_hidden: list[str] = field(default_factory=list)  # Books' columns hidden (by name; Name always shows)
    book_read: list[str] = field(default_factory=list)  # Books' patterns reading file names (empty = the defaults)
    # Edit's Text and Fill (card_tools): kept until changed (the user's request)
    card_text: dict = field(default_factory=dict)   # font, size, bold, italic, colour, align, spacing
    card_fill: dict = field(default_factory=dict)   # mode, tolerance, everywhere, colour
    card_recent: list = field(default_factory=list)  # the recent colours
    window_state: str = ""        # where the Folders, Selected and Tags panels are

    path: Path = field(default_factory=lambda: config_dir() / "settings.json", repr=False)

    @classmethod
    def load(cls, path: Path | None = None) -> "MediaSettings":
        s = cls()
        if path:
            s.path = path
        try:
            data = json.loads(s.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        for key, value in data.items():
            if key != "path" and hasattr(s, key) and type(getattr(s, key)) is type(value):
                setattr(s, key, value)
        return s

    def save(self) -> None:
        data = asdict(self)
        data.pop("path", None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)
