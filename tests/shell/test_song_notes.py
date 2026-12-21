from datetime import date
from types import SimpleNamespace

from media_manager import song_notes


def _details(**kw):
    track = SimpleNamespace(title="Riptide", artist="Vance Joy", album="Dream Your Life Away", album_artist="",
                            year="2014", genre="Pop", rating=4, track="3", obsidian_tags="summer; road-trip",
                            obsidian_notes="Heard it at the lake.")
    for k, v in kw.items():
        setattr(track, k, v)
    return SimpleNamespace(track=track, lyrics="I was scared of dentists and the dark\n")


def test_note_from_template(tmp_path):
    vault = tmp_path / "Dashboard"
    (vault / "Templates").mkdir(parents=True)
    (vault / "Templates" / "Song.md").write_text("# {{title}}\nby {{ artist }} ({{year}}) ★{{rating}}\n"
                                                 "tags: [music, {{obsidian_tags}}]\n{{lyrics}}\n<% tp.date.now() %> "
                                                 "{{unknown}}", encoding="utf-8")
    vals = song_notes.values(_details(), r"C:\Music\Vance Joy - Riptide.mp3", date(2026, 12, 21))
    assert vals["date"] == "2026-12-21" and vals["obsidian_tags"] == "summer, road-trip"
    note = song_notes.make_note(vault, r"Music\Songs".replace("\\", "/"), "Templates/Song.md",
                                "{{artist}} - {{title}}", vals)
    assert note == vault / "Music" / "Songs" / "Vance Joy - Riptide.md"
    text = note.read_text(encoding="utf-8")
    assert text.startswith("# Riptide\nby Vance Joy (2014) ★4\ntags: [music, summer, road-trip]\nI was scared")
    assert "<% tp.date.now() %> {{unknown}}" in text  # the vault's own template tools' bits kept
    note.write_text("my edits", encoding="utf-8")
    assert song_notes.make_note(vault, "Music/Songs", "Templates/Song.md", "", vals) is None  # never overwritten
    assert note.read_text(encoding="utf-8") == "my edits"
    # No template: the plain song note; names Windows can't have are cleaned.
    vals = song_notes.values(_details(title='What? "Now"', artist="AC/DC"), "x.mp3")
    note = song_notes.make_note(vault, "", "", "", vals)
    assert note.name == "ACDC - What Now.md" and "artist: \"AC/DC\"" in note.read_text(encoding="utf-8")


def test_dialog_and_keep_hook(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager import song_notes_window
    from music_manager.core import tags
    vault = tmp_path / "Dashboard"
    vault.mkdir()
    media = SimpleNamespace(obsidian_vault=str(vault), song_notes_on=False, song_notes_folder="",
                            song_notes_template="", song_notes_name="", save=lambda: None)
    dlg = song_notes_window.SongNotesDialog(media)
    dlg.on.setChecked(True)
    dlg.folder.setText("Music")
    dlg.save()
    assert media.song_notes_on and media.song_notes_folder == "Music" and media.song_notes_name

    monkeypatch.setattr(tags, "read", lambda path, with_details=False: _details())
    made, problems = song_notes_window.notes_for(media, [str(tmp_path / "Riptide.mp3")])
    assert [p.name for p in made] == ["Vance Joy - Riptide.md"] and not problems
    media.song_notes_on = False
    assert song_notes_window.notes_for(media, ["x.mp3"]) == ([], [])
