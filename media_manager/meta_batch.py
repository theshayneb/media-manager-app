"""Bug 46: Photos reads tags in chunks of 100, and each chunk that changed a date rebuilt the whole grid (a model
reset). With 40,000 photos that is about 400 rebuilds in a row, so the grid flashed for many minutes.
Here a chunk's rebuild waits: one rebuild every few seconds while chunks are still coming, and one right away when
the last one has come. Photo Manager is not changed: its _meta_loaded is wrapped."""

from __future__ import annotations

from PySide6.QtCore import QTimer

MIN_WAIT_MS = 1500
WAIT_PER_PHOTO_MS = 0.1  # (40,000 photos: about 5.5 s between rebuilds)
MAX_WAIT_MS = 8000
SAVE_EVERY_MS = 60_000  # Bug 49: the tags read so far are kept every minute (Photo Manager saved them only 5 s after
#                        the last chunk, so a long first read closed half way kept nothing)


def wait_ms(count: int) -> int:
    return int(min(MAX_WAIT_MS, MIN_WAIT_MS + count * WAIT_PER_PHOTO_MS))


class MetaBatch:
    def __init__(self, photos) -> None:  # type: ignore[no-untyped-def]
        self.photos = photos
        self.dirty = False
        self.timer = QTimer(photos)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.flush)
        self.saver = QTimer(photos)
        self.saver.timeout.connect(photos.model.meta_cache.save)  # (does nothing when nothing new was read)
        self.saver.start(SAVE_EVERY_MS)
        self._original = photos._meta_loaded
        photos._meta_loaded = self._meta_loaded

    def _meta_loaded(self, metas, error) -> None:  # type: ignore[no-untyped-def]
        model = self.photos.model
        wanted = model.needs_regroup_for_meta()
        seen = {"changed": False}
        real_set = model.set_meta

        def set_meta(m):  # type: ignore[no-untyped-def]
            changed = real_set(m)
            seen["changed"] = seen["changed"] or bool(changed)
            return changed

        model.set_meta = set_meta
        model.needs_regroup_for_meta = lambda: False
        try:
            self._original(metas, error)
        finally:
            del model.set_meta, model.needs_regroup_for_meta  # (the class's own again)
        if seen["changed"] and wanted:
            self.dirty = True
        if not self.dirty:
            return
        if self.photos.bg.pending <= 0:  # (the last chunk: rebuild now)
            self.flush()
        elif not self.timer.isActive():
            self.timer.start(wait_ms(len(model.all_items)))

    def flush(self) -> None:
        self.timer.stop()
        if not self.dirty:
            return
        self.dirty = False
        if self.photos.model.needs_regroup_for_meta():
            self.photos.regroup()
