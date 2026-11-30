def test_suggests_the_keyword_being_typed():
    from PySide6.QtWidgets import QApplication, QLineEdit

    QApplication.instance() or QApplication([])
    from photo_manager.ui.keyword_completer import KeywordCompleter

    edit = QLineEdit()
    c = KeywordCompleter(edit)
    edit.setCompleter(c)
    c.set_words(["queens", "Brooklyn", "brooklyn", "new york", "museum"])
    assert c.model().stringList() == ["Brooklyn", "museum", "new york", "queens"]  # once each, A–Z
    edit.setText("queens, bro")
    assert c.splitPath(edit.text()) == ["bro"]
    c.setCompletionPrefix("bro")
    assert c.currentIndex().data() == "Brooklyn"
    assert c.currentCompletion() == "queens, Brooklyn"  # the first keyword kept
    edit.setText("yor")
    c.setCompletionPrefix("yor")
    assert c.currentCompletion() == "new york"  # (found anywhere in the keyword; nothing before it)
