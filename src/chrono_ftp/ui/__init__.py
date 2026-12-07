"""The PySide6 user interface. Pure window actions live here; server work does not."""

import sys

from PySide6.QtWidgets import QApplication

from chrono_ftp.core.language import _
from chrono_ftp.core import language

from chrono_ftp.ui import theme
from chrono_ftp.ui.exactfont import program_font
from chrono_ftp.ui.icons import application_icon
from chrono_ftp.ui.languageswitch import install, install_qt_translation
from chrono_ftp.ui.mainwindow import WINDOW_TITLE, MainWindow
from chrono_ftp.ui.singlecopy import SingleCopy, socket_name, tell_running_copy

# --- Version ------------------------------------------------------------
__version__ = "__init__.py 0.0.66"

# --- Version history ----------------------------------------------------
# v0.0.66: Every part of Qt notes the texts it gets from _ before the first window is made, so a change of language sets them again (D-115)
# v0.0.65: The text of the whole program is in Noto Sans, shipped with it (D-114)
# v0.0.60: Qt's own texts (the Yes and No of a question, the Cancel of a window) come in the language of the program too (D-112)
# v0.0.45: A workspace chosen to open by itself opens at start, and the connections window then stays shut (FI-02)
# v0.0.31: The connections window starts on the connection that was last live (D-053)
# v0.0.25: One Chrono FTP at a time: a second start brings the running one to the front (D-051)
# v0.0.14: The program icon, and the windows belong to the start-menu entry chrono-ftp
# v0.0.5: The connection list opens at start, because there is no tab yet
# v0.0.4: The description follows D-022
# v0.0.3: The program starts here
# v0.0.1: Initial skeleton


install()  # every part of Qt notes the texts it gets from _, before the first window is made (D-115)

DESKTOP_FILE_NAME: str = "chrono-ftp"  # the start-menu entry chrono-ftp.desktop; the taskbar puts the windows on its button


def main() -> int:
    application = QApplication(sys.argv)
    application.setFont(program_font(application.font()))  # Noto Sans, at the size the desktop gives its text (D-114)
    install_qt_translation(application, language.in_use())  # Qt's own words in the language of the program
    application.setApplicationName(_(WINDOW_TITLE))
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
