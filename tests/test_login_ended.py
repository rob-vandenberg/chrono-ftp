"""A server that answers and then ends the login is never told as one that could not be reached (D-111): its host and port are right."""

import socket
import threading
from collections.abc import Generator
from contextlib import contextmanager

import pytest

from chrono_ftp.connections import ftp, ssh
from chrono_ftp.connections.ftp import FtpConnection
from chrono_ftp.connections.ssh import SshConnection
from chrono_ftp.core.connection import FTP, Connection
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import SshOptions

# --- Version ------------------------------------------------------------
__version__ = "test_login_ended.py 0.0.58"

# --- Version history ----------------------------------------------------
# v0.0.58: Initial (D-111)

SSH_GREETING: bytes = b"SSH-2.0-OpenSSH_9.6\r\n"
FTP_GREETING: bytes = b"220 Welcome\r\n"


@contextmanager
def greets_and_hangs_up(greeting: bytes) -> Generator[int]:
    """A server that sends its greeting and closes the connection at once, as a server does that refuses a login early: too many
    logins, an address it blocks, or no algorithm in common. Its port, while the block lasts."""
    listener = socket.create_server(("127.0.0.1", 0))
    listener.settimeout(0.2)
    stop = threading.Event()

    def serve() -> None:
        while not stop.is_set():
            try:
                client, _place = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with client:
                client.sendall(greeting)
                client.settimeout(2)
                try:
                    client.recv(4096)  # what the client says first, read as a real server reads it before it hangs up
                    client.shutdown(socket.SHUT_WR)  # an orderly end: closed with data unread, Windows would reset the line instead
                except OSError:
                    pass

    server = threading.Thread(target=serve, daemon=True)
    server.start()
    try:
        yield listener.getsockname()[1]
    finally:
        stop.set()
        server.join(5)
        listener.close()


def nothing_listens() -> int:
    """A port of this computer that nothing listens on: the connection is refused, as for a wrong port."""
    with socket.create_server(("127.0.0.1", 0)) as taken:
        return taken.getsockname()[1]


def ssh_login(port: int, options: SshOptions = SshOptions()) -> str:
    made = SshConnection(Connection(name="T", host="127.0.0.1", port=port, user="anna", ssh=options), "secret")
    try:
        with pytest.raises(ConnectionFailed) as raised:
            made.connect()
    finally:
        made.close()
    return str(raised.value)


def ftp_login(port: int) -> str:
    made = FtpConnection(Connection(name="T", host="127.0.0.1", port=port, user="anna", protocol=FTP), "secret")
    with pytest.raises(ConnectionFailed) as raised:
        made.connect()
    made.close()
    return str(raised.value)


def test_an_ssh_server_that_greets_and_hangs_up_is_never_said_to_be_unreachable() -> None:
    with greets_and_hangs_up(SSH_GREETING) as port:
        said = ssh_login(port)
    assert said == ssh.CLOSED_TEXT  # no word about the host and the port, which are right, nor about lists it does not name


def test_the_algorithm_lists_of_the_connection_are_named_as_a_possibility_only_when_it_names_them() -> None:
    with greets_and_hangs_up(SSH_GREETING) as port:
        said = ssh_login(port, SshOptions(host_key_types="ssh-rsa"))
    assert said == ssh.CLOSED_TEXT + ssh.LISTS_HINT_TEXT and "may" in said  # a possibility, never the cause


def test_an_ssh_server_that_is_not_there_could_not_be_reached() -> None:
    assert ssh_login(nothing_listens()) == ssh.NOT_REACHED_TEXT


def test_an_ftp_server_that_greets_and_hangs_up_is_never_said_to_be_unreachable() -> None:
    with greets_and_hangs_up(FTP_GREETING) as port:
        said = ftp_login(port)
    assert said == ftp.CLOSED_TEXT


def test_an_ftp_server_that_is_not_there_could_not_be_reached() -> None:
    assert ftp_login(nothing_listens()) == ftp.NOT_REACHED_TEXT


def test_a_second_login_on_the_same_connection_is_judged_on_its_own() -> None:
    """A first login that reached the server says nothing of a second one after that server went away (review round 1)."""
    with greets_and_hangs_up(SSH_GREETING) as port:
        made = SshConnection(Connection(name="T", host="127.0.0.1", port=port, user="anna"), "secret")
        with pytest.raises(ConnectionFailed) as first:
            made.connect()
    with pytest.raises(ConnectionFailed) as second:
        made.connect()  # nothing listens on that port any more
    made.close()
    assert (str(first.value), str(second.value)) == (ssh.CLOSED_TEXT, ssh.NOT_REACHED_TEXT)
