"""The About window and the updates in the window (D-116, D-117; the application requirements, sections 6 and 7): F1, its layout and
sizes at every scale, its colours, its keys, Check for update with every answer, the update windows, Restart or Close, and the automatic
check. GitHub is never asked: its answers are given here."""

import time
from collections.abc import Callable, Generator
from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QWidget
from pytestqt.qtbot import QtBot

from chrono_ftp.config.settings import MONTHLY, NEVER
from chrono_ftp.connections.releases import DownloadStopped, GitHubBusy, GitHubUnreachable, Release, ReleaseFile, parse_version
from chrono_ftp.core import colours
from chrono_ftp.core.appinfo import program_version
from chrono_ftp.engine import updates
from chrono_ftp.ui import scaling, updatewindows
from chrono_ftp.ui.aboutdialog import (
    BUTTON_HEIGHT, CHECK_WIDTH, CLOSE_WIDTH, COULD_NOT_REACH_TEXT, GITHUB_BUSY_TEXT, HEIGHT, ICON_SIZE, LICENCE_HEIGHT, LICENCE_WIDTH, TITLE, WIDTH,
    AboutWindow,
)
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.settingsdialog import SettingsDialog
from chrono_ftp.ui.updatewindows import UpdateAvailableWindow, UpdateDownloadedWindow, UpdateInstalledWindow

# --- Version ------------------------------------------------------------
__version__ = "test_ui_about.py 1.0.67"

# --- Version history ----------------------------------------------------
# v1.0.67: The About window of every Chrono program and the updates: its layout, sizes, colours and keys, Check for update, the update
#          windows, Restart or Close, the automatic check (D-116, D-117)
# v0.0.36: The title bar shows the version
# v0.0.35: Initial: F1 opens the About window, which shows the version and closes with Close, Enter and Escape

NEWER: str = "99.0.1"


def a_release(tag: str = NEWER) -> Release:
    name = f"chrono-ftp-{tag}-amd64.deb"
    return Release(parse_version(tag) or (), tag, f"https://github.com/rob-vandenberg/chrono-ftp/releases/tag/{tag}",
                   (ReleaseFile(name, 5 * 1024 * 1024, "0" * 64, "https://github.com/a"),))


@pytest.fixture
def installed(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Release, ...] | Exception]:
    """This copy as one installed from the .deb, and GitHub's answers, the first given first: a list of releases, or what fails."""
    answers: list[tuple[Release, ...] | Exception] = []

    def fetch_releases(address: str, user_agent: str, **_options: object) -> tuple[Release, ...]:
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(updates, "install_kind", lambda: updates.DEB)
    monkeypatch.setattr(updates, "fetch_releases", fetch_releases)
    return answers


@pytest.fixture
def at_scale() -> Generator[QApplication]:
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    yield application
    scaling.set_scale(application, scaling.STANDARD_SCALE)


def main_window(qtbot: QtBot) -> MainWindow:
    window = MainWindow()
    qtbot.addWidget(window)
    with qtbot.waitExposed(window):
        window.show()
    return window


def about_opened_by_f1(qtbot: QtBot) -> tuple[MainWindow, AboutWindow]:
    window = main_window(qtbot)
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow)  # a key reaches only the active window
    window.local_side.file_list.setFocus()
    QTest.keySequence(window.local_side.file_list, QKeySequence("F1"))  # as a person presses it, on the part that has the focus
    qtbot.waitUntil(lambda: window.updates.about_window is not None and window.updates.about_window.isVisible())
    about = window.updates.about_window
    assert about is not None
    return window, about


def shown[T: QWidget](qtbot: QtBot, kind: type[T]) -> T:
    qtbot.waitUntil(lambda: any(isinstance(widget, kind) and widget.isVisible() for widget in QApplication.topLevelWidgets()))
    return next(widget for widget in QApplication.topLevelWidgets() if isinstance(widget, kind) and widget.isVisible())


