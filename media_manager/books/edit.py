"""Changing what a book says about itself (the Books table's Title, Author, Series and Year cells): an EPUB's
OPF (dc:title, dc:creator, dc:date, Calibre's series + EPUB 3's collection), a PDF's Title and Author (with
pypdf; its series and year as /Series, /SeriesNumber and /Year, which Books reads back). The file is
written to a copy beside it, which then takes its place: a failure leaves the book as it was."""

from __future__ import annotations

import io
import os
import re
import time
import zipfile
from xml.etree import ElementTree

from .info import CONTAINER, DC, OPF
from .naming import BookInfo

OPF_NS = OPF[1:-1]
_SERIES = re.compile(r"^(.*?)(?:[\s,]+(?:(?:book|vol\.?|volume|no\.?)\s*)?#?|\s*#)(\d+(?:\.\d+)?)$", re.IGNORECASE)


def split_series(text: str) -> tuple[str, str]:
    """"Mistborn 2" / "Mistborn #2" / "Mistborn, Book 2" → ("Mistborn", "2"); "Mistborn" → ("Mistborn", "")."""
    text = re.sub(r"\s+", " ", text).strip()
    found = _SERIES.match(text)
    if found and found.group(1).strip():
        return found.group(1).strip(" ,-"), found.group(2)
    return text, ""


def authors_of(text: str) -> list[str]:
    return [a.strip() for a in re.split(r"\s*(?:&|;)\s*", text) if a.strip()]


def write_info(path: str, info: BookInfo) -> None:
    lower = path.lower()
    if lower.endswith(".epub"):
        write_epub(path, info)
    elif lower.endswith(".pdf"):
        write_pdf(path, info)
    else:
        raise ValueError("Only EPUB and PDF books can be changed")


def _replace(temp: str, path: str) -> None:
    """temp takes path's place (tried for a few seconds: a reading app or the cover may have it open)."""
    deadline = time.monotonic() + 5
    while True:
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                os.remove(temp)
                raise
            time.sleep(0.25)


def _temp(path: str) -> str:
    folder, name = os.path.split(path)
    return os.path.join(folder, f".{name}.saving")


# ------------------------------------------------------------ EPUB
def _register_namespaces(data: bytes) -> None:
    """The OPF's own prefixes (dc:, opf:, calibre: …) kept when it's written back."""
    for _event, (prefix, uri) in ElementTree.iterparse(io.BytesIO(data), events=("start-ns",)):
        if prefix and not re.fullmatch(r"ns\d+", prefix):
            try:
                ElementTree.register_namespace(prefix, uri)
            except ValueError:
                pass


def _metas(meta: ElementTree.Element) -> list[ElementTree.Element]:
    return meta.findall(f"{OPF}meta")


def _drop(meta: ElementTree.Element, element: ElementTree.Element) -> int:
    """Remove element and the EPUB 3 metas that refine it; returns where it was."""
    index = list(meta).index(element)
    meta.remove(element)
    ident = element.get("id")
    if ident:
        for m in _metas(meta):
            if m.get("refines") == f"#{ident}":
                meta.remove(m)
    return index


