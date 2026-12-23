"""The user's digital scrapbooking cards, from their Obsidian notes (no Qt; 0.7.133, the user's request).

Each card has a note in the vault's Hobbies\\Digital Craft Supplies folder (about 17,000 of them). Only the note's
properties (front matter) are read: Image (a wikilink to the picture in that folder's Images folder), Type, Size,
Colors, Themes, Brand, Kit, Project (a wikilink to the album: [[Project Life]], [[December Daily]], a mini album) and
Date (the day it's for; for a whole week, any day in it). What's read is kept in cache_dir()/card-notes.json with each
note's size and modified time, so later reads open only notes that changed. Notes only in OneDrive (not on this PC)
are skipped: reading them would download them. Never run on the window's thread (Bug 50)."""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .obsidian import _online_only

FOLDER = "Hobbies/Digital Craft Supplies"  # inside the vault (the user's)
IMAGES = "Images"
VERSION = 1
HEAD = 16 * 1024  # the properties are at the top: no more of a note is read
LISTS = ("type", "size", "colors", "themes", "project")  # (properties that can hold more than one value)
FIELDS = ("type", "size", "colors", "themes", "brand", "kit", "project")
TITLES = {"type": "Type", "size": "Size", "colors": "Colors", "themes": "Themes", "brand": "Brand", "kit": "Kit",
          "project": "Project"}
_LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


@dataclass
class Card:
    note: str                       # the note's path
    image: str = ""                 # the Image property's file name (its wikilink's target)
    type: list[str] = field(default_factory=list)
    size: list[str] = field(default_factory=list)
    colors: list[str] = field(default_factory=list)
    themes: list[str] = field(default_factory=list)
    brand: str = ""
    kit: str = ""
    project: list[str] = field(default_factory=list)  # album names, without [[ ]]
    date: str = ""                  # ISO date ("" = none)
    path: str = ""                  # the picture on this PC ("" = not found); filled by Cards.read

    @property
    def title(self) -> str:
        return Path(self.note).stem

    @property
    def day(self) -> date | None:
        try:
            return date.fromisoformat(self.date) if self.date else None
        except ValueError:
            return None

    def values(self, key: str) -> list[str]:
        v = getattr(self, key)
        return [x for x in (v if isinstance(v, list) else [v]) if x]


def folder_of(vault: Path | None, chosen: str = "") -> Path | None:
    """The cards' notes folder: the one chosen, else <vault>\\Hobbies\\Digital Craft Supplies."""
    if chosen and os.path.isdir(chosen):
        return Path(chosen)
    if vault is not None and (vault / FOLDER).is_dir():
        return vault / FOLDER
    return None


