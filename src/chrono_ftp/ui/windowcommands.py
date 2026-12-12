"""The console of a tab, the command line under the two sides, and the custom commands (block FO): each command for the server runs on a
channel of its own of the tab's SSH connection, on a thread of its own, so browsing and transfers go on meanwhile. What needs a shell is
greyed with its reason where there is none, and not shown on FTP (OR-7, OR-20, D-027)."""

import os
import shlex
import subprocess
import threading
import time
from collections.abc import Callable
from typing import override

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QSizePolicy, QWidget

from chrono_ftp.config.bookmarks import LOCAL, REMOTE
from chrono_ftp.core import platforms
from chrono_ftp.core.connection import FTP
from chrono_ftp.core.customcommands import COPY, IGNORE, SHOW, CustomCommand, command_lines, needs_names, questions, quoted_for_here
from chrono_ftp.core.errors import ChronoFtpError, ConnectionLost
from chrono_ftp.core.language import _, N_
from chrono_ftp.engine.terminal import console_command, console_line
from chrono_ftp.ui.consolewindow import ConsoleWindow, OutputWindow
from chrono_ftp.ui.plaintext import box_text
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.windowbase import WindowBase

# --- Version ------------------------------------------------------------
__version__ = "windowcommands.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the console (FO-02), the command line under the sides (FO-03) and the custom commands (FO-04)

COMMANDS_TEXT: str = N_("Commands")
NO_COMMANDS_TEXT: str = N_("No commands yet: add them in Settings, Commands")
NEEDS_SHELL_TEXT: str = N_("This command runs on the server, which has no shell for this login.")
NOT_LIVE_TEXT: str = N_("This command runs on the server: connect first.")
SERVER_SIDE_TEXT: str = N_("This command runs on the server's files: choose it in the server's list.")
LOCAL_SIDE_TEXT: str = N_("This command runs on this computer's files: choose it in this computer's list.")
SELECT_FIRST_TEXT: str = N_("Select the files for {name} first.")
COPIED_TEXT: str = N_("The output of {name} is on the clipboard.")
FAILED_TEXT: str = N_("{name} ended with an error:\n\n{errors}")
NO_OUTPUT_TEXT: str = N_("(no output)")
COMMAND_LINE_LABEL: str = N_("Command")
COMMAND_LINE_TIP: str = N_("A command for the server's shell, run in the folder on the right; its output shows in the console.")
CONSOLE_BUSY_TEXT: str = N_("The console is still running a command. Stop it there, or wait until it ends, then press Enter again.")
FLUSH_SECONDS: float = 0.1  # the console gets what arrived at most this often, so a long output never floods the window


