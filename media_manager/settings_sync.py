"""Settings shared by every PC (the user's request, 0.7.119: folders and the rest set up once, on any PC). No Qt.

Each PC writes its own copy into OneDrive (Documents\\Phone\\Media Manager\\PC settings\\<PC name>\\), so two PCs
never write the same file. Every setting carries the time it last changed on the PC that changed it; at start,
before the parts read their settings, each setting newer on another PC is taken (the later change wins, setting by
setting). The window's place and size, volumes, printers and program paths stay each PC's own (LOCAL); the panels
follow (0.7.121, the user's request). Paths inside OneDrive
are kept as "{OneDrive}\\…", so they work on a PC whose OneDrive folder is elsewhere. The Steam/video import lists
are joined (a file imported on either PC isn't imported again).

The first time a PC finds another PC's settings it asks (`ask`): use them, or keep its own (then only later
changes travel). This PC's settings as they were before a change are kept in config_dir()/before-sync."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import time
from collections.abc import Callable
from pathlib import Path

FOLDER = Path("Documents") / "Phone" / "Media Manager" / "PC settings"
TOKEN = "{OneDrive}"  # a path inside OneDrive, with backslashes as written
TOKEN_LOWER = "{onedrive}"  # the same, normcased (the dictionaries keyed by os.path.normcase)
TOKEN_SLASH = "{OneDrive/}"  # with forward slashes
LOCAL = {  # each PC's own: never sent, never taken
    "Photos settings.json": {"window_geometry", "last_folder", "exiftool_path", "migrations", "steam_path"},
    "Music settings.json": {"window_geometry", "volume", "ffmpeg_path"},
    "Media Manager settings.json": {"window_geometry", "last_kind", "last_key", "movie_volume", "printer_name",
                                    "printer_setup", "printer_profile", "start_with_windows", "minimize_to_tray"},
}


def pc_name() -> str:
    name = os.environ.get("COMPUTERNAME") or platform.node() or "PC"
    return "".join(c for c in name if c.isalnum() or c in " -_") or "PC"


def _files() -> list[tuple[Path, str]]:
    """(the file on this PC, its name in OneDrive): JSON settings, then the import lists (joined)."""
    from music_manager.core import settings as music
    from photo_manager.core import settings as photo

    from . import settings as media

    return [
        (photo.config_dir() / "settings.json", "Photos settings.json"),
        (music.config_dir() / "settings.json", "Music settings.json"),
        (media.config_dir() / "settings.json", "Media Manager settings.json"),
        (photo.config_dir() / "steam_imported.txt", "Photos steam_imported.txt"),
        (photo.config_dir() / "video_imported.txt", "Photos video_imported.txt"),
    ]


def _stamps_path() -> Path:
    from . import settings as media

    return media.config_dir() / "settings-sync.json"


# ------------------------------------------------------------------ paths inside OneDrive
def _swap(value, change: Callable[[str], str]):  # type: ignore[no-untyped-def]
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [_swap(v, change) for v in value]
    if isinstance(value, dict):
        return {change(k): _swap(v, change) for k, v in value.items()}
    return value


def to_shared(value, root: str):  # type: ignore[no-untyped-def]
    """Paths under this PC's OneDrive folder → "{OneDrive}…" (anywhere in the value, dictionary keys too)."""
    if not root:
        return value
    plain = root.replace("/", "\\").rstrip("\\")

    def change(s: str) -> str:
        n = len(plain)
        if len(s) < n or s[:n].replace("/", "\\").casefold() != plain.casefold():
            return s
        rest = s[n:]
        if rest and rest[0] not in "\\/":
            return s
        if "/" in s[:n] or (rest[:1] == "/"):
            return TOKEN_SLASH + rest
        if s[:n] != plain and s[:n] == plain.lower() and s == s.lower():  # (os.path.normcase on Windows)
            return TOKEN_LOWER + rest
        return TOKEN + rest

    return _swap(value, change)


def from_shared(value, root: str):  # type: ignore[no-untyped-def]
    """The other way: "{OneDrive}…" → this PC's OneDrive folder."""
    if not root:
        return value
    plain = root.replace("/", "\\").rstrip("\\")

    def change(s: str) -> str:
        if s.startswith(TOKEN_SLASH):
            return plain.replace("\\", "/") + s[len(TOKEN_SLASH):]
        if s.startswith(TOKEN_LOWER):
            return plain.lower() + s[len(TOKEN_LOWER):]
        if s.startswith(TOKEN):
            return plain + s[len(TOKEN):]
        return s

    return _swap(value, change)