# ------------------------------------------------------------------ a note's properties
def _scalar(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    return text.strip()


def _unlink(text: str) -> str:
    m = _LINK.search(text)
    return (m.group(1) if m else text).strip()


def properties(text: str) -> dict[str, list[str]]:
    """A note's front matter as {lower-case key: [values]}: `key: value`, `key: [a, b]` and `- a` lists."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    found: dict[str, list[str]] = {}
    key = ""
    for line in text[3:end].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"\s+-\s*(.*)$", line) or re.match(r"-\s+(.*)$", line)
        if item and key:
            value = _scalar(item.group(1))
            if value:
                found[key].append(value)
            continue
        m = re.match(r"([^:\s][^:]*):\s*(.*)$", line)
        if not m:
            continue
        key = m.group(1).strip().lower()
        rest = m.group(2).strip()
        found[key] = []
        if rest.startswith("[") and not rest.startswith("[["):
            found[key] = [_scalar(v) for v in _split_inline(rest[1:-1] if rest.endswith("]") else rest[1:])]
            found[key] = [v for v in found[key] if v]
        elif rest:
            found[key] = [_scalar(rest)]
    return found


def _split_inline(text: str) -> list[str]:
    """`a, "b, c", [[d]]` → its parts (commas inside quotes or wikilinks kept)."""
    parts, word, quote, depth = [], "", "", 0
    for ch in text:
        if quote:
            word += ch
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
            word += ch
        elif ch == "[":
            depth += 1
            word += ch
        elif ch == "]":
            depth -= 1
            word += ch
        elif ch == "," and depth <= 0:
            parts.append(word)
            word = ""
        else:
            word += ch
    parts.append(word)
    return parts


def card_from(note: str, text: str) -> Card | None:
    """The card a note describes, or None (no Image property: not a card note)."""
    props = properties(text)
    image = next((_unlink(v) for v in props.get("image", []) if v), "")
    if not image:
        return None
    card = Card(note=note, image=os.path.basename(image.replace("\\", "/")))
    for key in LISTS:
        values = [_unlink(v) for v in props.get(key, [])]
        setattr(card, key, [v for v in values if v])
    card.brand = next((_unlink(v) for v in props.get("brand", []) if v), "")
    card.kit = next((_unlink(v) for v in props.get("kit", []) if v), "")
    m = next((_DATE.search(v) for v in props.get("date", []) if _DATE.search(v)), None)
    card.date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    return card


# ------------------------------------------------------------------ the whole folder
class Cards:
    """Every card note in a folder, read again only when changed. `read` is for a background thread."""

    def __init__(self, cache: Path | None = None) -> None:
        self.cache = cache
        self.cards: list[Card] = []
        self.skipped = 0  # notes only in OneDrive (not read)
        self.stats: dict[str, os.stat_result] = {}  # normcase(picture) → its stat (from the listing)
        self._kept: dict[str, tuple[int, float, dict | None]] = {}  # note → (size, mtime, card or None)
        self._loaded = False

    def _load(self) -> None:
        self._loaded = True
        if self.cache is None:
            return
        try:
            data = json.loads(self.cache.read_text(encoding="utf-8"))
            if data.get("version") == VERSION:
                self._kept = {k: (v[0], v[1], v[2]) for k, v in data.get("notes", {}).items()}
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            self._kept = {}

    def _save(self) -> None:
        if self.cache is None:
            return
        try:
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": VERSION, "notes": self._kept}), encoding="utf-8")
            os.replace(tmp, self.cache)
        except OSError:
            pass

    def read(self, folder: Path | None, progress=None) -> list[Card]:  # type: ignore[no-untyped-def]
        """Every card under folder (its Images folder's pictures found by name). progress(done, total) now and then."""
        if not self._loaded:
            self._load()
        if folder is None or not folder.is_dir():
            self.cards = []
            return []
        notes: list[tuple[str, os.stat_result]] = []
        pictures: dict[str, tuple[str, os.stat_result]] = {}
        stack = [str(folder)]
        while stack:  # (scandir: on Windows each file's size and times come with the listing, no extra reads)
            try:
                entries = list(os.scandir(stack.pop()))
            except OSError:
                continue
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if not entry.name.startswith("."):
                            stack.append(entry.path)
                    elif entry.name.lower().endswith(".md"):
                        notes.append((entry.path, entry.stat()))
                    else:
                        pictures.setdefault(entry.name.lower(), (entry.path, entry.stat()))
                except OSError:
                    continue
        kept: dict[str, tuple[int, float, dict | None]] = {}
        cards: list[Card] = []
        stats: dict[str, os.stat_result] = {}
        skipped = 0
        changed = False
        for n, (path, st) in enumerate(notes):
            if progress is not None and n % 500 == 0:
                progress(n, len(notes))
            old = self._kept.get(path)
            if old is not None and old[0] == st.st_size and old[1] == st.st_mtime:
                kept[path] = old
            elif _online_only(st):
                skipped += 1
                continue
            else:
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        card = card_from(path, f.read(HEAD))
                except OSError:
                    continue
                kept[path] = (st.st_size, st.st_mtime, asdict(card) if card else None)
                changed = True
            data = kept[path][2]
            if data:
                card = Card(**{k: v for k, v in data.items() if k in Card.__dataclass_fields__})
                found = pictures.get(card.image.lower())
                if found is not None:
                    card.path = found[0]
                    stats[os.path.normcase(found[0])] = found[1]
                cards.append(card)
        if changed or len(kept) != len(self._kept):
            self._kept = kept
            self._save()
        if progress is not None:
            progress(len(notes), len(notes))
        self.cards, self.skipped, self.stats = cards, skipped, stats
        return cards


# ------------------------------------------------------------------ filtering
def passes(card: Card, chosen: dict[str, set[str]], words: str = "") -> bool:
    """Within a property any chosen value will do; every property with a choice must match. Words: each one in the
    note's name or any value."""
    for key, wanted in chosen.items():
        if wanted and not {v.casefold() for v in card.values(key)} & {w.casefold() for w in wanted}:
            return False
    if words:
        text = " ".join([card.title, *(v for k in FIELDS for v in card.values(k))]).casefold()
        return all(w in text for w in words.casefold().split())
    return True


def facets(cards: list[Card], key: str) -> list[tuple[str, int]]:
    """A property's values with how many cards have each, most first (same counts: A to Z)."""
    counts: Counter = Counter()
    shown: dict[str, str] = {}
    for card in cards:
        for v in card.values(key):
            counts[v.casefold()] += 1
            shown.setdefault(v.casefold(), v)
    return sorted(((shown[k], n) for k, n in counts.items()), key=lambda c: (-c[1], c[0].casefold()))

