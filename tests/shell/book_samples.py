"""Sample EPUBs (and their covers) for the Books tests."""
import io
import zipfile

from PIL import Image, ImageDraw

CONTAINER = ('<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
             'version="1.0"><rootfiles><rootfile full-path="OEBPS/content.opf" '
             'media-type="application/oebps-package+xml"/></rootfiles></container>')


def epub(path, title=None, authors=(), series=None, index=None, date=None, cover=None):
    meta = []
    if title:
        meta.append(f"<dc:title>{title}</dc:title>")
    for i, a in enumerate(authors):
        meta.append(f'<dc:creator opf:role="aut" id="c{i}">{a}</dc:creator>')
    if date:
        meta.append(f"<dc:date>{date}</dc:date>")
    if series:
        meta.append(f'<meta name="calibre:series" content="{series}"/>'
                    f'<meta name="calibre:series_index" content="{index}"/>')
    manifest = ""
    if cover:
        meta.append('<meta name="cover" content="cov"/>')
        manifest = '<item id="cov" href="images/cover.jpg" media-type="image/jpeg"/>'
    opf = f'''<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">{"".join(meta)}</metadata>
<manifest>{manifest}</manifest></package>'''
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", opf)
        if cover:
            z.writestr("OEBPS/images/cover.jpg", cover)


def cover(text, colour):
    im = Image.new("RGB", (600, 900), colour)
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 560, 860), outline=(255, 255, 255), width=6)
    y = 300
    for line in text.split("\n"):
        d.text((80, y), line, fill=(255, 255, 255))
        y += 80
    b = io.BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()
