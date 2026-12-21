"""The user's Obsidian vault (no Qt). People (0.7.128, the user's request): every note tagged #people is someone
to look for in Photos › People, by its file name in lower case. The vault is read straight from its folder
(Obsidian needn't be open); each note is read again only when it changed."""
from __future__ import annotations

import os
import re
from pathlib import Path

TAG = "people"
SKIP = {".obsidian", ".trash", ".git", "node_modules"}
BIGGEST = 512 * 1024  # a note bigger than this isn't read (no person note is that long)
MOST_NOTES = 20_000   # a folder with more notes than this isn't a vault worth reading every time
_INLINE = re.compile(r"(?<![\w/#&])#people(?:/[\w/-]*)?(?![\w-])", re.IGNORECASE)
_seen: dict[str, tuple[float, bool]] = {}  # note → (mtime, tagged)


def vault(chosen: str = "") -> Path | None:
    """The vault folder: the one chosen, else Documents\\Dashboard (the user's)."""
    for folder in (chosen, str(Path.home() / "Documents" / "Dashboard")):
        if folder and os.path.isdir(folder):
            return Path(folder)
    return None


PEOPLE_FOLDER = "Reference/People"  # where the user keeps people notes (read alone when it's there)


def people_folder(folder: Path | None, sub: str = PEOPLE_FOLDER) -> Path | None:
    """The vault's people folder when it's there (quicker), else the whole vault."""
    if folder is None:
        return None
    inside = folder / sub if sub else folder
    return inside if inside.is_dir() else folder


def _front_tags(text: str) -> list[str]:
    """The tags in a note's properties (YAML front matter): `tags: a, b`, `tags: [a, b]` or a `- a` list."""
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 3)
    if end < 0:
        return []
    tags: list[str] = []
    lines = text[3:end].splitlines()
    for n, line in enumerate(lines):
        m = re.match(r"\s*tags?\s*:\s*(.*)$", line, re.IGNORECASE)
        if not m:
            continue
        rest = m.group(1).strip().strip("[]")
        if rest:
            tags += [t.strip().strip("'\"#") for t in rest.split(",")]
        for more in lines[n + 1:]:
            item = re.match(r"\s*-\s*(.+)$", more)
            if not item:
                break
            tags.append(item.group(1).strip().strip("'\"#"))
    return tags


def tagged(text: str, tag: str = TAG) -> bool:
    """The note has #people (or #people/…) in its text or its properties."""
    if any(t.lower() == tag or t.lower().startswith(tag + "/") for t in _front_tags(text)):
        return True
    body = re.sub(r"```.*?```", "", text, flags=re.DOTALL)  # (not in code blocks)
    return bool(_INLINE.search(body))


def people(folder: Path | None) -> list[str]:
    """The names of the vault's #people notes, lower case, sorted."""
    if folder is None:
        return []
    names = set()
    counted = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            if not name.lower().endswith(".md"):
                continue
            path = os.path.join(root, name)
            counted += 1
            if counted > MOST_NOTES:
                return sorted(n for n in names if n)
            try:
                st = os.stat(path)
                mtime = st.st_mtime
                known = _seen.get(path)
                if known is None and (st.st_size > BIGGEST or _online_only(st)):
                    continue  # (only in OneDrive: reading it would download it)
                if known is None or known[0] != mtime:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        known = (mtime, tagged(f.read()))
                    _seen[path] = known
            except OSError:
                continue
            if known[1]:
                names.add(name[:-3].strip().lower())
    return sorted(n for n in names if n)


def _online_only(st: os.stat_result) -> bool:
    """A OneDrive file that's only in the cloud (Windows): reading it would download it."""
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & (0x400000 | 0x40000 | 0x1000))  # RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE


def add_people(current: list[str], found: list[str], removed: list[str]) -> list[str]:
    """The People list with the vault's people added (not ones already there, nor ones the user removed)."""
    have = {p.lower() for p in current} | {p.lower() for p in removed}
    return list(current) + [p for p in found if p.lower() not in have]
