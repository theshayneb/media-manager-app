"""0.7.119 (the user's request): settings shared by every PC through OneDrive (settings_sync)."""
import json

from media_manager import settings_sync as ss


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        self.t += 1
        return self.t


def _pc(tmp_path, name, onedrive, clock):  # type: ignore[no-untyped-def]
    home = tmp_path / name
    files = [(home / "photo.json", "Photos settings.json"), (home / "media.json", "Media Manager settings.json"),
             (home / "steam.txt", "Photos steam_imported.txt")]
    return home, files, lambda: ss.Sync(onedrive, files, home / "sync.json", name, clock)


def _write(path, data):  # type: ignore[no-untyped-def]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _read(path):  # type: ignore[no-untyped-def]
    return json.loads(path.read_text(encoding="utf-8"))


def test_onedrive_paths_travel(tmp_path):
    root = "C:\\Users\\Shayne\\OneDrive"
    value = {"c:\\users\\shayne\\onedrive\\pictures": "week", "list": ["C:\\Users\\Shayne\\OneDrive\\Music",
             "C:/Users/Shayne/OneDrive/Books", "D:\\Review", "C:\\Users\\Shayne\\OneDriveOld"]}
    shared = ss.to_shared(value, root)
    assert shared == {"{onedrive}\\pictures": "week", "list": ["{OneDrive}\\Music", "{OneDrive/}/Books",
                                                               "D:\\Review", "C:\\Users\\Shayne\\OneDriveOld"]}
    other = ss.from_shared(shared, "C:\\Users\\shayn\\OneDrive")
    assert other["list"][:3] == ["C:\\Users\\shayn\\OneDrive\\Music", "C:/Users/shayn/OneDrive/Books", "D:\\Review"]
    assert "c:\\users\\shayn\\onedrive\\pictures" in other


def test_two_pcs(tmp_path):
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    desk, desk_files, desk_sync = _pc(tmp_path, "DESK", onedrive, clock)
    lap, lap_files, lap_sync = _pc(tmp_path, "BAOBAO", onedrive, clock)
    _write(desk / "photo.json", {"favorites": [str(onedrive / "Pictures")], "window_geometry": "desk"})
    _write(desk / "media.json", {"movie_folders": ["D:\\Movies"], "dock_sizes": {"a": 1}})
    (desk / "steam.txt").write_text("a\nb\n", encoding="utf-8")
    desk_sync().start()  # the first PC: nothing to take, its copy sent
    assert (onedrive / ss.FOLDER / "DESK" / "settings.json").exists()
    # the laptop has its own settings: it asks; "Use them" takes everything but its own window and docks
    _write(lap / "photo.json", {"favorites": ["C:\\Mine"], "window_geometry": "lap"})
    (lap / "steam.txt").write_text("c\n", encoding="utf-8")
    asked = []
    changed = lap_sync().start(ask=lambda pc: asked.append(pc) or True)
    assert asked == ["DESK"] and "Photos settings.json" in changed
    photo = _read(lap / "photo.json")
    assert photo["favorites"] == [str(onedrive / "Pictures")] and photo["window_geometry"] == "lap"
    assert _read(lap / "media.json") == {"movie_folders": ["D:\\Movies"], "dock_sizes": {"a": 1}}  # (panels too)
    assert (lap / "steam.txt").read_text().split() == ["c", "a", "b"]
    assert (lap / "before-sync").is_dir()  # (the laptop's own, kept)
    # a change on the laptop reaches the desktop at its next start; the desktop's untouched settings stay
    lap_s = lap_sync()
    _write(lap / "media.json", {"movie_folders": ["D:\\Movies", "E:\\TV"]})
    assert lap_s.send()
    desk_s = desk_sync()
    assert desk_s.pending() == ["BAOBAO"]
    desk_s.start(ask=lambda pc: (_ for _ in ()).throw(AssertionError("asked again")))
    assert _read(desk / "media.json")["movie_folders"] == ["D:\\Movies", "E:\\TV"]
    assert _read(desk / "photo.json")["window_geometry"] == "desk"
    assert desk_sync().pending() == []
    # the later change wins, setting by setting; an old value the laptop never changed doesn't come back
    _write(desk / "media.json", {"movie_folders": ["D:\\Movies"], "dock_sizes": {"a": 1}})
    desk_sync().send()
    lap_sync().send()  # (the laptop, still with E:\TV, never changed it again)
    desk_sync().start()
    assert _read(desk / "media.json")["movie_folders"] == ["D:\\Movies"]
    lap_sync().start()
    assert _read(lap / "media.json")["movie_folders"] == ["D:\\Movies"]