def _hash(value) -> str:  # type: ignore[no-untyped-def]
    return hashlib.sha1(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ------------------------------------------------------------------ the sync
class Sync:
    def __init__(self, root: Path | None, files: list[tuple[Path, str]] | None = None,
                 stamps_path: Path | None = None, pc: str | None = None, now: Callable[[], float] = time.time):
        self.root = root
        self.files = files if files is not None else _files()
        self.stamps_path = stamps_path or _stamps_path()
        self.pc = pc or pc_name()
        self.now = now
        data = _read_json(self.stamps_path) or {}
        self.stamps: dict = data.get("files") or {}  # name → key → [time, hash]
        self.started = bool(data.get("started"))  # this PC has synced before
        self.seen: dict = data.get("seen") or {}  # other PC → its copy's "saved" as last merged
        self.take_from: str = str(data.get("take_from") or "")  # at the next start: everything from this PC

    @property
    def folder(self) -> Path | None:
        return self.root / FOLDER if self.root else None

    def _save_stamps(self) -> None:
        try:
            _write(self.stamps_path, json.dumps({"started": self.started, "files": self.stamps, "seen": self.seen,
                                                "take_from": self.take_from},
                                                indent=1))
        except OSError:
            pass

    def _others(self) -> dict[str, dict]:
        """Other PCs' copies: PC name → {file name → its content}."""
        out: dict[str, dict] = {}
        folder = self.folder
        if folder is None or not folder.is_dir():
            return out
        try:
            pcs = [p for p in folder.iterdir() if p.is_dir() and p.name.casefold() != self.pc.casefold()]
        except OSError:
            return out
        for pc in pcs:
            copy = _read_json(pc / "settings.json")
            if copy and isinstance(copy.get("files"), dict):
                out[pc.name] = copy
        return out

    def _note_local(self, name: str, data: dict, first: bool) -> bool:
        """Stamp the settings that changed on this PC since last time (first time: time 0, i.e. "unknown, old")."""
        stamps = self.stamps.setdefault(name, {})
        changed = False
        for key, value in data.items():
            if key in LOCAL.get(name, ()):
                continue
            h = _hash(value)
            old = stamps.get(key)
            if old is None or old[1] != h:
                stamps[key] = [0.0 if first else self.now(), h]
                changed = True
        return changed

    def pending(self) -> list[str]:
        """Other PCs whose copy changed since this PC last took settings from them (and that have something newer)."""
        out = []
        for pc, copy in self._others().items():
            if copy.get("saved") == self.seen.get(pc):
                continue
            if self._newer(copy):
                out.append(pc)
        return out

    def _newer(self, copy: dict) -> bool:
        for name, entries in (copy.get("files") or {}).items():
            if not isinstance(entries, dict) or name.endswith(".txt"):
                continue
            mine = self.stamps.get(name, {})
            for key, (at, value) in entries.items():
                if key in LOCAL.get(name, ()):
                    continue
                if at > (mine.get(key) or [0.0, ""])[0] and _hash(from_shared(value, str(self.root))) != \
                        (mine.get(key) or ["", ""])[1]:
                    return True
        return False

    def start(self, ask: Callable[[str], bool] | None = None) -> list[str]:
        """At start, before the parts read their settings: take what's newer on other PCs. Returns the names of the
        settings files changed here."""
        if self.root is None:
            return []
        others = self._others()
        first = not self.started
        root = str(self.root)
        locals_: dict[str, dict] = {}
        for local, name in self.files:
            if name.endswith(".json"):
                data = _read_json(local)
                locals_[name] = data if data is not None else {}
                self._note_local(name, locals_[name], first)
        # Take everything from one PC: asked for (Use settings from another PC…), a PC with no settings of its own,
        # or the first time this PC meets another PC's copy (asked: 0.7.119 asked only on this PC's very first sync,
        # so a PC that synced before the other's copy arrived never took it).
        source = self.take_from if self.take_from in others else None
        self.take_from = ""
        meet = [pc for pc in others if pc not in self.seen]
        if source is None and meet:
            newest = max(meet, key=lambda pc: others[pc].get("saved", 0))
            has_own = any(local.exists() for local, name in self.files if name.endswith(".json"))
            if not has_own or not self._has_folders(locals_):
                source = newest  # (a new PC, or one never set up: simply everything)
            elif self._differs(others[newest], locals_, unknown_only=True) and ask is not None and ask(newest):
                source = newest
        changed: list[str] = []
        for local, name in self.files:
            if name.endswith(".txt"):
                if self._join_lines(local, name, others):
                    changed.append(name)
                continue
            data = locals_[name]
            stamps = self.stamps.setdefault(name, {})
            best: dict[str, tuple[float, object]] = {}
            for copy in others.values():
                for key, entry in ((copy.get("files") or {}).get(name) or {}).items():
                    if key in LOCAL.get(name, ()) or not isinstance(entry, list) or len(entry) != 2:
                        continue
                    at, value = entry
                    if key not in best or at > best[key][0]:
                        best[key] = (at, value)
            new = dict(data)
            if source is not None:  # that PC's values, every one (later changes elsewhere still win below)
                for key, entry in ((others[source].get("files") or {}).get(name) or {}).items():
                    if key in LOCAL.get(name, ()) or not isinstance(entry, list) or len(entry) != 2:
                        continue
                    value = from_shared(entry[1], root)
                    new[key] = value
                    stamps[key] = [max(entry[0], (best.get(key) or (0.0,))[0]), _hash(value)]
            for key, (at, value) in best.items():
                value = from_shared(value, root)
                mine = stamps.get(key) or [0.0, ""]
                if at > mine[0]:
                    stamps[key] = [at, _hash(value)]
                    new[key] = value
            if new != data:
                self._keep_before(local)
                try:
                    _write(local, json.dumps(new, indent=2, ensure_ascii=False))
                    changed.append(name)
                except OSError:
                    continue
        for pc, copy in others.items():
            self.seen[pc] = copy.get("saved")
        self.started = True
        self._save_stamps()
        self.send()
        return changed

    def others(self) -> list[str]:
        """The other PCs with settings in OneDrive, the most recently saved first."""
        found = self._others()
        return sorted(found, key=lambda pc: -float(found[pc].get("saved") or 0))

    def take_next_start(self, pc: str) -> None:
        """Use settings from another PC…: everything from pc at the next start (then Media Manager restarts)."""
        self.take_from = pc
        self._save_stamps()

    @staticmethod
    def _has_folders(locals_: dict[str, dict]) -> bool:
        """Whether this PC was ever set up: Music has a folder, or Photos/Media Manager has folders listed."""
        music = locals_.get("Music settings.json") or {}
        photos = locals_.get("Photos settings.json") or {}
        media = locals_.get("Media Manager settings.json") or {}
        return bool(music.get("review_folder") or music.get("library_folder") or photos.get("favorites")
                    or media.get("movie_folders") or media.get("book_folders") or media.get("folder_order"))

    def _differs(self, copy: dict, locals_: dict[str, dict], unknown_only: bool = False) -> bool:
        """Whether copy has settings unlike this PC's (unknown_only: only those of unknown age, time 0 = as they
        were at that PC's first sync; later changes are simply merged, no need to ask)."""
        for name, entries in (copy.get("files") or {}).items():
            if name not in locals_ or not isinstance(entries, dict):
                continue
            for key, entry in entries.items():
                if key in LOCAL.get(name, ()) or not isinstance(entry, list) or len(entry) != 2:
                    continue
                if unknown_only and entry[0]:
                    continue
                if from_shared(entry[1], str(self.root)) != locals_[name].get(key):
                    return True
        return False

    def _join_lines(self, local: Path, name: str, others: dict[str, dict]) -> bool:
        try:
            mine = local.read_text(encoding="utf-8").splitlines() if local.exists() else []
        except OSError:
            return False
        have = set(mine)
        extra = []
        for copy in others.values():
            for line in (copy.get("files") or {}).get(name) or []:
                if isinstance(line, str) and line and line not in have:
                    have.add(line)
                    extra.append(line)
        if not extra:
            return False
        try:
            _write(local, "\n".join(mine + extra) + "\n")
        except OSError:
            return False
        return True

    def _keep_before(self, local: Path) -> None:
        """This PC's file as it was, in before-sync (the last one kept), in case a change is unwanted."""
        try:
            if local.exists():
                keep = self.stamps_path.parent / "before-sync" / f"{local.parent.name} {local.name}"
                keep.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(local, keep)
        except OSError:
            pass

    def send(self) -> bool:
        """Write this PC's copy into OneDrive when something changed (every minute and at close). Returns whether it
        wrote."""
        folder = self.folder
        if folder is None or not self.started:
            return False
        root = str(self.root)
        files: dict[str, object] = {}
        stamped = False
        for local, name in self.files:
            if name.endswith(".txt"):
                try:
                    files[name] = local.read_text(encoding="utf-8").splitlines() if local.exists() else []
                except OSError:
                    files[name] = []
                continue
            data = _read_json(local)
            if data is None:
                continue
            stamped = self._note_local(name, data, False) or stamped
            stamps = self.stamps.get(name, {})
            files[name] = {k: [stamps[k][0], to_shared(v, root)] for k, v in data.items() if k in stamps}
        target = folder / self.pc / "settings.json"
        old = _read_json(target)
        if old is not None and old.get("files") == files:
            if stamped:
                self._save_stamps()
            return False
        try:
            _write(target, json.dumps({"pc": self.pc, "saved": self.now(), "files": files}, indent=1,
                                      ensure_ascii=False))
        except OSError:
            return False
        self._save_stamps()
        return True
