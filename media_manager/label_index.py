"""Which photos have which label, everywhere (no Qt): the label views' photos from any folder (the user's request:
Camera Roll, Project Life, "01 January 2026"… all in one view).

Looks through the roots (OneDrive's Pictures, the print folder and each view's own folder): a photo Photos has read
already (its meta cache, by size + modified time) costs nothing; any other is read with ExifTool (its label only),
once, and kept in cache_dir()/photo-labels.json by size + modified time. Photos only in OneDrive (not on this PC)
are skipped, so nothing is downloaded.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from pathlib import Path

VERSION = 1
BATCH = 100


def roots_of(folders: list[str]) -> list[str]:
    """The folders that are there, each once, none inside another."""
    out: list[str] = []
    for f in sorted({os.path.normpath(f) for f in folders if f and os.path.isdir(f)}, key=len):
        key = os.path.normcase(f)
        if not any(key == os.path.normcase(r) or key.startswith(os.path.normcase(r).rstrip("\\/") + os.sep)
                   for r in out):
            out.append(f)
    return out


def common_folder(roots: list[str]) -> str:
    """The folder the view is shown as (Subfolder grouping is from here): what the roots have in common."""
    if not roots:
        return ""
    try:
        common = os.path.commonpath(roots)
    except ValueError:  # different drives
        return roots[0]
    return common if os.path.isdir(common) and len(common) > 3 else roots[0]


class LabelIndex:
    def __init__(self, file: Path | None) -> None:
        self.file = file
        self.entries: dict[str, list] = {}  # normcase path -> [path, size, mtime, label]
        self.lock = threading.Lock()
        self.stopped = False
        self.progress = (0, 0)  # (read, to read) while ExifTool reads
        self.online_only = 0
        if file is not None:
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("version") == VERSION:
                    self.entries = data.get("photos", {})
            except (OSError, ValueError):
                pass

    # ------------------------------------------------------------------ what's known
    def paths(self, label: str) -> list[str]:
        with self.lock:
            return [e[0] for e in self.entries.values() if e[3] == label]

    def count(self, label: str) -> int:
        return len(self.paths(label))

    def found(self, label: str) -> list[tuple[str, str, os.stat_result]]:
        """(path, kind, stat) of the photos with label, as Photos' grid lists a folder."""
        from photo_manager.core.media import kind

        out = []
        for path in self.paths(label):
            k = kind(path)
            try:
                st = os.stat(path)
            except OSError:
                continue  # gone since
            if k:
                out.append((path, k, st))
        return out

    def note(self, path: str, size: int, mtime: float, label: str) -> None:
        """Photos read (or wrote) a photo's label: known at once."""
        with self.lock:
            self.entries[os.path.normcase(path)] = [path, size, mtime, label]

    # ------------------------------------------------------------------ looking again
    def refresh(self, roots: list[str], known: Callable[[str, int, float], str | None], et,  # type: ignore[no-untyped-def]
                online_only: Callable[[str], bool] = lambda p: False,
                progress: Callable[[int, int], None] = lambda done, total: None) -> bool:
        """Look through roots. known(path, size, mtime): the label Photos knows (None: not read). et: an ExifTool
        (None: only what's known). Returns whether any photo's label changed."""
        from photo_manager.ui.grid import scan_media

        files: dict[str, tuple[str, int, float]] = {}
        for root in roots_of(roots):
            for path, _k, st in scan_media(root, True):
                files[os.path.normcase(path)] = (path, st.st_size, st.st_mtime)
        with self.lock:
            old = dict(self.entries)
        new: dict[str, list] = {}
        todo: list[tuple[str, int, float]] = []
        for key, (path, size, mtime) in files.items():
            label = known(path, size, mtime)
            if label is not None:
                new[key] = [path, size, mtime, label]
                continue
            e = old.get(key)
            if e and e[1] == size and e[2] == mtime:
                new[key] = [path, size, mtime, e[3]]
            else:
                todo.append((path, size, mtime))
        self.online_only = sum(1 for t in todo if online_only(t[0]))
        todo = [t for t in todo if not online_only(t[0])]
        if et is None:
            todo = []
        self.progress = (0, len(todo))
        for start in range(0, len(todo), BATCH):
            if self.stopped:
                break
            chunk = todo[start:start + BATCH]
            labels: dict[str, str] = {}
            try:
                for data in et.read([p for p, _s, _m in chunk], ["-XMP:Label"]):
                    labels[os.path.normcase(os.path.normpath(str(data.get("SourceFile", ""))))] = \
                        str(data.get("XMP:Label") or "")
            except Exception:  # noqa: BLE001 - these are read next time
                continue
            for path, size, mtime in chunk:
                label = labels.get(os.path.normcase(os.path.normpath(path)))
                if label is not None:
                    new[os.path.normcase(path)] = [path, size, mtime, label]
            self.progress = (min(start + BATCH, len(todo)), len(todo))
            progress(*self.progress)
        self.progress = (0, 0)
        with self.lock:
            # (a photo noted meanwhile keeps what was noted)
            for key, e in self.entries.items():
                if key not in old or old[key] != e:
                    new[key] = e
            changed = {k: e[3] for k, e in new.items() if e[3]} != {k: e[3] for k, e in self.entries.items() if e[3]}
            self.entries = new
        self.save()
        return changed

    def save(self) -> None:
        if self.file is None:
            return
        with self.lock:
            text = json.dumps({"version": VERSION, "photos": self.entries}, separators=(",", ":"))
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.file)
        except OSError:
            pass
