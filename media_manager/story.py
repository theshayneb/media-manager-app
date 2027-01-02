"""The Story tab (0.7.156, the user's request and approved mock-up): the selected photo's scrapbook week as the user's
daily notes tell it, one compact card per date: what they did (flat teal labels), what they wrote (plain text), what
they watched, read or played (flat grey labels). It only shows; the user writes the cards herself: nothing is drafted,
and no note is ever written. The labels aren't buttons and mustn't look like the app's chips.

Read from the notes' properties (Activities, Places, Steps, Notes, Related), in the background."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetrics, QPalette
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from . import obsidian

FOLDER = "Planning & Productivity/Journal Entries"  # in the vault; then <year>/<YYYY-MM-DD>.md
LEFT_OUT = {"chores", "listen to music", "self-care", "medicine"}  # the user's choice (headache stays)
WORDING = {"talk to mom": "Talked to Mom"}
CUT = 78  # a longer entry is cut here, with "more"
_TIME = re.compile(r"^\d{1,2}:\d{2}\s?[ap]m:\s*", re.IGNORECASE)
_FEELING = re.compile(r"^Feeling\s+.+?(?:\.\s+(?P<rest>.+))?$", re.IGNORECASE | re.DOTALL)
_LINK = re.compile(r"!?\[\[([^\]|#]*)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
_YEAR = re.compile(r"\s*\((?:19|20)\d{2}\)$")


@dataclass
class Day:
    day: date
    did: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)
    media: list[str] = field(default_factory=list)
    steps: int = 0

    def __bool__(self) -> bool:
        return bool(self.did or self.words or self.media)


# ------------------------------------------------------------------ reading a daily note (no Qt)
def _value(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1].replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\").strip()
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'").strip()
    return "" if text in ("[]", "null") else text


def properties(text: str) -> dict[str, list[str]]:
    """A note's properties as {lower-case name: [values]}, with text over several lines (`|-`, `>-`) kept whole."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found: dict[str, list[str]] = {}
    key, n = "", 1
    while n < len(lines) and lines[n].rstrip() != "---":
        line = lines[n]
        n += 1
        top = re.match(r"([^\s:#-][^:]*):(?:\s+(.*))?$", line)
        item = None if top else re.match(r"(\s*)-(?:\s+(.*))?$", line)
        if top:
            key = top.group(1).strip().lower()
            found[key] = []
            rest, indent = (top.group(2) or "").strip(), 0
        elif item and key:
            rest, indent = (item.group(2) or "").strip(), len(item.group(1))
        else:
            continue
        if re.fullmatch(r"[|>][+-]?\d*", rest):  # the text is on the lines below, further in
            block: list[str] = []
            while n < len(lines) and (not lines[n].strip() or len(lines[n]) - len(lines[n].lstrip()) > indent):
                block.append(lines[n].strip())
                n += 1
            value = (" " if rest[0] == ">" else "\n").join(block).strip()
        elif rest[:1] in "\"'" and rest and not (len(rest) > 1 and rest.endswith(rest[0])):  # quoted text, wrapped
            while n < len(lines) and lines[n].rstrip() != "---":
                rest += " " + lines[n].strip()
                n += 1
                if rest.endswith(rest[0]):
                    break
            value = _value(rest)
        elif top and rest.startswith("[") and not rest.startswith("[["):
            found[key] = [v for v in (_value(p) for p in rest.strip("[]").split(",")) if v]
            continue
        else:
            value = _value(rest)
        if value:
            found[key].append(value)
    return found


def name_of(text: str) -> str:
    """`[[Media/Movies/Wicker (2026).md|Wicker (2026)]]` → "Wicker"."""
    m = _LINK.search(text)
    name = (m.group(1) if m else text).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return _YEAR.sub("", re.sub(r"\.md$", "", name, flags=re.IGNORECASE)).strip()


def activity(text: str) -> str:
    """"✂️ crafting" → "Crafting"; "" for one left out, or only an emoji."""
    words = re.sub(r"^[^\w]+", "", text).strip()
    if not words or words.casefold() in LEFT_OUT:
        return ""
    return WORDING.get(words.casefold(), words[0].upper() + words[1:])


def entry(text: str) -> str:
    """A journal entry as written, without its time, its leading emoji, and links' brackets; "" for only a mood."""
    text = _TIME.sub("", text.strip())
    feeling = _FEELING.match(text)
    if feeling:
        text = feeling.group("rest") or ""
    text = re.sub(r"^[^\w\s\"'“‘(\[*•-]+\s*", "", text)  # (💾 memory, 🌙 dream)
    return _LINK.sub(lambda m: (m.group(2) or name_of(m.group(1))).strip(), text).strip()


