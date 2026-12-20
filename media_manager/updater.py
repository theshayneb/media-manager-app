"""In-app updates from GitHub Releases (the user's request: automatically, with a note).

A little after start (and once a day) the newest release is looked up; when it's newer than this copy, a note pops up
by the clock and the tray menu says "Update to X". Updating downloads MediaManager-windows.zip, unpacks it, and hands
over to a small PowerShell script that waits for this copy to close, copies the new files over the installed ones
(robocopy) and starts Media Manager again. Only in the installed (frozen) app; running from source it does nothing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog, QSystemTrayIcon

from . import __version__

REPO = "theshayneb/media-manager-app"
ASSET = "MediaManager-windows.zip"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DAY_MS = 24 * 60 * 60 * 1000
TITLE = "Media Manager update"


@dataclass(frozen=True)
class Release:
    version: str
    url: str  # the zip
    page: str  # the release's web page


def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4])


def parse(data: dict, current: str = __version__) -> Release | None:
    """The release in GitHub's answer, if it's newer than `current` and has the zip."""
    tag = str(data.get("tag_name") or "").lstrip("v")
    url = next((a.get("browser_download_url") for a in data.get("assets") or [] if a.get("name") == ASSET), None)
    if not tag or not url or not version_key(tag) or version_key(tag) <= version_key(current):
        return None
    return Release(tag, url, str(data.get("html_url") or f"https://github.com/{REPO}/releases/latest"))


def _get(url: str, timeout: float = 30):  # type: ignore[no-untyped-def]
    request = urllib.request.Request(url, headers={"User-Agent": "app-updater/1.0",
                                                   "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 (a fixed https address)


PAGE = f"https://github.com/{REPO}/releases/latest"


def check() -> Release | None:
    """The newest release if it's newer than this copy. Raises OSError when GitHub can't be reached.
    GitHub's API first; when it turns us away (it limits how often one address may ask) or fails, the
    ordinary release page, which leads to the newest release's own address (…/releases/tag/<version>)."""
    try:
        with _get(API) as answer:
            return parse(json.load(answer))
    except (OSError, ValueError) as error:
        try:
            with _get(PAGE) as answer:
                return from_page(answer.geturl())
        except OSError:
            raise error from None


def from_page(final_url: str, current: str = __version__) -> Release | None:
    """The release from where …/releases/latest led (its tag at the end); None when it's not newer."""
    match = re.search(r"/releases/tag/([^/?#]+)", final_url)
    if not match:
        raise ValueError(f"No release at {final_url}")
    tag = urllib.request.unquote(match.group(1))
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    return parse({"tag_name": tag, "assets": [{"name": ASSET, "browser_download_url": url}],
                  "html_url": final_url}, current)


def reason(error: BaseException) -> str:
    """Why a check failed, in words."""
    import urllib.error

    if isinstance(error, urllib.error.HTTPError):
        if error.code in (403, 429):
            return "GitHub said to wait a while (too many checks from this network). Try again in an hour."
        return f"GitHub answered {error.code} {error.reason}."
    if isinstance(error, urllib.error.URLError):
        text = str(error.reason)
        if "CERTIFICATE" in text.upper():
            return f"This PC didn't trust GitHub's certificate ({text})."
        return f"No connection to GitHub ({text})."
    if isinstance(error, TimeoutError):
        return "GitHub didn't answer in time."
    return str(error)


def install_dir() -> Path:
    return Path(sys.executable).resolve().parent


def script_text(pid: int, source: Path, target: Path, folder: Path, page: str) -> str:
    """PowerShell: wait for this copy to close, copy the new files in, start the new one, tidy up."""
    exe = target / "MediaManager.exe"

    def q(s: object) -> str:
        return "'" + str(s).replace("'", "''") + "'"

    return "\n".join([
        f"try {{ Wait-Process -Id {pid} -Timeout 300 -ErrorAction Stop }} catch {{ }}",
        "Start-Sleep -Milliseconds 500",
        f"robocopy {q(source)} {q(target)} /E /R:10 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null",
        f"if ($LASTEXITCODE -ge 8) {{ Start-Process {q(page)} }}",  # it didn't copy: the release page instead
        f"Start-Process -FilePath {q(exe)}",
        f"Remove-Item -LiteralPath {q(folder)} -Recurse -Force -ErrorAction SilentlyContinue",
        "",
    ])


