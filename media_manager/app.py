"""Start-up: the settings of each part, ExifTool (photos), ffmpeg (music), and the window."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__

ICON = Path(__file__).resolve().parent / "assets" / "icon.png"


def build_window():  # type: ignore[no-untyped-def]
    from music_manager.core.settings import Settings as MusicSettings
    from music_manager.ui.main_window import MainWindow as MusicWindow
    from music_manager.ui.theme import apply_theme
    from photo_manager.app import start_exiftool
    from photo_manager.core.settings import Settings as PhotoSettings
    from photo_manager.ui.main_window import MainWindow as PhotoWindow

    from . import backup, companion, settings_sync
    from .settings import MediaSettings
    from .shell import MediaWindow

    # Settings shared by every PC (settings_sync): what's newer on another PC, before they're read.
    sync = settings_sync.Sync(companion.onedrive_folder())
    sync.start(ask=_use_other_pc)
    # A new PC (or Windows set up again) with only the old single backup in OneDrive.
    backup.restore_if_new(companion.onedrive_folder())
    photo_settings = PhotoSettings.load()
    music_settings = MusicSettings.load()
    apply_theme(music_settings.theme)
    from .scrub import patch_photo_videos
    from .zoom import patch_preview

    patch_photo_videos()  # before Photo Manager's video player is made
    patch_preview()  # mouse-wheel zoom in the big preview
    photos = PhotoWindow(photo_settings, start_exiftool(photo_settings))
    music = MusicWindow(music_settings)
    window = MediaWindow(MediaSettings.load(), photos, music)
    window.start_settings_sync(sync)
    return window


def _use_other_pc(pc: str) -> bool:
    """The first time this PC finds another PC's settings in OneDrive."""
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox(QMessageBox.Icon.Question, "Settings from another PC",
                      f"Media Manager's settings from {pc} are in OneDrive (folders, keyword sets, rename patterns, "
                      "panels and the rest).\n\nUse them on this PC? The window's place and size and the printers "
                      "stay this PC's own; folders this PC doesn't have show empty. From now on, a change on either "
                      "PC comes to the other.")
    use = box.addButton(f"Use {pc}'s settings", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Keep this PC's", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(use)
    box.exec()
    return box.clickedButton() is use


def self_test(out_path: str) -> int:
    """Used by CI on the built exe: ExifTool, ffmpeg, audio/video playback and the window load, and a
    FLAC really converts to a tagged MP3."""
    import json
    import tempfile

    result: dict[str, object] = {}
    try:
        from music_manager.core import convert, tags
        from music_manager.core.ffmpeg import find_ffmpeg, run
        from photo_manager.app import start_exiftool
        from photo_manager.core.settings import Settings as PhotoSettings

        ffmpeg = find_ffmpeg()
        result["ffmpeg"] = ffmpeg
        et = start_exiftool(PhotoSettings())
        result["exiftool"] = et.execute("-ver")[0].strip() if et else None
        if et:
            et.close()
        with tempfile.TemporaryDirectory() as tmp:
            flac = str(Path(tmp) / "test.flac")
            run(ffmpeg or "ffmpeg", ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", flac])
            tags.write(flac, {"title": "Test", "rating": 5})
            mp3 = convert.to_mp3(ffmpeg, flac, "V0")
            result["convert_ok"] = tags.read_track(mp3).title == "Test"
        import pypdf  # noqa: F401  (Books: PDF details read and changed)
        from PIL import Image
        from PySide6.QtPdf import QPdfDocument  # noqa: F401  (Books: PDF titles and covers)

        from photo_manager.core import thumbs  # noqa: F401  (registers the HEIC opener)

        result["pdf"] = True
        result["heic"] = ".heic" in Image.registered_extensions()
        from PySide6.QtMultimedia import QMediaPlayer

        result["media"] = QMediaPlayer().isAvailable()
        from PySide6.QtPrintSupport import QPrinter  # Print sheet

        result["print"] = QPrinter().resolution() > 0
        from PIL import ImageCms  # Print sheet's printer profile

        result["icc"] = bool(ImageCms.createProfile("sRGB"))
        from .icons import icon  # the line icons (QtSvg)

        result["icons"] = not icon("delete").pixmap(20, 20).toImage().isNull()
        from .faces.engine import Engine, available  # Photos › People

        result["faces"] = available()
        if result["faces"]:
            from PIL import Image as _Image

            with tempfile.TemporaryDirectory() as tmp:
                blank = str(Path(tmp) / "blank.jpg")
                _Image.new("RGB", (320, 240), (128, 128, 128)).save(blank)
                result["faces_run"] = Engine().faces(blank) == []  # runs (and finds no face in a grey picture)
        # Photo Templates' layers (template_layers: psd-tools; its shadows/strokes need scipy, imported lazily)
        import scipy.interpolate  # noqa: F401
        import scipy.ndimage  # noqa: F401
        import scipy.spatial  # noqa: F401
        from psd_tools import PSDImage
        from psd_tools.api.layers import PixelLayer

        psd = PSDImage.new("RGBA", (40, 30))
        psd.append(PixelLayer.frompil(_red_square(), psd, "photo", 5, 5))
        result["psd"] = psd.composite(force=True).getpixel((10, 10))[:3] == (200, 30, 40)
        window = build_window()
        window.close()
        result["icon"] = ICON.exists()
        result["ok"] = bool(ffmpeg and result["exiftool"] and result["convert_ok"] and result["heic"]
                            and result["media"] and result["icon"] and result["print"]
                            and result["icc"] and result["icons"] and result["faces"] and result.get("faces_run")
                            and result["psd"])
    except Exception as exc:  # noqa: BLE001
        result["error"] = repr(exc)
        result["ok"] = False
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f)
    return 0 if result["ok"] else 1


def _red_square():  # type: ignore[no-untyped-def]
    from PIL import Image

    return Image.new("RGBA", (20, 20), (200, 30, 40, 255))


def install_error_handler() -> None:
    """Show unexpected errors instead of failing silently (the exe has no console)."""
    import traceback
    from datetime import datetime

    from PySide6.QtWidgets import QMessageBox

    from .settings import cache_dir

    log = cache_dir() / "errors.log"
    showing = False

    def hook(exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        nonlocal showing
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} (v{__version__})\n{text}\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)
        if showing or QApplication.instance() is None:
            return
        showing = True
        try:
            QMessageBox.warning(None, "Media Manager — something went wrong",
                                f"{exc_type.__name__}: {exc}\n\nDetails were saved to:\n{log}")
        finally:
            showing = False

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    app = QApplication(argv)
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MediaManager.MediaManager")
        except (AttributeError, OSError):
            pass
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    if "--self-test" in argv:
        return self_test(argv[argv.index("--self-test") + 1])
    app.setApplicationName("Media Manager")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("MediaManager")
    install_error_handler()
    window = build_window()
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    from PySide6.QtWidgets import QSystemTrayIcon

    from .autostart import TRAY_ARG

    if TRAY_ARG in argv and window.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
        window._was_maximized = window.isMaximized()  # started with Windows: in the tray (click it to open)
    else:
        window.show()
    code = app.exec()
    if app.property("restart"):  # (settings changed on another PC: its tray note clicked)
        import subprocess

        args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "media_manager"]
        try:
            subprocess.Popen(args, close_fds=True)
        except OSError:
            pass
    # Everything that writes was finished and saved when the window closed (each part's closeEvent); any
    # reading still going on in the background (a slow network or OneDrive file) mustn't keep the program
    # running, with its window frozen on the screen, so it ends here.
    for stream in (sys.stdout, sys.stderr):  # (None in the installed app: it has no console)
        if stream is not None:
            try:
                stream.flush()
            except (OSError, ValueError):
                pass
    os._exit(code)
