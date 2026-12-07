"""Qt's own texts in the language of the program (D-112): the Yes and No of a question and the Cancel of a window are Qt's words, and
come in the chosen language as the program's own texts do. A language picked in Settings shows at once, in every open window, and Cancel
puts the one before back (D-115)."""

import gettext
from collections.abc import Generator
from pathlib import Path
from typing import override

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QDialogButtonBox, QGroupBox, QLabel, QLineEdit, QListWidget, QWidget
from pytestqt.qtbot import QtBot

from chrono_ftp.config.settings import Settings
from chrono_ftp.core import language
from chrono_ftp.ui import install_qt_translation, languageswitch
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.settingsdialog import SettingsDialog

# --- Version ------------------------------------------------------------
__version__ = "test_ui_language.py 0.0.66"

# --- Version history ----------------------------------------------------
# v0.0.66: After a change only the texts from _ are set again: names, typed text and text set later stay; a second change works too (D-115)
# v0.0.65: A language picked in Settings shows at once in every open window, Qt's words too, and Cancel puts the one before back;
#          the person's own words never change (D-115)
# v0.0.60: Initial: Qt's own words in the chosen language, a country form falling back to its language, US English untouched (D-112)


@pytest.fixture
def application(qtbot: QtBot) -> Generator[QApplication]:
    del qtbot  # it makes the application
    found = QApplication.instance()
    assert isinstance(found, QApplication)
    yield found


def test_qts_own_buttons_come_in_the_chosen_language(application: QApplication) -> None:
    translator = install_qt_translation(application, "nl")
    assert translator is not None
    try:
        assert QCoreApplication.translate("QPlatformTheme", "&Yes") == "&Ja"
        assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "Annuleren"
    finally:
        application.removeTranslator(translator)
    assert QCoreApplication.translate("QPlatformTheme", "&Yes") == "&Yes"


def test_a_language_of_a_country_takes_qts_words_of_its_language(application: QApplication) -> None:
    translator = install_qt_translation(application, "nl_BE")  # Qt has nl, not nl_BE
    assert translator is not None
    application.removeTranslator(translator)


def test_us_english_and_a_language_qt_does_not_have_leave_qts_words_as_they_are(application: QApplication) -> None:
    assert install_qt_translation(application, language.DEFAULT_LANGUAGE) is None
    assert install_qt_translation(application, "xx") is None
    assert QCoreApplication.translate("QPlatformTheme", "&Yes") == "&Yes"


MARK_OPEN: str = "\u27ea"  # a text of the test language is the US English one between these, so a text left in US English is seen
MARK_CLOSE: str = "\u27eb"


def marked(text: str) -> str:
    return MARK_OPEN + text + MARK_CLOSE


class Marked(gettext.NullTranslations):
    """The test language: every text of the program, whatever it is, between marks."""

    @override
    def gettext(self, message: str) -> str:
        return marked(message)

    @override
    def ngettext(self, msgid1: str, msgid2: str, n: int) -> str:
        return marked(msgid1 if n == 1 else msgid2)


def shown_texts(application: QApplication) -> list[str]:
    """Every text a person can read in the open windows: titles, labels, buttons, boxes, choices, rows, menus, tips."""
    texts: list[str] = []
    for widget in application.allWidgets():
        if not widget.isVisible():
            continue
        texts += [widget.toolTip(), widget.windowTitle() if widget.isWindow() else ""]
        if isinstance(widget, (QLabel, QAbstractButton)):
            texts.append(widget.text())
        elif isinstance(widget, QLineEdit):
            texts.append(widget.text())
        elif isinstance(widget, QGroupBox):
            texts.append(widget.title())
        elif isinstance(widget, QComboBox):
            texts += [widget.itemText(index) for index in range(widget.count())]
        elif isinstance(widget, QListWidget):
            texts += [item.text() for item in (widget.item(row) for row in range(widget.count())) if item is not None]
        for action in widget.actions():
            texts += [action.text(), action.toolTip()]
    return [text for text in texts if text]


