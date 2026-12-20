import shutil
from types import SimpleNamespace

import pytest
from PIL import Image

from photo_manager.core import places
from photo_manager.core.metadata import READ_TAGS, location_args, parse_meta


def test_place_names_from_openstreetmap_parts():
    assert places.place_of({"city": "City of New York", "state": "New York", "country": "United States"}) == (
        "new york", "new york", "usa")  # the user's own spelling: USA, all lower case
    assert places.place_of({"village": "Giverny", "state": "Normandy", "country": "France"}) == (
        "giverny", "normandy", "france")


def test_location_args():
    assert location_args("a.jpg", city="Queens") == ["-P", "-XMP-photoshop:City=Queens", "-IPTC:City=Queens",
                                                     "-IPTC:CodedCharacterSet=UTF8"]
    assert location_args("a.png", "", None, "France") == ["-P", "-XMP-photoshop:City=", "-XMP-photoshop:Country=France"]


@pytest.mark.skipif(not shutil.which("exiftool"), reason="needs ExifTool")
def test_written_and_read_back(tmp_path):
    from photo_manager.core.exiftool import ExifTool, find_exiftool

    path = tmp_path / "a.jpg"
    Image.new("RGB", (8, 8)).save(path)
    with ExifTool(find_exiftool()) as et:
        et.write(str(path), location_args(str(path), "Zürich", "Zürich", "Switzerland")
                 + ["-GPSLatitude=40.72", "-GPSLatitudeRef=N", "-GPSLongitude=73.83", "-GPSLongitudeRef=W"])
        meta = parse_meta(et.read([str(path)], READ_TAGS)[0])
        assert (meta.city, meta.state, meta.country) == ("Zürich", "Zürich", "Switzerland")
        assert meta.gps and abs(meta.gps[0] - 40.72) < 1e-6 and abs(meta.gps[1] + 73.83) < 1e-6
        data = et.read([str(path)], ["-IPTC:City"])[0]
        assert data["IPTC:City"] == "Zürich"  # (UTF-8 in IPTC too)
        et.write(str(path), location_args(str(path), city=""))
        meta = parse_meta(et.read([str(path)], READ_TAGS)[0])
        assert (meta.city, meta.country) == ("", "Switzerland")


def test_panel_shows_common_values_and_writes_for_all(monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.location_panel import LocationPanel

    writes = []
    settings = SimpleNamespace(location_places=[{"city": "fernley", "state": "nevada", "country": "usa"}],
                               save=lambda: None)
    ctl = SimpleNamespace(exiftool_ok=True, write_metadata=lambda jobs, what: writes.append(jobs),
                          model=SimpleNamespace(all_items=[]), settings=settings)
    panel = LocationPanel(ctl)
    items = [SimpleNamespace(path="a.jpg", meta=Meta(city="Queens", country="United States")),
             SimpleNamespace(path="b.jpg", meta=Meta(city="Brooklyn", country="United States"))]
    panel.refresh(items)
    assert panel.edits["country"].text() == "United States"
    assert panel.edits["city"].text() == "" and panel.edits["city"].placeholderText() == "Different"
    panel._typed("city")  # nothing typed where they differ: left alone
    assert writes == []
    panel.edits["state"].setText("New York")
    panel._typed("state")
    assert [p for p, _ in writes[0]] == ["a.jpg", "b.jpg"] and "-XMP-photoshop:State=New York" in writes[0][0][1]
    items[0].meta.gps = None
    panel.from_gps()
    assert "GPS" in panel.note.text() and not panel.note.isHidden()


def test_saved_places(monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.location_panel import LocationPanel

    writes = []
    settings = SimpleNamespace(location_places=[{"city": "fernley", "state": "nevada", "country": "usa"}],
                               save=lambda: None)
    ctl = SimpleNamespace(exiftool_ok=True, write_metadata=lambda jobs, what: writes.append(jobs),
                          model=SimpleNamespace(all_items=[]), settings=settings)
    panel = LocationPanel(ctl)
    panel.refresh([SimpleNamespace(path="a.jpg", meta=Meta())])
    panel._use_place(settings.location_places[0])
    assert writes[0][0][1][:4] == ["-P", "-XMP-photoshop:City=fernley", "-IPTC:City=fernley",
                                   "-XMP-photoshop:State=nevada"]
    panel.edits["city"].setText("reno")
    panel._add_place()
    assert settings.location_places[0] == {"city": "reno", "state": "", "country": ""}  # the newest first
    names = [panel.places_row.itemAt(i).widget().text() for i in range(panel.places_row.count())
             if panel.places_row.itemAt(i).widget()]
    assert names == ["reno", "fernley", "＋"]
    # the last-used place first (cards, the user's approved mock-up)
    panel._use_place(settings.location_places[1])
    assert [p["city"] for p in settings.location_places] == ["fernley", "reno"]
