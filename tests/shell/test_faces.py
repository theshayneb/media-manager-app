import numpy as np

from media_manager.faces.engine import Face, available
from media_manager.faces.store import Store


def emb(*vals):
    v = np.zeros(128, dtype="float32")
    v[: len(vals)] = vals
    v /= np.linalg.norm(v)
    return v.tobytes()


def face(e):
    return Face((0.1, 0.1, 0.2, 0.2), 0.95, e)


MOM, JOSH = (1, 0.1, 0), (0, 1, 0.1)


def test_learns_from_tagged_one_face_photos_and_suggests(tmp_path):
    s = Store(tmp_path / "faces.db")
    s.put("a.jpg", 1, 1, ["mom", "travel"], [face(emb(*MOM))])          # learn: mom
    s.put("b.jpg", 1, 1, ["mom"], [face(emb(1, 0.15, 0.05))])           # learn: mom
    s.put("c.jpg", 1, 1, ["josh"], [face(emb(*JOSH))])                  # learn: josh
    s.put("d.jpg", 1, 1, [], [face(emb(0.98, 0.12, 0.02))])             # looks like mom: suggest
    s.put("e.jpg", 1, 1, ["josh"], [face(emb(0.02, 0.97, 0.12)), face(emb(0.97, 0.1, 0.05))])  # mom too, with josh
    s.put("f.jpg", 1, 1, [], [face(emb(0, 0, 1))])                      # nobody
    s.put("g.jpg", 1, 1, ["mom"], [face(emb(0.99, 0.1, 0))])            # already has mom: not suggested
    out, learned = s.suggestions(["Mom", "josh", "rowan"])
    assert learned == {"mom": 3, "josh": 1, "rowan": 0}
    assert [x.path for x in out["mom"]] == ["d.jpg", "e.jpg"] or [x.path for x in out["mom"]] == ["e.jpg", "d.jpg"]
    assert out["josh"] == [] and out["rowan"] == []
    assert all(x.sureness == "very likely" for x in out["mom"])
    # a "no" is remembered; a tag ends the suggestion
    s.answer("mom", "d.jpg", 0, False)
    s.add_keyword("e.jpg", "mom")
    out, _ = s.suggestions(["mom", "josh"])
    assert out["mom"] == []


def test_keywords_and_forgetting(tmp_path):
    s = Store(tmp_path / "faces.db")
    s.put("a.jpg", 5, 10, ["Aunt C", "mom"], [])
    assert s.known() == {"a.jpg": (5, 10)}
    assert s.all_keywords() == ["Aunt C", "mom"]
    s.forget(["a.jpg"])
    assert s.known() == {}


def test_engine_reports_whether_models_are_there():
    assert isinstance(available(), bool)  # (CI has them: the built exe's self-test runs them)


def test_scan_skips_known_and_reads_keywords(tmp_path, monkeypatch):
    from PIL import Image

    from media_manager.faces import scan

    (tmp_path / "pics" / "sub").mkdir(parents=True)
    Image.new("RGB", (50, 40)).save(tmp_path / "pics" / "sub" / "a.jpg")
    (tmp_path / "pics" / "notes.txt").write_text("x")

    class FakeEngine:
        def faces(self, path):
            return [face(emb(*MOM))]

    monkeypatch.setattr(scan, "Engine", FakeEngine)
    store = Store(tmp_path / "faces.db")
    et = type("ET", (), {"read": lambda self, paths, tags: [{"SourceFile": paths[0], "XMP:Subject": ["mom", "x"]}]})()
    sc = scan.Scan(store, str(tmp_path / "pics"), et)
    assert sc.run() == 1
    assert sc.run() == 0  # unchanged: not looked at again
    assert store.all_keywords() == ["mom", "x"]