def _once(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def day_from(text: str, day: date) -> Day:
    p = properties(text)
    steps = re.sub(r"[^\d.]", "", (p.get("steps") or [""])[0]).split(".")[0]
    places = [name_of(v) for v in p.get("places", [])]
    return Day(day, _once(places + [activity(v) for v in p.get("activities", [])]),
               _once([entry(v) for v in p.get("notes", [])]), _once([name_of(v) for v in p.get("related", [])]),
               int(steps or 0))


def read_week(vault: Path | None, start: date, last: date) -> list[Day]:
    """The days from start to last that have something to show, in order. The steps are on the best day only."""
    days: list[Day] = []
    if vault is None:
        return days
    for n in range((last - start).days + 1):
        day = start + timedelta(days=n)
        try:
            note = vault / FOLDER / f"{day:%Y}" / f"{day:%Y-%m-%d}.md"
            text = note.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        days.append(day_from(text, day))
    walked = [d for d in days if d.steps]
    if len(walked) > 1:
        best = max(walked, key=lambda d: d.steps)
        best.did.append(f"{best.steps:,} steps, most this week")
    return [d for d in days if d]


def cut(text: str) -> str:
    """An entry's start, to a whole word, or all of it when it's short."""
    flat = " ".join(text.split())
    if len(flat) <= CUT + 20 and text.count("\n") < 2:
        return text
    return flat if len(flat) <= CUT else flat[:CUT].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"


def _rich(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(\S(?:.*?\S)?)\*(?![\w*])", r"<i>\1</i>", text)
    return text.replace("\n", "<br>")


# ------------------------------------------------------------------ the tab
class Tag(QLabel):
    """A flat label (squared, no outline, no hover: not a chip). Too long for the panel: cut with "…", never wider."""

    def __init__(self, text: str, style: str) -> None:
        super().__init__(text)
        self.full = text
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setStyleSheet("QLabel { padding: 1px 6px; border-radius: 3px; font-size: 11px; " + style + " }")

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(20, super().minimumSizeHint().height())

    def fit(self, width: int) -> None:
        self.ensurePolished()
        self.setMaximumWidth(max(20, width))  # (never wider than the panel, whatever the layout asks first)
        shown = QFontMetrics(self.font()).elidedText(self.full, Qt.TextElideMode.ElideRight, max(20, width - 14))
        if shown != self.text():
            self.setText(shown)
            self.setToolTip("" if shown == self.full else self.full)


class Tags(QWidget):
    def __init__(self, texts: list[str], style: str) -> None:
        super().__init__()
        from photo_manager.ui.flowlayout import FlowLayout

        self.flow = FlowLayout(self, spacing=3)
        self.tags = [Tag(t, style) for t in texts]
        for tag in self.tags:
            self.flow.addWidget(tag)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        for tag in self.tags:
            tag.fit(self.width())
        super().resizeEvent(event)


class Words(QLabel):
    """An entry in quotes; a long one is cut, with "more" (then "less")."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.whole, self.short, self.open = text, cut(text), False
        self.setWordWrap(True)
        self.setMinimumWidth(1)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                     | Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.linkActivated.connect(lambda _l: self.toggle())
        self.show_text()

    def toggle(self) -> None:
        self.open = not self.open
        self.show_text()

    def show_text(self) -> None:
        if self.short == self.whole:
            self.setText(f"“{_rich(self.whole)}”")
            return
        text = _rich(self.whole) if self.open else html.escape(re.sub(r"\*+", "", self.short), quote=False)
        colour = self.palette().color(QPalette.ColorRole.Link).name()
        self.setText(f"“{text}” <a href='#' style='color: {colour}; text-decoration: none;'>"
                     f"{'less' if self.open else 'more'}</a>")


class StoryPanel(QWidget):
    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        super().__init__()
        from music_manager.ui.workers import Background

        from .cards import Cards

        self.shell = shell
        self.background = Background(1)
        self.week: tuple[int, int, date, date] | None = None
        self.days: list[Day] | None = None
        self._asked = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        content = Cards()
        self.box = QVBoxLayout()  # (the cards, made again when the week changes)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)
        content.box.addLayout(self.box)
        content.box.addStretch(1)
        self.scroll.setWidget(content)

    def refresh(self) -> None:
        """The selected photo's week (this week with none), read again: a note may have changed."""
        week = self.shell.layouts.album_week(inside=False)
        vault = obsidian.vault(self.shell.media.obsidian_vault)
        self._asked += 1
        asked = self._asked

        def done(days, error) -> None:  # type: ignore[no-untyped-def]
            if asked != self._asked:  # (another photo was selected meanwhile)
                return
            days = [] if error or days is None else days
            if (week, days) == (self.week, self.days):  # the same: an entry opened with "more" stays open
                return
            moved = week != self.week
            self.week, self.days = week, days
            self._fill(vault is not None)
            if moved:
                self.scroll.verticalScrollBar().setValue(0)

        self.background.run(lambda: read_week(vault, week[2], week[3]), done)

    def _fill(self, found_vault: bool) -> None:
        from .cards import Card

        while self.box.count():
            widget = self.box.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        assert self.week is not None and self.days is not None
        _year, number, start, last = self.week
        self.box.addWidget(Card(f"Week {number} · {_shown(start)} – {_shown(last)}, {last.year}"))
        if not self.days:
            empty = Card()
            empty.add(QLabel("No daily notes this week" if found_vault else "No Obsidian vault found"))
            self.box.addWidget(empty)
        dark = self.palette().color(QPalette.ColorRole.Window).lightness() < 128
        did = "background: #2c4a49; color: #d5ecea;" if dark else "background: #d3e9e7; color: #1d4b48;"
        media = "background: #3a3d44; color: #d2d5db;" if dark else "background: #e3e5e9; color: #3b3f46;"
        for day in self.days:
            card = Card(_shown(day.day))
            card.layout().setContentsMargins(10, 6, 10, 8)
            card.layout().setSpacing(4)
            card.body.setSpacing(9)
            if day.did:
                card.add(Tags(day.did, did))
            for text in day.words:
                card.add(Words(text))
            if day.media:
                card.add(Tags(day.media, media))
            self.box.addWidget(card)


def _shown(day: date) -> str:
    return f"{day:%a}, {day:%b} {day.day}"
