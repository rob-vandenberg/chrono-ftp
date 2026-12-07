"""Updates of Chrono FTP in the window (the application requirements, section 7; D-117): the automatic check, the About window's Check for
update, and the windows that offer, download and install a newer version, and restart it."""

import html
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import override

from PySide6.QtCore import QEvent, QObject, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from chrono_ftp.config.settings import NEVER, Settings
from chrono_ftp.connections.releases import DownloadInterrupted, DownloadStopped, GitHubBusy, GitHubUnreachable
from chrono_ftp.core import platforms
from chrono_ftp.core.language import _, N_
from chrono_ftp.engine import updates
from chrono_ftp.engine.jobs import Worker
from chrono_ftp.ui.aboutdialog import COULD_NOT_REACH_TEXT, GITHUB_BUSY_TEXT, AboutWindow
from chrono_ftp.ui.bridge import Bridge
from chrono_ftp.ui.scaling import scale_margins, scale_spacing, scaled, when_scaled

# --- Version ------------------------------------------------------------
__version__ = "updatewindows.py 1.0.67"

# --- Version history ----------------------------------------------------
# v1.0.67: Initial: the automatic check, Update available (Download, Skip this update, Cancel), the Install window (Install, Close), Restart
#          or Close after an install on Linux, the setup after Chrono FTP closed on Windows (D-117)

WINDOW_WIDTH: int = 460  # the text of an update window wraps at this width, at 100 %
EDGE: int = 12  # the spacing standard (the application requirements, section 2.5)
ABOVE_BUTTONS: int = 24
BETWEEN_BUTTONS: int = 6
FIRST_CHECK_MILLISECONDS: int = 10_000  # the automatic check runs shortly after the start
CHECK_EVERY_MILLISECONDS: int = 3_600_000  # and then every hour while Chrono FTP runs
CLEAN_UP_SECONDS: float = 5.0  # Chrono FTP closes: a download that stops is given this long to remove what it saved
MEGABYTE: int = 1024 * 1024
RELEASE_PAGES: str = "https://github.com/"  # the page of a release is opened only there
AVAILABLE_TITLE: str = N_("Update available")
AVAILABLE_TEXT: str = N_("Chrono FTP {version} is available. You have {running}.")
WHAT_IS_NEW_TEXT: str = N_("What is new in Chrono FTP {version} (on GitHub)")
DOWNLOAD_TEXT: str = N_("Download")
SKIP_TEXT: str = N_("Skip this update")
DOWNLOADING_TEXT: str = N_("Downloading the update…")
DOWNLOADING_SIZE_TEXT: str = N_("Downloading the update… {done:,} of {total:,} MB")
INTERRUPTED_TEXT: str = N_("The download was interrupted. Try again later.")
NOT_DOWNLOADED_TEXT: str = N_("The update could not be downloaded. Try again later.")
DOWNLOADED_TITLE: str = N_("Update downloaded")
DOWNLOADED_TEXT: str = N_("The update to Chrono FTP {version} was downloaded and checked: it is complete and unchanged.")
SAVED_IN_TEXT: str = N_("Saved in {folder}")
INSTALL_TEXT: str = N_("Install")
INSTALLING_TEXT: str = N_("Installing the update… your system may ask for its password.")
STILL_THERE_TEXT: str = N_("{reason} The update is still in its folder; you can also open it there to install it.")
INSTALLED_TITLE: str = N_("Chrono FTP was updated")
INSTALLED_TEXT: str = N_("Chrono FTP was updated to {version}. Restart it to use the new version.")
RESTART_TEXT: str = N_("Restart")
NOT_STARTED_TEXT: str = N_("The update could not be started: {reason}")
NOT_RESTARTED_TEXT: str = N_("Chrono FTP could not be started again: {reason}. Start it again yourself.")


