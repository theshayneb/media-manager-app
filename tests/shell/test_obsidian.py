from types import SimpleNamespace

from media_manager import obsidian


def test_people_notes_by_tag(tmp_path):
    vault = tmp_path / "Dashboard"
    (vault / "People").mkdir(parents=True)
    (vault / ".obsidian").mkdir()
    (vault / "People" / "Aunt C.md").write_text("Lives in Ohio. #people", encoding="utf-8")
    (vault / "Kandy.md").write_text("---\ntags:\n  - family\n  - people\n---\nhi", encoding="utf-8")
    (vault / "Rowan.md").write_text("---\ntags: [people/kids]\n---\n", encoding="utf-8")
    (vault / "Recipes.md").write_text("#peoples #recipe and ```#people``` in code", encoding="utf-8")
    (vault / "Page.md").write_text("see [[x#people]] and url/#people", encoding="utf-8")
    (vault / ".obsidian" / "Hidden.md").write_text("#people", encoding="utf-8")
    assert obsidian.people(vault) == ["aunt c", "kandy", "rowan"]
    assert obsidian.people_folder(vault) == vault  # no Reference/People: the whole vault
    (vault / "Reference" / "People").mkdir(parents=True)
    (vault / "Reference" / "People" / "Josh.md").write_text("#people", encoding="utf-8")
    assert obsidian.people(obsidian.people_folder(vault)) == ["josh"]  # only that folder, when it's there
    assert obsidian.vault(str(vault)) == vault and obsidian.vault(str(tmp_path / "none")) in (None, obsidian.vault())
    # Added to People: not twice, and not the ones the user removed.
    assert obsidian.add_people(["Mom", "Kandy"], ["aunt c", "kandy", "rowan"], ["rowan"]) == ["Mom", "Kandy", "aunt c"]


def test_people_window_takes_them_and_remembers_removals(tmp_path):
    from PySide6.QtWidgets import QApplication, QWidget

    QApplication.instance() or QApplication([])
    from media_manager.faces.store import Store
    from media_manager.faces.window import People, PeopleWindow

    vault = tmp_path / "Dashboard"
    vault.mkdir()
    (vault / "Teela.md").write_text("#people", encoding="utf-8")
    (vault / "Josh.md").write_text("#people", encoding="utf-8")

    class Photos(QWidget):
        settings = None

    media = SimpleNamespace(face_people=["mom"], face_removed=[], obsidian_vault=str(vault), save=lambda: None)
    people = People(media, Photos(), Store(tmp_path / "faces.db"))
    people.timer.stop()
    assert people.from_obsidian() == ["josh", "teela"] and media.face_people == ["mom", "josh", "teela"]
    win = PeopleWindow(people)
    win.remove_person("josh", ask=False)
    assert media.face_removed == ["josh"]
    people.from_obsidian()
    assert media.face_people == ["mom", "teela"]  # not back


def test_vault_is_never_read_on_the_window_thread(tmp_path, monkeypatch):
    """0.7.131: reading the vault at start on the window's thread froze the app (online-only notes download)."""
    import threading
    import time

    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([])
    from media_manager.faces import window
    from media_manager.faces.store import Store

    threads = []

    def slow(chosen):
        threads.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.3)
        return ["teela"]

    monkeypatch.setattr(window, "_vault_people", slow)

    class Photos(QWidget):
        settings = None

    media = SimpleNamespace(face_people=["mom"], face_removed=[], obsidian_vault="", save=lambda: None)
    people = window.People(media, Photos(), Store(tmp_path / "faces.db"))
    people.timer.stop()
    started = time.monotonic()
    people.refresh()
    assert time.monotonic() - started < 0.2  # back at once
    deadline = time.monotonic() + 5
    while media.face_people == ["mom"] and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    assert threads == [False] and media.face_people == ["mom", "teela"]
