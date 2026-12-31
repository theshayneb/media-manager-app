"""Customize top bar (0.7.153, the user's approved mock-up)."""

from PySide6.QtWidgets import QApplication, QToolBar


def _names(bar):
    from media_manager import bar_custom

    out = []
    for a in bar.actions():
        if a.isSeparator():
            out.append("|")
        elif bar_custom._is_space(getattr(a, "defaultWidget", lambda: None)()):
            out.append("~")
        else:
            out.append(bar_custom.name_of(a, bar))
    return out


def test_customize_a_bar(tmp_path):
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import bar_custom
    from media_manager.app import build_window

    win = build_window()
    win.show()
    setup = win.bar_setups["photos"]
    bar = win.photos.findChildren(QToolBar)[0]
    assert set(win.bar_setups) == {"photos", "music", "movies", "books"}
    usual = _names(bar)
    assert usual[:4] == ["View", "Edit", "Convert", "Open"] and usual[-1] == "Settings"
    gear = setup.items["Settings"].action.defaultWidget().menu()
    assert bar_custom.TITLE in [a.text() for a in gear.actions()]

    dlg = bar_custom.CustomizeDialog(setup)
    on = dlg.on
    # Delete off the bar; Edit to the end, before Settings; Open icon only with its own text; a separator first
    row = next(i for i in range(on.count()) if on.item(i).text().startswith("Delete"))
    on.setCurrentRow(row)
    dlg._take()
    edit = on.takeItem(1)
    on.insertItem(on.count() - 1, edit)
    on.setCurrentRow(next(i for i in range(on.count()) if on.item(i).text().startswith("Open ")))
    dlg.radios["icon"].setChecked(True)
    dlg.text.setText("Show")
    dlg._set("text", "Show")
    dlg.off.setCurrentRow(dlg.off.count() - 2)  # (Separator)
    on.setCurrentRow(-1)
    dlg._add()
    QApplication.processEvents()
    assert dlg.off.count() >= 2 and dlg.off.item(dlg.off.count() - 2).text().strip("─ ") == "Separator"
    # Settings can't be taken off
    on.setCurrentRow(next(i for i in range(on.count()) if on.item(i).text().startswith("Settings")))
    dlg._take()
    assert "Settings" in _names(bar)
    dlg.accept()
    now = _names(bar)
    assert "Delete" not in now and now.index("Edit") > now.index("Refresh") and now[0] == "View"
    assert now[-3:] == ["Edit", "Settings", "|"]  # (the separator was added at the end)
    delete = setup.items["Delete"].action
    assert delete in win.photos.actions()  # (its shortcut still works)
    open_ = setup.items["Open"].action
    assert open_.iconText() == "Show"
    from PySide6.QtWidgets import QToolButton

    assert bar.widgetForAction(open_).toolButtonStyle() == QToolButton().toolButtonStyle().ToolButtonIconOnly
    kept = win.media.top_bars["photos"]
    assert {"id": "Open", "style": "icon", "text": "Show"} in kept

    # Cancel puts it back as it was
    dlg = bar_custom.CustomizeDialog(setup)
    dlg._reset()
    assert _names(bar) == usual
    dlg.reject()
    assert _names(bar) == now
    # Reset + Save: the usual again, nothing kept
    dlg = bar_custom.CustomizeDialog(setup)
    dlg._reset()
    dlg.accept()
    assert _names(bar) == usual and "photos" not in win.media.top_bars
    win.close()
