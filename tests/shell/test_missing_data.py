from types import SimpleNamespace

from photo_manager.core.metadata import Meta
from photo_manager.core.templates import rename_pattern_regex
from photo_manager.ui.grid import missing_data

REGEX = rename_pattern_regex("{MM}-{DD}-{YYYY} {hh}-{mm}-{ss} {AMPM}")


def item(name, **meta):
    return SimpleNamespace(name=name, path=name, kind="image", meta=Meta(**meta))


def test_what_is_missing():
    complete = item("11-21-2026 02-53-12 PM.jpg", keywords=["queens"], city="queens")
    assert missing_data(complete, REGEX) == []
    assert missing_data(item("PXL_20261121_195312.jpg", keywords=["a"], country="usa"), REGEX) == [
        "Name not in your rename format"]
    assert missing_data(item("11-21-2026 02-53-12 PM.jpg"), REGEX) == [
        "Keywords: none", "Location: no City, State or Country"]
    # not read yet, or not a photo: no mark
    assert missing_data(SimpleNamespace(name="x.jpg", path="x.jpg", kind="image", meta=None), REGEX) == []
    assert missing_data(SimpleNamespace(name="x.mp4", path="x.mp4", kind="video", meta=Meta()), REGEX) == []
