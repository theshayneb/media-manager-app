"""Photos › 👤 People: the review window (the user's approved mock-up) and the background looking-through.
Nothing is tagged without the user's yes."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .store import Store, Suggestion

PAGE = 50  # suggestions shown at a time (the user's request, 0.7.96)
RESCAN_EVERY_MS = 30 * 60 * 1000


def _vault_people(chosen: str) -> list[str]:
    from .. import obsidian

    try:
        return obsidian.people(obsidian.people_folder(obsidian.vault(chosen)))
    except Exception:  # noqa: BLE001 - the vault can't be read now: next time
        return []


def obsidian_add(current: list[str], found: list[str], removed: list[str]) -> list[str]:
    from .. import obsidian

    return obsidian.add_people(current, found, removed)


class _Relay(QObject):
    progress = Signal(int, int)
    finished = Signal(int)
    suggested = Signal(object, object)
    found = Signal(object)  # the Obsidian vault's people (read in the background)


class People(QObject):
    """Looks through the Pictures folder in the background and keeps the suggestions up to date."""

    changed = Signal()  # new suggestions (or a scan's progress)

    def __init__(self, media, photos, store: Store) -> None:  # type: ignore[no-untyped-def]
        super().__init__(photos)
        self.media, self.photos, self.store = media, photos, store
        self.suggestions: dict[str, list[Suggestion]] = {}
        self.learned: dict[str, int] = {}
        self.progress = (0, 0)
        self.online_only = 0
        self.scan = None
        self._relay = _Relay()
        self._relay.progress.connect(self._progress)
        self._relay.finished.connect(self._finished)
        self._relay.suggested.connect(self._suggested)
        self._relay.found.connect(lambda found: self.from_obsidian(found))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.start_scan)
        self.timer.start(RESCAN_EVERY_MS)
        QTimer.singleShot(45_000, self.start_scan)  # (not while the app is starting)
        QTimer.singleShot(2_000, self.refresh)      # what was found before, at once

    @property
    def waiting(self) -> int:
        return sum(len(v) for v in self.suggestions.values())

    def start_scan(self) -> None:
        from .scan import Scan, pictures_folder

        folder = pictures_folder()
        if folder is None or self.scan is not None:
            return
        from photo_manager.app import start_exiftool

        relay = self._relay
        self.scan = scan = Scan(self.store, folder, None)

        def work() -> None:
            et = None
            try:
                et = start_exiftool(self.photos.settings)
                scan.et = et
                last = [0.0]

                def progress(done: int, total: int) -> None:
                    if time.monotonic() - last[0] > 1 or done == total:
                        last[0] = time.monotonic()
                        relay.progress.emit(done, total)

                n = scan.run(progress)
            except Exception:  # noqa: BLE001 - try again next time
                n = 0
            finally:
                if et is not None:
                    et.close()
            try:
                relay.finished.emit(n)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def stop(self) -> None:
        if self.scan is not None:
            self.scan.stop()

    def _progress(self, done: int, total: int) -> None:
        self.progress = (done, total)
        self.changed.emit()

    def _finished(self, n: int) -> None:
        self.online_only = self.scan.online_only if self.scan else 0
        self.scan = None
        self.progress = (0, 0)
        self.refresh()

    def refresh(self) -> None:
        """The suggestions worked out again (in the background). The Obsidian vault's #people notes join the list
        first (the user's request, 0.7.128) — read on the same background thread (0.7.131: reading the vault on the
        window's thread froze the app at start)."""
        people = list(self.media.face_people)
        removed = list(getattr(self.media, "face_removed", []) or [])
        chosen = getattr(self.media, "obsidian_vault", "")
        relay = self._relay

        def work() -> None:
            found = _vault_people(chosen)
            out, learned = self.store.suggestions(obsidian_add(people, found, removed))
            try:
                relay.found.emit(found)
                relay.suggested.emit(out, learned)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def from_obsidian(self, found: list[str] | None = None) -> list[str]:
        """Names of #people notes not on the list yet (nor removed by the user) added to it (found: already read)."""
        if found is None:
            found = _vault_people(getattr(self.media, "obsidian_vault", ""))
        old = list(self.media.face_people)
        new = obsidian_add(old, found, list(getattr(self.media, "face_removed", []) or []))
        if len(new) != len(old):
            self.media.face_people = new
            self.media.save()
            self.changed.emit()
        return new[len(old):]

    def _suggested(self, out, learned) -> None:  # type: ignore[no-untyped-def]
        self.suggestions, self.learned = out, learned
        self.changed.emit()

    def status(self) -> str:
        done, total = self.progress
        if total:
            return f"Looking for faces: {done:,} of {total:,} photos…"
        return ""


class FaceCard(QFrame):
    """One suggested face: the photo with the face outlined, its name, how sure, ✓ Yes / ✕ No."""

    answered = Signal()

    def __init__(self, s: Suggestion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.s = s
        self.answer: bool | None = None
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFixedWidth(170)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(2)
        self.pic = QLabel()
        self.pic.setFixedSize(160, 120)
        self.pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.pic)
        import os

        name = QLabel(os.path.basename(s.path))
        name.setToolTip(s.path)
        name.setStyleSheet("font-size: 11px;")
        name.setMaximumWidth(160)
        lay.addWidget(name)
        sure = QLabel(s.sureness)
        sure.setStyleSheet("color: #9a9ea6; font-size: 11px;")
        lay.addWidget(sure)
        row = QHBoxLayout()
        self.yes, self.no = QPushButton("✓ Yes"), QPushButton("✕ No")
        for b in (self.yes, self.no):
            b.setCheckable(True)
            row.addWidget(b)
        self.yes.clicked.connect(lambda: self._set(True))
        self.no.clicked.connect(lambda: self._set(False))
        lay.addLayout(row)
        QTimer.singleShot(0, self._load)

    def _load(self) -> None:
        """The photo, small, with the face outlined (and centred on it if the photo is big)."""
        try:
            from PIL import Image, ImageOps

            from photo_manager.core import thumbs  # noqa: F401  (HEIC)

            with Image.open(self.s.path) as im:
                im = ImageOps.exif_transpose(im)
                im.draft("RGB", (640, 640))
                im = im.convert("RGB")
                x, y, w, h = self.s.box
                # around the face: three times its size, so who it is (and where) can be seen
                cx, cy = (x + w / 2) * im.width, (y + h / 2) * im.height
                side = max(w * im.width, h * im.height) * 3
                left = max(0, min(im.width - side, cx - side / 2))
                top = max(0, min(im.height - side * 0.75, cy - side * 0.375))
                crop = (int(left), int(top), int(min(im.width, left + side)), int(min(im.height, top + side * 0.75)))
                part = im.crop(crop)
                part.thumbnail((160, 120))
                data = part.tobytes("raw", "RGB")
                qi = QImage(data, part.width, part.height, part.width * 3, QImage.Format.Format_RGB888).copy()
                sx, sy = part.width / (crop[2] - crop[0]), part.height / (crop[3] - crop[1])
                p = QPainter(qi)
                p.setPen(QPen(QColor("#e2b04a"), 2))
                p.drawRect(QRectF((x * im.width - crop[0]) * sx, (y * im.height - crop[1]) * sy,
                                  w * im.width * sx, h * im.height * sy))
                p.end()
                self.pic.setPixmap(QPixmap.fromImage(qi))
        except Exception:  # noqa: BLE001
            self.pic.setText("(can't show it)")

    def _set(self, yes: bool) -> None:
        self.answer = None if self.answer is yes else yes
        self.yes.setChecked(self.answer is True)
        self.no.setChecked(self.answer is False)
        # Yes = green, No = red (the user's request), nothing = no border
        colour = {True: "#30a050", False: "#c9473b"}.get(self.answer)
        self.setStyleSheet(f"FaceCard {{ border: 2px solid {colour}; }}" if colour else "")
        self.answered.emit()


class PeopleWindow(QWidget):
    def __init__(self, people: People, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.people = people
        self.setWindowTitle("People")
        self.resize(1000, 640)
        lay = QVBoxLayout(self)
        split = QSplitter()
        lay.addWidget(split, 1)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(lambda _r: self._show())
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        self.again = ""  # the person whose face is being chosen again (0.7.105)
        ll.addWidget(self.list, 1)
        learn = QPushButton("＋ Learn someone else…")
        learn.setToolTip("Pick a keyword you use for them")
        learn.clicked.connect(self._learn)
        ll.addWidget(learn)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel()
        self.head.setStyleSheet("font-size: 16px; font-weight: 600;")
        rl.addWidget(self.head)
        self.hint = QLabel()
        self.hint.setStyleSheet("color: #9a9ea6;")
        self.hint.setWordWrap(True)
        rl.addWidget(self.hint)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        rl.addWidget(self.scroll, 1)
        foot = QHBoxLayout()
        self.all_yes = QPushButton("✓ Yes to all shown")
        self.all_yes.clicked.connect(self._all_yes)
        foot.addWidget(self.all_yes)
        self.all_no = QPushButton("✕ No to all shown")
        self.all_no.clicked.connect(self._all_no)
        foot.addWidget(self.all_no)
        foot.addStretch(1)
        self.counts = QLabel()
        self.counts.setStyleSheet("color: #9a9ea6;")
        foot.addWidget(self.counts)
        from ..edit_view import primary

        self.tag = primary(QPushButton("Save choices"), "save_close")  # one name, blue (the user's request)
        self.tag.setDefault(True)
        self.tag.clicked.connect(self._tag)
        foot.addWidget(self.tag)
        rl.addLayout(foot)
        from .show_me import ShowMe

        self.show_me = ShowMe(people)  # someone not learned yet: "Show me <person>" (0.7.102)
        self.show_me.learned.connect(self._chosen_again)
        self.pages = QStackedWidget()
        self.pages.addWidget(right)
        self.pages.addWidget(self.show_me)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.addWidget(self.pages)
        split.addWidget(holder)
        split.setSizes([230, 770])
        self.status = QLabel()
        self.status.setStyleSheet("color: #9a9ea6;")
        lay.addWidget(self.status)
        self.cards: list[FaceCard] = []
        people.changed.connect(self._update)
        self._update()

    def _person(self) -> str:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else ""

    def _update(self) -> None:
        current = self._person()
        self.list.blockSignals(True)
        self.list.clear()
        for person in sorted(self.people.media.face_people, key=str.casefold):
            key = person.lower()
            n = len(self.people.suggestions.get(key, []))
            item = QListWidgetItem(f"{person}   {n} waiting" if n else
                                   f"{person}   not learned yet" if self.people.learned.get(key) == 0 else person)
            item.setToolTip(f"learned from {self.people.learned.get(key, 0)} photos")
            item.setData(Qt.ItemDataRole.UserRole, person)
            self.list.addItem(item)
            if person == current:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        extra = f"  ·  {self.people.online_only:,} photos are only in OneDrive (not on this PC), so they weren't " \
                "looked at." if self.people.online_only else ""
        self.status.setText((self.people.status() or "Looked through your Pictures folder.") + extra)
        if not self.cards and not self.again and (self.pages.currentWidget() is not self.show_me or
                                                   self.people.learned.get(self._person().lower())):
            self._show()

    def _show(self) -> None:
        person = self._person()
        key = person.lower()
        suggestions = self.people.suggestions.get(key, [])[:PAGE]
        learned = self.people.learned.get(key, 0)
        if self.again and self.again != person:
            self.again = ""  # (another person picked: choosing again given up)
        if person and (self.again or (key in self.people.learned and not learned)):
            self.cards = []
            self.show_me.set_person(person, again=bool(self.again))
            self.pages.setCurrentWidget(self.show_me)
            return
        self.pages.setCurrentIndex(0)
        self.head.setText(f"Is this {person}?" if person else "")
        if not learned:
            self.hint.setText(f"Not learned yet: no photo with the keyword \"{person}\" and only one face in it "
                              "has been found yet. Tag a few clear photos of them; they're learned at the next look.")
        else:
            total = len(self.people.suggestions.get(key, []))
            self.hint.setText(f"{total} photo{'s' if total != 1 else ''} without the \"{person}\" keyword, best "
                              f"matches first (learned from {learned} photo{'s' if learned != 1 else ''}).")
        host = QWidget()
        grid = QGridLayout(host)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.cards = []
        cols = max(1, (self.scroll.viewport().width() - 10) // 180)
        for n, s in enumerate(suggestions):
            card = FaceCard(s)
            card.answered.connect(self._counts)
            grid.addWidget(card, n // cols, n % cols)
            self.cards.append(card)
        self.scroll.setWidget(host)
        self._counts()

    def _counts(self) -> None:
        yes = sum(1 for c in self.cards if c.answer is True)
        no = sum(1 for c in self.cards if c.answer is False)
        self.counts.setText(f"{yes} yes, {no} no" if (yes or no) else "")
        self.tag.setEnabled(bool(yes or no))
        self.tag.setToolTip(f"Tag {yes} photo{'s' if yes != 1 else ''} and keep {no} no{'s' if no != 1 else ''}"
                            if yes or no else "Say yes or no to some first")
        self.tag.setEnabled(bool(yes or no))
        self.all_yes.setEnabled(bool(self.cards))
        self.all_no.setEnabled(bool(self.cards))

    def _all_yes(self) -> None:
        for c in self.cards:
            if c.answer is not True:
                c._set(True)

    def _all_no(self) -> None:
        for c in self.cards:
            if c.answer is not False:
                c._set(False)

    def _tag(self) -> None:
        """The yes ones get the person's keyword (as Details › Keywords adds it); every answer is remembered."""
        from photo_manager.core.metadata import keyword_args

        person = self._person()
        yes = [c.s for c in self.cards if c.answer is True]
        for c in self.cards:
            if c.answer is not None:
                self.people.store.answer(person, c.s.path, c.s.face, c.answer)
        if yes:
            paths = list(dict.fromkeys(s.path for s in yes))
            self.people.photos.write_metadata([(p, keyword_args(p, add=[person])) for p in paths],
                                              f"keyword {person} (People)")
            for p in paths:  # not suggested again while the photo waits to be looked at again
                self.people.store.add_keyword(p, person)
        self.cards = []
        self.people.refresh()

    def _list_menu(self, pos) -> None:  # type: ignore[no-untyped-def]
        item = self.list.itemAt(pos)
        if item is None:
            return
        from PySide6.QtWidgets import QMenu

        person = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.addAction("Choose their face again…", lambda: self.choose_again(person))
        menu.addSeparator()
        menu.addAction(f"Remove {person} from People…", lambda: self.remove_person(person))
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def remove_person(self, person: str, ask: bool = True) -> None:
        """Off the People list (the user's request, 0.7.127): no more suggestions for them. Their keyword stays in
        the photos, and their answers are kept, so learning them again starts where it stopped."""
        if ask and QMessageBox.question(
                self, "People", f"Stop looking for {person}?\n\nTheir keyword stays in your photos; "
                "＋ Learn someone else brings them back.") != QMessageBox.StandardButton.Yes:
            return
        key = person.lower()
        media = self.people.media
        media.face_people = [p for p in media.face_people if p.lower() != key]
        removed = list(getattr(media, "face_removed", []) or [])
        if key not in removed:
            media.face_removed = [*removed, key]  # (not added back from Obsidian)
        media.save()
        if self.again.lower() == key:
            self.again = ""
        self.cards = []
        self._update()
        self.people.refresh()

    def choose_again(self, person: str) -> None:
        """The faces shown for them forgotten; "Show me" opens again (answers kept)."""
        self.people.store.forget_shown(person)
        self.again = person
        self.show_me.person = ""  # (shown from the start)
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) == person:
                self.list.blockSignals(True)
                self.list.setCurrentRow(row)
                self.list.blockSignals(False)
        self._show()
        self.people.refresh()

    def _chosen_again(self) -> None:
        self.again = ""

    def _learn(self) -> None:
        known = [k for k in self.people.store.all_keywords()
                 if k.lower() not in {p.lower() for p in self.people.media.face_people}]
        name, ok = QInputDialog.getItem(self, "Learn someone else", "The keyword you use for them:", known, 0, True)
        name = name.strip()
        if ok and name and name.lower() not in {p.lower() for p in self.people.media.face_people}:
            self.people.media.face_people.append(name)
            removed = getattr(self.people.media, "face_removed", None)
            if removed:
                self.people.media.face_removed = [p for p in removed if p != name.lower()]
            self.people.media.save()
            self.people.refresh()
