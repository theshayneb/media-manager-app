import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from media_manager.books import files
from media_manager.books.info import epub_cover, epub_info, pdf_cover, pdf_info
from media_manager.books.naming import (
    DEFAULT_READ,
    BookInfo,
    PatternError,
    compile_read,
    make_name,
    read_name,
    series_text,
)
from media_manager.movies.watch import Watch, scan

from .book_samples import cover, epub


@pytest.mark.parametrize("name, expected", [
    ("Jane Austen - Pride and Prejudice.epub", BookInfo("Pride and Prejudice", "Jane Austen")),
    ("Brandon Sanderson - Mistborn 2 - The Well of Ascension.epub",
     BookInfo("The Well of Ascension", "Brandon Sanderson", "Mistborn", "2")),
    ("Andy Weir - Project Hail Mary (2021).pdf", BookInfo("Project Hail Mary", "Andy Weir", year="2021")),
    ("Dune by Frank Herbert.epub", BookInfo("Dune", "Frank Herbert")),
    ("Knitting Basics (2019).pdf", BookInfo("Knitting Basics", year="2019")),
    ("some_random_book.pdf", BookInfo("some random book")),
])
def test_reading_names(name, expected):
    assert read_name(name, DEFAULT_READ) == expected


def test_reading_patterns_are_tried_in_order_and_checked():
    assert read_name("Dune - Frank Herbert.epub", ["{title} - {author}"]).author == "Frank Herbert"
    assert read_name("x.epub", []) == BookInfo()
    assert read_name("ABC123 Dune.epub", ["*# {title}"]).title == "Dune"
    with pytest.raises(PatternError):
        compile_read("{writer} - {title}")


def test_new_names_drop_empty_fields_and_separators():
    full = BookInfo("The Well of Ascension", "Brandon Sanderson", "Mistborn", "2.0", "2007")
    pattern = "{author} - {series} {number} - {title}"
    assert make_name(pattern, full, ".EPUB") == "Brandon Sanderson - Mistborn 02 - The Well of Ascension.epub"
    assert make_name(pattern, BookInfo("Dune", "Frank Herbert"), ".pdf") == "Frank Herbert - Dune.pdf"
    assert make_name("{title} ({year})", BookInfo("Dune"), ".pdf") == "Dune.pdf"
    assert make_name("{title} - {author}", BookInfo("Dune"), ".pdf") == "Dune.pdf"
    assert make_name("{author} - {title}", BookInfo(author="Nobody"), ".pdf") == ""  # no title: not renamed
    assert make_name("{title}", BookInfo('Who: "Why"? A/B'), ".epub") == "Who - Why AB.epub"
    assert make_name("{series} {number}", BookInfo("t", series="S", number="2.5"), ".epub") == "S 2.5.epub"
    assert series_text(full) == "Mistborn 2"


def test_a_book_named_by_the_pattern_reads_back_the_same(tmp_path):
    path = tmp_path / "Dune - Frank Herbert.epub"
    epub(str(path))
    book = files.Book(str(path), 1)
    assert book.info(DEFAULT_READ).author == "Dune"  # (the defaults alone read it author first)
    assert book.new_name("{title} - {author}", DEFAULT_READ) == "Dune - Frank Herbert.epub"


def test_epub_info_and_cover(tmp_path):
    path = str(tmp_path / "b.epub")
    epub(path, "The Well of Ascension", ["Brandon Sanderson", "An Editor"], "Mistborn", "2.0", "2007-08-21",
         cover("COVER", (10, 20, 30)))
    assert epub_info(path) == BookInfo("The Well of Ascension", "Brandon Sanderson & An Editor", "Mistborn",
                                       "2.0", "2007")
    assert epub_cover(path)[:2] == b"\xff\xd8"
    empty = str(tmp_path / "e.epub")
    epub(empty)
    assert epub_info(empty) == BookInfo() and epub_cover(empty) is None
    (tmp_path / "broken.epub").write_bytes(b"not a zip")
    assert epub_info(str(tmp_path / "broken.epub")) == BookInfo()


def _pdf(path, title=""):
    from PySide6.QtGui import QFont, QPainter, QPdfWriter

    writer = QPdfWriter(path)
    writer.setTitle(title)
    painter = QPainter(writer)
    font = QFont()
    font.setPointSize(30)
    painter.setFont(font)
    painter.drawText(500, 1500, "A PDF book")
    painter.end()