@pytest.mark.usefixtures("program_style")
def test_f1_opens_the_about_window_with_its_three_lines_and_the_licence_with_the_focus(qtbot: QtBot) -> None:
    _window, about = about_opened_by_f1(qtbot)
    assert about.windowTitle() == TITLE == "About Chrono FTP"
    assert about.title.text() == f"Chrono FTP {program_version()}" and about.title.font().bold()
    assert about.copyright.text() == "Copyright © 2026 Rob Vandenberg"
    assert "https://github.com/rob-vandenberg/chrono-ftp" in about.link.text()
    text = about.licence.toPlainText()
    assert text.lstrip().startswith("GNU AFFERO GENERAL PUBLIC LICENSE")
    assert "Everyone is permitted to copy and distribute verbatim copies of this license document, but changing it is not allowed." in text
    qtbot.waitUntil(about.licence.hasFocus)
    assert about.close_button.isDefault() and about.check_button.isVisible()
    QTest.keyClick(about, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not about.isVisible())


def test_enter_closes_the_about_window(qtbot: QtBot) -> None:
    _window, about = about_opened_by_f1(qtbot)
    QTest.keyClick(about, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not about.isVisible())


@pytest.mark.usefixtures("program_style")
@pytest.mark.parametrize("percent", [100, 150])
def test_the_about_window_has_the_sizes_of_the_requirements_at_every_scale(qtbot: QtBot, at_scale: QApplication, percent: int) -> None:
    main = main_window(qtbot)  # the program starts at the scaling of its settings
    scaling.set_scale(at_scale, percent)
    about = AboutWindow(main)
    qtbot.addWidget(about)
    with qtbot.waitExposed(about):
        about.show()

    def at(size: int) -> int:
        return round(size * percent / 100)

    assert (about.width(), about.height()) == (at(WIDTH), at(HEIGHT))
    assert (about.minimumWidth(), about.minimumHeight()) == (at(WIDTH), at(HEIGHT))
    assert about.icon.size().width() == at(ICON_SIZE) and about.lines.height() == at(ICON_SIZE)
    assert (about.licence.width(), about.licence.height()) == (at(LICENCE_WIDTH), at(LICENCE_HEIGHT))
    assert (about.check_button.width(), about.check_button.height()) == (at(CHECK_WIDTH), at(BUTTON_HEIGHT))
    assert (about.close_button.width(), about.close_button.height()) == (at(CLOSE_WIDTH), at(BUTTON_HEIGHT))
    assert about.licence.mapTo(about, QPoint(0, 0)) == QPoint(at(18), at(18 + 80 + 18))
    bar = about.bar.mapTo(about, QPoint(0, 0))
    assert bar.x() == at(18 + 629 + 6) and about.bar.width() == at(18)
    assert about.close_button.mapTo(about, QPoint(0, 0)).y() + about.close_button.height() == about.height() - at(18)
    about.resize(about.width() + 100, about.height() + 80)
    qtbot.waitUntil(lambda: about.licence.width() == at(LICENCE_WIDTH) + 100 and about.licence.height() == at(LICENCE_HEIGHT) + 80)


@pytest.mark.parametrize("look", [colours.DARK, colours.LIGHT])
def test_the_about_window_has_its_own_colours_on_both_looks(qtbot: QtBot, look: str) -> None:
    was = colours.in_use()
    colours.use(look)
    try:
        about = AboutWindow()
        qtbot.addWidget(about)
        wanted = colours.ABOUT_LIGHT if look == colours.LIGHT else colours.ABOUT_DARK
        style = about.styleSheet()
        for colour in (wanted.window, wanted.field, wanted.border, wanted.handle, wanted.button_top, wanted.button_bottom, wanted.button_outline):
            assert colour in style
        assert wanted.link in about.link.text()
    finally:
        colours.use(was)


