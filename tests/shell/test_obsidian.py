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
