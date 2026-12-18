"""What a book says about itself: an EPUB's title/author/series/date and cover (its OPF file), a PDF's
Title/Author (pypdf) and first page as its cover (Qt's PDF reader)."""

from __future__ import annotations

import posixpath
import re
import zipfile
from xml.etree import ElementTree

from .naming import BookInfo

DC = "{http://purl.org/dc/elements/1.1/}"
OPF = "{http://www.idpf.org/2007/opf}"
CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
_YEAR = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")


def _opf(book: zipfile.ZipFile) -> tuple[str, ElementTree.Element]:
    container = ElementTree.fromstring(book.read("META-INF/container.xml"))
    path = container.find(f".//{CONTAINER}rootfile").get("full-path")  # type: ignore[union-attr]
    return path, ElementTree.fromstring(book.read(path))


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def epub_info(path: str) -> BookInfo:
    try:
        with zipfile.ZipFile(path) as book:
            _path, root = _opf(book)
    except (OSError, KeyError, AttributeError, zipfile.BadZipFile, ElementTree.ParseError):
        return BookInfo()
    meta = root.find(f"{OPF}metadata")
    if meta is None:
        return BookInfo()
    title = _clean(meta.findtext(f"{DC}title"))
    authors = []
    for creator in meta.findall(f"{DC}creator"):
        role = creator.get(f"{OPF}role") or ""
        refined = [m for m in meta.findall(f"{OPF}meta")
                   if m.get("property") == "role" and m.get("refines") == "#" + (creator.get("id") or "")]
        if refined:
            role = _clean(refined[0].text)
        if role in ("", "aut") and _clean(creator.text):
            authors.append(_clean(creator.text))
    series = number = ""
    for m in meta.findall(f"{OPF}meta"):
        name, prop = m.get("name") or "", m.get("property") or ""
        if name == "calibre:series":
            series = _clean(m.get("content"))
        elif name == "calibre:series_index":
            number = _clean(m.get("content"))
        elif prop == "belongs-to-collection" and not series:
            series = _clean(m.text)
            ident = m.get("id")
            for n in meta.findall(f"{OPF}meta"):
                if n.get("property") == "group-position" and n.get("refines") == f"#{ident}":
                    number = _clean(n.text)
    found = _YEAR.search(meta.findtext(f"{DC}date") or "")
    return BookInfo(title, " & ".join(authors[:2]), series, number if series else "", found.group(1) if found else "")


def epub_cover(path: str) -> bytes | None:
    """The cover picture's bytes (the manifest's cover-image, the <meta name="cover">, else an image
    named cover)."""
    try:
        with zipfile.ZipFile(path) as book:
            opf_path, root = _opf(book)
            items = root.findall(f"{OPF}manifest/{OPF}item")
            href = next((i.get("href") for i in items if "cover-image" in (i.get("properties") or "")), None)
            if not href:
                cover_id = next((m.get("content") for m in root.findall(f"{OPF}metadata/{OPF}meta")
                                 if m.get("name") == "cover"), None)
                href = next((i.get("href") for i in items if cover_id and i.get("id") == cover_id), None)
            if not href:
                href = next((i.get("href") for i in items if (i.get("media-type") or "").startswith("image/")
                             and "cover" in (i.get("href") or "").lower()), None)
            if not href:
                return None
            from urllib.parse import unquote

            return book.read(posixpath.normpath(posixpath.join(posixpath.dirname(opf_path), unquote(href))))
    except (OSError, KeyError, AttributeError, zipfile.BadZipFile, ElementTree.ParseError):
        return None


def pdf_info(path: str) -> BookInfo:
    """Title and Author (its date is when the file was made: not the book's year), and the /Series,
    /SeriesNumber and /Year that Books writes."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(path)
        if reader.is_encrypted:
            return BookInfo()
        meta = reader.metadata or {}
        values = {k: _clean(str(meta.get(k) or "")) for k in ("/Title", "/Author", "/Series", "/SeriesNumber",
                                                               "/Year")}
    except Exception:  # noqa: BLE001 - a damaged PDF: nothing read from inside it
        return BookInfo()
    title = values["/Title"]
    # PDF makers often put the file name or "Microsoft Word - x.docx" as the title: not a title
    if re.search(r"\.(docx?|pdf|indd|tex|rtf)$|^untitled$|^microsoft word", title, re.IGNORECASE):
        title = ""
    year = values["/Year"] if re.fullmatch(r"\d{4}", values["/Year"]) else ""
    return BookInfo(title, values["/Author"], values["/Series"],
                    values["/SeriesNumber"] if values["/Series"] else "", year)


def pdf_cover(path: str, height: int = 600):  # type: ignore[no-untyped-def]
    """The first page as a QImage (None if it can't be read)."""
    from PySide6.QtCore import QSize
    from PySide6.QtPdf import QPdfDocument

    doc = QPdfDocument()
    if doc.load(path) != QPdfDocument.Error.None_ or doc.pageCount() < 1:
        return None
    try:
        page = doc.pagePointSize(0)
        if page.height() <= 0:
            return None
        width = round(page.width() * height / page.height())
        image = doc.render(0, QSize(width, height))
        return None if image.isNull() else image
    finally:
        doc.close()


def book_info(path: str) -> BookInfo:
    lower = path.lower()
    if lower.endswith(".epub"):
        return epub_info(path)
    if lower.endswith(".pdf"):
        return pdf_info(path)
    return BookInfo()
