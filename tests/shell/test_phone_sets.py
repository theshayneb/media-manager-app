import json

from media_manager import phone_sets


def test_changes_apply_in_order_once(tmp_path):
    (tmp_path / phone_sets.FILE).parent.mkdir(parents=True)
    (tmp_path / phone_sets.FILE).write_text(json.dumps({"changes": [
        {"time": 30, "set": "Travel", "keywords": ["paris", "louvre"]},
        {"time": 10, "set": "Old", "keywords": ["x"]},
        {"time": 40, "set": "Trips", "keywords": ["paris", "louvre", "rome"], "renamed_from": "Travel"},
        {"time": 50, "set": "Shayne", "keywords": ["me", "josh", "queens"]},
    ]}))
    sets = {"Shayne": ["me", "josh"], "Work": ["office"]}
    changes = phone_sets.read_changes(tmp_path)
    out, newest = phone_sets.apply(sets, changes, after=20)  # (10 was applied before)
    assert out == {"Shayne": ["me", "josh", "queens"], "Work": ["office"], "Trips": ["paris", "louvre", "rome"]}
    assert newest == 50
    assert phone_sets.apply(out, changes, after=50) == (out, 50)  # nothing again


def test_rename_keeps_place_and_delete_keeps_one(tmp_path):
    sets = {"A": ["1"], "B": ["2"], "C": ["3"]}
    out, _ = phone_sets.apply(sets, [{"time": 1, "set": "Bee", "keywords": ["2", "two"], "renamed_from": "B"}], 0)
    assert list(out) == ["A", "Bee", "C"] and out["Bee"] == ["2", "two"]
    out, _ = phone_sets.apply({"Only": ["x"]}, [{"time": 2, "set": "Only", "keywords": None}], 0)
    assert out == {"Only": ["x"]}
    out, _ = phone_sets.apply(sets, [{"time": 2, "set": "A", "keywords": None}], 0)
    assert list(out) == ["B", "C"]


def test_no_file_no_changes(tmp_path):
    assert phone_sets.read_changes(tmp_path) == []


def test_window_applies_phone_sets(tmp_path, monkeypatch):
    import time

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from music_manager.core.settings import Settings as MusicSettings

    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m = MusicSettings.load()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    onedrive = tmp_path / "OneDrive"
    (onedrive / phone_sets.FILE).parent.mkdir(parents=True)
    monkeypatch.setenv("OneDrive", str(onedrive))
    monkeypatch.delenv("OneDriveConsumer", raising=False)
    change = {"time": 123, "set": "Phone set", "keywords": ["a", "b"]}
    (onedrive / phone_sets.FILE).write_text(json.dumps({"changes": [change]}))
    (onedrive / phone_sets.PLACES_FILE).write_text(json.dumps({"changed": 99, "places": [{"city": "reno"}]}))
    win = build_window()
    win.check_phone_sets()
    companion = onedrive / "Documents" / "Phone" / "Media Manager" / "companion.json"
    end = time.time() + 10
    while time.time() < end and not (
            companion.exists() and json.loads(companion.read_text()).get("phone_applied") == 123):
        QApplication.processEvents()
        time.sleep(0.05)
    data = json.loads(companion.read_text())
    assert data["phone_applied"] == 123 and data["keyword_sets"]["Phone set"] == ["a", "b"]
    assert win.photos.settings.keyword_sets["Phone set"] == ["a", "b"]
    assert win.photos.settings.location_places == [{"city": "reno", "state": "", "country": ""}]
    assert data["places_changed"] == 99 or json.loads(companion.read_text())["places_changed"] == 99
    # An older copy of Photos' settings saved over these (e.g. another Media Manager still open): the set and the
    # "done up to" go back together, so the phone's change is simply done again (Bug 28).
    settings = win.photos.settings
    del settings.keyword_sets["Phone set"]
    settings.phone_sets_applied = 0
    win.check_phone_sets()
    end = time.time() + 10
    while time.time() < end and "Phone set" not in settings.keyword_sets:
        QApplication.processEvents()
        time.sleep(0.05)
    assert settings.keyword_sets["Phone set"] == ["a", "b"]
    win.close()


def test_phone_places(tmp_path):
    assert phone_sets.read_places(tmp_path) is None
    (tmp_path / phone_sets.PLACES_FILE).parent.mkdir(parents=True)
    (tmp_path / phone_sets.PLACES_FILE).write_text(json.dumps(
        {"changed": 55, "places": [{"city": "fernley", "state": "nevada", "country": "usa"}, {"city": "reno"}]}))
    assert phone_sets.read_places(tmp_path) == ([{"city": "fernley", "state": "nevada", "country": "usa"},
                                                {"city": "reno", "state": "", "country": ""}], 55)
