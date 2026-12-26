"""Bug 53, part 2 (0.7.142): the user still saw Project Life (21 photos) open grouped wrongly, then regroup a couple
of seconds later; here it opens grouped at once. For SEEN_S seconds after a Photos folder opens, this notes in
cache_dir()/open.log what the grid was given (photos known from the meta cache, and why the others weren't), each
regroup (groups, when, who asked) and each tag chunk that changed a photo (its date or label before and after).
Nothing is changed; the log only says what happens."""

from __future__ import annotations

import os
import time
import traceback

SEEN_S = 20.0
KEEP_LINES = 800


class OpenLog:
    def __init__(self, photos) -> None:  # type: ignore[no-untyped-def]
        self.photos = photos
        self.opened = 0.0
        self.lines: list[str] = []
        model = photos.model
        open_folder, load_folder, regroup = photos.open_folder, model.load_folder, model.regroup
        meta_loaded = photos._meta_loaded

        def opening(folder: str) -> None:
            self.opened = time.monotonic()
            self._note(f"=== open {folder}  (group {photos.model.group_by}, sort {photos.model.sort_by})")
            open_folder(folder)
            self._note(f"open done: {self._groups()}")
            self._flush()

        def loading(folder: str) -> None:
            load_folder(folder)
            if self._watching():
                self._note(self._known(folder))

        def regrouping() -> None:
            regroup()
            if self._watching():
                self._note(f"regroup ({self._caller()}): {self._groups()}")
                self._flush()

        def loaded(metas, error) -> None:  # type: ignore[no-untyped-def]
            if not self._watching() or not metas:
                meta_loaded(metas, error)
                return
            before = {p: self._item_meta(p) for p in metas}
            meta_loaded(metas, error)
            changed = []
            for p, old in before.items():
                new = self._item_meta(p)
                if self._short(old) != self._short(new):
                    changed.append(f"{os.path.basename(p)}: {self._short(old)} → {self._short(new)}")
            self._note(f"tags read for {len(metas)}, changed {len(changed)}"
                       + (": " + "; ".join(changed[:8]) if changed else ""))
            self._flush()

        photos.open_folder, model.load_folder, model.regroup = opening, loading, regrouping
        photos._meta_loaded = loaded

    # -------------------------------------------------------------- what's noted
    def _watching(self) -> bool:
        return self.opened and time.monotonic() - self.opened < SEEN_S

    def _item_meta(self, path):  # type: ignore[no-untyped-def]
        item = self.photos.model.item(path)
        return item.meta if item is not None else None

    @staticmethod
    def _short(meta) -> str:  # type: ignore[no-untyped-def]
        if meta is None:
            return "unread"
        when = meta.date_taken.strftime("%Y-%m-%d %H:%M") if meta.date_taken else "no date"
        return f"{when} ({meta.date_source or '-'})" + (f" label {meta.label}" if meta.label else "")

    def _known(self, folder: str) -> str:
        model = self.photos.model
        cache = model.meta_cache.entries
        missed = []
        known = 0
        for item in model.all_items:
            if item.meta is not None:
                known += 1
                continue
            entry = cache.get(os.path.normcase(item.path))
            if not entry:
                why = "not in the cache"
            elif entry[0] != item.size:
                why = f"size {entry[0]} → {item.size}"
            elif entry[1] != item.mtime:
                why = f"modified {entry[1]} → {item.mtime}"
            else:
                why = "cache entry unreadable"
            missed.append(f"{os.path.basename(item.path)} ({why})")
        hide = getattr(self.photos, "hide_labelled", None)  # (Project Life hides labelled photos)
        hidden = sum(1 for i in model.all_items if not hide(i)) if hide is not None else 0
        return (f"listed {len(model.all_items)}, known {known}, labelled hidden {hidden}, cache has {len(cache)}"
                + (f"; not known: {', '.join(missed[:12])}" if missed else ""))

    def _groups(self) -> str:
        from photo_manager.ui.grid import GroupHeader

        out, title, count = [], None, 0
        for row in self.photos.model.rows:
            if isinstance(row, GroupHeader):
                if title is not None:
                    out.append(f"{title} ({count})")
                title, count = row.title, 0
            else:
                count += 1
        if title is not None:
            out.append(f"{title} ({count})")
        return " | ".join(out[:10]) + (f" | … {len(out)} groups" if len(out) > 10 else "") or "no groups"

    @staticmethod
    def _caller() -> str:
        here = os.path.dirname(__file__)
        calls = [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in traceback.extract_stack()[:-3]
                 if (f.filename.startswith(here) or "photo_manager" in f.filename)
                 and not f.filename.endswith("open_log.py")]
        return " → ".join(calls[-4:])

    def _note(self, text: str) -> None:
        ms = int((time.monotonic() - self.opened) * 1000) if self.opened else 0
        self.lines.append(time.strftime("%H:%M:%S ") + f"+{ms} ms  {text}")

    def _flush(self) -> None:
        if not self.lines:
            return
        try:
            from .settings import cache_dir

            path = cache_dir() / "open.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
            path.write_text("\n".join([*old, *self.lines][-KEEP_LINES:]) + "\n", encoding="utf-8")
        except OSError:
            pass
        self.lines = []
