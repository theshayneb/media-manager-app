"""Photos › right-click a video › "QR code for print…": signs in to OneDrive the first time (a code, as on the
phone), gets the video's link, and saves the QR print into the print folder."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout

from .onedrive import DeviceCode, OneDrive


class _Relay(QObject):
    done = Signal(object, object)  # result, error


def _in_background(fn, then) -> None:  # type: ignore[no-untyped-def]
    relay = _Relay()

    def work() -> None:
        try:
            result, error = fn(), None
        except Exception as exc:  # noqa: BLE001
            result, error = None, exc
        try:
            relay.done.emit(result, error)
        except RuntimeError:
            pass

    relay.done.connect(then)
    relay.setParent(None)
    _keep.append(relay)
    threading.Thread(target=work, daemon=True).start()


_keep: list = []  # (the relays, while their work runs)


class SignInDialog(QDialog):
    """Sign in to OneDrive on this PC, once: enter the code on any device."""

    def __init__(self, drive: OneDrive, parent=None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.drive = drive
        self.code: DeviceCode | None = None
        self.setWindowTitle("Sign in to OneDrive")
        lay = QVBoxLayout(self)
        self.text = QLabel("Getting a sign-in code from Microsoft…")
        self.text.setWordWrap(True)
        lay.addWidget(self.text)
        self.big = QLabel()
        self.big.setStyleSheet("font-size: 28px; font-weight: 700;")
        self.big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.big.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.big)
        self.open_btn = QPushButton("Copy the code and open the page")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open)
        lay.addWidget(self.open_btn)
        note = QLabel("Once (it's remembered). The video's link is made in your OneDrive: anyone who scans the code "
                      "can watch that video, nothing else.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #9a9ea6;")
        lay.addWidget(note)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._check)
        _in_background(drive.start_sign_in, self._got_code)

    def _got_code(self, code, error) -> None:  # type: ignore[no-untyped-def]
        if error:
            self.text.setText(f"Couldn't reach Microsoft: {error}")
            return
        self.code = code
        self.text.setText(f"On any device, go to {code.url} and enter this code:")
        self.big.setText(code.user_code)
        self.open_btn.setEnabled(True)
        self.timer.start(code.interval * 1000)

    def _open(self) -> None:
        if self.code:
            QGuiApplication.clipboard().setText(self.code.user_code)
            QDesktopServices.openUrl(QUrl(self.code.url))

    def _check(self) -> None:
        if self.code is None:
            return
        self.timer.stop()
        _in_background(lambda: self.drive.finish_sign_in(self.code), self._checked)

    def _checked(self, done, error) -> None:  # type: ignore[no-untyped-def]
        if error:
            self.text.setText(f"Sign-in didn't work: {error}")
            return
        if done:
            self.accept()
        else:
            self.timer.start((self.code.interval if self.code else 5) * 1000)


def make_qr(shell, path: str) -> None:  # type: ignore[no-untyped-def]
    """The QR print for one video (in the OneDrive folder) into the print folder, dated to its week."""
    from . import companion, qr_print
    from .settings import config_dir

    photos, media = shell.photos, shell.media
    where = qr_print.onedrive_path(path, companion.onedrive_folder())
    if where is None:
        QMessageBox.information(photos, "QR code for print", "This video isn't in your OneDrive folder, so it has no "
                                "OneDrive link. Move it into OneDrive (e.g. Pictures › 2026) first.")
        return
    if not os.path.isdir(media.print_folder):
        folder = QFileDialog.getExistingDirectory(photos, "Where should print copies go?")
        if not folder:
            return
        media.print_folder = folder
    if getattr(shell, "onedrive", None) is None:
        shell.onedrive = OneDrive(config_dir())
    drive = shell.onedrive
    if not drive.signed_in and SignInDialog(drive, photos).exec() != QDialog.DialogCode.Accepted:
        return
    item = photos.model.item(path)
    taken = item.meta.date_taken if item is not None and item.meta is not None else None
    folder = media.print_folder
    photos.status.setText(f"Making the QR code for {os.path.basename(path)}…")

    def work() -> str:
        link = drive.share_link(where)
        return qr_print.save_qr(path, link, folder, taken, photos.et)

    def done(result, error) -> None:  # type: ignore[no-untyped-def]
        if error:
            text = str(error)
            if "404" in text or "itemNotFound" in text:
                text = "OneDrive doesn't have this video yet (is it still uploading?). Try again once it's synced."
            photos.status.setText("No QR code made")
            QMessageBox.warning(photos, "QR code for print", text)
            return
        photos.status.setText(f"QR code saved: {os.path.basename(result)} (in the print folder)")

    photos.bg.run(work, done)