class Updater(QObject):
    found = Signal(object, bool)  # Release | None, quiet
    failed = Signal(bool)  # quiet
    progress = Signal(int, int)
    downloaded = Signal(object)  # the unpacked folder, or an error message (str)

    def __init__(self, shell) -> None:  # type: ignore[no-untyped-def]
        super().__init__(shell)
        self.shell = shell
        self.release: Release | None = None
        self.reason = ""  # why the last check failed (shown when you asked)
        self.busy = False
        self.enabled = bool(getattr(sys, "frozen", False))
        menu = shell.tray.contextMenu()
        quit_action = menu.actions()[-1]
        self.action = menu.addAction("Check for updates")
        menu.insertAction(quit_action, self.action)
        menu.insertSeparator(quit_action)
        self.action.triggered.connect(self.from_menu)
        self.action.setVisible(self.enabled)
        shell.tray.messageClicked.connect(self._note_clicked)
        self.found.connect(self._found)
        self.failed.connect(self._failed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.start_check(quiet=True))
        if self.enabled:
            QTimer.singleShot(15_000, lambda: self.start_check(quiet=True))
            self.timer.start(DAY_MS)

    # ------------------------------------------------------------ checking
    def start_check(self, quiet: bool) -> None:
        if self.busy:
            return

        def work() -> None:
            try:
                self.found.emit(check(), quiet)
            except (OSError, ValueError) as error:
                self.reason = reason(error)
                self.failed.emit(quiet)

        threading.Thread(target=work, daemon=True).start()

    def _found(self, release: Release | None, quiet: bool) -> None:
        self.release = release
        if release is None:
            if not quiet:
                QMessageBox.information(self.shell, "Media Manager",
                                        f"Media Manager {__version__} is the newest version.")
            return
        self.action.setText(f"Update to {release.version}")
        self.shell.tray_note = "update"
        self.shell.tray.showMessage(TITLE, f"Version {release.version} is ready. Click here to update.",
                                    QSystemTrayIcon.MessageIcon.Information, 10_000)

    def _failed(self, quiet: bool) -> None:
        if not quiet:
            QMessageBox.information(self.shell, "Media Manager", "Couldn't reach GitHub to check for updates."
                                    + (f"\n\n{self.reason}" if self.reason else "")
                                    + f"\n\nThe newest version is always at {PAGE}")

    def from_menu(self) -> None:
        if self.release is None:
            self.start_check(quiet=False)
        else:
            self.update(self.release)

    def _note_clicked(self) -> None:
        if self.release is not None and self.shell.tray_note == "update":
            self.update(self.release)

    # ------------------------------------------------------------ updating
    def update(self, release: Release) -> None:
        if self.busy:
            return
        shell = self.shell
        shell.show_from_tray()
        answer = QMessageBox.question(
            shell, TITLE, f"Update to Media Manager {release.version}?\n\nIt downloads the new version, closes, "
            "and starts again by itself.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.busy = True
        self.action.setEnabled(False)
        dialog = QProgressDialog(f"Downloading Media Manager {release.version}…", "Cancel", 0, 100, shell)
        dialog.setWindowTitle(TITLE)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setValue(0)
        cancelled = threading.Event()
        dialog.canceled.connect(cancelled.set)
        self.progress.connect(lambda done, total: dialog.setValue(int(done * 100 / total) if total else 0))

        def finished(result: object) -> None:
            self.progress.disconnect()
            self.downloaded.disconnect()
            dialog.close()
            self.busy = False
            self.action.setEnabled(True)
            if isinstance(result, Path):
                self._hand_over(result, release)
            elif not cancelled.is_set():
                QMessageBox.warning(shell, TITLE, f"The update didn't download: {result}\n\n"
                                    "You can get it from the release page instead.")
                import webbrowser

                webbrowser.open(release.page)

        self.downloaded.connect(finished)
        threading.Thread(target=self._download, args=(release, cancelled), daemon=True).start()

    def _download(self, release: Release, cancelled: threading.Event) -> None:
        try:
            folder = Path(tempfile.mkdtemp(prefix="MediaManager-update-"))
            zip_path = folder / ASSET
            with _get(release.url, timeout=60) as answer, open(zip_path, "wb") as out:
                total = int(answer.headers.get("Content-Length") or 0)
                done = 0
                while chunk := answer.read(1 << 20):
                    if cancelled.is_set():
                        raise OSError("cancelled")
                    out.write(chunk)
                    done += len(chunk)
                    self.progress.emit(done, total)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(folder / "new")
            zip_path.unlink()
            source = folder / "new" / "MediaManager"
            if not (source / "MediaManager.exe").is_file():
                raise OSError("the download doesn't hold MediaManager.exe")
            self.downloaded.emit(source)
        except (OSError, zipfile.BadZipFile) as e:
            self.downloaded.emit(str(e))

    def _hand_over(self, source: Path, release: Release) -> None:
        """Start the copying script, then close (it waits for this copy to end)."""
        folder = source.parent.parent
        script = folder / "update.ps1"
        script.write_text(script_text(os.getpid(), source, install_dir(), folder, release.page), encoding="utf-8")
        if not self.shell.close():  # something said "not now": no update this time
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                          "-File", str(script)], creationflags=flags, close_fds=True)
        from PySide6.QtWidgets import QApplication

        QApplication.instance().quit()
