"""The PySide6 user interface. Pure window actions live here; server work does not."""

import sys
from pathlib import Path

import PySide6
from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication

from chrono_ftp.core import language

from chrono_ftp.ui import theme
from chrono_ftp.ui.icons import application_icon
from chrono_ftp.ui.mainwindow import WINDOW_TITLE, MainWindow
from chrono_ftp.ui.singlecopy import SingleCopy, socket_name, tell_running_copy

# --- Version ------------------------------------------------------------
__version__ = "__init__.py 0.0.60"

# --- Version history ----------------------------------------------------
# v0.0.60: Qt's own texts (the Yes and No of a question, the Cancel of a window) come in the language of the program too (D-112)
# v0.0.45: A workspace chosen to open by itself opens at start, and the connections window then stays shut (FI-02)
# v0.0.31: The connections window starts on the connection that was last live (D-053)
# v0.0.25: One Chrono FTP at a time: a second start brings the running one to the front (D-051)
# v0.0.14: The program icon, and the windows belong to the start-menu entry chrono-ftp
# v0.0.5: The connection list opens at start, because there is no tab yet
# v0.0.4: The description follows D-022
# v0.0.3: The program starts here
# v0.0.1: Initial skeleton


DESKTOP_FILE_NAME: str = "chrono-ftp"  # the start-menu entry chrono-ftp.desktop; the taskbar puts the windows on its button


QT_TRANSLATIONS: str = "qtbase_{code}.qm"  # Qt's own texts, as PySide6 ships them


def qt_translations_folders() -> list[Path]:
    """Where Qt's own translations may stand: where Qt says, and where PySide6 keeps them on Linux and on Windows."""
    package = Path(PySide6.__file__).resolve().parent
    return [Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)), package / "Qt" / "translations", package / "translations"]


def install_qt_translation(application: QApplication, code: str) -> QTranslator | None:
    """Qt's own words in the language of the program: nl_BE first, then nl. A language Qt has no file for keeps them in US English."""
    if code == language.DEFAULT_LANGUAGE:
        return None
    for name in dict.fromkeys((code, code.split("_")[0])):
        for folder in qt_translations_folders():
            translator = QTranslator(application)
            if translator.load(str(folder / QT_TRANSLATIONS.format(code=name))):
                application.installTranslator(translator)
                return translator
    return None


def main() -> int:
    application = QApplication(sys.argv)
    install_qt_translation(application, language.in_use())  # the texts of the program are already in that language: they load with their modules
    application.setApplicationName(WINDOW_TITLE)
    application.setDesktopFileName(DESKTOP_FILE_NAME)
    application.setWindowIcon(application_icon())
    if tell_running_copy(socket_name()):
        return 0  # the running Chrono FTP comes to the front instead
    theme.apply(application)
    window = MainWindow()
    single_copy = SingleCopy(socket_name(), window.come_forward, application)
    window.show()
    if not window.open_start_workspace():  # a workspace that opens by itself fills the window: the connections window would be in the way (FI-02)
        window.show_connection_list_at_start()
    result = application.exec()
    single_copy.close()
    return result