def test_keep_this_pcs(tmp_path):
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    desk, _f, desk_sync = _pc(tmp_path, "DESK", onedrive, clock)
    lap, _g, lap_sync = _pc(tmp_path, "BAOBAO", onedrive, clock)
    _write(desk / "photo.json", {"theme": "dark", "favorites": ["A"]})
    desk_sync().start()
    _write(lap / "photo.json", {"theme": "light", "favorites": ["B"]})
    lap_sync().start(ask=lambda pc: False)
    assert _read(lap / "photo.json") == {"theme": "light", "favorites": ["B"]}
    desk_sync().start(ask=lambda pc: False)
    assert _read(desk / "photo.json") == {"theme": "dark", "favorites": ["A"]}  # (neither overwritten)


def test_a_new_pc_takes_everything_without_asking(tmp_path):
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    desk, _f, desk_sync = _pc(tmp_path, "DESK", onedrive, clock)
    lap, _g, lap_sync = _pc(tmp_path, "BAOBAO", onedrive, clock)
    _write(desk / "photo.json", {"theme": "dark"})
    desk_sync().start()
    lap_sync().start(ask=lambda pc: (_ for _ in ()).throw(AssertionError("asked")))
    assert _read(lap / "photo.json") == {"theme": "dark"}


def test_no_onedrive_does_nothing(tmp_path):
    _home, _files, make = _pc(tmp_path, "DESK", None, Clock())
    sync = make()
    assert sync.start() == [] and not sync.send() and sync.pending() == []


def test_the_window_sends_and_notes(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    home, files, make = _pc(tmp_path, "HERE", onedrive, clock)
    _o, _f, other = _pc(tmp_path, "OTHER", onedrive, clock)
    _write(home / "photo.json", {"theme": "dark"})
    sync = make()
    sync.start()
    win.start_settings_sync(sync)
    _write(tmp_path / "OTHER" / "photo.json", {"theme": "light"})
    o = other()
    o.start(ask=lambda pc: False)
    _write(tmp_path / "OTHER" / "photo.json", {"theme": "blue"})
    o.send()
    shown = []
    monkeypatch.setattr(win.tray, "showMessage", lambda *a: shown.append(a))
    win._sync_settings()
    assert shown and "OTHER" in shown[0][0] and win.tray_note == "settings"
    win._sync_settings()
    assert len(shown) == 1  # (once)
    monkeypatch.setattr(win, "quit_app", lambda: None)
    win._sync_note_clicked()
    assert QApplication.instance().property("restart")
    QApplication.instance().setProperty("restart", False)
    win.close()


def test_the_other_pcs_copy_arriving_later(tmp_path):
    """0.7.119's bug: BaoBao synced before the desktop's copy was there, then never took it (both stamped 0)."""
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    desk, _f, desk_sync = _pc(tmp_path, "DESK", onedrive, clock)
    lap, _g, lap_sync = _pc(tmp_path, "BAOBAO", onedrive, clock)
    _write(lap / "photo.json", {"theme": "light"})  # (never set up: no folders)
    lap_sync().start()
    _write(desk / "photo.json", {"theme": "dark", "favorites": ["A"]})
    _write(desk / "media.json", {"movie_folders": ["E:\\Movies"], "folder_order": ["x"]})
    desk_sync().start(ask=lambda pc: False)  # (keeps its own)
    lap_sync().start(ask=lambda pc: (_ for _ in ()).throw(AssertionError("asked")))
    assert _read(lap / "photo.json") == {"theme": "dark", "favorites": ["A"]}
    assert _read(lap / "media.json")["movie_folders"] == ["E:\\Movies"]  # (shown empty when E: isn't there)


def test_use_settings_from_another_pc(tmp_path):
    clock = Clock()
    onedrive = tmp_path / "OneDrive"
    desk, _f, desk_sync = _pc(tmp_path, "DESK", onedrive, clock)
    lap, _g, lap_sync = _pc(tmp_path, "BAOBAO", onedrive, clock)
    _write(desk / "photo.json", {"favorites": ["A"], "window_geometry": "desk"})
    desk_sync().start()
    _write(lap / "photo.json", {"favorites": ["B"], "window_geometry": "lap"})
    lap_sync().start(ask=lambda pc: False)
    _write(lap / "photo.json", {"favorites": ["B", "C"], "window_geometry": "lap"})  # (a later change of its own)
    s = lap_sync()
    assert s.others() == ["DESK"]
    s.send()
    s.take_next_start("DESK")
    lap_sync().start()
    assert _read(lap / "photo.json") == {"favorites": ["A"], "window_geometry": "lap"}
    lap_sync().start()  # (only once)
    assert _read(lap / "photo.json")["favorites"] == ["A"]


def test_music_never_blocks_start_with_its_settings_box(tmp_path, monkeypatch):
    from tests.shell.test_uniform import _window

    win = _window(tmp_path)
    shown = []
    monkeypatch.setattr("music_manager.ui.main_window.SettingsDialog", lambda *a, **k: shown.append(a))
    win.music.open_settings(first_run=True)
    assert not shown and "Settings" in win.music.statusBar().currentMessage()
    win.close()
