"""Windows and dialog boxes, button icons and the exact text size (D-114): a window keeps its size and place, a dialog box is fixed and
centred, both have only a close button; on Linux the buttons of a button row carry the program's icons; text grows with every 5 %."""

from collections.abc import Generator

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QMessageBox, QStyle, QVBoxLayout
from pytestqt.qtbot import QtBot

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.core import platforms
from chrono_ftp.transfers.options import Conflict
from chrono_ftp.ui import scaling, theme, windowkinds
from chrono_ftp.ui.exactfont import FAMILY, exact_pixel_size, program_font
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.overwritedialog import OverwriteDialog

# --- Version ------------------------------------------------------------
__version__ = "test_ui_windowkinds.py 1.0.68"

# --- Version history ----------------------------------------------------
# v1.0.68: A place is kept with Qt's saveGeometry; a place of before is still read; damaged ones (D-114)
# v1.0.67: The three update windows are dialog boxes (D-117)
# v0.0.65: Initial release: windows and dialog boxes, button icons on Linux, exact text sizes (D-114)

STEPS: range = range(50, 205, 5)  # every UI scaling the settings offer
SAMPLE: str = "The quick brown fox jumps over the lazy dog"


class NotesWindow(QDialog):
    """A window as the program has them: one that is no dialog box."""

    def __init__(self, parent: MainWindow) -> None:
        super().__init__(parent)
        QVBoxLayout(self).addWidget(QDialogButtonBox(QDialogButtonBox.StandardButton.Close))


class Question(QMessageBox):
    """A message box: a dialog box, whatever it is called."""


@pytest.fixture
def at_full_size(qtbot: QtBot) -> Generator[QApplication]:
    """The program's own font at 100 %, as the program starts (ui.main); afterwards the font and the scale the tests run with. On Windows
    the tests have no font of the system, so text has a real size there only in the program's own font."""
    del qtbot  # it makes the application
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    font_was = application.font()
    scaling.set_scale(application, scaling.STANDARD_SCALE)
    application.setFont(program_font(font_was))
    scaling._state.font_at_full_size = None  # noqa: SLF001 - the program's own font is the font at 100 %, as at its start
    yield application
    scaling.set_scale(application, scaling.STANDARD_SCALE)
    application.setFont(font_was)
    scaling._state.font_at_full_size = None  # noqa: SLF001


def conflict() -> Conflict:
    """A file that is there already: the question of the overwrite dialog box."""
    return Conflict("report.txt", "/srv", True, 5, 1_700_000_000.0, 3, 1_600_000_000.0, None, connection="Shop")


def main_window(qtbot: QtBot) -> MainWindow:
    window = MainWindow()
    qtbot.addWidget(window)
    with qtbot.waitExposed(window):
        window.show()
    return window


def shown(qtbot: QtBot, window: QDialog) -> QDialog:
    with qtbot.waitExposed(window):
        window.show()
    return window


def test_the_true_dialog_boxes_are_the_message_boxes_and_the_seven_named() -> None:
    assert windowkinds.DIALOG_BOXES == {"QMessageBox", "OverwriteDialog", "HostKeyDialog", "Countdown", "UpdateAvailableWindow", "UpdateDownloadedWindow", "UpdateInstalledWindow"}
    assert OverwriteDialog.__name__ in windowkinds.DIALOG_BOXES


@pytest.mark.usefixtures("program_style")
def test_a_window_has_only_a_close_button_and_can_be_resized(qtbot: QtBot) -> None:
    window = shown(qtbot, NotesWindow(main_window(qtbot)))
    flags = window.windowFlags()
    assert flags & Qt.WindowType.WindowCloseButtonHint
    assert not flags & (Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint)
    assert not flags & Qt.WindowType.WindowContextHelpButtonHint
    assert window.minimumSize() != window.maximumSize()


