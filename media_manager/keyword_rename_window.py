"""Rename keyword (the user's approved mock-up, 0.7.108): right-click a keyword in Details › Keywords.

The dialog finds the photos with the keyword in Photos' tag cache (keyword_rename.find, in the background, with the
count of photos never read), then saves the new name into them ten at a time on Photos' write thread, so the user can
keep working; Stop ends it after the batch being saved. When every photo is done, the keyword sets (which the phone
gets at its next sync) and People (the person, their answers and shown faces) follow, if ticked.
"""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import keyword_rename

CHUNK = 10  # photos saved per job on Photos' write thread
WARN_STYLE = "QFrame#warn { background: #3a2f1c; border: 1px solid #6b5326; border-radius: 4px; }"


class _Relay(QObject):
    found = Signal(object, object)  # Found (real paths), folders line
    unread = Signal(int)


def _muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setProperty("hint", True)
    label.setStyleSheet("color: gray;")
    return label


def _real(path: str) -> str:
    """The cache keeps paths in Windows' lower case: the file's own spelling, for showing and saving."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


class RenameKeywordDialog(QDialog):
    def __init__(self, photos, media, old: str, people=None, roots: list[str] | None = None,  # type: ignore[no-untyped-def]
                 parent: QWidget | None = None) -> None:
        super().__init__(parent or photos)
        self.photos, self.media, self.old, self.people = photos, media, old, people
        self.setWindowTitle("Rename keyword")
        self.setMinimumWidth(420)
        self.entries = dict(getattr(photos.model.meta_cache, "entries", {}) or {})
        self.found: keyword_rename.Found | None = None
        self.done_n = 0
        self.stopped = False
        self.running = False
        self._closing = False
        self._relay = _Relay()
        self._relay.found.connect(self._found)
        self._relay.unread.connect(self._unread)

        self.pages = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.addWidget(self.pages)
        self.pages.addWidget(self._ask_page())
        self.pages.addWidget(self._run_page())

        old_ = old
        entries = self.entries
        relay = self._relay
        stop = lambda: self._closing  # noqa: E731

        def look() -> None:
            found = keyword_rename.find(entries, old_)
            found.paths = [_real(p) for p in found.paths]
            found.spellings = {_real(k): v for k, v in found.spellings.items()}
            line = keyword_rename.folders_line(found.paths)
            try:
                relay.found.emit(found, line)
            except RuntimeError:
                return
            n = keyword_rename.unread(roots or [], entries, stop=stop)
            try:
                relay.unread.emit(n)
            except RuntimeError:
                pass

        threading.Thread(target=look, daemon=True).start()

    # -- the question --

    def _ask_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(8)
        title = QLabel("Rename keyword")
        font = title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.2)
        title.setFont(font)
        v.addWidget(title)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.addWidget(_muted("Keyword"), 0, 0)
        grid.addWidget(QLabel(self.old), 0, 1)
        grid.addWidget(_muted("New name"), 1, 0)
        self.new_edit = QLineEdit(self.old)
        self.new_edit.selectAll()
        self.new_edit.textChanged.connect(self._update)
        self.new_edit.returnPressed.connect(lambda: self.go_btn.isEnabled() and self.start())
        grid.addWidget(self.new_edit, 1, 1)
        v.addLayout(grid)
        self.merge_note = _muted()
        self.merge_note.setWordWrap(True)
        v.addWidget(self.merge_note)
        self.found_label = QLabel("Looking for photos with it…")
        v.addWidget(self.found_label)
        self.folders_label = _muted()
        self.folders_label.setWordWrap(True)
        v.addWidget(self.folders_label)
        self.warn = QFrame()
        self.warn.setObjectName("warn")
        self.warn.setStyleSheet(WARN_STYLE)
        wv = QVBoxLayout(self.warn)
        wv.setContentsMargins(8, 6, 8, 6)
        self.warn_label = QLabel()
        self.warn_label.setWordWrap(True)
        wv.addWidget(self.warn_label)
        self.warn.setVisible(False)
        v.addWidget(self.warn)

        sets = keyword_rename.sets_with(self.photos.settings.keyword_sets, self.old)
        person = self.people is not None and keyword_rename.is_person(list(self.media.face_people), self.old)
        self.also = _muted("Also renamed in")
        v.addWidget(self.also)
        self.sets_box = QCheckBox(f"Keyword sets: {', '.join(sets)}")
        self.phone_box = QCheckBox("The phone's keyword sets (next sync)")
        self.people_box = QCheckBox(f"People: {self.old} → the new name")
        for box, shown in ((self.sets_box, bool(sets)), (self.phone_box, bool(sets)), (self.people_box, person)):
            box.setChecked(shown)
            box.setVisible(shown)
            v.addWidget(box)
        self.also.setVisible(bool(sets) or person)
        # The phone gets Photos' keyword sets: its box follows the sets box.
        self.phone_box.setEnabled(False)
        self.sets_box.toggled.connect(self.phone_box.setChecked)
        note = _muted("Each changed photo is saved again, so OneDrive uploads it again.")
        note.setWordWrap(True)
        v.addWidget(note)
        v.addSpacing(4)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.go_btn = QPushButton("Rename")
        self.go_btn.setProperty("primary", True)
        self.go_btn.setDefault(True)
        self.go_btn.clicked.connect(self.start)
        row.addWidget(cancel)
        row.addWidget(self.go_btn)
        v.addLayout(row)
        self._update()
        return page

    def new_name(self) -> str:
        return " ".join(self.new_edit.text().split())

    def _merging(self) -> bool:
        new = self.new_name()
        return bool(new) and new.casefold() != self.old.casefold() and keyword_rename.count_new(self.entries, new) > 0

    def _update(self) -> None:
        new = self.new_name()
        n = len(self.found.paths) if self.found else 0
        same = new == self.old
        if self._merging():
            have = keyword_rename.count_new(self.entries, new)
            self.merge_note.setText(f"“{new}” is already on {have:,} photo{'s' if have != 1 else ''}: these will "
                                    f"just have “{new}” (merged).")
            self.go_btn.setText(f"Merge into “{new}” ({n:,})")
        else:
            self.merge_note.setText("")
            self.go_btn.setText(f"Rename on {n:,} photo{'s' if n != 1 else ''}")
        self.merge_note.setVisible(bool(self.merge_note.text()))
        self.go_btn.setEnabled(bool(new) and not same and self.found is not None and "," not in new
                               and (n > 0 or self.sets_box.isChecked() or self.people_box.isChecked()))

    def _found(self, found: keyword_rename.Found, line: tuple[int, str]) -> None:
        self.found = found
        n = len(found.paths)
        folders, text = line
        self.found_label.setText(f"<b>{n:,} photo{'s' if n != 1 else ''}</b> have it" +
                                 (f", in {folders:,} folder{'s' if folders != 1 else ''}" if n else ""))
        self.folders_label.setText(text)
        self.folders_label.setVisible(bool(text))
        self._update()

    def _unread(self, n: int) -> None:
        if n:
            self.warn_label.setText(f"⚠  {n:,} photo{'s' if n != 1 else ''} haven't been read yet (online-only or "
                                    f"still reading): any of them with “{self.old}” won't change.")
        self.warn.setVisible(bool(n))

    # -- renaming --

    def _run_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(8)
        title = QLabel("Rename keyword")
        font = title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.2)
        title.setFont(font)
        v.addWidget(title)
        self.what = QLabel()
        v.addWidget(self.what)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        v.addWidget(self.bar)
        self.progress = _muted()
        self.progress.setWordWrap(True)
        v.addWidget(self.progress)
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setVisible(False)
        v.addWidget(self.result)
        v.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop)
        self.close_btn = QPushButton("Close")
        self.close_btn.setProperty("primary", True)
        self.close_btn.clicked.connect(self.accept)
        self.close_btn.setVisible(False)
        row.addWidget(self.stop_btn)
        row.addWidget(self.close_btn)
        v.addLayout(row)
        return page

    def start(self) -> None:
        if self.found is None or not self.go_btn.isEnabled():
            return
        self.new = self.new_name()
        self.what.setText(f"{self.old} → {self.new}")
        self.todo = list(self.found.paths)
        self.bar.setRange(0, max(1, len(self.todo)))
        self.bar.setValue(0)
        self.errors: list[tuple[str, str]] = []
        self.running = True
        self.pages.setCurrentIndex(1)
        self._next()

    def stop(self) -> None:
        self.stopped = True
        self.stop_btn.setEnabled(False)
        self.progress.setText("Stopping after the photos being saved…")

    def _next(self) -> None:
        total = len(self.found.paths) if self.found else 0
        self.bar.setValue(self.done_n)
        if self.stopped or self.done_n >= total:
            self._finish()
            return
        self.progress.setText(f"{self.done_n:,} of {total:,} photos…\nYou can keep working; it carries on in the "
                              "background.")
        chunk = self.todo[self.done_n:self.done_n + CHUNK]
        photos, new, spellings = self.photos, self.new, self.found.spellings
        from photo_manager.core.metadata import keyword_args

        jobs = [(p, keyword_args(p, add=[new], remove=[s for s in spellings.get(p, []) if s != new]))
                for p in chunk]
        photos._release_video(chunk)
        et = photos.et

        def work():  # type: ignore[no-untyped-def]
            errors = []
            for path, args in jobs:
                error = et.write(path, args) if et is not None else "ExifTool isn't available"
                if error:
                    errors.append((path, error))
            return errors, photos._read_meta(chunk)

        def done(result, error) -> None:  # type: ignore[no-untyped-def]
            if error:
                self.errors.append(("", error))
                self.stopped = True
            else:
                errors, metas = result
                self.errors += errors
                self._saved(metas)
            self.done_n += len(chunk)
            if not self._closing:
                self._next()

        photos.bg.run(work, done)

    def _saved(self, metas: dict) -> None:
        """Photos' model and tag cache learn the new keywords (photos in other folders too)."""
        model = self.photos.model
        cache = getattr(model, "meta_cache", None)
        for path, meta in metas.items():
            model.refresh_file(path)
            if cache is not None:
                try:
                    st = os.stat(path)
                    cache.put(path, st.st_size, st.st_mtime, meta)
                except OSError:
                    pass
        self.photos._meta_loaded(metas, None)

    def _finish(self) -> None:
        self.running = False
        total = len(self.found.paths) if self.found else 0
        saved = min(self.done_n, total) - len([e for e in self.errors if e[0]])
        complete = not self.stopped
        changed = []
        if complete and self.sets_box.isChecked():
            changed = keyword_rename.rename_in_sets(self.photos.settings.keyword_sets, self.old, self.new)
            keywords = self.photos.sidebar.keywords
            keywords._reload_sets()
        person = complete and self.people_box.isChecked() and self.people is not None
        if person:
            self.media.face_people[:] = keyword_rename.renamed_list(list(self.media.face_people), self.old, self.new)
            self.people.store.rename(self.old, self.new)
            save = getattr(self.media, "save", None)
            if save is not None:
                save()
            self.people.refresh()
        try:
            self.photos.settings.save()
            cache = getattr(self.photos.model, "meta_cache", None)
            if cache is not None:
                cache.save()
        except OSError:
            pass
        self.photos.refresh_sidebar()
        self.bar.setValue(self.done_n)
        if not self.isVisible():  # closed while it worked: the result shows again
            self.show()
        if complete:
            text = f"✓  Renamed “{self.old}” to “{self.new}” on {saved:,} photo{'s' if saved != 1 else ''}."
            also = [w for w, on in (("Keyword sets", bool(changed)), ("People", person)) if on]
            more = f"{' and '.join(also)} updated." if also else ""
        else:
            text = f"Stopped: {saved:,} of {total:,} photos renamed."
            more = "Rename it again to finish (keyword sets and People weren't changed)."
        if self.errors:
            failed = [e for e in self.errors if e[0]]
            lines = [f"• {os.path.basename(p)}: {e}" for p, e in failed[:5]] + \
                [f"• {e}" for p, e in self.errors if not p][:1]
            more = (more + "\n" if more else "") + f"{len(failed):,} couldn't be changed:\n" + "\n".join(lines)
        self.progress.setText(more)
        self.result.setText(text)
        self.result.setVisible(True)
        self.stop_btn.setVisible(False)
        self.close_btn.setVisible(True)
        self.close_btn.setFocus()

    def reject(self) -> None:  # Esc or ✕ while renaming: it carries on (Stop stops it)
        if self.running:
            self.hide()
            return
        self._closing = True
        super().reject()

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.running:
            event.ignore()
            self.hide()
            return
        self._closing = True
        super().closeEvent(event)


def roots_for(photos, media) -> list[str]:  # type: ignore[no-untyped-def]
    """Where "not read yet" photos are counted: the Library folder and the Folders list's photo folders."""
    from . import photo_library

    roots = [r for r in [photo_library.root(media)] if r] + list(photos.settings.favorites)
    out: list[str] = []
    for root in roots:
        norm = os.path.normcase(os.path.normpath(root))
        if os.path.isdir(root) and not any(norm == o or norm.startswith(o + os.sep) for o in
                                           (os.path.normcase(os.path.normpath(x)) for x in out)):
            out.append(root)
    return out


def open_rename(photos, media, old: str, people=None) -> RenameKeywordDialog:  # type: ignore[no-untyped-def]
    dialog = RenameKeywordDialog(photos, media, old, people, roots_for(photos, media))
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.show()
    return dialog