@pytest.fixture
def marked_language(monkeypatch: pytest.MonkeyPatch, application: QApplication) -> Generator[str]:
    """The test language "nl" (so Qt's own Dutch words come too), every text between marks; US English again afterwards."""
    real_load = language.load

    def load(code: str, folder: Path | None = None) -> gettext.NullTranslations | None:
        return Marked() if code == "nl" else real_load(code, folder)

    monkeypatch.setattr(language, "load", load)
    yield "nl"
    languageswitch.switch(application, language.DEFAULT_LANGUAGE)
    language.start(language.DEFAULT_LANGUAGE)


def test_a_language_picked_in_settings_shows_at_once_everywhere_and_cancel_puts_the_one_before_back(
        qtbot: QtBot, application: QApplication, marked_language: str) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    dialog = SettingsDialog(window.settings, window, None, window._try_out_settings)  # noqa: SLF001 - the call open_settings makes
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.language.addItem("Nederlands", marked_language)
    before = shown_texts(application)
    dialog.language.setCurrentIndex(dialog.language.findData(marked_language))
    now = shown_texts(application)
    assert sum(text.startswith(MARK_OPEN) for text in now) > len(now) // 2
    assert marked("Settings") in now and marked("Language") in now
    cancel = dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel)
    assert cancel is not None
    qtbot.waitUntil(lambda: cancel.text() == "Annuleren")  # Qt's own words come in the language too: Qt tells its parts in an event
    window.settings = dialog.kept(window.settings)  # Cancel, as open_settings does it
    window._apply_settings()  # noqa: SLF001
    qtbot.waitUntil(lambda: cancel.text() == "Cancel")
    assert shown_texts(application) == before


def test_only_texts_from_the_program_change_never_names_or_what_was_typed(qtbot: QtBot, application: QApplication, marked_language: str) -> None:
    """A name that reads exactly like a text of the program, in a label, on a tab, in a field or in a list, stays as the person wrote
    it: only what the program set from _ is set again (D-115)."""
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    word = "Connections"  # a word of the program, used as a name
    window.tab_bar.addTab(word)
    label = QLabel(word)
    field = QLineEdit(word)
    rows = QListWidget()
    rows.addItems([word, language._(word)])
    for part in (label, field, rows):
        qtbot.addWidget(part)
    languageswitch.switch(application, marked_language)
    assert window.tab_bar.tabText(window.tab_bar.count() - 1) == word
    assert label.text() == word and field.text() == word
    assert [item.text() for item in (rows.item(0), rows.item(1)) if item is not None] == [word, marked(word)]


def test_a_sentence_from_the_program_keeps_the_name_in_it(qtbot: QtBot, application: QApplication, marked_language: str) -> None:
    label = QLabel(language._("The folder sizes could not be counted: {reason}").format(reason="Connections"))
    qtbot.addWidget(label)
    languageswitch.switch(application, marked_language)
    assert label.text() == marked("The folder sizes could not be counted: {reason}").format(reason="Connections")


def test_a_text_set_later_without_the_program_words_is_left_alone(qtbot: QtBot, application: QApplication, marked_language: str) -> None:
    label = QLabel(language._("Refresh"))
    qtbot.addWidget(label)
    label.setText("/srv/www")  # a path put in its place
    languageswitch.switch(application, marked_language)
    assert label.text() == "/srv/www"


def test_a_second_change_sets_the_texts_again_too(qtbot: QtBot, application: QApplication, marked_language: str) -> None:
    holder = QWidget()
    qtbot.addWidget(holder)
    action = QAction(language._("Refresh"), holder)
    holder.addAction(action)
    languageswitch.switch(application, marked_language)
    assert action.text() == marked("Refresh") == action.toolTip()
    languageswitch.switch(application, language.DEFAULT_LANGUAGE)
    assert action.text() == "Refresh"
    action.setText("Elsewhere")
    assert action.toolTip() == "Elsewhere"  # a tooltip Qt makes of the text still follows it
