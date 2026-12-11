"""The pages FTP and Server of the connection window, the question about a server without TLS, and a connection lost while idle that
logs in again by itself (FL-01 to FL-07, D-118)."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot

from chrono_ftp.config import connections
from chrono_ftp.config.settings import Settings
from chrono_ftp.core import serveroptions
from chrono_ftp.core.connection import FTP, SFTP, Connection
from chrono_ftp.core.errors import ConnectionFailed, ConnectionLost, NotReached
from chrono_ftp.core.serveroptions import STANDARD, ServerOptions
from chrono_ftp.engine.jobs import Worker
from chrono_ftp.ui import windowfolders, windowtabs
from chrono_ftp.ui.connectionlist import ConnectionList
from chrono_ftp.ui.serveroptionspages import ONLY_FTP
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.windowfolders import FoldersPart
from chrono_ftp.ui.windowtabs import TabsPart

# --- Version ------------------------------------------------------------
__version__ = "test_ui_serveroptions.py 1.0.72"

# --- Version history ----------------------------------------------------
# v1.0.72: Initial (FL-01 to FL-07)

FULL: ServerOptions = ServerOptions(
    encryption=serveroptions.EXPLICIT_TLS,
    passive=False,
    passive_address=serveroptions.AUTO,
    mlsd=serveroptions.OFF,
    list_all=serveroptions.ON,
    account="acct-1",
    tls_reuse=False,
    tls_lowest="1.1",
    tls_highest="1.2",
    client_certificate="/keys/client.pem",
    active_port_lowest=50000,
    active_port_highest=50100,
    keepalive=serveroptions.KEEPALIVE_LISTING,
    keepalive_seconds=45,
    time_automatic=False,
    time_minutes=-60,
    utf8=serveroptions.OFF,
    resolve_links=False,
    follow_folder_links=True,
)


def window_with(qtbot: QtBot, *saved: Connection) -> ConnectionList:
    connections.save(saved)
    window = ConnectionList()
    qtbot.addWidget(window)
    return window


def test_what_the_pages_read_back_is_exactly_what_was_shown(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", protocol=FTP, port=21, server=FULL))
    window.select_connection("Shop")
    assert window.server_pages.chosen() == FULL
    assert window.from_fields().server == FULL


def test_a_connection_with_no_options_of_its_own_shows_the_standards_and_keeps_them(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Plain", host="plain.example.com", protocol=FTP, port=21), Connection(name="Secure", host="s.example.com"))
    window.select_connection("Plain")
    assert window.server_pages.chosen() == STANDARD
    window.select_connection("Secure")
    assert window.server_pages.chosen() == STANDARD


def test_on_an_ssh_connection_the_ftp_fields_are_greyed_with_their_reason_and_the_keepalive_offers_what_ssh_has(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Secure", host="s.example.com"))
    window.select_connection("Secure")
    pages = window.server_pages
    assert not pages.encryption.isEnabled() and pages.encryption.toolTip() == ONLY_FTP
    assert pages.resolve_links.isEnabled() and pages.keepalive.isEnabled()
    kinds = [pages.keepalive.itemData(index) for index in range(pages.keepalive.count())]
    assert kinds == list(serveroptions.SSH_KEEPALIVES)
    window.protocol.setCurrentIndex(window.protocol.findData(FTP))
    assert pages.encryption.isEnabled()
    assert [pages.keepalive.itemData(index) for index in range(pages.keepalive.count())] == list(serveroptions.FTP_KEEPALIVES)
    assert pages.chosen().keepalive == serveroptions.PROTOCOL_STANDARD  # the standard of SSH became the standard of FTP, not a choice


def test_implicit_tls_takes_its_own_port_and_gives_it_back(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", protocol=FTP, port=21))
    window.select_connection("Shop")
    pages = window.server_pages
    pages.encryption.setCurrentIndex(pages.encryption.findData(serveroptions.IMPLICIT_TLS))
    pages._encryption_picked(pages.encryption.currentIndex())
    assert window.port.value() == serveroptions.IMPLICIT_PORT
    pages.encryption.setCurrentIndex(pages.encryption.findData(serveroptions.EXPLICIT_TLS))
    pages._encryption_picked(pages.encryption.currentIndex())
    assert window.port.value() == 21


def test_port_990_follows_a_change_of_protocol_and_comes_back_with_ftp(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", protocol=FTP, port=21))
    window.select_connection("Shop")
    pages = window.server_pages
    pages.encryption.setCurrentIndex(pages.encryption.findData(serveroptions.IMPLICIT_TLS))
    pages._encryption_picked(pages.encryption.currentIndex())
    window.protocol.setCurrentIndex(window.protocol.findData(SFTP))
    assert window.port.value() == 22
    window.protocol.setCurrentIndex(window.protocol.findData(FTP))
    assert window.port.value() == serveroptions.IMPLICIT_PORT


# --- the question about a server without TLS (FL-01) ---------------------------


class _NoWorker:
    def submit(self, *_args: object) -> None:
        pass


class _Box:
    """The question window, answered at once with the button whose text starts with what the test chose (AGENTS.md 4.4.4)."""

    answer: str = ""
    Icon = QMessageBox.Icon
    StandardButton = QMessageBox.StandardButton
    ButtonRole = QMessageBox.ButtonRole

    def __init__(self, *_args: object) -> None:
        self.buttons: list[tuple[str, object]] = []
        self.clicked: object | None = None

    def addButton(self, text: str, _role: object) -> object:
        button = object()
        self.buttons.append((text, button))
        return button

    def exec(self) -> int:
        self.clicked = next((button for text, button in self.buttons if text.startswith(_Box.answer)), None)
        return 0

    def clickedButton(self) -> object | None:
        return self.clicked


class _JustTheChoice:
    connection_list: ConnectionList | None = None


@pytest.mark.parametrize(("answer", "encryption", "port"), [("None", serveroptions.NO_TLS, 21), ("Implicit", serveroptions.IMPLICIT_TLS, 990), ("Explicit", serveroptions.EXPLICIT_TLS, 21)])
def test_the_encryption_chosen_for_a_server_without_tls_is_kept_with_the_connection(monkeypatch: pytest.MonkeyPatch, answer: str, encryption: str, port: int) -> None:
    connection = Connection(name="Shop", host="shop.example.com", protocol=FTP, port=21, user="anna")
    connections.save([connection])
    session = Session(connection=connection, worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    monkeypatch.setattr(_Box, "answer", answer)
    monkeypatch.setattr(windowtabs, "QMessageBox", _Box)
    choose = cast(Callable[[object, Session], bool], TabsPart._choose_encryption)
    assert choose(_JustTheChoice(), session)
    assert session.connection.server.encryption == encryption and session.connection.port == port
    assert connections.load().connections == (session.connection,)


def test_no_choice_leaves_the_connection_as_it_was(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = Connection(name="Shop", host="shop.example.com", protocol=FTP, port=21, user="anna")
    connections.save([connection])
    session = Session(connection=connection, worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    monkeypatch.setattr(_Box, "answer", "nothing at all")
    monkeypatch.setattr(windowtabs, "QMessageBox", _Box)
    choose = cast(Callable[[object, Session], bool], TabsPart._choose_encryption)
    assert not choose(_JustTheChoice(), session)
    assert session.connection == connection and connections.load().connections == (connection,)


# --- a connection lost while idle (FL-04) ----------------------------------------


class _Status:
    def __init__(self) -> None:
        self.said: list[str] = []

    def showMessage(self, text: str) -> None:
        self.said.append(text)


class _Tabs(QObject):
    """What reconnect_by_itself and _not_connected reach of the main window; a login is noted, never made (AGENTS.md 4.4.4)."""

    def __init__(self, settings: Settings, session: Session) -> None:
        super().__init__()
        self.settings: Settings = settings
        self.sessions: list[Session] = [session]
        self.status: _Status = _Status()
        self.logins: list[Session] = []
        self.refreshed: int = 0

    def reconnect_by_itself(self, session: Session) -> None:
        TabsPart.reconnect_by_itself(cast(TabsPart, self), session)

    def _try_again(self, session: Session, lost_at: float) -> None:
        TabsPart._try_again(cast(TabsPart, self), session, lost_at)

    def _connect(self, session: Session) -> None:
        self.logins.append(session)

    def update_actions(self) -> None:
        self.refreshed += 1


def lost_tab(settings: Settings) -> tuple[_Tabs, Session]:
    session = Session(connection=Connection(name="Shop", host="shop.example.com", user="anna"), worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    return _Tabs(settings, session), session


def test_a_connection_lost_while_idle_logs_in_again_by_itself(qtbot: QtBot) -> None:
    tabs, session = lost_tab(Settings(reconnect_idle_seconds=1))
    tabs.reconnect_by_itself(session)
    qtbot.waitUntil(lambda: tabs.logins == [session], timeout=5000)
    assert session.by_itself


def test_a_plain_failure_of_that_login_is_tried_again_quietly(qtbot: QtBot) -> None:
    tabs, session = lost_tab(Settings(reconnect_idle_seconds=1))
    session.by_itself = True
    session.lost_at = 1.0e12  # just now, as far as the limit knows
    not_connected = cast(Callable[[object, Session, Exception], None], TabsPart._not_connected)
    not_connected(tabs, session, NotReached("The server could not be reached. Please check the host and the port."))
    assert tabs.status.said and tabs.refreshed == 1
    qtbot.waitUntil(lambda: tabs.logins == [session], timeout=5000)


def test_never_and_a_passed_time_limit_leave_a_lost_connection_alone(qtbot: QtBot) -> None:
    never, session = lost_tab(Settings(reconnect_idle_seconds=0))
    never.reconnect_by_itself(session)
    assert session.lost_at is None
    limited, other = lost_tab(Settings(reconnect_idle_seconds=1, reconnect_limit_seconds=5))
    other.lost_at = 1.0  # long ago
    limited.reconnect_by_itself(other)
    assert other.lost_at is None
    qtbot.wait(1500)
    assert never.logins == [] and limited.logins == []


def test_a_connection_without_a_user_name_is_never_logged_in_again_by_itself(qtbot: QtBot) -> None:
    tabs, session = lost_tab(Settings(reconnect_idle_seconds=1))
    session.connection = replace(session.connection, user="")
    tabs.reconnect_by_itself(session)
    qtbot.wait(1500)
    assert tabs.logins == []


def test_the_ssh_and_ftp_connections_list_both_carry_the_options(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Secure", host="s.example.com", protocol=SFTP, server=replace(STANDARD, follow_folder_links=True)))
    window.select_connection("Secure")
    assert window.server_pages.follow_folder_links.isChecked()


def test_a_refusal_no_waiting_changes_ends_the_trying_and_is_shown(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    tabs, session = lost_tab(Settings(reconnect_idle_seconds=1))
    session.by_itself = True
    session.lost_at = 1.0e12
    shown: list[str] = []
    def noted(_parent: object, _title: str, text: str) -> None:
        shown.append(text)

    monkeypatch.setattr(windowtabs.QMessageBox, "information", noted)
    not_connected = cast(Callable[[object, Session, Exception], None], TabsPart._not_connected)
    not_connected(tabs, session, ConnectionFailed("This server's certificate has changed since you trusted it, so Chrono FTP did not connect."))
    assert session.lost_at is None and shown and "certificate has changed" in shown[0]
    qtbot.wait(1500)
    assert tabs.logins == []


class _Folders(_Tabs):
    """Only what a failure that finds the connection lost uses."""

    def _mark_lost(self, session: Session) -> None:
        session.alive = False

    def _failed(self, session: Session, error: Exception) -> None:
        FoldersPart._failed(cast(FoldersPart, self), session, error)


def test_a_connection_found_lost_by_an_action_of_the_person_logs_in_again_by_itself(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Not only the keepalive finds a connection gone: a click on a folder does as well, and the tab comes back by itself (FL-04)."""
    session = Session(connection=Connection(name="Shop", host="shop.example.com", user="anna"), worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    session.alive = True
    folders = _Folders(Settings(reconnect_idle_seconds=1), session)
    def answered(*_args: object) -> None:
        pass

    monkeypatch.setattr(windowfolders.QMessageBox, "information", answered)
    folders._failed(session, ConnectionLost("The connection to the server was lost."))
    assert not session.alive
    qtbot.waitUntil(lambda: folders.logins == [session], timeout=5000)
