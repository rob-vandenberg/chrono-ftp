"""Qt's own texts in the language of the program (D-112): the Yes and No of a question and the Cancel of a window are Qt's words, and
come in the chosen language as the program's own texts do."""

from collections.abc import Generator

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from chrono_ftp.core import language
from chrono_ftp.ui import install_qt_translation

# --- Version ------------------------------------------------------------
__version__ = "test_ui_language.py 0.0.60"

# --- Version history ----------------------------------------------------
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