def test_window_tags_the_yes_ones(tmp_path):
    from types import SimpleNamespace

    from PIL import Image
    from PySide6.QtWidgets import QApplication, QWidget

    QApplication.instance() or QApplication([])
    from PySide6.QtCore import Qt

    from media_manager.faces.window import People, PeopleWindow

    for name in ("d.jpg", "e.jpg"):
        Image.new("RGB", (200, 150), (90, 90, 90)).save(tmp_path / name)
    store = Store(tmp_path / "faces.db")
    store.put("a.jpg", 1, 1, ["mom"], [face(emb(*MOM))])
    store.put(str(tmp_path / "d.jpg"), 1, 1, [], [face(emb(0.98, 0.12, 0.02))])
    store.put(str(tmp_path / "e.jpg"), 1, 1, [], [face(emb(0.97, 0.15, 0.02))])
    writes = []

    class Photos(QWidget):
        settings = None

        def write_metadata(self, jobs, what):
            writes.append(jobs)

    media = SimpleNamespace(face_people=["mom", "josh"], save=lambda: None)
    people = People(media, Photos(), store)
    people.timer.stop()
    out, learned = store.suggestions(media.face_people)
    people._suggested(out, learned)
    assert people.waiting == 2
    win = PeopleWindow(people)
    names = [win.list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(win.list.count())]
    assert names == ["josh", "mom"]  # A to Z, whatever order they were added in
    win.list.setCurrentRow(1)
    assert win.head.text() == "Is this mom?" and len(win.cards) == 2
    win.cards[0]._set(True)
    win.cards[1]._set(False)
    assert "#30a050" in win.cards[0].styleSheet() and "#c9473b" in win.cards[1].styleSheet()  # yes green, no red
    win._all_no()
    assert all(c.answer is False for c in win.cards)
    win.cards[0]._set(True)  # (back as it was for the rest of the test)
    assert win.tag.text() == "Save choices" and win.tag.isEnabled() and "Tag 1 photo" in win.tag.toolTip()
    first = win.cards[0].s.path
    win._tag()
    assert [p for p, _ in writes[0]] == [first] and "-XMP-dc:Subject+=mom" in writes[0][0][1]
    out, _ = store.suggestions(media.face_people)
    assert out["mom"] == []  # one tagged, one said no to
    # Right-click › Remove: off the list (no question here), the keyword left in the photos.
    win.remove_person("Josh", ask=False)
    assert media.face_people == ["mom"]
    assert [win.list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(win.list.count())] == ["mom"]


def test_shown_faces_and_yes_answers_teach(tmp_path):
    s = Store(tmp_path / "faces.db")
    s.put("group1.jpg", 1, 1, ["lisa"], [face(emb(*JOSH)), face(emb(*MOM))])  # never alone: not learned
    s.put("group2.jpg", 1, 1, [], [face(emb(0, 0, 1)), face(emb(0.97, 0.12, 0.03))])
    s.put("group3.jpg", 1, 1, [], [face(emb(0.96, 0.15, 0.02))])
    out, learned = s.suggestions(["lisa"])
    assert learned == {"lisa": 0} and out["lisa"] == []
    assert s.photos_with("Lisa") == ["group1.jpg"]
    s.show("Lisa", "group1.jpg", (0.5, 0.1, 0.2, 0.2), emb(*MOM))  # "Show me Lisa": this face
    out, learned = s.suggestions(["lisa"])
    assert learned == {"lisa": 1}
    assert sorted(x.path for x in out["lisa"]) == ["group2.jpg", "group3.jpg"] and out["lisa"][0].face in (0, 1)
    s.answer("lisa", "group3.jpg", 0, True)  # a ✓ Yes teaches too
    s.put("group1.jpg", 2, 2, ["lisa"], [face(emb(*JOSH)), face(emb(*MOM))])  # looked at again: still known
    _, learned = s.suggestions(["lisa"])
    assert learned == {"lisa": 2}


