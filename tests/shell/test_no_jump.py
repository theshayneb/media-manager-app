"""0.7.123 (the user saw Details shrink, then jump back, at each switch): every width it takes while a switch is laid
out is its one width."""
import time

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication


class Widths(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[tuple[str, int]] = []

    def eventFilter(self, obj, event):  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() == QEvent.Type.Resize and obj.isVisible():
            self.seen.append((obj.objectName(), obj.width()))
        return False


def _wait(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()


def test_details_never_drawn_at_another_width(tmp_path):
    from media_manager.shell import DETAILS_KEY
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    win.show_kind("music")
    _wait(0.4)
    win.media.dock_sizes[DETAILS_KEY] = 420
    win.media.dock_sizes["media-folders"] = 230
    win.show_kind("photos")
    _wait(0.4)
    widths = Widths()
    for dock in (win.details_dock, win.tags_dock, win.folders_dock):
        dock.installEventFilter(widths)
    for kind in ("music", "photos", "movies", "music", "photos"):
        win.show_kind(kind)
        _wait(0.4)
    want = {win.details_dock.objectName(): 420, win.tags_dock.objectName(): 420, win.folders_dock.objectName(): 230}
    assert widths.seen and all(abs(w - want[name]) <= 2 for name, w in widths.seen), widths.seen
    assert win.details_dock.maximumWidth() > 10000  # (let go after: still draggable)
    win.close()
