"""Music › ⚙ › Obsidian song notes… (0.7.129, the user's approved mock-up) and the hook that makes a note for each
song Keep moved into the Library (song_notes.py)."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import obsidian, song_notes
from .cards import Card, Cards
from .edit_view import button_row, primary


class SongNotesDialog(QDialog):
    def __init__(self, media, parent: QWidget | None = None):  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.media = media
        self.setWindowTitle("Obsidian song notes")
        self.setMinimumWidth(560)
        panel = Cards()
        when = Card("When you Keep a song")
        self.on = QCheckBox("Make a note for it in Obsidian")
        self.on.setChecked(bool(media.song_notes_on))
        when.body.addWidget(self.on)
        hint = QLabel("One note per song. A note that's already there is left as it is.")
        hint.setProperty("hint", True)
        hint.setWordWrap(True)
        when.body.addWidget(hint)
        panel.box.addWidget(when)

        found = obsidian.vault(media.obsidian_vault)
        where = Card("Where", QLabel(f"your vault: {found}" if found else "no vault found yet"))
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        self.vault = QLineEdit(media.obsidian_vault or (str(found) if found else ""))
        self.folder = QLineEdit(media.song_notes_folder)
        self.folder.setPlaceholderText("the vault's top folder")
        self.template = QLineEdit(media.song_notes_template)
        self.template.setPlaceholderText("none: a plain song note")
        self.name = QLineEdit(media.song_notes_name or song_notes.DEFAULT_NAME)
        rows = [("Vault", self.vault, self._pick_vault), ("New notes in", self.folder, self._pick_folder),
                ("Template", self.template, self._pick_template), ("Note name", self.name, None)]
        for r, (label, edit, pick) in enumerate(rows):
            grid.addWidget(QLabel(label), r, 0)
            grid.addWidget(edit, r, 1, 1, 1 if pick else 2)
            if pick:
                browse = QPushButton("Browse…")
                browse.clicked.connect(pick)
                grid.addWidget(browse, r, 2)
        where.body.addLayout(grid)
        panel.box.addWidget(where)

        fills = Card("Fill-ins for the template")
        flow = QGridLayout()
        flow.setSpacing(4)
        for n, key in enumerate(song_notes.FILL_INS):
            chip = QPushButton("{{" + key + "}}")
            chip.setToolTip("Click to copy it")
            chip.clicked.connect(lambda _c=False, k=key: QApplication.clipboard().setText("{{" + k + "}}"))
            flow.addWidget(chip, n // 4, n % 4)
        fills.body.addLayout(flow)
        tip = QLabel("Click one to copy it. Anything else in the template is kept as it is.")
        tip.setProperty("hint", True)
        tip.setWordWrap(True)
        fills.body.addWidget(tip)
        panel.box.addWidget(fills)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.save_btn = primary(QPushButton("Save"), "save_close")
        self.save_btn.clicked.connect(self.save)
        foot = QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(button_row([cancel, self.save_btn]))
        layout = QVBoxLayout(self)
        layout.addWidget(panel)
        layout.addLayout(foot)

    def _vault(self) -> str:
        return self.vault.text().strip()

    def _inside(self, path: str) -> str:
        """A path inside the vault written relative to it (so it's the same on every PC)."""
        try:
            return str(Path(path).relative_to(self._vault())) if self._vault() else path
        except ValueError:
            return path

    def _pick_vault(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Your Obsidian vault", self._vault())
        if folder:
            self.vault.setText(os.path.normpath(folder))

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "New song notes go in", self._vault())
        if folder:
            self.folder.setText(self._inside(os.path.normpath(folder)))

    def _pick_template(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "The template note", self._vault(), "Notes (*.md)")
        if path:
            self.template.setText(self._inside(os.path.normpath(path)))

    def save(self) -> None:
        m = self.media
        found = obsidian.vault()
        vault = self._vault()
        m.obsidian_vault = "" if found and vault and os.path.normcase(vault) == os.path.normcase(str(found)) else vault
        m.song_notes_on = self.on.isChecked()
        m.song_notes_folder = self.folder.text().strip()
        m.song_notes_template = self.template.text().strip()
        m.song_notes_name = self.name.text().strip() or song_notes.DEFAULT_NAME
        m.save()
        self.accept()


def notes_for(media, paths: list[str]) -> tuple[list[Path], list[str]]:  # type: ignore[no-untyped-def]
    """A note for each kept song (when turned on): (notes made, problems)."""
    if not media.song_notes_on or not paths:
        return [], []
    from music_manager.core import tags

    vault = obsidian.vault(media.obsidian_vault)
    if vault is None:
        return [], ["the Obsidian vault wasn't found"]
    made, problems = [], []
    for path in paths:
        try:
            vals = song_notes.values(tags.read(path, with_details=True), path)
            note = song_notes.make_note(vault, media.song_notes_folder, media.song_notes_template,
                                        media.song_notes_name, vals)
            if note is not None:
                made.append(note)
        except Exception as exc:  # noqa: BLE001 - the song was kept all the same
            problems.append(f"{os.path.basename(path)}: {exc}")
    return made, problems


def install(shell):  # type: ignore[no-untyped-def]
    """After Music's Keep: the notes (Music's own _after_keep runs first, unchanged)."""
    music, media = shell.music, shell.media
    original = music._after_keep

    def after_keep(results, failures, next_row, playing):  # type: ignore[no-untyped-def]
        original(results, failures, next_row, playing)
        made, problems = notes_for(media, [dest for _item, (dest, _warnings) in results])
        if made or problems:
            words = f"Made {len(made)} Obsidian note{'' if len(made) == 1 else 's'}" if made else ""
            if problems:
                words += ("; " if words else "") + "no note for " + "; ".join(problems[:3])
            music.statusBar().showMessage(words, 8000)

    music._after_keep = after_keep
    return SongNotesDialog


def open_dialog(shell) -> None:  # type: ignore[no-untyped-def]
    SongNotesDialog(shell.media, shell).exec()
