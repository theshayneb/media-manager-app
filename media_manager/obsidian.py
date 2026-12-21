"""The user's Obsidian vault (no Qt). People (0.7.128, the user's request): every note tagged #people is someone
to look for in Photos › People, by its file name in lower case. The vault is read straight from its folder
(Obsidian needn't be open); each note is read again only when it changed."""
from __future__ import annotations

import os
import re
from pathlib import Path

TAG = "people"
SKIP = {".obsidian", ".trash", ".git"}
_INLINE = re.compile(r"(?<![\w/#&])#people(?:/[\w/-]*)?(?![\w-])", re.IGNORECASE)
_seen: dict[str, tuple[float, bool]] = {}  # note → (mtime, tagged)


def vault(chosen: str = "") -> Path | None:
    """The vault folder: the one chosen, else Documents\\Dashboard (the user's)."""
    for folder in (chosen, str(Path.home() / "Documents" / "Dashboard")):
        if folder and os.path.isdir(folder):
            return Path(folder)
    return None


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
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            if not name.lower().endswith(".md"):
                continue
            path = os.path.join(root, name)
            try:
                mtime = os.path.getmtime(path)
                known = _seen.get(path)
                if known is None or known[0] != mtime:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        known = (mtime, tagged(f.read()))
                    _seen[path] = known
            except OSError:
                continue
            if known[1]:
                names.add(name[:-3].strip().lower())
    return sorted(n for n in names if n)


def add_people(current: list[str], found: list[str], removed: list[str]) -> list[str]:
    """The People list with the vault's people added (not ones already there, nor ones the user removed)."""
    have = {p.lower() for p in current} | {p.lower() for p in removed}
    return list(current) + [p for p in found if p.lower() not in have]