class CommandsPart(WindowBase):
    """The console, the command line and the custom commands of the main window."""

    def _build_command_line(self) -> QWidget:
        """The command line under the two sides, with the commands typed before (FO-03)."""
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(_(COMMAND_LINE_LABEL))
        self.command_line = QComboBox()
        self.command_line.setEditable(True)
        self.command_line.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.command_line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.command_line.setToolTip(_(COMMAND_LINE_TIP))
        label.setToolTip(_(COMMAND_LINE_TIP))
        line = self.command_line.lineEdit()
        if line is not None:
            line.returnPressed.connect(self._command_line_entered)
        layout.addWidget(label)
        layout.addWidget(self.command_line, 1)
        self.command_row = row
        return row

    def _shell_reason(self, session: Session | None) -> str:
        """Why a command for the server can't run in this tab now; empty when it can."""
        if session is None or not session.alive or session.remote is None:
            return _(NOT_LIVE_TEXT)
        if not session.capabilities.shell:
            return _(NEEDS_SHELL_TEXT)
        return ""

    @override
    def _update_command_line(self) -> None:
        """Hidden on FTP, greyed with its reason without a shell (OR-7, OR-20)."""
        session = self.current()
        self.command_row.setVisible(session is None or session.connection.protocol != FTP)
        why = self._shell_reason(session)
        self.command_line.setEnabled(not why)
        self.command_line.setToolTip(why or _(COMMAND_LINE_TIP))

    def _command_line_entered(self) -> None:
        typed = self.command_line.currentText().strip()
        session = self.current()
        if not typed or session is None or self._shell_reason(session):
            return
        window = self._console_of(session)
        if window.running:  # one command at a time: what was typed stays, and the person is told why it waits
            self.status.showMessage(_(CONSOLE_BUSY_TEXT))
            return
        found = self.command_line.findText(typed)
        if found >= 0:
            self.command_line.removeItem(found)
        self.command_line.insertItem(0, typed)
        self.command_line.setCurrentText("")
        window.folder = self.remote_side.folder or session.remote_folder  # the folder on the screen (FO-03)
        window.run(typed)

    # --- the console (FO-02) ---------------------------------------------

    def open_console(self) -> None:
        session = self.current()
        if session is not None and not self._shell_reason(session):
            self._console_of(session)

    def _console_of(self, session: Session) -> ConsoleWindow:
        window = self.consoles.get(session)
        if window is None:
            folder = self.remote_side.folder or session.remote_folder
            history = [self.command_line.itemText(index) for index in range(self.command_line.count())]
            window = ConsoleWindow(session.connection.name, folder, history, self)
            window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.consoles[session] = window
            stop = threading.Event()
            state = {"closed": False}

            def gone() -> None:
                state["closed"] = True
                stop.set()
                self.consoles.pop(session, None)

            window.destroyed.connect(gone)
            window.stop_requested.connect(stop.set)
            def run_requested(folder: str, typed: str, console: ConsoleWindow = window) -> None:
                self._run_in_console(session, console, folder, typed, stop, state)

            window.run_requested.connect(run_requested)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _run_in_console(self, session: Session, window: ConsoleWindow, folder: str, typed: str, stop: threading.Event, state: dict[str, bool]) -> None:
        remote = session.remote
        if remote is None or not session.alive:
            window.ended("", True, _("The connection is closed."))
            return
        stop.clear()
        waiting: list[str] = []
        ended_in: list[str] = []
        lock = threading.Lock()
        last = [time.monotonic()]

        def to_window(call: Callable[[], None]) -> None:
            self.bridge.deliver(lambda: None if state["closed"] else call())

        def flush() -> None:
            with lock:
                lines = waiting[:]
                waiting.clear()
            if lines:
                to_window(lambda: window.add_lines(lines))

        def each(line: str) -> None:
            shown, folder_now = console_line(line)
            with lock:
                if folder_now is not None:
                    ended_in.append(folder_now)
                    if shown:
                        waiting.append(shown)
                else:
                    waiting.append(shown)
            if time.monotonic() - last[0] >= FLUSH_SECONDS:
                last[0] = time.monotonic()
                flush()

        def work() -> None:
            problem = ""
            complete = False
            try:
                complete = remote.run_streamed(console_command(folder, typed), lambda: not stop.is_set(), each)
            except ChronoFtpError as error:
                problem = str(error)
                if isinstance(error, ConnectionLost):
                    self.bridge.deliver(lambda lost=error: self._failed(session, lost))
            flush()
            to_window(lambda: window.ended(ended_in[-1] if ended_in else "", complete or bool(problem), problem))

        threading.Thread(target=work, daemon=True).start()

    # --- the custom commands (FO-04) -------------------------------------

    def _fill_commands_menu(self, menu: QMenu, side: str) -> None:
        """Every custom command, each greyed with its reason where it can't run from this side now; the server's ones are not shown on
        FTP (OR-7, OR-20)."""
        menu.clear()
        menu.setToolTipsVisible(True)
        session = self.current()
        on_ftp = session is not None and session.connection.protocol == FTP
        shown = [command for command in self.settings.commands if not (command.on_server and on_ftp)]
        if not shown:
            empty = QAction(_(NO_COMMANDS_TEXT), menu)
            empty.setEnabled(False)
            menu.addAction(empty)
            return
        for command in shown:
            action = QAction(command.name, menu)
            why = self._command_reason(command, side, session)
            if why:
                action.setEnabled(False)
                action.setToolTip(why)
            else:
                action.setToolTip(command.line)
                action.triggered.connect(lambda _checked=False, chosen=command: self.run_command(chosen, side))
            menu.addAction(action)

    def _command_reason(self, command: CustomCommand, side: str, session: Session | None) -> str:
        if command.on_server and side == LOCAL:
            return _(SERVER_SIDE_TEXT)
        if not command.on_server and side == REMOTE:
            return _(LOCAL_SIDE_TEXT)
        return self._shell_reason(session) if command.on_server else ""

    @override
    def _add_commands_items(self, menu: QMenu, side: str) -> None:
        """Commands ▸ in a right-click menu (FO-04)."""
        submenu = menu.addMenu(_(COMMANDS_TEXT))
        self._fill_commands_menu(submenu, side)

    def show_commands_menu(self) -> None:
        """The Commands button: the commands for the side that has the keyboard focus (OR-21)."""
        menu = QMenu(self)
        self._fill_commands_menu(menu, self.focused_side)
        button = self.general_bar.widgetForAction(self.actions_by_name["commands"])
        place = button.mapToGlobal(button.rect().bottomLeft()) if button is not None else self.cursor().pos()
        menu.exec(place)
        menu.deleteLater()

    def run_command(self, command: CustomCommand, side: str) -> None:
        session = self.current()
        if side == REMOTE:
            screen = self._on_screen()
            if screen is None:
                return
            session, folder, chosen = screen
            names = [entry.name for entry in chosen]
        else:
            folder = self.local_side.folder
            names = [os.path.basename(path) for path in self.local_side.selected_paths()]
        if needs_names(command.line) and not names:
            self.status.showMessage(_(SELECT_FIRST_TEXT).format(name=command.name))
            return
        answers: list[str] = []
        for question in questions(command.line):
            answer, given = QInputDialog.getText(self, command.name, question.question, QLineEdit.EchoMode.Normal, question.default)
            if not given:
                return
            answers.append(answer)
        host = session.connection.host if session is not None else ""
        user = session.connection.user if session is not None else ""
        windows_here = not command.on_server and platforms.WINDOWS
        lines = command_lines(command.line, names, folder, host, user, answers, shlex.quote if command.on_server else lambda text: quoted_for_here(text, windows_here))
        if command.on_server:
            remote = session.remote if session is not None else None
            if session is None or remote is None or self._shell_reason(session):
                return

            def on_server() -> tuple[str, str]:
                said: list[str] = []
                errors: list[str] = []
                for line in lines:
                    result = remote.run(f"cd {shlex.quote(folder)} && {line}")
                    said.append(result.output)
                    if result.status != 0:
                        errors.append(result.errors.strip() or _("Exit status {status}").format(status=result.status))
                return "".join(said), "\n".join(errors)

            self._run_command_away(command, on_server)
        else:

            def here() -> tuple[str, str]:
                said: list[str] = []
                errors: list[str] = []
                for line in lines:
                    try:
                        result = subprocess.run(line, shell=True, cwd=folder or None, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")  # nothing to type into: a command that reads ends
                    except OSError as error:
                        errors.append(str(error))
                        continue
                    said.append(result.stdout)
                    if result.returncode != 0:
                        errors.append(result.stderr.strip() or _("Exit status {status}").format(status=result.returncode))
                return "".join(said), "\n".join(errors)

            self._run_command_away(command, here)

    def _run_command_away(self, command: CustomCommand, work: Callable[[], tuple[str, str]]) -> None:
        """The command on a thread of its own; its output goes where the command says once it ended."""

        def go() -> None:
            try:
                output, errors = work()
            except ChronoFtpError as error:
                output, errors = "", str(error)
            self.bridge.deliver(lambda: self._command_ended(command, output, errors))

        threading.Thread(target=go, daemon=True).start()

    def _command_ended(self, command: CustomCommand, output: str, errors: str) -> None:
        if command.output == SHOW:
            text = output + ("\n" + errors if errors and output else errors)
            window = OutputWindow(command.name, text or _(NO_OUTPUT_TEXT), self)
            window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            window.show()
            return
        if command.output == COPY:
            clipboard = QGuiApplication.clipboard()
            clipboard.setText(output)
            self.status.showMessage(_(COPIED_TEXT).format(name=command.name))
        if errors and command.output in (COPY, IGNORE):
            QMessageBox.information(self, command.name, box_text(_(FAILED_TEXT).format(name=command.name, errors=errors)))

    @override
    def _end_commands_of(self, session: Session) -> None:
        """A closed tab: its console stops and closes."""
        window = self.consoles.pop(session, None)
        if window is not None:
            window.stop_requested.emit()
            window.close()