def test_the_keys_scroll_the_licence(qtbot: QtBot) -> None:
    about = AboutWindow()
    qtbot.addWidget(about)
    with qtbot.waitExposed(about):
        about.show()
    QTest.keyClick(about.licence, Qt.Key.Key_End)
    qtbot.waitUntil(lambda: about.bar.value() == about.bar.maximum() > 0)
    QTest.keyClick(about.licence, Qt.Key.Key_Home)
    assert about.bar.value() == 0
    QTest.keyClick(about.licence, Qt.Key.Key_PageDown)
    down = about.bar.value()
    assert down > 0
    QTest.keyClick(about.licence, Qt.Key.Key_Up)
    assert 0 < about.bar.value() < down


def test_check_for_update_in_a_copy_not_installed_with_an_installer_says_so(qtbot: QtBot) -> None:
    _window, about = about_opened_by_f1(qtbot)
    about.check_button.click()
    qtbot.waitUntil(lambda: about.check_button.isEnabled() and about.update_note.text() == updates.NOT_INSTALLED_TEXT)


def test_check_for_update_says_the_newest_version_or_why_it_could_not_check(qtbot: QtBot, installed: list[tuple[Release, ...] | Exception]) -> None:
    _window, about = about_opened_by_f1(qtbot)
    installed.append(())
    about.check_button.click()
    qtbot.waitUntil(lambda: about.check_button.isEnabled() and about.update_note.text() == f"You have the newest version, {program_version()}.")
    for error, said in ((GitHubUnreachable("no network"), COULD_NOT_REACH_TEXT), (GitHubBusy("GitHub answered 403"), GITHUB_BUSY_TEXT)):
        installed[:] = [error]
        about.check_button.click()
        qtbot.waitUntil(lambda said=said: about.check_button.isEnabled() and about.update_note.text() == said)


def test_check_for_update_offers_a_newer_version_and_skip_is_not_offered_by_itself(qtbot: QtBot, installed: list[tuple[Release, ...] | Exception]) -> None:
    window, about = about_opened_by_f1(qtbot)
    installed.append((a_release(),))
    about.check_button.click()
    offered = shown(qtbot, UpdateAvailableWindow)
    qtbot.waitUntil(lambda: window.updates.about_window is None)  # About closed: the newer version has a window of its own
    assert f"Chrono FTP {NEWER} is available. You have {program_version()}." == offered.headline.text()
    assert offered.page_link is not None and offered.download_button.isDefault()
    assert [button.text() for button in (offered.download_button, offered.skip_button, offered.cancel_button)] == ["Download", "Skip this update", "Cancel"]
    offered.skip_button.click()
    qtbot.waitUntil(lambda: window.updates.open_window is None)
    assert updates.read_state().skipped == NEWER
    window.updates.check_by_itself()  # the automatic check passes over it
    qtbot.waitUntil(lambda: not window.updates.checking)
    assert window.updates.open_window is None


def test_a_downloaded_update_is_installed_and_close_keeps_this_version_running(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, installed: list[tuple[Release, ...] | Exception]) -> None:
    monkeypatch.setattr(updatewindows.platforms, "WINDOWS", False)
    window = main_window(qtbot)
    asked: list[str] = []
    def install_package(downloaded: updates.Downloaded) -> None:
        asked.append(downloaded.version)

    monkeypatch.setattr(updates, "install_package", install_package)
    window.updates._downloaded(updates.Downloaded("/home/someone/Downloads/chrono-ftp-99.0.1-amd64.deb", NEWER, "0" * 64))  # noqa: SLF001 - a finished download
    downloaded = shown(qtbot, UpdateDownloadedWindow)
    assert [downloaded.install_button.text(), downloaded.close_button.text()] == ["Install", "Close"]
    downloaded.install_button.click()
    restart = shown(qtbot, UpdateInstalledWindow)
    assert asked == [NEWER]
    assert [restart.restart_button.text(), restart.close_button.text()] == ["Restart", "Close"]
    restart.close_button.click()
    qtbot.waitUntil(lambda: window.updates.open_window is None)
    assert window.isVisible()  # Close closes only that window: the version running stays (Q136)
    window.updates.about()
    about = window.updates.about_window
    assert about is not None
    about.check_button.click()  # Check for update brings Restart back
    shown(qtbot, UpdateInstalledWindow)


