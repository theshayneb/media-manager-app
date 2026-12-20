"""In-app updates: what counts as newer, the copying script, and the tray's note and menu item."""

import io
import zipfile

from PySide6.QtWidgets import QApplication

from media_manager import updater
from tests.shell.test_window import _music_folders, _wait


def _answer(tag, assets=("MediaManager-windows.zip",)):
    return {"tag_name": tag, "html_url": f"https://github.com/x/releases/tag/{tag}",
            "assets": [{"name": a, "browser_download_url": f"https://example.com/{tag}/{a}"} for a in assets]}


def test_only_a_newer_release_with_the_zip_counts():
    assert updater.parse(_answer("0.7.40"), "0.7.39").version == "0.7.40"
    assert updater.parse(_answer("0.7.40"), "0.7.39").url.endswith("/0.7.40/MediaManager-windows.zip")
    assert updater.parse(_answer("0.8.0"), "0.7.39") is not None
    assert updater.parse(_answer("0.7.100"), "0.7.99") is not None  # numbers, not text
    assert updater.parse(_answer("0.7.39"), "0.7.39") is None
    assert updater.parse(_answer("0.7.38"), "0.7.39") is None
    assert updater.parse(_answer("0.7.40", assets=("other.zip",)), "0.7.39") is None
    assert updater.parse({}, "0.7.39") is None


def test_the_script_waits_copies_and_restarts(tmp_path):
    text = updater.script_text(1234, tmp_path / "new" / "MediaManager", tmp_path / "Media Manager's",
                               tmp_path, "https://github.com/x")
    assert "Wait-Process -Id 1234" in text
    assert "robocopy" in text and "/E" in text
    assert "Media Manager''s" in text  # quotes in the path are escaped for PowerShell
    assert "MediaManager.exe" in text and text.index("robocopy") < text.index("Start-Process -FilePath")


def test_download_unpacks_the_zip(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("MediaManager/MediaManager.exe", b"MZ" + b"0" * 100)
        z.writestr("MediaManager/_internal/x.dll", b"x")

    class Answer(io.BytesIO):
        headers = {"Content-Length": str(len(data.getvalue()))}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(updater, "_get", lambda url, timeout=30: Answer(data.getvalue()))
    monkeypatch.setattr(updater.tempfile, "mkdtemp", lambda prefix="": str(tmp_path))
    got = []
    up = updater.Updater.__new__(updater.Updater)
    updater.QObject.__init__(up)
    up.downloaded.connect(got.append)
    up._download(updater.Release("9.9.9", "https://example.com/z.zip", "p"), updater.threading.Event())
    assert got == [tmp_path / "new" / "MediaManager"]
    assert (tmp_path / "new" / "MediaManager" / "_internal" / "x.dll").is_file()


def test_tray_menu_and_note(tmp_path):
    QApplication.instance() or QApplication([])
    _music_folders(tmp_path)
    from media_manager.app import build_window

    win = build_window()
    up = win.updater
    texts = [a.text() for a in win.tray.contextMenu().actions()]
    assert "Check for updates" in texts and texts[-1] == "Quit"
    assert not up.enabled and not up.action.isVisible()  # running from source: no checking
    up._found(updater.Release("9.9.9", "u", "p"), True)
    assert up.action.text() == "Update to 9.9.9" and win.tray_note == "update"
    asked = []
    up.update = asked.append
    win._open_new_videos()  # the videos handler leaves an update note alone
    up._note_clicked()
    assert asked == [up.release]
    win.tray_note = "videos"
    up._note_clicked()
    assert len(asked) == 1
    _wait(lambda: False, 0.5)
    win.close()


def test_the_release_page_when_the_api_says_no(monkeypatch):
    import io
    import urllib.error

    class Page(io.BytesIO):
        def geturl(self):  # type: ignore[no-untyped-def]
            return "https://github.com/theshayneb/media-manager-app/releases/tag/99.0.0"

    def get(url, timeout=30):  # type: ignore[no-untyped-def]
        if url == updater.API:
            raise urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)
        return Page(b"")

    monkeypatch.setattr(updater, "_get", get)
    release = updater.check()
    assert release.version == "99.0.0" and release.url.endswith("/99.0.0/MediaManager-windows.zip")
    assert updater.from_page("https://github.com/x/releases/tag/0.0.1") is None  # (not newer)
    assert "wait" in updater.reason(urllib.error.HTTPError("u", 403, "x", {}, None))
    assert "No connection" in updater.reason(urllib.error.URLError("getaddrinfo failed"))
