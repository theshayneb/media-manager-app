"""Edit's Blur background (the user's approved mock-up): the subject found by u2netp, fixed with Keep sharp / Blur
strokes, saved like the other edits, and in Print size's copy too."""

import time

import numpy as np
import pytest
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication

from media_manager import blur
from media_manager.photo_edit import Turn


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _photo(w=400, h=300) -> Image.Image:
    """Stripes (sharp edges to blur) with a red disc in the middle (the subject)."""
    im = Image.new("RGB", (w, h), (200, 200, 200))
    d = ImageDraw.Draw(im)
    for x in range(0, w, 8):
        d.line([(x, 0), (x, h)], fill=(30, 30, 30), width=3)
    d.ellipse((w // 2 - 60, h // 2 - 60, w // 2 + 60, h // 2 + 60), fill=(220, 30, 30))
    return im


def _disc(size, r=60) -> np.ndarray:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    return (((xx - w / 2) ** 2 + (yy - h / 2) ** 2) <= r * r).astype(np.float32)


def _busy(im: Image.Image, box) -> float:
    """How much the pixels differ from their neighbours there (stripes: a lot; blurred: little)."""
    a = np.asarray(im.convert("L").crop(box), np.float32)
    return float(np.abs(np.diff(a, axis=1)).mean())


def test_upright_point_undoes_every_turn():
    im = Image.new("RGB", (40, 30))
    im.putpixel((5, 7), (255, 0, 0))
    for quarter in range(4):
        for mirror in (False, True):
            turn = Turn(quarter, mirror)
            shown = turn.image(im)
            [(x, y)] = [(x, y) for x in range(shown.width) for y in range(shown.height)
                        if shown.getpixel((x, y)) == (255, 0, 0)]
            fx, fy = blur.upright_point((x + 0.5) / shown.width, (y + 0.5) / shown.height, quarter, mirror)
            assert (int(fx * 40), int(fy * 30)) == (5, 7), turn


def test_the_background_is_blurred_and_strokes_fix_the_subject():
    im = _photo()
    subject = _disc(im.size)
    assert blur.apply_blur(im, blur.Blur(0), subject) is im  # strength 0: nothing
    out = blur.apply_blur(im, blur.Blur(60), subject)
    assert _busy(out, (0, 0, 80, 300)) < _busy(im, (0, 0, 80, 300)) / 4  # the stripes are blurred
    assert out.getpixel((200, 150)) == im.getpixel((200, 150))           # the subject isn't
    # (only the background's own colours are blurred: no red halo spreading out of the disc)
    r, g, b = out.getpixel((200 - 75, 150))
    assert r < g + 60
    # A Keep sharp stroke over the left edge, and a Blur stroke over the subject.
    strokes = [blur.Stroke(True, 0.05, [(0.02, 0.1), (0.02, 0.9)]), blur.Stroke(False, 0.05, [(0.5, 0.5)])]
    fixed = blur.apply_blur(im, blur.Blur(60, strokes), subject)
    assert _busy(fixed, (0, 60, 10, 240)) > _busy(out, (0, 60, 10, 240)) * 2   # kept sharp
    m = blur.mask(im.size, subject, strokes)
    assert m[150, 200] < 0.2 and m[150, 3] > 0.8 and m[150, 155] > 0.8  # (155: in the disc, off the Blur stroke)


def test_edges_soften_where_the_subject_meets_the_blur():
    im = _photo()
    subject = _disc(im.size)

    def border(edges: int) -> int:  # how many pixels along a line out of the disc are between sharp and blurred
        m = blur.mask(im.size, subject, [], edges)
        return int(((m[150, 200:] > 0.05) & (m[150, 200:] < 0.95)).sum())

    assert border(0) < border(blur.EDGES) < border(100)
    assert border(0) <= 4 and border(100) >= 12
    crisp = blur.apply_blur(im, blur.Blur(60, edges=0), subject)
    soft = blur.apply_blur(im, blur.Blur(60, edges=100), subject)
    assert crisp.getpixel((200, 150)) == im.getpixel((200, 150))  # the middle stays sharp either way
    assert soft.getpixel((200, 150)) == im.getpixel((200, 150))
    assert crisp.tobytes() != soft.tobytes()


@pytest.mark.skipif(blur.model_path() is None, reason="u2netp.onnx isn't in vendor/faces")
def test_the_model_finds_the_subject():
    found = blur.find_subject(_photo(800, 600))
    assert found.shape == (600, 800)
    assert found[300, 400] > 0.5 and found[20, 20] < 0.5


def test_blur_in_the_edit_window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent

    from media_manager import blur_tool
    from media_manager.app import build_window

    found = []
    monkeypatch.setattr(blur, "find_subject", lambda image: found.append(image.size) or _disc(image.size,
                                                                                             image.width * 0.15))
    monkeypatch.setattr(blur, "model_path", lambda: tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    _photo().save(pics / "a.jpg", quality=95)
    win = build_window()
    win.show()
    win.resize(1300, 850)
    win.media.print_folder = str(tmp_path / "Project Life")
    (tmp_path / "Project Life").mkdir()
    photos = win.photos
    _wait(lambda: False, 0.3)
    win.show_kind("photos")
    photos.open_folder(str(pics))
    photos.grid.select_paths([str(pics / "a.jpg")], current=str(pics / "a.jpg"))
    photos.edit_mode.toggle()
    view = win.edit.view
    tool = view.blur
    assert win.edit.active and not tool.open and not view.save_btn.isEnabled()

    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_B, Qt.KeyboardModifier.NoModifier))  # B
    assert tool.open and tool.bar.isVisible() and tool.button.isChecked()
    assert tool.state.strength == blur.STRENGTH and view.save_btn.isEnabled() and view.keep_btn.isEnabled()
    assert found  # the subject was found on the screen-sized photo

    # A Keep sharp stroke across the left edge, painted with the mouse.
    rect = view.view.picture_rect()
    start, end = QPointF(rect.left() + 3, rect.top() + 20), QPointF(rect.left() + 3, rect.bottom() - 20)

    def mouse(kind, at, button=Qt.MouseButton.LeftButton):
        return QMouseEvent(kind, at, at, button, button, Qt.KeyboardModifier.NoModifier)

    view.view.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, start))
    view.view.mouseMoveEvent(mouse(QEvent.Type.MouseMove, end))
    view.view.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, end))
    assert len(tool.state.strokes) == 1 and tool.state.strokes[0].keep
    assert tool.state.strokes[0].points[0][0] < 0.05
    assert view.view.split == 0.0  # (the compare line didn't move: the clicks were Blur's)
    tool.show_sharp.setChecked(True)
    assert not view.view.grab().isNull() and tool._wash() is not None
    tool.undo()
    assert tool.state.strokes == []
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_BracketRight, Qt.KeyboardModifier.NoModifier))
    assert tool.size.value() == round(blur_tool.BRUSH * 1.25)
    tool.strength.setValue(80)
    assert tool.state.strength == 80
    assert tool.state.edges == blur.EDGES and tool.edges.value() == blur.EDGES
    tool.edges.setValue(70)
    assert tool.state.edges == 70 and tool.edges_number.text() == "70"
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert not tool.open and tool.settings().strength == 80 and tool.settings().edges == 70  # Done: kept

    # Cancel takes back what was done since it was opened.
    tool.start()
    assert tool.edges.value() == 70  # (the slider shows the edit's own)
    tool.strength.setValue(20)
    tool.edges.setValue(5)
    tool.cancel()
    assert not tool.open and tool.state.strength == 80 and tool.state.edges == 70

    # Print size: the copy is blurred too.
    view.start_print()
    view.apply_print()
    assert _wait(lambda: not photos.bg.pending and list((tmp_path / "Project Life").glob("*.jpg")), 10)
    [copy] = list((tmp_path / "Project Life").glob("*.jpg"))
    with Image.open(copy) as im:
        assert im.size[0] > 0  # (a print copy at its size)

    # Saved like the other edits; the photo stays open (Save, keep editing), no blur on it now.
    win.edit.save_keep()
    assert _wait(lambda: not photos.bg.pending and tool.settings() is None, 10)
    with Image.open(pics / "a.jpg") as im:
        assert _busy(im, (0, 0, 80, 300)) < _busy(_photo(), (0, 0, 80, 300)) / 3
        r, g, b = im.convert("RGB").getpixel((200, 150))
        assert r > 180 and g < 80  # the subject is still red
    view.close_with_shortcut()
    win.close()


def test_print_size_copies_are_blurred_too(tmp_path, monkeypatch):
    from media_manager import print_size
    from media_manager.photo_edit import Adjustments

    monkeypatch.setattr(blur, "find_subject", lambda image: _disc(image.size, image.width * 0.15))
    src = tmp_path / "a.jpg"
    _photo().save(src, quality=95)
    size = print_size.BY_NAME["3x4"]
    plain = print_size.save_print(str(src), Adjustments(), Turn(), (0, 0, 225, 300), size, False, str(tmp_path / "o1"))
    blurred = print_size.save_print(str(src), Adjustments(), Turn(), (0, 0, 225, 300), size, False,
                                    str(tmp_path / "o2"), blur=blur.Blur(80))
    with Image.open(plain) as a, Image.open(blurred) as b:
        assert a.size == b.size
        box = (0, 0, a.width // 4, a.height)  # the left edge: background stripes
        assert _busy(b, box) < _busy(a, box) / 3
