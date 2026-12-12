"""Block FO on the screen: the console and the command line, the custom commands, the commands after login and the recycle folder on the
page Server, a delete into the recycle folder, and keeping a remote folder up to date."""

import os
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QMessageBox, QTabWidget, QWidget
from pytestqt.qtbot import QtBot

from chrono_ftp.config.bookmarks import LOCAL, REMOTE
from chrono_ftp.core.connection import FTP, Connection
from chrono_ftp.core.customcommands import COPY, CustomCommand
from chrono_ftp.core.serveroptions import STANDARD
from chrono_ftp.engine.keeping import Change, Kind
from chrono_ftp.ui.commandsettings import CommandsEditor
from chrono_ftp.ui.consolewindow import ConsoleWindow
from chrono_ftp.ui.keeper import CantWatch, Keeper
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.serveroptionspages import ServerOptionsPages
from tests.fakeservers import PASSWORD, USER, ftp_server, ssh_server
from tests.ui.test_ui_sessions import connected, names_on_the_right, select, settled_tab, ssh_settings, trust_server, window

# --- Version ------------------------------------------------------------
__version__ = "test_ui_shell_tools.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the console, the command line, the custom commands, the page Server, the recycle folder and keeping a folder up to
#          date on the screen (FO)

__all__ = ["window"]  # the fixture of test_ui_sessions.py, used here as it is


def ftp_settings(port: int, recycle: str = "") -> Connection:
    return Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/", server=replace(STANDARD, recycle_folder=recycle))


def console_of(window: MainWindow) -> ConsoleWindow:
    session = window.current()
    assert session is not None and session in window.consoles
    return window.consoles[session]