@pytest.mark.usefixtures("program_style")
def test_a_dialog_box_is_fixed_centred_on_the_main_window_and_remembers_nothing(qtbot: QtBot) -> None:
    main = main_window(qtbot)
    box = Question(QMessageBox.Icon.Question, "Chrono FTP", "Replace the file?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, main)
    shown(qtbot, box)
    flags = box.windowFlags()
    assert flags & Qt.WindowType.WindowCloseButtonHint
    assert not flags & (Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint)
    assert box.minimumSize() == box.maximumSize() == box.size()
    middle = box.frameGeometry().center() - main.frameGeometry().center()
    assert abs(middle.x()) <= 1 and abs(middle.y()) <= 1
    box.move(box.pos() + QPoint(30, 20))
    box.hide()
    assert not any(name.endswith("Question") for name in windowkinds.saved())


@pytest.mark.usefixtures("program_style")
def test_a_dialog_box_keeps_a_fixed_size_that_grows_with_the_ui_scaling(qtbot: QtBot, at_full_size: QApplication) -> None:
    box = shown(qtbot, OverwriteDialog(conflict(), main_window(qtbot)))
    at_100 = box.size()
    assert box.minimumSize() == box.maximumSize() == at_100
    scaling.set_scale(at_full_size, 150)
    qtbot.waitUntil(lambda: box.width() > at_100.width() and box.height() > at_100.height())  # its texts wrap anew, so not exactly 1.5
    assert box.minimumSize() == box.maximumSize() == box.size()


@pytest.mark.usefixtures("program_style")
def test_a_window_opens_where_it_was_with_its_size_after_a_restart_and_follows_the_scaling(qtbot: QtBot, at_full_size: QApplication) -> None:
    main = main_window(qtbot)
    notes = shown(qtbot, NotesWindow(main))
    notes.setGeometry(QRect(60, 40, 400, 300))
    placed = notes.pos()
    notes.close()
    main.close()  # the window file is written as the program ends
    assert saved_settings.load_window()[windowkinds.PLACE_PREFIX + "NotesWindow"].startswith("400,300;")  # its size at 100 %, then Qt's own geometry
    main = main_window(qtbot)  # the program starts at the scaling of its settings
    scaling.set_scale(at_full_size, 150)
    again = shown(qtbot, NotesWindow(main))
    assert again.pos() == placed
    assert again.size() == QSize(600, 450)


@pytest.mark.usefixtures("program_style")
def test_a_window_whose_screen_is_gone_opens_in_the_middle_of_the_main_window(qtbot: QtBot) -> None:
    saved_settings.save_window({windowkinds.PLACE_PREFIX + "NotesWindow": "90000,90000,400,300"})  # a screen far to the right, unplugged
    main = main_window(qtbot)
    notes = shown(qtbot, NotesWindow(main))
    assert notes.size() == QSize(400, 300)
    middle = notes.frameGeometry().center() - main.frameGeometry().center()
    assert abs(middle.x()) <= 1 and abs(middle.y()) <= 1


@pytest.mark.parametrize("damaged", ["", "a,b,c,d", "1,2,3", "1,2,0,300", "1,2,-5,300", "1,2,99999999999,3", "400,300;", "400,300;not base64!",
                                     "a,b;AAAA", "0,300;AAAA", "400;AAAA", "400,300;" + "A" * 5000])
def test_a_damaged_place_opens_the_window_as_a_new_one(damaged: str) -> None:
    assert windowkinds._place(damaged) is None  # noqa: SLF001 - the reading of window.json itself (OR-15)


@pytest.mark.skipif(platforms.WINDOWS, reason="Windows shows no icons on buttons")
@pytest.mark.usefixtures("program_style")
def test_on_linux_the_buttons_of_a_button_row_have_the_programs_icons_in_the_colour_of_the_text(qtbot: QtBot) -> None:
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    qtbot.addWidget(buttons)
    for which in (QDialogButtonBox.StandardButton.Ok, QDialogButtonBox.StandardButton.Cancel):
        button = buttons.button(which)
        assert button is not None and not button.icon().isNull()
        # the program's own Breeze icon, drawn in the text colour of the look in use (test_ui_icons): visible on Dark and on Light alike
        assert button.icon().name() == theme.STANDARD_ICONS[QStyle.StandardPixmap.SP_DialogOkButton if which == QDialogButtonBox.StandardButton.Ok else QStyle.StandardPixmap.SP_DialogCancelButton]


@pytest.mark.skipif(not platforms.WINDOWS, reason="only Windows shows no icons on buttons")
@pytest.mark.usefixtures("program_style")
def test_on_windows_the_buttons_of_a_button_row_have_no_icons(qtbot: QtBot) -> None:
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    qtbot.addWidget(buttons)
    button = buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert button is not None and button.icon().isNull()


def test_every_five_percent_step_gives_another_text_size(at_full_size: QApplication) -> None:
    widths: list[float] = []
    sizes: list[float] = []
    for percent in STEPS:
        scaling.set_scale(at_full_size, percent)
        widths.append(QFontMetricsF(at_full_size.font()).horizontalAdvance(SAMPLE))
        sizes.append(exact_pixel_size(at_full_size.font()))
    assert all(smaller < larger for smaller, larger in zip(widths, widths[1:], strict=False))
    at_100 = sizes[STEPS.index(100)]
    for percent, size in zip(STEPS, sizes, strict=True):
        assert size == pytest.approx(at_100 * percent / 100, abs=0.05)  # exactly as large, to a twentieth of a pixel


def test_the_text_of_the_program_is_noto_sans(qtbot: QtBot) -> None:
    del qtbot
    font = program_font(QApplication.font())
    assert font.family() == FAMILY


@pytest.mark.usefixtures("program_style")
def test_a_place_kept_by_version_1_0_67_still_opens_the_window_there(qtbot: QtBot) -> None:
    saved_settings.save_window({windowkinds.PLACE_PREFIX + "NotesWindow": "60,40,400,300"})  # the corner of the frame, as 1.0.67 kept it
    notes = shown(qtbot, NotesWindow(main_window(qtbot)))
    assert notes.pos() == QPoint(60, 40) and notes.size() == QSize(400, 300)


@pytest.mark.usefixtures("program_style")
def test_a_saved_geometry_whose_screen_is_gone_opens_in_the_middle_of_the_main_window(qtbot: QtBot) -> None:
    far = QDialog()
    qtbot.addWidget(far)
    far.setGeometry(QRect(90000, 90000, 400, 300))  # a screen far to the right, unplugged
    geometry = bytes(far.saveGeometry().toBase64().data()).decode("ascii")
    saved_settings.save_window({windowkinds.PLACE_PREFIX + "NotesWindow": f"400,300;{geometry}"})
    main = main_window(qtbot)
    notes = shown(qtbot, NotesWindow(main))
    assert notes.size() == QSize(400, 300)
    middle = notes.frameGeometry().center() - main.frameGeometry().center()
    assert abs(middle.x()) <= 1 and abs(middle.y()) <= 1
