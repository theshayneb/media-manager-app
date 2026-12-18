"""Book names: reading title/author/series out of a file name (patterns you set, like Photos' filename
templates) and building the new name from your rename pattern.

Patterns (both kinds) use {title} {author} {series} {number} {year}. A reading pattern also takes
*  any text,  ?  one character,  #  one digit; it must match the whole name (without .epub / .pdf).
In the rename pattern a field with nothing in it is left out with the separator next to it,
so "{author} - {series} {number} - {title}" also suits a book with no series.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields, replace

FIELDS = ("title", "author", "series", "number", "year")
DEFAULT_PATTERN = "{author} - {title}"
DEFAULT_READ = [
    "{author} - {series} {number} - {title}",
    "{author} - {title} ({year})",
    "{author} - {title}",
    "{title} by {author}",
    "{title} ({year})",
    "{title}",
]
BOOK_EXTS = (".epub", ".pdf")
_BAD = re.compile(r'[<>"/\\|?*\x00-\x1f]')


@dataclass
class BookInfo:
    title: str = ""
    author: str = ""
    series: str = ""
    number: str = ""
    year: str = ""

    def filled_from(self, other: BookInfo) -> BookInfo:
        """These values, with the empty ones taken from other."""
        return replace(self, **{f.name: getattr(self, f.name) or getattr(other, f.name) for f in fields(self)})

    def empty(self) -> bool:
        return not any(getattr(self, f) for f in FIELDS)


def is_book(name: str) -> bool:
    return name.lower().endswith(BOOK_EXTS)


def split_ext(name: str) -> tuple[str, str]:
    dot = name.rfind(".")
    return (name[:dot], name[dot:]) if dot > 0 else (name, "")


class PatternError(ValueError):
    pass


_PIECE = re.compile(r"\{(\w+)\}|(\*)|(\?)|(#)|([^{*?#]+|\{)")


def compile_read(pattern: str) -> re.Pattern[str]:
    out, seen = [], set()
    for token, star, one, digit, text in _PIECE.findall(pattern):
        if token:
            key = token.lower()
            if key not in FIELDS:
                raise PatternError(f"{{{token}}} isn't a field (use {', '.join('{' + f + '}' for f in FIELDS)})")
            if key in seen:
                out.append(f"(?P={key})")
                continue
            seen.add(key)
            out.append(rf"(?P<{key}>\d+(?:\.\d+)?)" if key == "number" else
                       rf"(?P<{key}>\d{{4}})" if key == "year" else rf"(?P<{key}>.+?)")
        elif star:
            out.append(".*?")
        elif one:
            out.append(".")
        elif digit:
            out.append(r"\d")
        else:
            out.append(r"\s*".join(re.escape(part) for part in re.split(r"\s+", text)) if text.strip()
                       else r"\s+" if text else "")
    return re.compile("".join(out) + r"\s*", re.IGNORECASE)


def read_name(name: str, patterns: list[str]) -> BookInfo:
    """Fields read from a file name by the first pattern that fits it (patterns are tried in order)."""
    stem = split_ext(name)[0].replace("_", " ").strip()
    for pattern in patterns:
        try:
            found = compile_read(pattern).fullmatch(stem)
        except (PatternError, re.error):
            continue
        if found:
            values = {k: (v or "").strip() for k, v in found.groupdict().items()}
            return BookInfo(**values)
    return BookInfo()


def number_text(number: str) -> str:
    """Series numbers as 01, 02 … (so they sort), 2.5 stays 2.5, 3.0 is 03."""
    try:
        value = float(number)
    except ValueError:
        return number
    return f"{int(value):02d}" if value == int(value) else f"{value:g}"


def series_text(info: BookInfo) -> str:
    """"Mistborn 2" (as shown; file names get 02)."""
    try:
        value = float(info.number)
        number = f"{value:g}"
    except ValueError:
        number = info.number
    return f"{info.series} {number}".strip() if info.series else ""


def safe(text: str) -> str:
    """Text that Windows takes in a file name."""
    text = text.replace(":", " -")
    text = _BAD.sub("", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(".")


def make_name(pattern: str, info: BookInfo, ext: str) -> str:
    """The new file name, or "" when the pattern's title is missing. Missing fields are dropped with
    their separators: "{author} - {series} {number} - {title}" with no series = "Author - Title"."""
    if "{title}" in pattern.lower() and not info.title:
        return ""
    values = {f: safe(getattr(info, f)) for f in FIELDS}
    if values["number"]:
        values["number"] = number_text(values["number"])
    parts = re.split(r"(\{\w+\})", pattern)
    out = []
    for part in parts:
        key = part[1:-1].lower() if part.startswith("{") and part.endswith("}") else None
        out.append(values.get(key, "") if key else part)
    text = "".join(out)
    text = re.sub(r"\(\s*\)|\[\s*\]", "", text)           # brackets left empty
    text = re.sub(r"\s*([-–,])(\s*[-–,])+", r" \1", text)   # separators left side by side
    text = re.sub(r"\s+", " ", text).strip(" -–,_.")
    return safe(text) + ext.lower() if text else ""
