"""Rename a keyword everywhere (0.7.108, the user's approved mock-up)."""
import os
import time
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from media_manager import keyword_rename as kr
from photo_manager.core.exiftool import find_exiftool
from tests.shell.test_window import _music_folders, _wait


def test_find_and_lists(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.jpg", "b.jpg", "c.jpg"))
    entries = {os.path.normcase(str(a)): [1, 1, {"keywords": ["Brookyln", "me"]}],
               os.path.normcase(str(b)): [1, 1, {"keywords": ["queens"]}],
               os.path.normcase(str(c)): [1, 1, {"keywords": ["brookyln", "Queens"]}]}
    found = kr.find(entries, "brookyln", check=lambda p, e: True)
    assert found.paths == sorted([os.path.normcase(str(a)), os.path.normcase(str(c))])
    assert found.spellings[os.path.normcase(str(a))] == ["Brookyln"]
    assert kr.count_new(entries, "queens") == 2
    assert kr.find(entries, "brookyln").paths == []  # no such files: not trusted
    assert kr.renamed_list(["me", "Brookyln", "queens"], "brookyln", "queens") == ["me", "queens"]
    assert kr.renamed_list(["me", "Brookyln"], "brookyln", "brooklyn") == ["me", "brooklyn"]
    sets = {"Shayne": ["me", "brookyln"], "Places": ["queens"]}
    assert kr.sets_with(sets, "Brookyln") == ["Shayne"]
    assert kr.rename_in_sets(sets, "brookyln", "brooklyn") == ["Shayne"] and sets["Shayne"] == ["me", "brooklyn"]
    n, line = kr.folders_line([str(tmp_path / "x" / "1.jpg"), str(tmp_path / "x" / "2.jpg"), str(tmp_path / "y.jpg")])
    assert n == 2 and line.startswith(f"{tmp_path.name} › x 2")
    (tmp_path / "x").mkdir()
    for name in ("1.jpg", "2.jpg"):
        (tmp_path / "x" / name).write_bytes(b"x")
    known = tmp_path / "x" / "1.jpg"
    st = known.stat()
    assert kr.unread([str(tmp_path)], {os.path.normcase(str(known)): [st.st_size, st.st_mtime, {}]}) == 1


@pytest.mark.skipif(not find_exiftool(), reason="ExifTool not installed")
def test_rename_dialog_renames_files_sets_and_people(tmp_path):
    from PIL import Image

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.keyword_rename_window import RenameKeywordDialog
    from photo_manager.core.metadata import keyword_args

    _music_folders(tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    for name in ("one.jpg", "two.jpg", "three.jpg"):
        Image.new("RGB", (8, 8)).save(pics / name)
    win = build_window()
    win.show()
    win.show_kind("photos")
    _wait(lambda: False, 0.5)  # Photo Manager opens its last folder at start-up
    photos = win.photos
    assert photos.et is not None
    for name in ("one.jpg", "two.jpg"):
        photos.et.write(str(pics / name), keyword_args(str(pics / name), add=["Brookyln", "trip"]))
    photos.open_folder(str(pics))
    assert _wait(lambda: all(i.meta is not None for i in photos.model.all_items) and
                 len(photos.model.all_items) == 3 and not photos.bg.pending, 10)
    photos.settings.keyword_sets = {"Shayne": ["me", "brookyln"]}
    renamed = []
    people = SimpleNamespace(store=SimpleNamespace(rename=lambda o, n: renamed.append((o, n))),
                             refresh=lambda: None)
    win.media.face_people = ["Brookyln"]
    dialog = RenameKeywordDialog(photos, win.media, "Brookyln", people, [str(pics)])
    dialog.show()
    assert _wait(lambda: dialog.found is not None)
    assert len(dialog.found.paths) == 2 and "2 photos" in dialog.found_label.text()
    assert dialog.people_box.isVisible() and dialog.sets_box.isChecked()
    dialog.new_edit.setText("trip")
    assert dialog.go_btn.text().startswith("Merge into “trip”")
    dialog.new_edit.setText("Brooklyn Rose")
    assert dialog.go_btn.text() == "Rename on 2 photos" and dialog.go_btn.isEnabled()
    dialog.start()
    assert _wait(lambda: dialog.close_btn.isVisible(), 20)
    assert "on 2 photos" in dialog.result.text()
    metas = photos._read_meta([str(pics / n) for n in ("one.jpg", "two.jpg", "three.jpg")])
    keywords = sorted(sorted(m.keywords) for m in metas.values())
    assert keywords == [[], ["Brooklyn Rose", "trip"], ["Brooklyn Rose", "trip"]]
    assert photos.settings.keyword_sets["Shayne"] == ["me", "Brooklyn Rose"]
    assert win.media.face_people == ["Brooklyn Rose"] and renamed == [("Brookyln", "Brooklyn Rose")]
    # the tag cache knows: a second rename finds them under the new name
    assert len(kr.find(photos.model.meta_cache.entries, "brooklyn rose").paths) == 2
    dialog.accept()
    time.sleep(0.05)
    win.close()


def test_store_rename(tmp_path):
    from media_manager.faces.store import Store

    store = Store(tmp_path / "faces.db")
    store.answer("Brookyln", "a.jpg", 0, True)
    store.answer("Rose", "a.jpg", 0, False)
    store.show("brookyln", "b.jpg", (0, 0, 1, 1), b"x")
    store.rename("Brookyln", "Rose")
    rows = sorted(store.db.execute("SELECT person, path, yes FROM answers"))
    assert rows == [("rose", "a.jpg", 0)]  # merged: the new name's own answer kept
    assert list(store.db.execute("SELECT person FROM shown")) == [("rose",)]
