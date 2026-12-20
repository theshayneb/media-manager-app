"""Rename a keyword everywhere (the user's approved mock-up, 0.7.108). No Qt.

The photos with the keyword come from Photos' tag cache (photo-meta.json: every photo read so far, in any folder);
a cache entry is only trusted while the file's size and modified time are the same. Photos never read (or changed
since) can't be known without reading them, so they're counted and left alone.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field

from photo_manager.core.media import is_media, metadata_writable


@dataclass
class Found:
    paths: list[str] = field(default_factory=list)  # photos with the keyword (writable ones)
    spellings: dict[str, list[str]] = field(default_factory=dict)  # path -> the keyword as written in that file


def _same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def _fresh(path: str, entry: list) -> bool:
    try:
        st = os.stat(path)
    except OSError:
        return False
    return entry[0] == st.st_size and entry[1] == st.st_mtime


def find(entries: dict[str, list], old: str, check=_fresh) -> Found:  # type: ignore[no-untyped-def]
    """The photos in the tag cache (normcase path -> [size, mtime, meta JSON]) whose keywords hold `old`."""
    found = Found()
    for key, entry in entries.items():
        try:
            keywords = entry[2].get("keywords") or []
        except (AttributeError, IndexError, TypeError):
            continue
        mine = [k for k in keywords if _same(k, old)]
        if not mine or not metadata_writable(key) or not check(key, entry):
            continue
        found.paths.append(key)
        found.spellings[key] = mine
    found.paths.sort()
    return found


def count_new(entries: dict[str, list], new: str) -> int:
    """How many photos already have the new name (the merge note)."""
    n = 0
    for entry in entries.values():
        try:
            if any(_same(k, new) for k in entry[2].get("keywords") or []):
                n += 1
        except (AttributeError, IndexError, TypeError):
            continue
    return n


def folders_line(paths: list[str], shown: int = 3) -> tuple[int, str]:
    """(how many folders, "Camera Roll 98 · 2025 › Summer 31 · 9 more")."""
    counts = Counter(os.path.dirname(p) for p in paths)
    parts = []
    for folder, n in counts.most_common(shown):
        parent, name = os.path.split(folder)
        label = name if not parent or not os.path.basename(parent) else f"{os.path.basename(parent)} › {name}"
        parts.append(f"{label} {n:,}")
    if len(counts) > shown:
        parts.append(f"{len(counts) - shown:,} more")
    return len(counts), " · ".join(parts)


def unread(roots: list[str], entries: dict[str, list], online_only=None, stop=None) -> int:  # type: ignore[no-untyped-def]
    """Photos under the roots that the tag cache doesn't know (never read, or changed since): their keywords
    aren't known, so they won't be renamed. online_only(path) → skipped files count as unread too."""
    seen, n = set(), 0
    for root in roots:
        for folder, dirs, files in os.walk(root):
            if stop is not None and stop():
                return n
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                path = os.path.join(folder, name)
                key = os.path.normcase(path)
                if key in seen or not is_media(path):
                    continue
                seen.add(key)
                entry = entries.get(key)
                if entry is None or not _fresh(path, entry):
                    n += 1
    return n


def renamed_list(words: list[str], old: str, new: str) -> list[str]:
    """A list of keywords with `old` renamed to `new` (once: a list already holding `new` just loses `old`)."""
    if not any(_same(w, old) for w in words):
        return list(words)
    out: list[str] = []
    for w in words:
        w = new if _same(w, old) else w
        if not any(_same(w, o) for o in out):
            out.append(w)
    return out


def rename_in_sets(sets: dict[str, list[str]], old: str, new: str) -> list[str]:
    """Photos' keyword sets: `old` renamed in each; returns the names of the sets that changed."""
    changed = []
    for name, words in sets.items():
        updated = renamed_list(words, old, new)
        if updated != words:
            sets[name] = updated
            changed.append(name)
    return changed


def sets_with(sets: dict[str, list[str]], old: str) -> list[str]:
    return [name for name, words in sets.items() if any(_same(w, old) for w in words)]


def is_person(people: list[str], old: str) -> bool:
    return any(_same(p, old) for p in people)
