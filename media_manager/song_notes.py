"""Keep → an Obsidian note for the song (0.7.129, the user's approved mock-up; no Qt). The note is made from a
template note in the vault: {{title}}, {{artist}}… are filled in, everything else is kept as it is. One note
per song; a note that's already there is left as it is."""
from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path

FILL_INS = ["title", "artist", "album", "album_artist", "year", "genre", "rating", "track", "file", "date",
            "obsidian_tags", "obsidian_notes", "lyrics"]
DEFAULT_NAME = "{{artist}} - {{title}}"
DEFAULT_TEMPLATE = """---
artist: "{{artist}}"
album: "{{album}}"
year: {{year}}
rating: {{rating}}
tags: [music, {{obsidian_tags}}]
kept: {{date}}
---
# {{title}}

{{obsidian_notes}}

## Lyrics
{{lyrics}}
"""
_FILL = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def values(details, path: str, today: date | None = None) -> dict[str, str]:  # type: ignore[no-untyped-def]
    """The fill-ins for a kept song, from its tags (music_manager.core.tags.read(path, with_details=True))."""
    t = details.track
    tags = [x.strip() for x in re.split(r"[;,]", t.obsidian_tags or "") if x.strip()]
    return {
        "title": t.title or Path(path).stem, "artist": t.artist, "album": t.album,
        "album_artist": t.album_artist, "year": t.year, "genre": t.genre,
        "rating": str(t.rating) if t.rating else "", "track": t.track, "file": os.path.basename(path),
        "date": (today or date.today()).isoformat(), "obsidian_tags": ", ".join(tags),
        "obsidian_notes": t.obsidian_notes, "lyrics": (details.lyrics or "").strip(),
    }


def fill(template: str, vals: dict[str, str]) -> str:
    """{{name}} → its value (unknown names are left as they are, for the vault's own template tools)."""
    return _FILL.sub(lambda m: vals[m.group(1).lower()] if m.group(1).lower() in vals else m.group(0), template)


def note_name(pattern: str, vals: dict[str, str]) -> str:
    """The note's file name: the pattern filled in, with characters Windows can't have in a name taken out."""
    name = fill(pattern or DEFAULT_NAME, vals)
    name = re.sub(r'[\\/:*?"<>|#^\[\]]', "", name)
    name = re.sub(r"\s+", " ", name).strip(" .-") or vals.get("file", "Song")
    return name[:150]


def make_note(vault: Path, folder: str, template: str, pattern: str, vals: dict[str, str]) -> Path | None:
    """Writes the note (vault/folder/<name>.md) unless it's there already. Returns it, or None when it was there.
    `template` is a path inside the vault (or empty: DEFAULT_TEMPLATE)."""
    text = DEFAULT_TEMPLATE
    if template:
        path = Path(template) if os.path.isabs(template) else vault / template
        text = path.read_text(encoding="utf-8")
    where = (Path(folder) if os.path.isabs(folder) else vault / folder) if folder else vault
    where.mkdir(parents=True, exist_ok=True)
    note = where / (note_name(pattern, vals) + ".md")
    if note.exists():
        return None
    with open(note, "x", encoding="utf-8", newline="\n") as f:
        f.write(fill(text, vals))
    return note
