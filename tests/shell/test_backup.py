from media_manager import backup


def test_back_up_and_restore_on_a_new_pc(tmp_path, monkeypatch):
    onedrive = tmp_path / "OneDrive"
    files = backup._files()
    for local, name in files:
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text(f"settings of {name}")
    assert backup.back_up(onedrive) == len(files)
    assert backup.back_up(onedrive) == 0  # unchanged: nothing copied again
    assert backup.restore_if_new(onedrive) == 0  # this PC has its own: never overwritten
    for local, _ in files:
        local.unlink()
    assert backup.restore_if_new(onedrive) == len(files)
    assert all(local.read_text() == f"settings of {name}" for local, name in files)


def test_nothing_without_onedrive():
    assert backup.back_up(None) == 0 and backup.restore_if_new(None) == 0