def test_the_automatic_check_offers_an_update_only_when_due_and_never_with_never(qtbot: QtBot, installed: list[tuple[Release, ...] | Exception]) -> None:
    installed.append((a_release(),))
    window = main_window(qtbot)
    window.settings = replace(window.settings, update_check=NEVER)
    window.updates.check_by_itself()
    assert not window.updates.checking and window.updates.open_window is None
    window.settings = replace(window.settings, update_check=MONTHLY)
    window.updates.check_by_itself()
    offered = shown(qtbot, UpdateAvailableWindow)
    assert offered.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # found by itself, it never takes the keyboard
    offered.cancel_button.click()
    qtbot.waitUntil(lambda: window.updates.open_window is None)
    window.updates.check_by_itself()  # GitHub answered a moment ago: not due again within the month
    assert not window.updates.checking and window.updates.open_window is None


def test_an_update_found_while_the_main_window_is_minimized_waits_for_it(qtbot: QtBot, installed: list[tuple[Release, ...] | Exception]) -> None:
    installed.append((a_release(),))
    window = main_window(qtbot)
    window.showMinimized()
    qtbot.waitUntil(window.isMinimized)
    window.updates._found_by_itself(updates.UpdateCheck(updates.AVAILABLE, program_version(), NEWER, "https://github.com/x"))  # noqa: SLF001
    assert window.updates.open_window is None and window.updates.waiting is not None
    window.showNormal()
    shown(qtbot, UpdateAvailableWindow)


def test_settings_general_offers_how_often_to_check_for_updates(qtbot: QtBot) -> None:
    window = main_window(qtbot)
    dialog = SettingsDialog(window.settings, window)
    qtbot.addWidget(dialog)
    box = dialog.update_check
    assert isinstance(box, QComboBox)
    assert [box.itemText(index) for index in range(box.count())] == ["Daily", "Weekly", "Monthly", "Never"]
    assert box.currentData() == "daily"
    box.setCurrentIndex(box.findData(MONTHLY))
    assert dialog.chosen().update_check == MONTHLY


def test_cancel_during_a_download_closes_the_window_and_a_late_progress_goes_nowhere(qtbot: QtBot, installed: list[tuple[Release, ...] | Exception]) -> None:
    window = main_window(qtbot)
    window.updates.offer(updates.UpdateCheck(updates.AVAILABLE, program_version(), NEWER, "https://github.com/x"), by_hand=True)
    offered = shown(qtbot, UpdateAvailableWindow)
    offered.downloading = True  # as while a download runs
    offered.cancel_button.click()
    qtbot.waitUntil(lambda: window.updates.open_window is None)  # closed at once, and gone
    offered._progress(1, 5)  # noqa: SLF001 - a progress that was already on its way: nothing happens, nothing fails


def test_closing_chrono_ftp_during_a_download_waits_for_it_to_remove_its_half_file(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    cleaned: list[str] = []

    def fetch(version: str, folder: object, progress: object, stopped: Callable[[], bool], opened: object) -> updates.Downloaded:
        while not stopped():
            time.sleep(0.01)
        time.sleep(0.3)  # a slow disk: removing the half file takes a moment
        cleaned.append(version)
        raise DownloadStopped("The download was stopped")

    monkeypatch.setattr(updates, "fetch", fetch)
    window = main_window(qtbot)
    window.updates.offer(updates.UpdateCheck(updates.AVAILABLE, program_version(), NEWER, "https://github.com/x"), by_hand=True)
    offered = shown(qtbot, UpdateAvailableWindow)
    offered.download_button.click()
    window.close()
    assert cleaned == [NEWER]  # the program ended only after the half file was gone
