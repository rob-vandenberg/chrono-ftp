"""Qt's own texts in the language of the program (D-112): the Yes and No of a question and the Cancel of a window are Qt's words, and
come in the chosen language as the program's own texts do. A language picked in Settings shows at once, in every open window, and Cancel
puts the one before back (D-115)."""

import struct
from collections.abc import Generator
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QDialogButtonBox, QGroupBox, QLabel, QListWidget, QWidget
from pytestqt.qtbot import QtBot

from chrono_ftp.config.settings import Settings
from chrono_ftp.core import language
from chrono_ftp.ui import install_qt_translation, languageswitch
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.settingsdialog import SettingsDialog

# --- Version ------------------------------------------------------------
__version__ = "test_ui_language.py 0.0.65"

# --- Version history ----------------------------------------------------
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
HEADER: str = "Content-Type: text/plain; charset=UTF-8\nPlural-Forms: nplurals=2; plural=(n != 1);\n"


def marked(text: str) -> str:
    return MARK_OPEN + text + MARK_CLOSE


def write_marked_language(path: Path) -> None:
    """A compiled translation of every text the program has asked for so far, each the US English text between marks, as msgfmt
    writes one (the test needs no gettext tools)."""
    texts, plurals = language.asked()
    entries = [(b"", HEADER.encode())]
    entries += [(text.encode(), marked(text).encode()) for text in texts if text]
    entries += [((one + "\0" + many).encode(), (marked(one) + "\0" + marked(many)).encode()) for one, many in plurals]
    entries.sort()
    keys_start = 28
    values_start = keys_start + len(entries) * 8
    data_start = values_start + len(entries) * 8
    keys, values, data = b"", b"", b""
    for original, _translated in entries:
        keys += struct.pack("<II", len(original), data_start + len(data))
        data += original + b"\0"
    for _original, translated in entries:
        values += struct.pack("<II", len(translated), data_start + len(data))
        data += translated + b"\0"
    path.write_bytes(struct.pack("<IIIIIII", 0x950412DE, 0, len(entries), keys_start, values_start, 0, 0) + keys + values + data)


def shown_texts(application: QApplication) -> list[str]:
    """Every text a person can read in the open windows: titles, labels, buttons, boxes, choices, rows of the program, menus, tips."""
    texts: list[str] = []
    for widget in application.allWidgets():
        if not widget.isVisible():
            continue
        texts += [widget.toolTip(), widget.windowTitle() if widget.isWindow() else ""]
        if isinstance(widget, (QLabel, QAbstractButton)):
            texts.append(widget.text())
        elif isinstance(widget, QGroupBox):
            texts.append(widget.title())
        elif isinstance(widget, QComboBox) and not widget.isEditable():
            texts += [widget.itemText(index) for index in range(widget.count())]
        elif isinstance(widget, QListWidget):
            texts += [item.text() for item in (widget.item(row) for row in range(widget.count())) if item is not None]
        for action in widget.actions():
            texts += [action.text(), action.toolTip()]
    return [text for text in texts if text]


@pytest.fixture
def marked_language(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, application: QApplication) -> Generator[Path]:
    """The test language "nl" (so Qt's own Dutch words come too), every text of the program between marks; US English again after."""
    monkeypatch.setattr(language, "TRANSLATIONS_FOLDER", tmp_path)
    yield tmp_path / "nl.mo"
    languageswitch.switch(application, language.DEFAULT_LANGUAGE)
    language.start(language.DEFAULT_LANGUAGE)


def test_a_language_picked_in_settings_shows_at_once_everywhere_and_cancel_puts_the_one_before_back(
        qtbot: QtBot, application: QApplication, marked_language: Path) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    write_marked_language(marked_language)  # every text the main window asked for
    dialog = SettingsDialog(window.settings, window, None, window._try_out_settings)  # noqa: SLF001 - the call open_settings makes
    qtbot.addWidget(dialog)
    dialog.show()
    write_marked_language(marked_language)  # and those of the settings window
    dialog.language.addItem("Nederlands", "nl")  # the file was written after the window listed the languages
    before = shown_texts(application)
    program_texts = {text for text in before if language.catalogue().gettext(text) == text and text in language.asked()[0]}
    dialog.language.setCurrentIndex(dialog.language.findData("nl"))
    now = shown_texts(application)
    left = sorted(text for text in now if text in program_texts)
    assert left == [], f"still in US English after the change: {left}"
    assert any(text.startswith(MARK_OPEN) for text in now)
    cancel = dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel)
    assert cancel is not None
    qtbot.waitUntil(lambda: cancel.text() == "Annuleren")  # Qt's own words come in the language too: Qt tells its parts in an event
    window.settings = dialog.kept(window.settings)  # Cancel, as open_settings does it
    window._apply_settings()  # noqa: SLF001
    qtbot.waitUntil(lambda: cancel.text() == "Cancel")
    assert shown_texts(application) == before


def test_the_persons_own_words_never_change_language(qtbot: QtBot, application: QApplication, marked_language: Path) -> None:
    """A tab is named after its connection, and a field holds what the person typed: even a name that is also a word of the program
    stays exactly as the person wrote it (7.F of D-115)."""
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    word = "Connections"  # a word of the program, used as the person's own name
    language._(word)  # asked for, as the program asks for it
    window.tab_bar.addTab(word)
    write_marked_language(marked_language)
    assert word in language.asked()[0]
    languageswitch.switch(application, "nl")
    assert window.tab_bar.tabText(window.tab_bar.count() - 1) == word


def test_an_action_whose_tooltip_follows_its_text_keeps_following_it(qtbot: QtBot, application: QApplication, marked_language: Path) -> None:
    holder = QWidget()
    qtbot.addWidget(holder)
    action = QAction(language._("Refresh"), holder)
    holder.addAction(action)
    write_marked_language(marked_language)
    languageswitch.switch(application, "nl")
    assert action.text() == marked("Refresh") == action.toolTip()
    action.setText("Elsewhere")
    assert action.toolTip() == "Elsewhere"


def test_a_sentence_with_a_name_in_it_keeps_the_name(qtbot: QtBot, application: QApplication, marked_language: Path) -> None:
    label = QLabel(language._("The folder sizes could not be counted: {reason}").format(reason="Connections"))
    qtbot.addWidget(label)
    write_marked_language(marked_language)
    languageswitch.switch(application, "nl")
    assert label.text() == marked("The folder sizes could not be counted: Connections")
    assert Qt.TextFormat.AutoText == label.textFormat()
