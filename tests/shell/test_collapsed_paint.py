"""Bug 30: a photo in a collapsed group was drawn in the grid's top-left corner, over the headings, when its
thumbnail arrived (Qt repaints a hidden row where it "is": the corner)."""

from PIL import Image
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

from photo_manager.ui.grid import Item, PhotoModel, ThumbGrid


def test_a_collapsed_photo_is_never_drawn(tmp_path):
    QApplication.instance() or QApplication([])
    for name in ("PL 6x12 a.jpg", "3x12 b.jpg"):
        Image.new("RGB", (30, 40), "red").save(tmp_path / name)
    model = PhotoModel()
    grid = ThumbGrid(model)
    model.group_by = "size"
    model.load_folder(str(tmp_path))
    title = next(r.title for r in model.rows if not isinstance(r, Item))
    grid.toggle_group(title)  # the first group collapsed
    hidden = next(n for n, r in enumerate(model.rows) if isinstance(r, Item) and grid.isRowHidden(n))
    shown = next(n for n, r in enumerate(model.rows) if isinstance(r, Item) and not grid.isRowHidden(n))
    red = QPixmap(30, 40)
    red.fill(QColor("red"))
    for r in model.rows:
        if isinstance(r, Item):
            r.thumb = red  # its thumbnail arrived

    def painted(row: int) -> bool:
        image = QImage(300, 300, QImage.Format.Format_ARGB32)
        image.fill(QColor("black"))
        option = QStyleOptionViewItem()
        grid.initViewItemOption(option)
        option.rect = image.rect()
        painter = QPainter(image)
        grid.itemDelegate().paint(painter, option, model.index(row))
        painter.end()
        return any(image.pixelColor(x, y) != QColor("black") for x in range(0, 300, 10) for y in range(0, 300, 10))

    assert painted(shown)
    assert not painted(hidden)
