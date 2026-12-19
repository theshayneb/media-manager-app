"""Bug 46: tag chunks don't each rebuild the grid."""

from types import SimpleNamespace

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from media_manager import meta_batch


class _Model:
    all_items = list(range(40000))
    meta_cache = SimpleNamespace(save=lambda: None)

    def needs_regroup_for_meta(self):
        return True

    def set_meta(self, metas):
        return True


class _Photos(QObject):
    def __init__(self):
        super().__init__()
        self.model = _Model()
        self.bg = SimpleNamespace(pending=0)
        self.regroups = 0

    def _meta_loaded(self, metas, error):  # (Photo Manager's own, shortened)
        if self.model.set_meta(metas) and self.model.needs_regroup_for_meta():
            self.regroups += 1000  # (must never happen: the wrapper says no)

    def regroup(self):
        self.regroups += 1


def test_chunks_share_one_rebuild():
    QApplication.instance() or QApplication([])
    photos = _Photos()
    batch = meta_batch.MetaBatch(photos)
    photos.bg.pending = 399
    for _ in range(399):  # (chunks still to come: no rebuild yet)
        photos._meta_loaded({"a": 1}, None)
        photos.bg.pending -= 1
    assert photos.regroups == 0 and batch.timer.isActive()
    photos._meta_loaded({"a": 1}, None)  # the last chunk: rebuilt now, once
    assert photos.regroups == 1 and not batch.timer.isActive()
    assert "set_meta" not in vars(photos.model)  # (the model's own methods back)
    assert meta_batch.wait_ms(40000) == 5500 and meta_batch.wait_ms(10) == 1501


def test_a_write_goes_ahead_of_queued_tag_reads():
    """Bug 49: a keyword click waited behind the Library's 320 tag-reading chunks (one thread, in order)."""
    import threading

    from photo_manager.ui.workers import Background

    app = QApplication.instance() or QApplication([])
    bg = Background(threads=1)
    gate = threading.Event()
    order = []
    bg.run(lambda: gate.wait(5), lambda _r, _e: order.append("busy"))  # (a chunk being read now)
    for n in range(5):
        bg.run(lambda n=n: n, lambda r, _e: order.append(f"read {r}"), priority=-1)
    bg.run(lambda: "write", lambda r, _e: order.append(r))
    gate.set()
    bg.wait(5000)
    for _ in range(50):
        app.processEvents()
    assert order[:2] == ["busy", "write"] and len(order) == 7
    assert order[2:] == [f"read {n}" for n in range(5)]  # (the reads still in order)
