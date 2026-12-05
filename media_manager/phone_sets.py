"""Keyword sets made or changed on the phone, for the PC (no Qt). The phone keeps a list of its set changes in
OneDrive (Documents\\Phone\\Media Manager\\phone-keyword-sets.json); Media Manager applies the ones it hasn't yet
to Photos' keyword sets, and says in companion.json ("phone_applied") up to when, so the phone stops showing its
own copy of them. A change made later wins: a phone change replaces that set as the PC has it."""

from __future__ import annotations

import json
from pathlib import Path

FILE = Path("Documents") / "Phone" / "Media Manager" / "phone-keyword-sets.json"


def read_changes(root: Path) -> list[dict]:
    """[{"time": ms, "set": name, "keywords": [...] or None (deleted), "renamed_from": old name or ""}],
    oldest first."""
    try:
        data = json.loads((root / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    changes = [c for c in data.get("changes", [])
               if isinstance(c, dict) and c.get("set") and isinstance(c.get("time"), int)]
    return sorted(changes, key=lambda c: c["time"])


def apply(sets: dict[str, list[str]], changes: list[dict], after: int) -> tuple[dict[str, list[str]], int]:
    """The keyword sets with the phone's changes newer than `after` done to them (in order, keeping the sets'
    order; a renamed set keeps its place), and the newest change's time."""
    out = dict(sets)
    newest = after
    for c in changes:
        if c["time"] <= after:
            continue
        newest = max(newest, c["time"])
        name, old = str(c["set"]).strip(), str(c.get("renamed_from") or "").strip()
        keywords = c.get("keywords")
        if keywords is None:  # deleted (one set is always kept)
            if name in out and len(out) > 1:
                del out[name]
            continue
        keywords = [str(k).strip() for k in keywords if str(k).strip()]
        if old and old != name and old in out:  # renamed: in the old one's place
            out = {(name if k == old else k): (keywords if k == old else v)
                   for k, v in out.items() if k != name or k == old}
        else:
            out[name] = keywords
    return out, newest


# ------------------------------------------------------------------ saved places (Details › Location), both ways
PLACES_FILE = Path("Documents") / "Phone" / "Media Manager" / "phone-places.json"


def read_places(root: Path) -> tuple[list[dict], int] | None:
    """The phone's saved places and when they last changed (ms), or None if it hasn't sent any."""
    try:
        data = json.loads((root / PLACES_FILE).read_text(encoding="utf-8"))
        places = [{k: str(p.get(k, "")) for k in ("city", "state", "country")}
                  for p in data.get("places", []) if isinstance(p, dict)]
        return places, int(data.get("changed", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
