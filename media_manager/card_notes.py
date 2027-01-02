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

from .obsidian import _online_only, tagged

FOLDER = "Hobbies/Digital Craft Supplies"  # inside the vault (the user's)
IMAGES = "Images"
VERSION = 3  # (2: #archive notes marked; 3: comma lists split)
HEAD = 16 * 1024  # the properties are at the top: no more of a note is read
LISTS = ("type", "size", "colors", "themes", "project")  # (properties that can hold more than one value)
FIELDS = ("type", "size", "colors", "themes", "brand", "kit", "project")
# The user's Meta Bind options (in their order): the chips are their pieces, split at "/" and "&" (0.7.134, the
# user's request: "Vacation / exploration" = Vacation and Exploration, like a Base's "contains"); a value not in the
# list still gets its pieces' chips, after these.
OPTIONS = {
    "type": ["filler", "journaling", "sticker", "stamp", "paper"],
    "size": ["3x4", "6x4", "3x8", "6x8", "12x12", "square", "circle", "label", "tag", "tab / flag", "n/a"],
    "colors": ["white", "pink", "red", "brown", "orange", "yellow", "green", "teal", "blue", "purple", "grey",
               "black", "multi", "n/a"],
    "themes": ["4th of july", "alphas & numbers", "animals & insects", "arrows & stars", "birthday & celebrations",
               "books & comics", "christmas", "culture & hobbies", "disney", "easter", "fall", "fill-in / frame",
               "floral & botanical", "food & drink", "friends & family", "games & fun", "halloween", "harry potter",
               "home & local", "movies / tv / theatre", "music", "negative", "nyc", "new year", "politics & news",
               "positive / happy", "quotes / inspiration", "spring", "st. patrick", "summer", "thanksgiving",
               "timelines", "travel & exploration", "vacation & relaxation", "valentine / hearts & love",
               "weather & sky", "winter"],
}
SPLIT = tuple(OPTIONS)  # (Project, Brand and Kit are whole names)
ARCHIVE = "archive"  # notes tagged #archive aren't shown (the user's rule)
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
    archived: bool = False          # tagged #archive: not shown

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


# odd spaces pasted into notes, and their mis-decoded forms ("yellow,â orange"): a plain space
_ODD_SPACE = re.compile("(?:\u00e2\u20ac\u00af|\u00e2\u0080\u00af|\u00c2\u00a0|\u00c2|\u00e2(?=\\s)"
                        "|[\u00a0\u2000-\u200b\u202f\u205f\u3000\ufeff\u0080-\u009f\ufffd])")


def _clean(value: str) -> str:
    return " ".join(_ODD_SPACE.sub(" ", value).split())


def card_from(note: str, text: str) -> Card | None:
    """The card a note describes, or None (no Image property: not a card note)."""
    props = properties(text)
    image = next((_unlink(v) for v in props.get("image", []) if v), "")
    if not image:
        return None
    card = Card(note=note, image=os.path.basename(image.replace("\\", "/")))
    for key in LISTS:
        values = [_unlink(v) for v in props.get(key, [])]
        if key in SPLIT:  # ("christmas, disney" on one line = two values; 0.7.137)
            values = [_clean(p) for v in values for p in v.split(",")]
        setattr(card, key, list(dict.fromkeys(v for v in values if v)))
    card.brand = next((_unlink(v) for v in props.get("brand", []) if v), "")
    card.kit = next((_unlink(v) for v in props.get("kit", []) if v), "")
    m = next((_DATE.search(v) for v in props.get("date", []) if _DATE.search(v)), None)
    card.date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    card.archived = tagged(text, ARCHIVE)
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
                if not card.archived:
                    cards.append(card)
        if changed or len(kept) != len(self._kept):
            self._kept = kept
            self._save()
        if progress is not None:
            progress(len(notes), len(notes))
        self.cards, self.skipped, self.stats = cards, skipped, stats
        return cards


# ------------------------------------------------------------------ filtering
def pieces(value: str) -> list[str]:
    """A value's pieces, lower case: "valentine / hearts & love" → valentine, hearts, love ("n/a" stays whole)."""
    value = value.strip().casefold()
    if value == "n/a":
        return [value]
    return [p for p in (x.strip() for x in re.split(r"[/&]", value)) if p]


def card_pieces(card: Card, key: str) -> set[str]:
    if key in SPLIT:
        return {p for v in card.values(key) for p in pieces(v)}
    return {v.casefold() for v in card.values(key)}


def chip_pieces(key: str, chip: str) -> set[str]:
    """What a chip finds: its pieces ("animals & insects" → animals, insects) for the split properties."""
    return set(pieces(chip)) if key in SPLIT else {chip.casefold()}


def left_out(card: Card, out: dict[str, set[str]]) -> bool:
    """A chip clicked twice (0.7.165, the user's approved mock-up A): leave out the cards whose ONLY values for that
    property are left-out chips ("only christmas": christmas + winter still shows)."""
    for key, values in out.items():
        have = card_pieces(card, key) if values else set()
        if have and have <= {p for v in values for p in chip_pieces(key, v)}:
            return True
    return False


def passes(card: Card, chosen: dict[str, set[str]], words: str = "") -> bool:
    """Within a property any chosen chip will do; every property with a choice must match. A chip finds every card
    with ANY of its pieces in a value ("animals & insects": a Theme with animals or insects, e.g. "insects / garden").
    Words: each one in the note's name or any value."""
    for key, wanted in chosen.items():
        if wanted and not card_pieces(card, key) & {p for w in wanted for p in chip_pieces(key, w)}:
            return False
    if words:
        text = " ".join([card.title, *(v for k in FIELDS for v in card.values(k))]).casefold()
        return all(w in text for w in words.casefold().split())
    return True


def facets(cards: list[Card], key: str) -> list[tuple[str, int]]:
    """A property's chips with how many cards each finds. Split properties: the user's options, whole, in their
    order (every one, even at 0), then any value whose pieces are in none of them, A to Z. Others: values, most
    first."""
    if key not in SPLIT:
        counts: Counter = Counter()
        shown: dict[str, str] = {}
        for card in cards:
            for v in card.values(key):
                counts[v.casefold()] += 1
                shown.setdefault(v.casefold(), v)
        return sorted(((shown[k], n) for k, n in counts.items()), key=lambda c: (-c[1], c[0].casefold()))
    known = {p for option in OPTIONS[key] for p in pieces(option)}
    extras = sorted({v.strip().casefold() for card in cards for v in card.values(key)
                     if not set(pieces(v)) & known})
    chips = OPTIONS[key] + extras
    found = [card_pieces(card, key) for card in cards]
    return [(chip, sum(1 for have in found if have & chip_pieces(key, chip))) for chip in chips]


def chip_order(cards: list[Card], key: str) -> list[str]:
    """The chips in the Filter's order (Themes A to Z, n/a last), also the groups' order."""
    chips = [c for c, _n in facets(cards, key)]
    if key == "themes":
        chips.sort(key=lambda c: (c.casefold() == "n/a", c.casefold()))
    return chips


def chips_of(card: Card, key: str, order: list[str]) -> list[str]:
    """The chips that find this card (its groups), in order. Brand/Kit: its value."""
    if key not in SPLIT:
        return [v for v in card.values(key) if v]
    have = card_pieces(card, key)
    return [c for c in order if have & chip_pieces(key, c)]