# --- the console and the command line (FO-02, FO-03) -----------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_the_console_runs_a_command_and_shows_what_it_said(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    with ssh_server(tmp_path) as server:
        trust_server(server)
        connected(qtbot, window, ssh_settings(server))
        assert window.actions_by_name["console"].isEnabled()
        window.actions_by_name["console"].trigger()
        console = console_of(window)
        console.run("echo hello from the server")
        qtbot.waitUntil(lambda: not console.running, timeout=10000)
        assert "hello from the server" in console.output.toPlainText()
        assert "@@chrono-ftp-folder@@" not in console.output.toPlainText()
        console.close()


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_the_command_line_runs_in_the_console(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    with ssh_server(tmp_path) as server:
        trust_server(server)
        connected(qtbot, window, ssh_settings(server))
        assert window.command_row.isVisibleTo(window) and window.command_line.isEnabled()
        window.command_line.setCurrentText("echo typed below")
        line = window.command_line.lineEdit()
        assert line is not None
        line.returnPressed.emit()
        console = console_of(window)
        qtbot.waitUntil(lambda: "typed below" in console.output.toPlainText() and not console.running, timeout=10000)
        assert window.command_line.itemText(0) == "echo typed below"
        console.close()


def test_the_console_and_the_command_line_are_not_shown_on_ftp(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, ftp_settings(port))
        assert not window.actions_by_name["console"].isVisible()
        assert not window.command_row.isVisibleTo(window)
        assert window.actions_by_name["keep"].isVisible() and window.actions_by_name["commands"].isVisible()


# --- the custom commands (FO-04) ---------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_a_command_on_the_server_copies_its_output_for_the_selected_file(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    (tmp_path / "my file.txt").write_text("x", encoding="utf-8")
    command = CustomCommand("Name it", "echo !", True, COPY)
    window.settings = replace(window.settings, commands=(command,))
    with ssh_server(tmp_path) as server:
        trust_server(server)
        connected(qtbot, window, ssh_settings(server))
        qtbot.waitUntil(lambda: "my file.txt" in names_on_the_right(window))
        select(window, "my file.txt")
        QGuiApplication.clipboard().setText("")
        window.run_command(command, REMOTE)
        qtbot.waitUntil(lambda: QGuiApplication.clipboard().text().strip() == "my file.txt", timeout=10000)


def test_a_command_is_greyed_with_its_reason_in_the_list_it_does_not_run_on(qtbot: QtBot, window: MainWindow) -> None:
    from PySide6.QtWidgets import QMenu

    window.settings = replace(window.settings, commands=(CustomCommand("There", "ls !", True), CustomCommand("Here", "ls !", False)))
    menu = QMenu(window)
    window._fill_commands_menu(menu, LOCAL)
    there, here = menu.actions()
    assert not there.isEnabled() and "server's list" in there.toolTip()
    assert here.isEnabled()
    menu.deleteLater()


def test_the_commands_page_keeps_only_finished_commands(qtbot: QtBot) -> None:
    editor = CommandsEditor((CustomCommand("Count", "wc -l !"),))
    qtbot.addWidget(editor)
    editor.add_command()
    editor.name_field.setText("Half")
    editor._name_typed("Half")
    editor.line_field.setText("grep !?Look for")
    editor._line_typed("grep !?Look for")
    assert "not closed" in editor.problem.text()
    assert editor.chosen() == (CustomCommand("Count", "wc -l !"),)


# --- the page Server (FO-05) ------------------------------------------------------


def test_the_page_server_shows_and_keeps_the_commands_after_login_and_the_recycle_folder(qtbot: QtBot) -> None:
    holder = QWidget()
    qtbot.addWidget(holder)
    tabs = QTabWidget(holder)
    pages = ServerOptionsPages(tabs, lambda: None, lambda _title, start: start, lambda _encryption: None)
    options = replace(STANDARD, login_commands=("SITE UMASK 022", "NOOP"), recycle_folder="/srv/trash")
    pages.show_options(options, True)
    assert pages.chosen() == options
    pages.login_commands.setPlainText("one\n\n  two  \n")
    assert pages.chosen().login_commands == ("one", "two")


def test_a_delete_with_a_recycle_folder_says_so_and_moves_the_file(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "old.txt").write_text("x", encoding="utf-8")
    asked: list[str] = []

    def answer(_parent: object, _title: str, text: str, *_rest: object) -> QMessageBox.StandardButton:
        asked.append(text)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", answer)
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, ftp_settings(port, recycle="/trash"))
        qtbot.waitUntil(lambda: "old.txt" in names_on_the_right(window))
        select(window, "old.txt")
        window.delete()
        qtbot.waitUntil(lambda: (tmp_path / "trash" / "old.txt").exists(), timeout=10000)
        qtbot.waitUntil(lambda: "old.txt" not in names_on_the_right(window))
        current = window.current()
        assert current is not None
        settled_tab(qtbot, current)
    assert asked and "recycle folder /trash" in asked[0]


# --- keeping a remote folder up to date (FO-06) -----------------------------------