def update_opf(data: bytes, info: BookInfo) -> bytes:
    _register_namespaces(data)
    root = ElementTree.fromstring(data)
    epub3 = (root.get("version") or "").startswith("3")
    meta = root.find(f"{OPF}metadata")
    if meta is None:
        meta = ElementTree.Element(f"{OPF}metadata")
        root.insert(0, meta)

    # title (the first one; others are subtitles and the like)
    title = meta.find(f"{DC}title")
    if title is None:
        title = ElementTree.Element(f"{DC}title")
        meta.insert(0, title)
    title.text = info.title

    # authors: the old ones out (editors, illustrators … stay), the new ones where the first was
    first: int | None = None
    for creator in meta.findall(f"{DC}creator"):
        role = creator.get(f"{OPF}role") or ""
        refined = [m for m in _metas(meta) if m.get("property") == "role"
                   and m.get("refines") == "#" + (creator.get("id") or "-")]
        if refined:
            role = (refined[0].text or "").strip()
        if role in ("", "aut"):
            index = _drop(meta, creator)
            first = index if first is None else min(first, index)
    where = first if first is not None else list(meta).index(title) + 1
    for n, name in enumerate(authors_of(info.author)):
        creator = ElementTree.Element(f"{DC}creator")
        creator.text = name
        if epub3:
            ident = f"mm-author-{n + 1}"
            creator.set("id", ident)
            role = ElementTree.Element(f"{OPF}meta", {"refines": f"#{ident}", "property": "role",
                                                       "scheme": "marc:relators"})
            role.text = "aut"
            meta.insert(where + n, creator)
            meta.append(role)
        else:
            creator.set(f"{OPF}role", "aut")
            meta.insert(where + n, creator)

    # year: the publication date's year (a full date with the same year is kept)
    dates = meta.findall(f"{DC}date")
    published = next((d for d in dates if (d.get(f"{OPF}event") or "publication") == "publication"), None)
    if not info.year:
        if published is not None:
            _drop(meta, published)
    elif published is None:
        date = ElementTree.Element(f"{DC}date")
        date.text = info.year
        meta.append(date)
    elif not (published.text or "").strip().startswith(info.year):
        published.text = info.year

    # series: Calibre's metas (read by most apps) and, in EPUB 3, its collection
    for m in _metas(meta):
        if m.get("name") in ("calibre:series", "calibre:series_index") or m.get("property") == "belongs-to-collection":
            if m in list(meta):
                _drop(meta, m)
    if info.series:
        meta.append(ElementTree.Element(f"{OPF}meta", {"name": "calibre:series", "content": info.series}))
        if info.number:
            meta.append(ElementTree.Element(f"{OPF}meta", {"name": "calibre:series_index", "content": info.number}))
        if epub3:
            collection = ElementTree.Element(f"{OPF}meta", {"property": "belongs-to-collection",
                                                            "id": "mm-series"})
            collection.text = info.series
            meta.append(collection)
            kind = ElementTree.Element(f"{OPF}meta", {"refines": "#mm-series", "property": "collection-type"})
            kind.text = "series"
            meta.append(kind)
            if info.number:
                position = ElementTree.Element(f"{OPF}meta", {"refines": "#mm-series",
                                                              "property": "group-position"})
                position.text = info.number
                meta.append(position)
    # Written as the original was: the OPF's elements in the default namespace (some reading apps look for
    # <package>, not <opf:package>); opf: stays declared for attributes such as opf:role.
    ElementTree.register_namespace("opf", OPF_NS)
    out = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    out = re.sub(rb"<(/?)opf:", rb"<\1", out)
    return out.replace(b"<package ", f'<package xmlns="{OPF_NS}" '.encode(), 1)


def write_epub(path: str, info: BookInfo) -> None:
    with zipfile.ZipFile(path) as book:
        container = ElementTree.fromstring(book.read("META-INF/container.xml"))
        rootfile = container.find(f".//{CONTAINER}rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            raise ValueError("This EPUB has no OPF file")
        opf_path = rootfile.get("full-path")
        items = [(i, book.read(i.filename)) for i in book.infolist()]
    temp = _temp(path)
    try:
        with zipfile.ZipFile(temp, "w") as out:
            ordered = sorted(items, key=lambda pair: pair[0].filename != "mimetype")  # (mimetype first, stored)
            for item, data in ordered:
                if item.filename == opf_path:
                    data = update_opf(data, info)
                if item.filename == "mimetype":
                    out.writestr(item, data, compress_type=zipfile.ZIP_STORED)
                else:
                    out.writestr(item, data, compress_type=item.compress_type)
        _replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


# ------------------------------------------------------------ PDF
def write_pdf(path: str, info: BookInfo) -> None:
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ValueError("This PDF is locked (encrypted), so its details can't be changed")
    writer = PdfWriter(clone_from=reader)
    old = {k: v for k, v in (reader.metadata or {}).items() if isinstance(k, str)}
    new = {"/Title": info.title, "/Author": info.author, "/Series": info.series,
           "/SeriesNumber": info.number if info.series else "", "/Year": info.year}
    for key, value in new.items():
        old.pop(key, None)
        if value:
            old[key] = value
    writer.metadata = old
    temp = _temp(path)
    try:
        with open(temp, "wb") as out:
            writer.write(out)
        _replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