def test_pdf_info_and_cover(tmp_path):
    QApplication.instance() or QApplication([])
    path = str(tmp_path / "k.pdf")
    _pdf(path, "Knitting Basics")
    assert pdf_info(path).title == "Knitting Basics"
    image = pdf_cover(path, 300)
    assert image is not None and image.height() == 300
    _pdf(str(tmp_path / "w.pdf"), "Microsoft Word - notes.docx")  # (not a real title)
    assert pdf_info(str(tmp_path / "w.pdf")).title == ""
    (tmp_path / "bad.pdf").write_bytes(b"nope")
    assert pdf_info(str(tmp_path / "bad.pdf")) == BookInfo() and pdf_cover(str(tmp_path / "bad.pdf")) is None


def test_inside_first_then_name_rename_move_and_recycle(tmp_path, monkeypatch):
    lib = tmp_path / "Books"
    (lib / "sub").mkdir(parents=True)
    epub(str(lib / "mistborn2_final.epub"), "The Well of Ascension", ["Brandon Sanderson"], "Mistborn", "2")
    epub(str(lib / "sub" / "Dune by Frank Herbert.epub"))  # nothing inside: from its name
    epub(str(lib / "Jane Austen - Emma.epub"), "Emma", ["Jane Austen"])
    (lib / "notes.txt").write_text("not a book")
    books = files.list_books(str(lib))
    assert [b.name for b in books] == ["Jane Austen - Emma.epub", "mistborn2_final.epub",
                                       "Dune by Frank Herbert.epub"]
    plan = files.rename_plan(books, "{author} - {series} {number} - {title}", DEFAULT_READ)
    assert [(b.name, dest and dest[len(str(lib)) + 1:], note) for b, dest, note in plan] == [
        ("Jane Austen - Emma.epub", None, "already named this way"),
        ("mistborn2_final.epub", "Brandon Sanderson - Mistborn 02 - The Well of Ascension.epub", ""),
        ("Dune by Frank Herbert.epub", str(tmp_path / "Books" / "sub" / "Frank Herbert - Dune.epub")[
            len(str(lib)) + 1:], ""),
    ]
    done, failures = files.rename({b.path: d for b, d, _n in plan if d})
    assert len(done) == 2 and not failures
    assert (lib / "sub" / "Frank Herbert - Dune.epub").exists()
    out = tmp_path / "Read"
    out.mkdir()
    (out / "Jane Austen - Emma.epub").write_bytes(b"already here")
    moved, failures = files.move([str(lib / "Jane Austen - Emma.epub")], str(out))
    assert not failures and moved[str(lib / "Jane Austen - Emma.epub")] == str(out / "Jane Austen - Emma_1.epub")
    trashed = []
    monkeypatch.setattr(files, "send2trash", trashed.append)
    assert files.recycle([str(out / "Jane Austen - Emma_1.epub")]) == []
    assert trashed == [str(out / "Jane Austen - Emma_1.epub")]