def test_the_keeper_sends_a_file_changed_in_place_and_one_deleted(qtbot: QtBot, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one", encoding="utf-8")
    sent: list[Change] = []
    keeper = Keeper(str(tmp_path), "/www", 10, False, sent.extend)
    keeper.start()
    try:
        with open(tmp_path / "a.txt", "a", encoding="utf-8") as file:
            file.write(" more")  # in place: Qt tells only a file it watches itself
        qtbot.waitUntil(lambda: Change(Kind.UPLOAD, str(tmp_path / "a.txt"), "/www/a.txt", False) in sent, timeout=5000)
        (tmp_path / "a.txt").unlink()
        qtbot.waitUntil(lambda: Change(Kind.DELETE, str(tmp_path / "a.txt"), "/www/a.txt", False) in sent, timeout=5000)
        (tmp_path / "new").mkdir()
        (tmp_path / "new" / "b.txt").write_text("b", encoding="utf-8")
        qtbot.waitUntil(lambda: any(change.local == str(tmp_path / "new") for change in sent), timeout=5000)
        sent.clear()
        (tmp_path / "new" / "b.txt").write_text("changed", encoding="utf-8")
        qtbot.waitUntil(lambda: any(change.local == str(tmp_path / "new" / "b.txt") for change in sent), timeout=5000)  # a new folder is watched too
    finally:
        keeper.stop()


def test_keep_up_to_date_uploads_a_new_file_through_the_queue_and_stop_ends_it(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    def accepted(_dialog: QDialog) -> QDialog.DialogCode:
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", accepted)
    with ftp_server(there) as port:
        connected(qtbot, window, ftp_settings(port))
        window.local_side.go_to(str(here))
        qtbot.waitUntil(lambda: window.local_side.folder == str(here))
        window.actions_by_name["keep"].trigger()
        session = window.current()
        assert session is not None and session in window.keepers
        assert window.keeping_label.isVisibleTo(window) and not window.actions_by_name["keep"].isEnabled()
        (here / "page.html").write_text("<p>", encoding="utf-8")
        qtbot.waitUntil(lambda: (there / "page.html").exists() and (there / "page.html").read_text(encoding="utf-8") == "<p>", timeout=10000)
        qtbot.waitUntil(lambda: not window.keeping_jobs, timeout=10000)
        qtbot.waitUntil(lambda: "page.html" in names_on_the_right(window), timeout=10000)  # the tab reloads after the upload
        settled_tab(qtbot, session)
        window.keeping_stop.click()
        assert session not in window.keepers and not window.keeping_label.isVisibleTo(window)
    assert os.listdir(here) == ["page.html"]


def test_the_keeper_stops_and_deletes_nothing_when_its_folder_is_gone(qtbot: QtBot, tmp_path: Path) -> None:
    root = tmp_path / "watched"
    root.mkdir()
    (root / "a.txt").write_text("one", encoding="utf-8")
    sent: list[Change] = []
    ended: list[str] = []
    keeper = Keeper(str(root), "/www", 10, False, sent.extend)
    keeper.ended.connect(ended.append)
    keeper.start()
    try:
        shutil.rmtree(root)  # the folder gone, as with a drive unplugged: every name in it disappears at once
        qtbot.waitUntil(lambda: bool(ended), timeout=5000)
        assert sent == [] and "Nothing was deleted" in ended[0]
    finally:
        keeper.stop()


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_a_command_typed_below_while_the_console_runs_stays_and_is_told(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    with ssh_server(tmp_path) as server:
        trust_server(server)
        connected(qtbot, window, ssh_settings(server))
        window.actions_by_name["console"].trigger()
        console = console_of(window)
        console.run("sleep 3")
        window.command_line.setCurrentText("echo second")
        line = window.command_line.lineEdit()
        assert line is not None
        line.returnPressed.emit()
        assert window.command_line.currentText() == "echo second"
        assert "still running" in window.status.currentMessage()
        console.stop_requested.emit()
        qtbot.waitUntil(lambda: not console.running, timeout=10000)
        console.close()


def test_keep_up_to_date_refused_by_the_watch_limit_says_so_and_keeps_nothing(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtCore import QFileSystemWatcher

    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    (here / "a.txt").write_text("a", encoding="utf-8")
    told: list[str] = []

    def accepted(_dialog: QDialog) -> QDialog.DialogCode:
        return QDialog.DialogCode.Accepted

    def refused(_watcher: QFileSystemWatcher, paths: list[str]) -> list[str]:
        return list(paths)  # the system's limit on watches, reached

    def information(_parent: object, _title: str, text: str, *_rest: object) -> QMessageBox.StandardButton:
        told.append(text)
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QDialog, "exec", accepted)
    monkeypatch.setattr(QFileSystemWatcher, "addPaths", refused)
    monkeypatch.setattr(QMessageBox, "information", information)
    with pytest.raises(CantWatch):
        Keeper(str(here), "/www", 10, False, lambda _found: None).start()
    with ftp_server(there) as port:
        connected(qtbot, window, ftp_settings(port))
        window.local_side.go_to(str(here))
        qtbot.waitUntil(lambda: window.local_side.folder == str(here))
        window.actions_by_name["keep"].trigger()
        assert not window.keepers and not window.keeping_label.isVisibleTo(window)
        assert told and "can't watch" in told[0]


def test_a_delete_of_the_recycle_folder_with_a_file_says_which_is_deleted_for_real(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "trash").mkdir()
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    asked: list[str] = []

    def answer(_parent: object, _title: str, text: str, *_rest: object) -> QMessageBox.StandardButton:
        asked.append(text)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", answer)
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, ftp_settings(port, recycle="/trash"))
        qtbot.waitUntil(lambda: {"a.txt", "trash"} <= set(names_on_the_right(window)))
        select(window, "a.txt", "trash")
        window.delete()
    assert asked and "Move to the recycle folder /trash" in asked[0] and "a.txt" in asked[0].split("Deleted for real")[0]
    assert "Deleted for real" in asked[0] and "trash" in asked[0].split("Deleted for real")[1]


def test_a_change_made_while_the_connection_is_made_again_goes_once_it_is_back(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    (here / "late.txt").write_text("late", encoding="utf-8")
    with ftp_server(there) as port:
        connected(qtbot, window, ftp_settings(port))
        session = window.current()
        assert session is not None
        window.keepers[session] = Keeper(str(here), "/", 10, False, lambda _found: None, window)
        session.alive = False  # as while a dropped connection logs in again
        window._send_changes(session, [Change(Kind.UPLOAD, str(here / "late.txt"), "/late.txt", False)])
        assert not window.keeping_jobs and window.keeping_waiting[session]
        session.alive = True
        window.update_actions()
        qtbot.waitUntil(lambda: (there / "late.txt").exists(), timeout=10000)
        qtbot.waitUntil(lambda: not window.keeping_jobs, timeout=10000)
        qtbot.waitUntil(lambda: "late.txt" in names_on_the_right(window), timeout=10000)
        settled_tab(qtbot, session)
        window.stop_keeping()


@pytest.mark.skipif(sys.platform == "win32", reason="cat is a program of Linux")
def test_a_local_command_that_reads_its_input_ends_instead_of_waiting(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    command = CustomCommand("Read", "cat; echo ended", False, COPY)
    window.settings = replace(window.settings, commands=(command,))
    window.local_side.go_to(str(tmp_path))
    qtbot.waitUntil(lambda: window.local_side.folder == str(tmp_path))
    QGuiApplication.clipboard().setText("")
    window.run_command(command, LOCAL)
    qtbot.waitUntil(lambda: QGuiApplication.clipboard().text().strip() == "ended", timeout=5000)


def test_a_folder_replaced_by_a_file_and_made_again_is_watched_again(qtbot: QtBot, tmp_path: Path) -> None:
    (tmp_path / "box").mkdir()
    (tmp_path / "box" / "inner").mkdir()
    sent: list[Change] = []
    keeper = Keeper(str(tmp_path), "/www", 10, False, sent.extend)
    keeper.start()
    try:
        shutil.rmtree(tmp_path / "box")
        (tmp_path / "box").write_text("now a file", encoding="utf-8")
        qtbot.waitUntil(lambda: Change(Kind.UPLOAD, str(tmp_path / "box"), "/www/box", False) in sent, timeout=5000)
        assert str(tmp_path / "box" / "inner") not in keeper.tree
        (tmp_path / "box").unlink()
        (tmp_path / "box").mkdir()
        qtbot.waitUntil(lambda: Change(Kind.UPLOAD, str(tmp_path / "box"), "/www/box", True) in sent, timeout=5000)
        sent.clear()
        (tmp_path / "box" / "late.txt").write_text("x", encoding="utf-8")
        qtbot.waitUntil(lambda: any(change.local == str(tmp_path / "box" / "late.txt") for change in sent), timeout=5000)
    finally:
        keeper.stop()