def downloads_folder() -> Path:
    """The person's Downloads folder, the system's own; else their home folder."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home()))


def _text_label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)  # text from GitHub, a folder name or an error: never markup
    label.setWordWrap(True)
    when_scaled(label, lambda: label.setFixedWidth(scaled(WINDOW_WIDTH)))
    return label


def _link_label(address: str, text: str) -> QLabel:
    label = QLabel(f'<a href="{html.escape(address, quote=True)}">{html.escape(text)}</a>')
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    label.setToolTip(address)
    return label


def _note(label: QLabel, text: str) -> None:
    label.setText(text)
    label.setVisible(bool(text))


class UpdateWindow(QDialog):
    """A small update window with the spacing of every Chrono program: 12 to the edges, 24 above the buttons, 6 between them."""

    def __init__(self, title: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.body = QVBoxLayout()
        scale_spacing(self.body, BETWEEN_BUTTONS * 2)
        self.button_row = QHBoxLayout()
        scale_spacing(self.button_row, BETWEEN_BUTTONS)
        self.button_row.addStretch(1)
        layout = QVBoxLayout(self)
        scale_margins(layout, EDGE, EDGE, EDGE, EDGE)
        scale_spacing(layout, ABOVE_BUTTONS)
        layout.addLayout(self.body)
        layout.addLayout(self.button_row)

    def add_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        self.button_row.addWidget(button)
        return button


class UpdateAvailableWindow(UpdateWindow):
    """A newer version: what it is, its page on GitHub, and Download, Skip this update or Cancel. Download shows its progress here and
    Cancel stops it. Found by the automatic check it never takes the keyboard from someone who is typing."""

    downloaded = Signal(object)  # updates.Downloaded

    def __init__(self, check: updates.UpdateCheck, parent: QWidget | None, worker: Worker, deliver: Callable[[Callable[[], None]], None]) -> None:
        super().__init__(_(AVAILABLE_TITLE), parent)
        self.check: updates.UpdateCheck = check
        self._worker: Worker = worker
        self._deliver: Callable[[Callable[[], None]], None] = deliver
        self.downloading: bool = False
        self._stop: threading.Event = threading.Event()
        self.ended: threading.Event = threading.Event()  # the download's thread is done, its half file removed when it stopped
        self._interrupt: Callable[[], None] | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.headline = _text_label(_(AVAILABLE_TEXT).format(version=check.version, running=check.running))
        self.body.addWidget(self.headline)
        self.page_link: QLabel | None = None
        if check.page.startswith(RELEASE_PAGES):  # never a link to anywhere else, whatever the answer held
            self.page_link = _link_label(check.page, _(WHAT_IS_NEW_TEXT).format(version=check.version))
            self.body.addWidget(self.page_link)
        self.progress = QProgressBar()
        self.progress.hide()
        self.body.addWidget(self.progress)
        self.note = _text_label()
        self.note.hide()
        self.body.addWidget(self.note)
        self.download_button = self.add_button(_(DOWNLOAD_TEXT))
        self.skip_button = self.add_button(_(SKIP_TEXT))
        self.cancel_button = self.add_button(_("Cancel"))
        self.download_button.setDefault(True)
        self.download_button.clicked.connect(self.download)
        self.skip_button.clicked.connect(self.skip)
        self.cancel_button.clicked.connect(self.reject)

    def download(self) -> None:
        self.downloading = True
        self.download_button.setEnabled(False)
        self.skip_button.setEnabled(False)
        self.progress.setRange(0, 0)  # moving until the size is known
        self.progress.show()
        _note(self.note, _(DOWNLOADING_TEXT))
        stop = self._stop
        shown = [-1]

        def progress(received: int, size: int) -> None:  # on the download's thread
            megabytes = received // MEGABYTE
            if megabytes != shown[0]:
                shown[0] = megabytes
                self._deliver(lambda: self._progress(megabytes, max(1, size // MEGABYTE)))

        def opened(interrupt: Callable[[], None]) -> None:  # on the download's thread
            self._interrupt = interrupt
            if stop.is_set():
                interrupt()  # Cancel came while it connected

        version = self.check.version
        ended = self.ended
        ended.clear()

        def fetch() -> updates.Downloaded:  # on the download's thread
            try:
                return updates.fetch(version, downloads_folder(), progress, stop.is_set, opened)
            finally:
                ended.set()

        self._worker.submit(fetch, self._downloaded, self._failed)

    def _progress(self, done: int, total: int) -> None:
        if self._stop.is_set():
            return  # Cancel closed the window: a progress already on its way finds it gone
        if self.downloading:
            self.progress.setRange(0, total)
            self.progress.setValue(min(done, total))
            _note(self.note, _(DOWNLOADING_SIZE_TEXT).format(done=done, total=total))

    def _downloaded(self, result: updates.Downloaded) -> None:
        self.downloading = False
        if self._stop.is_set():
            return  # Cancel came too late to stop it: the file is complete and stays where it is
        self.downloaded.emit(result)
        self.accept()

    def _failed(self, error: Exception) -> None:
        self.downloading = False
        if self._stop.is_set() or isinstance(error, DownloadStopped):
            return
        self.progress.hide()
        _note(self.note, why_not_downloaded(error))
        self.download_button.setEnabled(True)
        self.skip_button.setEnabled(True)

    def skip(self) -> None:
        """Not this version: the automatic check offers nothing until a newer one is there."""
        try:
            updates.skip(self.check.version)
        except OSError as error:
            _note(self.note, str(error.strerror or error))
            return
        self.accept()

    def stop(self) -> None:
        """A download under way stops at once; what it saved is removed."""
        self._stop.set()
        if self._interrupt is not None:
            self._interrupt()

    @override
    def reject(self) -> None:
        """Cancel, Escape and the close button: the window closes at once and a download under way stops behind it."""
        if self.downloading:
            self.stop()
        super().reject()

    @override
    def closeEvent(self, arg__1: QCloseEvent) -> None:
        if self.downloading:
            self.stop()
        super().closeEvent(arg__1)


class UpdateDownloadedWindow(UpdateWindow):
    """The installer is complete and checked: Install it now, or Close and install it by hand from the folder shown (Q137)."""

    install = Signal()

    def __init__(self, result: updates.Downloaded, parent: QWidget | None) -> None:
        super().__init__(_(DOWNLOADED_TITLE), parent)
        self.download: updates.Downloaded = result
        self.installing: bool = False
        self.body.addWidget(_text_label(_(DOWNLOADED_TEXT).format(version=result.version)))
        folder = str(Path(result.path).parent)
        self.folder_link = _link_label(QUrl.fromLocalFile(folder).toString(), _(SAVED_IN_TEXT).format(folder=folder))
        self.body.addWidget(self.folder_link)
        self.note = _text_label()
        self.note.hide()
        self.body.addWidget(self.note)
        self.install_button = self.add_button(_(INSTALL_TEXT))
        self.close_button = self.add_button(_("Close"))
        self.install_button.setDefault(True)
        self.install_button.clicked.connect(self.install.emit)
        self.close_button.clicked.connect(self.reject)

    def installing_now(self) -> None:
        self.installing = True
        self.install_button.setEnabled(False)
        self.close_button.setEnabled(False)
        _note(self.note, _(INSTALLING_TEXT))

    def failed(self, error: Exception) -> None:
        self.installing = False
        _note(self.note, _(STILL_THERE_TEXT).format(reason=str(error)))
        self.install_button.setEnabled(True)
        self.close_button.setEnabled(True)

    @override
    def reject(self) -> None:
        if not self.installing:  # the system's installer is at work: the window waits for its answer
            super().reject()

    @override
    def closeEvent(self, arg__1: QCloseEvent) -> None:
        if self.installing:
            arg__1.ignore()
            return
        super().closeEvent(arg__1)


class UpdateInstalledWindow(UpdateWindow):
    """Linux, after the install: Restart closes Chrono FTP and starts the new version; Close closes only this window, and the version
    running stays until Chrono FTP is started again (the requirements, section 7.6; Q136)."""

    restart = Signal()

    def __init__(self, version: str, parent: QWidget | None) -> None:
        super().__init__(_(INSTALLED_TITLE), parent)
        self.body.addWidget(_text_label(_(INSTALLED_TEXT).format(version=version)))
        self.restart_button = self.add_button(_(RESTART_TEXT))
        self.close_button = self.add_button(_("Close"))
        self.restart_button.setDefault(True)
        self.restart_button.clicked.connect(self.restart.emit)
        self.close_button.clicked.connect(self.reject)


def why_not_downloaded(error: Exception) -> str:
    """What went wrong with a download, in calm words (OR-23)."""
    if isinstance(error, DownloadInterrupted):
        return _(INTERRUPTED_TEXT)
    if isinstance(error, GitHubUnreachable):
        return _(COULD_NOT_REACH_TEXT)
    if isinstance(error, GitHubBusy):
        return _(GITHUB_BUSY_TEXT)
    if isinstance(error, updates.UpdateProblem):
        return str(error)
    return _(NOT_DOWNLOADED_TEXT)


class Updates(QObject):
    """The part of the main window that looks for updates, by itself and from About, and the windows that offer, download and install a
    newer version. One update window at a time."""

    def __init__(self, window: QWidget, settings: Callable[[], Settings], clock: Callable[[], float] = time.time) -> None:
        super().__init__(window)
        self._window: QWidget = window
        self._settings: Callable[[], Settings] = settings
        self._clock: Callable[[], float] = clock
        self.bridge: Bridge = Bridge(self)
        self.checker: Worker = Worker(self.bridge.deliver)  # the checks, one after the other
        self.downloader: Worker = Worker(self.bridge.deliver)  # the download and the install, never in the way of a check
        self.about_window: AboutWindow | None = None
        self.open_window: QDialog | None = None
        self.checking: bool = False
        self.download_ended: threading.Event | None = None  # the last download's thread is done
        self.waiting: updates.UpdateCheck | None = None  # found while the main window was not on screen or a question was open
        self.installed: str = ""  # Linux: the version installed and not yet in use; Check for update brings Restart back
        self.timer: QTimer = QTimer(self)
        self.timer.timeout.connect(self.check_by_itself)
        window.installEventFilter(self)

    def start(self) -> None:
        """The automatic check: shortly after the start, then every hour (the requirements, section 7.1)."""
        QTimer.singleShot(FIRST_CHECK_MILLISECONDS, self, self.check_by_itself)
        self.timer.start(CHECK_EVERY_MILLISECONDS)

    def close(self) -> None:
        """Chrono FTP closes: a download under way stops at once, and nothing that answers later goes anywhere."""
        if isinstance(self.open_window, UpdateAvailableWindow) and self.open_window.downloading:
            self.open_window.stop()
        if self.download_ended is not None:
            self.download_ended.wait(CLEAN_UP_SECONDS)  # its half file is removed before the program ends
        self.timer.stop()
        self.bridge.close()
        self.checker.stop()
        self.downloader.stop()

    # --- the automatic check -----------------------------------------------------------------

    def check_by_itself(self) -> None:
        """Asks GitHub only when the interval chosen in Settings has passed since it last answered; a failure stays silent and is tried
        again at the next hour."""
        choice = self._settings().update_check
        if choice == NEVER or self.checking or self.open_window is not None or self.installed or not updates.install_kind():
            return
        if not updates.due(choice, self._clock(), updates.read_state()):
            return
        self.checking = True
        clock = self._clock
        self.checker.submit(lambda: updates.check(False, clock), self._found_by_itself, self._quiet)

    def _found_by_itself(self, result: updates.UpdateCheck) -> None:
        self.checking = False
        if result.outcome == updates.AVAILABLE:
            self.offer(result, by_hand=False)

    def _quiet(self, error: Exception) -> None:
        self.checking = False

    # --- About and Check for update -------------------------------------------------------------

    def about(self) -> None:
        """The About window, one at a time: F1 again brings the open one to the front."""
        if self.about_window is not None:
            self.about_window.raise_()
            self.about_window.activateWindow()
            return
        about = AboutWindow(self._window, self.check_by_hand)
        about.destroyed.connect(self._about_closed)
        self.about_window = about
        about.show()
        about.activateWindow()

    def _about_closed(self) -> None:
        self.about_window = None

    def check_by_hand(self, about: AboutWindow) -> None:
        """Check for update always checks; after an install on Linux it brings back Restart instead."""
        if self.installed:
            about.check_button.setEnabled(True)
            about.note("")
            self._show_installed(self.installed)
            return
        if self.open_window is not None:
            about.check_button.setEnabled(True)
            about.note("")
            self.open_window.raise_()
            self.open_window.activateWindow()
            return
        clock = self._clock
        self.checker.submit(lambda: updates.check(True, clock), lambda result: self._checked_by_hand(about, result),
                            lambda error: self._about_failed(about, error))

    def _checked_by_hand(self, about: AboutWindow, result: updates.UpdateCheck) -> None:
        if self.about_window is about:
            about.checked(result)
        if result.outcome == updates.AVAILABLE:
            if self.about_window is about:
                about.accept()  # the newer version is offered in a window of its own
            QTimer.singleShot(0, self, lambda: self.offer(result, by_hand=True))

    def _about_failed(self, about: AboutWindow, error: Exception) -> None:
        if self.about_window is about:
            about.failed(error)

    # --- the offer, the download and the install -------------------------------------------------

    def in_sight(self) -> bool:
        """The main window is on screen and nothing waits for an answer: an update found by itself may be offered."""
        window = self._window
        return window.isVisible() and not window.isMinimized() and QApplication.activeModalWidget() is None

    def offer(self, check: updates.UpdateCheck, by_hand: bool) -> None:
        if self.open_window is not None:
            return
        if not by_hand and not self.in_sight():
            self.waiting = check
            return
        self.waiting = None
        offered = UpdateAvailableWindow(check, self._window, self.downloader, self.bridge.deliver)
        offered.downloaded.connect(self._downloaded)
        offered.download_button.clicked.connect(lambda: setattr(self, "download_ended", offered.ended))
        self._show(offered, by_hand)

    def _show(self, dialog: QDialog, activate: bool) -> None:
        self.open_window = dialog
        dialog.destroyed.connect(lambda: self._closed(dialog))
        dialog.show()
        if activate:
            dialog.activateWindow()

    def _closed(self, dialog: QDialog) -> None:
        if self.open_window is dialog:
            self.open_window = None

    def _downloaded(self, result: updates.Downloaded) -> None:
        self.open_window = None  # the first window closes as this one opens
        downloaded = UpdateDownloadedWindow(result, self._window)
        downloaded.install.connect(lambda: self._install(downloaded))
        self._show(downloaded, True)

    def _install(self, window: UpdateDownloadedWindow) -> None:
        if platforms.WINDOWS:
            self._setup_after_closing(window.download)
            return
        window.installing_now()
        self.downloader.submit(lambda: updates.install_package(window.download), lambda _done: self._installed(window), window.failed)

    def _setup_after_closing(self, downloaded: updates.Downloaded) -> None:
        """Windows: Chrono FTP closes as it always does, its questions first; once it is closed the setup runs and opens it again."""
        if not self._window.close():
            return  # the person kept Chrono FTP open: nothing is installed
        try:
            updates.start_setup(downloaded)
        except (updates.UpdateFailed, OSError) as error:
            QMessageBox.warning(None, _(DOWNLOADED_TITLE), _(NOT_STARTED_TEXT).format(reason=str(error)))

    def _installed(self, window: UpdateDownloadedWindow) -> None:
        self.installed = window.download.version
        window.installing = False
        window.accept()
        self.open_window = None  # the Install window closes as this one opens
        self._show_installed(self.installed)

    def _show_installed(self, version: str) -> None:
        if isinstance(self.open_window, UpdateInstalledWindow):
            self.open_window.raise_()
            self.open_window.activateWindow()
            return
        if self.open_window is not None:
            return
        installed = UpdateInstalledWindow(version, self._window)
        installed.restart.connect(lambda: self._restart(installed))
        self._show(installed, True)

    def _restart(self, installed: UpdateInstalledWindow) -> None:
        """Restart closes Chrono FTP as it always does, its questions first, and starts the new version once it has ended."""
        installed.accept()
        if not self._window.close():
            return  # the person kept Chrono FTP open: it keeps running the version it runs
        try:
            updates.restart()
        except OSError as error:
            QMessageBox.warning(None, _(INSTALLED_TITLE), _(NOT_RESTARTED_TEXT).format(reason=str(error.strerror or error)))

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        comes = (QEvent.Type.Show, QEvent.Type.WindowStateChange, QEvent.Type.WindowActivate)  # shown, no longer minimized, back after a question
        if watched is self._window and event.type() in comes and self.waiting is not None:
            waiting = self.waiting
            QTimer.singleShot(0, self, lambda: self._offer_waiting(waiting))
        return False

    def _offer_waiting(self, check: updates.UpdateCheck) -> None:
        if self.waiting is check and self.open_window is None and self.in_sight():
            self.offer(check, by_hand=False)