def test_new_books_are_noticed(tmp_path):
    folder = tmp_path / "Books"
    folder.mkdir()
    epub(str(folder / "a.epub"))
    w = Watch({})
    assert w.new(str(folder), scan([str(folder)], files.book_paths)[str(folder)]) == []
    epub(str(folder / "b.epub"))
    (folder / "c.pdf").write_bytes(b"%PDF")
    (folder / "x.mkv").write_bytes(b"not a book")
    assert w.new(str(folder), scan([str(folder)], files.book_paths)[str(folder)]) == [
        str(folder / "b.epub"), str(folder / "c.pdf")]


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_books_in_the_window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.books import window as books_window
    from media_manager.settings import MediaSettings

    from .test_window import _music_folders

    lib = tmp_path / "Books"
    lib.mkdir()
    epub(str(lib / "mistborn2_final.epub"), "The Well of Ascension", ["Brandon Sanderson"], "Mistborn", "2",
         cover=cover("W", (40, 60, 110)))
    epub(str(lib / "Dune by Frank Herbert.epub"))
    _music_folders(tmp_path)
    s = MediaSettings.load()
    s.book_folders = [{"path": str(lib), "label": "Books inbox"}]
    s.save()
    win = build_window()
    win.show()
    labels = [win.list.item(r).text().strip() for r in range(win.list.count())]
    assert any("BOOKS" in label for label in labels) and "Books inbox" in labels
    item = win._item("books", "book:" + str(lib))
    win.list.setCurrentItem(item)
    win._clicked(item)
    books = win.books
    assert win.stack.currentWidget() is books
    assert _wait(lambda: books.table.rowCount() == 2)
    books.table.sortItems(0)
    rows = {books.table.item(r, 0).text(): [books.table.item(r, c).text() for c in range(6)] for r in range(2)}
    assert rows["mistborn2_final.epub"][1:] == ["The Well of Ascension", "Brandon Sanderson", "Mistborn 2", "",
                                                "Brandon Sanderson - The Well of Ascension.epub"]
    assert rows["Dune by Frank Herbert.epub"][5] == "Frank Herbert - Dune.epub"

    # the selected book's cover and details
    books.table.selectRow(next(r for r in range(2) if books.table.item(r, 0).text().startswith("mistborn")))
    assert _wait(lambda: not books.cover.image.isNull())
    assert "Mistborn 2" in books.about.text()

    # a new pattern shows in New name at once
    books.settings.book_pattern = "{title} - {author}"
    books._fill()
    assert any(books.table.item(r, 5).text() == "The Well of Ascension - Brandon Sanderson.epub" for r in range(2))

    # Rename by pattern (every book when none is selected), after the list of changes is accepted
    books.table.clearSelection()
    monkeypatch.setattr(books_window.PlanDialog, "exec", lambda self: books_window.QDialog.DialogCode.Accepted)
    books.rename_pattern()
    assert _wait(lambda: (lib / "Dune - Frank Herbert.epub").exists()
                 and (lib / "The Well of Ascension - Brandon Sanderson.epub").exists())
    assert _wait(lambda: books.table.rowCount() == 2 and all(
        books.table.item(r, 5) and books.table.item(r, 5).text() == "✓ already" for r in range(2))), \
        [books.table.item(r, 5).text() for r in range(books.table.rowCount())]

    # Move to
    out = tmp_path / "Read"
    out.mkdir()
    monkeypatch.setattr(books_window.QFileDialog, "getExistingDirectory", lambda *a, **k: str(out))
    books.table.selectRow(0)
    books.move_selected()
    assert _wait(lambda: books.table.rowCount() == 1 and len(list(out.iterdir())) == 1)
    assert books.settings.last_book_move == str(out)


def test_names_dialog():
    QApplication.instance() or QApplication([])
    from media_manager.books.window import NamesDialog

    d = NamesDialog("{author} - {title}", ["{title} by {author}"], "Dune by Frank Herbert.epub")
    assert "Frank Herbert - Dune.epub" in d.result.text() and d.ok.isEnabled()
    d.pattern.setText("no fields")
    assert not d.ok.isEnabled()
    d.pattern.setText("{title}")
    d._add("{writer}")
    assert not d.ok.isEnabled() and "isn't a field" in d.result.text()
    d.list.setCurrentRow(1)
    d._remove()
    assert d.ok.isEnabled() and d.reads() == ["{title} by {author}"]
    d._defaults()
    assert d.reads() == DEFAULT_READ