def test_show_me_page(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PIL import Image
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([])
    from media_manager.faces.window import People, PeopleWindow

    group, other = str(tmp_path / "group.jpg"), str(tmp_path / "other.jpg")
    Image.new("RGB", (400, 300), (90, 120, 90)).save(group)
    Image.new("RGB", (400, 300), (120, 90, 90)).save(other)
    store = Store(tmp_path / "faces.db")
    found = [Face((0.1, 0.2, 0.2, 0.3), 0.9, emb(*JOSH)), Face((0.6, 0.2, 0.2, 0.3), 0.9, emb(*MOM))]
    store.put(group, 1, 1, ["Lisa"], found)
    store.put(other, 1, 1, [], [Face((0.3, 0.3, 0.2, 0.3), 0.9, emb(0.97, 0.12, 0.03))])
    writes = []

    class Photos(QWidget):
        settings = None

        def write_metadata(self, jobs, what):
            writes.append(jobs)

    class FakeEngine:
        def faces(self, path):
            return found if path == group else []

        def face_at(self, path, box):
            return Face(box, 0.0, emb(*MOM))

    from media_manager.faces import engine

    monkeypatch.setattr(engine, "Engine", FakeEngine)
    media = SimpleNamespace(face_people=["Lisa"], save=lambda: None)
    people = People(media, Photos(), store)
    people.timer.stop()
    people._suggested(*store.suggestions(media.face_people))
    win = PeopleWindow(people)
    win.resize(1000, 680)
    win.show()
    sm = win.show_me

    def wait(cond):
        for _ in range(300):
            app.processEvents()
            if cond():
                return True
            QTest.qWait(10)
        return False

    assert win.pages.currentWidget() is sm and win.list.item(0).text() == "Lisa   not learned yet"
    assert sm.head.text() == "Show me Lisa" and sm.this_is.text() == "This is Lisa" and sm.paths == [group]
    assert wait(lambda: sm.picker.image is not None) and len(sm.picker.faces) == 2
    assert not sm.this_is.isEnabled()
    r = sm.picker._to_screen(found[1].box)
    QTest.mouseClick(sm.picker, Qt.MouseButton.LeftButton, pos=r.center().toPoint())
    assert sm.picker.chosen == 1 and sm.this_is.isEnabled()
    # a box drawn instead
    pic = sm.picker.picture_rect()
    a = QPoint(int(pic.x() + pic.width() * 0.4), int(pic.y() + pic.height() * 0.6))
    b = a + QPoint(40, 40)
    QTest.mousePress(sm.picker, Qt.MouseButton.LeftButton, pos=a)
    for k in range(1, 6):
        QTest.mouseMove(sm.picker, a + (b - a) * (k / 5))
    QTest.mouseRelease(sm.picker, Qt.MouseButton.LeftButton, pos=b)
    assert isinstance(sm.picker.chosen, tuple) and abs(sm.picker.chosen[0] - 0.4) < 0.02
    sm.confirm()
    assert wait(lambda: win.pages.currentIndex() == 0)  # learned: the suggestions again
    assert people.learned["lisa"] == 1 and [s.path for s in people.suggestions["lisa"]] == [other]
    assert writes == []  # (the photo had their keyword already)

    # "Choose their face again…" (0.7.105): the shown face forgotten, "Show me" again
    win.choose_again("Lisa")
    assert win.pages.currentWidget() is sm and "forgotten" in sm.hint.text()
    assert list(store.db.execute("SELECT * FROM shown")) == []
    assert wait(lambda: people.learned["lisa"] == 0)
    win._update()  # (a refresh while choosing: stays on "Show me")
    assert win.pages.currentWidget() is sm
    assert wait(lambda: sm.picker.image is not None)
    QTest.mouseClick(sm.picker, Qt.MouseButton.LeftButton, pos=sm.picker._to_screen(found[0].box).center().toPoint())
    sm.confirm()
    assert wait(lambda: win.pages.currentIndex() == 0)
    assert people.learned["lisa"] == 1 and not win.again