# ------------------------------------------------------------ changing a book's details (0.7.80)
EPUB3_OPF = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">urn:uuid:1</dc:identifier>
<dc:title>Old</dc:title>
<dc:creator id="a1">Old Author</dc:creator>
<meta refines="#a1" property="file-as">Author, Old</meta>
<dc:creator id="i1">An Illustrator</dc:creator>
<meta refines="#i1" property="role" scheme="marc:relators">ill</meta>
<dc:date>2001-02-03</dc:date>
<meta property="dcterms:modified">2020-01-01T00:00:00Z</meta>
</metadata>
<manifest><item id="t" href="t.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="t"/></spine>
</package>"""


def _epub3(path):
    import zipfile

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", EPUB3_OPF)
        z.writestr("OEBPS/t.xhtml", "<html>text</html>")


from .book_samples import CONTAINER  # noqa: E402


@pytest.mark.parametrize("text, expected", [
    ("Mistborn 2", ("Mistborn", "2")), ("Mistborn #2", ("Mistborn", "2")), ("Mistborn, Book 3", ("Mistborn", "3")),
    ("The Expanse 4.5", ("The Expanse", "4.5")), ("Discworld", ("Discworld", "")), ("Catch-22", ("Catch-22", "")),
    ("", ("", "")),
])
def test_split_series(text, expected):
    from media_manager.books.edit import split_series

    assert split_series(text) == expected


def test_epub2_details_saved_into_the_book(tmp_path):
    import zipfile

    from media_manager.books.edit import write_info

    path = str(tmp_path / "b.epub")
    epub(path, "Old", ["Old Author"], "Old Series", "1", "1999-05-06", cover("C", (1, 2, 3)))
    write_info(path, BookInfo("The Well of Ascension", "Brandon Sanderson & Someone", "Mistborn", "2", "2007"))
    assert epub_info(path) == BookInfo("The Well of Ascension", "Brandon Sanderson & Someone", "Mistborn", "2",
                                       "2007")
    with zipfile.ZipFile(path) as z:
        assert z.infolist()[0].filename == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
        opf = z.read("OEBPS/content.opf").decode()
    assert "<dc:title>" in opf and "<metadata" in opf and "ns0:" not in opf and opf.count("calibre:series\"") == 1
    assert epub_cover(path)[:2] == b"\xff\xd8"  # (the rest of the book is untouched)
    write_info(path, BookInfo("Plain"))  # cleared: no author, series or year left
    assert epub_info(path) == BookInfo("Plain")
    assert not list(tmp_path.glob(".*saving"))


def test_epub3_details_saved_and_other_people_kept(tmp_path):
    import zipfile

    from media_manager.books.edit import write_info

    path = str(tmp_path / "b3.epub")
    _epub3(path)
    write_info(path, BookInfo("New Title", "New Author", "Saga", "3", "2001"))
    assert epub_info(path) == BookInfo("New Title", "New Author", "Saga", "3", "2001")
    with zipfile.ZipFile(path) as z:
        opf = z.read("OEBPS/content.opf").decode()
        assert z.read("OEBPS/t.xhtml") == b"<html>text</html>"
    assert "An Illustrator" in opf and "Author, Old" not in opf  # the old author's file-as went with them
    assert "2001-02-03" in opf  # the same year: the full date kept
    assert 'property="belongs-to-collection"' in opf and 'property="group-position"' in opf
    assert "ns0:" not in opf and opf.count("<package") == 1 and "<package xmlns=" in opf
    from xml.etree import ElementTree

    assert ElementTree.fromstring(opf.encode()).tag == "{http://www.idpf.org/2007/opf}package"


def test_pdf_details_saved_into_the_book(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.books.edit import write_info

    path = str(tmp_path / "k.pdf")
    _pdf(path, "Old")
    write_info(path, BookInfo("Knitting Basics", "A. Knitter", "Crafts", "2", "2019"))
    assert pdf_info(path) == BookInfo("Knitting Basics", "A. Knitter", "Crafts", "2", "2019")
    assert pdf_cover(path, 100) is not None
    write_info(path, BookInfo("Knitting Basics"))
    assert pdf_info(path) == BookInfo("Knitting Basics")


def test_editing_cells_saves_into_the_book(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from media_manager.books.window import BooksWindow
    from media_manager.settings import MediaSettings

    lib = tmp_path / "Books"
    lib.mkdir()
    epub(str(lib / "Dune by Frank Herbert.epub"))  # nothing inside: read from its name
    w = BooksWindow(MediaSettings.load())
    w.open_entry({"path": str(lib), "label": "Books"})
    assert _wait(lambda: w.table.rowCount() == 1)
    warnings = []
    monkeypatch.setattr("media_manager.books.window.QMessageBox.warning", lambda *a: warnings.append(a[2]))

    w.table.item(0, 3).setText("Dune Chronicles #1")
    assert _wait(lambda: epub_info(str(lib / "Dune by Frank Herbert.epub")).series == "Dune Chronicles")
    # the shown title and author went in with it
    assert epub_info(str(lib / "Dune by Frank Herbert.epub")) == BookInfo("Dune", "Frank Herbert",
                                                                          "Dune Chronicles", "1")
    assert _wait(lambda: w.table.item(0, 3).text() == "Dune Chronicles 1")
    w.table.item(0, 4).setText("1965")
    assert _wait(lambda: w.table.item(0, 4).text() == "1965")
    w.table.item(0, 2).setText("F. Herbert")
    assert _wait(lambda: w.table.item(0, 5).text() == "F. Herbert - Dune.epub")
    assert _wait(lambda: epub_info(str(lib / "Dune by Frank Herbert.epub")) == BookInfo(
        "Dune", "F. Herbert", "Dune Chronicles", "1", "1965"))  # (quick changes one after another: all kept)

    w.table.item(0, 4).setText("65")  # not a year
    assert warnings and _wait(lambda: w.table.item(0, 4).text() == "1965")
    w.table.item(0, 1).setText("  ")  # a title is needed
    assert len(warnings) == 2 and _wait(lambda: w.table.item(0, 1).text() == "Dune")
    assert not w.table.item(0, 0).flags() & Qt.ItemFlag.ItemIsEditable
    w.close()
