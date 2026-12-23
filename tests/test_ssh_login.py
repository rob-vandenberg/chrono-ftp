"""The SSH options at the login itself (FK-01 to FK-08), against real SSH and SFTP servers inside the test process.

What needs no server at all — which option becomes which setting of the SSH library — is tested in tests/test_ssh_options.py.
"""

import asyncio
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import cast, override

import asyncssh
import pytest

from chrono_ftp.connections import ssh, sshlogin, trust
from chrono_ftp.connections.base import UnknownServer
from chrono_ftp.connections.ssh import SshConnection
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.errors import ChronoFtpError, ConnectionFailed, LoginRefused, PasswordExpired
from chrono_ftp.core.sshoptions import SshOptions
from tests.fakeservers import PASSWORD, USER, SshServer, forwarding_proxy, ssh_server

# --- Version ------------------------------------------------------------
__version__ = "test_ssh_login.py 1.0.79"

# --- Version history ----------------------------------------------------
# v1.0.79: A named host key type beside a trusted, changed, pinned or revoked key, and servers that know only the old form of RSA (D-127)
# v0.0.58: A server that hangs up over the algorithms before this computer has seen why is said as it is, which this test takes as true
# v0.0.53: Initial: a server command, the SFTP protocol version, a jump host, compression, the algorithms, a pinned host key, a key
#          trusted for this run only, and the three forms of a fingerprint (FK-01 to FK-08)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "server"
    folder.mkdir()
    (folder / "note.txt").write_text("hello")
    return folder


def login(server: SshServer, options: SshOptions = SshOptions()) -> Connection:
    return Connection(name="through", host="127.0.0.1", port=server.port, user=USER, ssh=options)


def trusted(server: SshServer) -> None:
    """The host key of this fake server, in the trust store of this test alone (the test's own settings folder)."""
    line = f"[127.0.0.1]:{server.port} {server.key.export_public_key('openssh').decode('ascii').strip()}"
    trust.remember_host_key(line)


def key_line(server: SshServer) -> str:
    return f"[127.0.0.1]:{server.port} {server.key.export_public_key('openssh').decode('ascii').strip()}"


def opened(connection: Connection, trusted_now: Sequence[str] = (), jump_password: str | None = None) -> Generator[SshConnection]:
    """A connection that is open for the length of one for-loop and closed whatever happens (AGENTS.md 4.4.4)."""
    made = SshConnection(connection, PASSWORD, None, trusted_now, None, jump_password)
    try:
        made.connect()
        yield made
    finally:
        made.close()


# --- FK-01: the server command and the protocol details -----------------


def test_a_connection_with_a_server_command_runs_that_command_and_still_lists_files(root: Path) -> None:
    with ssh_server(root, sftp_over_command=True) as server:
        trusted(server)
        connection = login(server, SshOptions(server_command="sudo /usr/lib/openssh/sftp-server"))
        for made in opened(connection):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
    assert "sudo /usr/lib/openssh/sftp-server" in server.commands_heard  # the server really was asked to run it


def test_a_connection_without_a_server_command_asks_for_the_servers_own_file_transfer(root: Path) -> None:
    with ssh_server(root, sftp_over_command=True) as server:
        trusted(server)
        for made in opened(login(server)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
    assert not [asked for asked in server.commands_heard if "sftp-server" in asked]  # the subsystem was asked for, as it always was


def test_the_packet_and_queue_sizes_reach_the_channel_that_is_opened(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        connection = login(server, SshOptions(packet_bytes=16384, queue_bytes=65536))
        asked: list[dict[str, object]] = []
        for made in opened(connection):
            client = made._client  # the login that was made; its sessions are what the sizes are for
            assert client is not None
            real = client.open_session

            async def noted(**given: object) -> object:
                asked.append(dict(given))
                return await real(**given)

            object.__setattr__(client, "open_session", noted)
            channel = made.login_of_its_own()
            channel.close()
        assert asked and asked[0]["max_pktsize"] == 16384 and asked[0]["window"] == 65536


def test_a_connection_that_names_no_size_and_no_command_is_told_neither(root: Path) -> None:
    options = sshlogin.asyncssh_options(login(SshServer(22, asyncssh.generate_private_key("ssh-ed25519"))), None, b"", lambda: asyncssh.SSHClient(), 20.0, 20.0, 3)
    assert "max_pktsize" not in options and "window" not in options


# --- FK-02: the network -------------------------------------------------


def test_a_connection_with_compression_on_logs_in_and_says_it_compresses(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(compression=True))):
            found = dict(made.server_info().encryption)
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
            assert found.get("Compression", "none") != "none"


def test_a_connection_held_to_ipv4_reaches_a_server_on_ipv4(root: Path) -> None:
    """The server of this test listens on IPv4 only, so this says the setting does not stand in the way; what it really decides is in
    the test below, where the same server is asked for over IPv6 and is not there."""
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(addresses="ipv4"))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_a_connection_goes_out_from_the_address_it_is_told_to(root: Path) -> None:
    """The address this computer goes out from really reaches the server, and one no card of this computer has says so and connects to
    nothing: a setting that is quietly ignored would be worse than one that fails (FK-02)."""
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(bind_address="127.0.0.1"))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        wrong = SshConnection(login(server, SshOptions(bind_address="192.0.2.254")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed):
                wrong.connect()
        finally:
            wrong.close()


def test_a_connection_lets_the_server_use_the_agent_where_it_is_told_to(root: Path) -> None:
    """Agent forwarding is a real setting of the login, not a field that is only stored (FK-05)."""
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(forward_agent=True))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_a_connection_that_makes_new_keys_after_very_little_still_works(root: Path) -> None:
    """A rekey setting reaches the SSH library and the connection goes on working with it (FK-07)."""
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(rekey_megabytes=1, rekey_minutes=1))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_the_file_transfer_version_the_connection_asks_for_is_the_one_it_speaks(root: Path) -> None:
    """Version 4 was saved, shown and accepted while the SSH library went on speaking 3, because it was never told (review round 3).
    The server of this test speaks 4, so what is agreed is what the connection asked for."""
    with ssh_server(root, sftp_over_command=True, sftp_version=4) as server:
        trusted(server)
        asking_four = login(server, SshOptions(server_command="/usr/lib/openssh/sftp-server", sftp_version=4))
        for made in opened(asking_four):
            assert made._sftp_now().version == 4
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        asking_three = login(server, SshOptions(server_command="/usr/lib/openssh/sftp-server", sftp_version=3))
        for made in opened(asking_three):
            assert made._sftp_now().version == 3  # a connection that asks for 3 gets 3, from the very same server
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_the_file_transfer_version_is_asked_for_on_the_librarys_own_channel_too(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A connection with no server command and no size of its own goes the SSH library's own way, and must be told the version there
    as well: that is where it was silently dropped (FK-01, review round 3)."""
    with ssh_server(root) as server:
        trusted(server)
        asked: list[object] = []
        real = cast(Callable[..., Awaitable[asyncssh.SFTPClient]], asyncssh.SSHClientConnection.start_sftp_client)

        async def noted(self: asyncssh.SSHClientConnection, *given: object, **wanted: object) -> asyncssh.SFTPClient:
            asked.append(wanted.get("sftp_version"))
            return await real(self, *given, **wanted)

        monkeypatch.setattr(asyncssh.SSHClientConnection, "start_sftp_client", noted)  # put back by the fixture, whatever happens
        for made in opened(login(server, SshOptions(sftp_version=4))):
            assert made.capabilities is not None
        assert asked == [4]


def test_a_trusted_keys_file_that_cannot_be_read_says_so_and_names_the_file(root: Path, tmp_path: Path) -> None:
    """A stray line in known_hosts used to be told as a setting of the connection, which sent the person to the wrong place and put the
    SSH library's own words in front of them (review round 3, OR-15, OR-23)."""
    with ssh_server(root) as server:
        damaged = tmp_path / "known_hosts"
        damaged.write_text("shop.example.com\n", encoding="utf-8")  # a line cut short by hand: a name and nothing else
        made = SshConnection(login(server), PASSWORD, str(damaged))
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "trusted host keys in" in said and str(damaged) in said
        assert "SSH pages" not in said  # it is not a setting of this connection


def test_a_connection_held_to_ipv6_does_not_reach_a_server_that_listens_on_ipv4_only(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(addresses="ipv6")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed):
                made.connect()
        finally:
            made.close()


# --- FK-04: the jump host -----------------------------------------------


def test_a_connection_through_a_jump_host_reaches_the_server_behind_it(root: Path, tmp_path: Path) -> None:
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)
        trusted(gate)
        connection = login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER))
        for made in opened(connection, jump_password=PASSWORD):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert gate.carried == [("127.0.0.1", server.port)]  # the jump host was asked for the server itself, under its own name


def test_a_jump_host_that_will_not_carry_the_connection_says_so_and_reaches_nothing(root: Path, tmp_path: Path) -> None:
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=False) as gate:
        trusted(server)
        trusted(gate)
        made = SshConnection(login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER)), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(ConnectionFailed):
                made.connect()
        finally:
            made.close()


def test_a_jump_host_whose_own_key_is_not_trusted_is_asked_about_as_itself(root: Path, tmp_path: Path) -> None:
    """The key the person is shown, and the line that would be remembered, are the jump host's own, never the server's behind it."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)  # the server behind it is trusted; the jump host is not
        made = SshConnection(login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER)), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == gate.key.get_fingerprint("sha256")  # the jump host's own key
        assert raised.value.fingerprints[0][1] != server.key.get_fingerprint("sha256")
        assert f"]:{gate.port}" in raised.value.to_remember  # and the line that would be remembered names the jump host
        assert "goes through" in str(raised.value)


def test_a_jump_host_that_is_trusted_for_this_run_only_lets_the_connection_through(root: Path, tmp_path: Path) -> None:
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)
        connection = login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER))
        for made in opened(connection, trusted_now=[key_line(gate)], jump_password=PASSWORD):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert not trust.known_hosts_path().read_text(encoding="utf-8").count(f"]:{gate.port}")  # nothing of it was written down


# --- FK-07: the algorithms ----------------------------------------------


def test_a_connection_that_names_its_key_exchange_uses_that_one(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(key_exchange="curve25519-sha256"))):
            assert dict(made.server_info().encryption).get("Key exchange") == "curve25519-sha256"


def test_the_key_the_person_is_shown_is_the_key_the_login_will_see(root: Path) -> None:
    """A connection held to one kind of host key was shown the server's other key, and trusting that one left the person told at every
    try that the server's key had changed, with no way out (FK-07, FK-08, review round 4)."""
    with ssh_server(root, two_keys=True) as server:
        other = server.other_key
        assert other is not None
        held_to_the_other = SshOptions(host_key_types=other.get_algorithm())  # not the kind the SSH library would pick by itself
        made = SshConnection(login(server, held_to_the_other), PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == other.get_fingerprint("sha256")  # the key this connection will really be shown
        assert raised.value.fingerprints[0][1] != server.key.get_fingerprint("sha256")
        trust.remember_host_key(raised.value.to_remember)  # the person trusts exactly what they were shown
        for opened_now in opened(login(server, held_to_the_other)):
            assert [entry.name for entry in opened_now.list_folder(".")] == ["note.txt"]  # and the login goes through, first try


def test_a_connection_that_names_an_algorithm_no_one_has_does_not_connect(root: Path) -> None:
    """A name the SSH software itself does not know is caught before any server is reached, and the sentence sends the person to the
    page the name is on."""
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(ciphers="no-such-cipher")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        assert "SSH options of this connection" in str(raised.value) and "no-such-cipher" in str(raised.value)


def test_a_connection_whose_algorithms_the_server_does_not_offer_says_that_and_not_that_it_was_unreachable(root: Path) -> None:
    """The server answered; the two could agree on nothing, because of a list this connection names. Telling the person to check the
    host and the port sends them to look at the one thing that is right (OR-23, review round 9)."""
    with ssh_server(root) as server:
        trusted(server)
        # the server of this test has an ed25519 key and no other kind, so a connection held to any other kind can agree on none
        for held in (SshOptions(host_key_types="ssh-rsa"), SshOptions(host_key_types="rsa-sha2-512"), SshOptions(host_key_types="ecdsa-sha2-nistp256,ssh-rsa")):
            made = SshConnection(login(server, held), PASSWORD)
            try:
                with pytest.raises(ConnectionFailed) as raised:
                    made.connect()
            finally:
                made.close()
            said = str(raised.value)
            # Which side notices first is the network's business: this computer sees no algorithm in common, or the server sees it
            # first and hangs up. Both are said as what they are, and neither sends the person to the host and the port (D-111).
            assert said in (ssh.NO_SHARED_ALGORITHM_OURS, ssh.CLOSED_TEXT + ssh.LISTS_HINT_TEXT), (held, said)
            assert "check the host and the port" not in said, held


# --- FK-08: the host key ------------------------------------------------


def test_an_unknown_server_is_told_with_all_three_forms_of_its_fingerprint(root: Path) -> None:
    with ssh_server(root) as server:
        made = SshConnection(login(server), PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()
        finally:
            made.close()
        names = [name for name, _ in raised.value.fingerprints]
        assert names == ["SHA-256", "SHA-1", "MD5"]
        assert all(value for _, value in raised.value.fingerprints)
        assert raised.value.fingerprints[0][1].startswith("SHA256:")


def test_a_key_trusted_for_this_run_only_lets_the_login_through_and_is_written_nowhere(root: Path) -> None:
    with ssh_server(root) as server:
        line = key_line(server)
        for made in opened(login(server), trusted_now=[line]):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert not trust.known_hosts_path().exists()  # nothing of it was remembered


def test_a_connection_with_a_key_pinned_to_it_trusts_that_key_and_no_file(root: Path) -> None:
    with ssh_server(root) as server:
        connection = login(server, SshOptions(pinned_host_key=key_line(server)))
        for made in opened(connection):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert not trust.known_hosts_path().exists()


def test_a_pinned_connection_whose_server_shows_another_key_says_so_and_offers_no_trust(root: Path, tmp_path: Path) -> None:
    """A pinned key exists to catch exactly this. The person is told the key is not the one this connection trusts, and is never asked
    whether to trust the new one, because one click would then defeat the pin (FK-08, OR-19)."""
    other_root = tmp_path / "other"
    other_root.mkdir()
    with ssh_server(root) as server, ssh_server(other_root) as other:
        wrong = key_line(other).replace(f"]:{other.port}", f"]:{server.port}")
        made = SshConnection(login(server, SshOptions(pinned_host_key=wrong)), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        assert not isinstance(raised.value, UnknownServer)  # no question is put: there is nothing to decide
        assert "trusts one host key of its own" in str(raised.value)


def test_a_connection_that_names_a_proxy_but_no_proxy_connects_to_nothing(root: Path) -> None:
    """Nothing may go out beside the proxy the person asked for, so a half-set proxy fails closed (FK-03, OR-19)."""
    with ssh_server(root) as server:
        trusted(server)
        for options, said in (
            (SshOptions(proxy_kind="socks5"), "no proxy is named"),
            (SshOptions(proxy_kind="socks5", proxy_host="p.example.com"), "no port is named"),
            (SshOptions(proxy_kind="command"), "no command is named"),
        ):
            made = SshConnection(login(server, options), PASSWORD)
            try:
                with pytest.raises(ConnectionFailed) as raised:
                    made.connect()
            finally:
                made.close()
            assert said in str(raised.value)


def test_asking_about_an_unknown_server_goes_through_the_jump_host_too(root: Path, tmp_path: Path) -> None:
    """The key the person is shown must come over the path the login itself uses, or it is a key from another network and the server's
    name has left this computer outside the way through (FK-04, OR-19)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(gate)  # the jump host is trusted; the server behind it is not
        made = SshConnection(login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER)), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == server.key.get_fingerprint("sha256")
        assert gate.carried.count(("127.0.0.1", server.port)) >= 2  # the login, and the look at the key, both went through it


def test_a_connection_pinned_to_another_servers_key_does_not_connect(root: Path, tmp_path: Path) -> None:
    other_root = tmp_path / "other"
    other_root.mkdir()
    with ssh_server(root) as server, ssh_server(other_root) as other:
        trusted(server)  # even trusted in the file, the pinned key is the only one this connection takes
        wrong = key_line(other).replace(f"]:{other.port}", f"]:{server.port}")
        made = SshConnection(login(server, SshOptions(pinned_host_key=wrong)), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed):
                made.connect()
        finally:
            made.close()


# --- FK-05 and FK-06: the ways of logging in ----------------------------


def test_a_connection_that_turns_the_servers_own_questions_off_does_not_answer_them(root: Path) -> None:
    class OnlyQuestions(asyncssh.SSHServer):
        """A server that lets nobody in except through its own questions, which is what a server with keyboard-interactive only does."""

        @override
        def begin_auth(self, username: str) -> bool:
            return True

        @override
        def kbdint_auth_supported(self) -> bool:
            return True

        @override
        def get_kbdint_challenge(self, username: str, lang: str, submethods: str) -> tuple[str, str, str, Sequence[tuple[str, bool]]]:
            return ("", "", "", [("Password:", False)])

        @override
        def validate_kbdint_response(self, username: str, responses: Sequence[str]) -> bool:
            return list(responses) == [PASSWORD]

    loop = asyncio.new_event_loop()

    async def listening() -> asyncssh.SSHAcceptor:
        return await asyncssh.listen("127.0.0.1", 0, server_host_keys=[key], server_factory=OnlyQuestions, sftp_factory=asyncssh.SFTPServer)

    key = asyncssh.generate_private_key("ssh-ed25519")
    import threading

    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    acceptor = asyncio.run_coroutine_threadsafe(listening(), loop).result(10)
    port = acceptor.get_port()
    line = f"[127.0.0.1]:{port} {key.export_public_key('openssh').decode('ascii').strip()}"
    trust.remember_host_key(line)
    try:
        answering = Connection(name="asked", host="127.0.0.1", port=port, user=USER)
        made = SshConnection(answering, PASSWORD)
        try:
            made.connect()  # the stored password answers the server's own question, as it always did
            assert made.capabilities is not None
        finally:
            made.close()
        silent = replace(answering, ssh=SshOptions(keyboard_interactive=False))
        quiet = SshConnection(silent, PASSWORD)
        try:
            with pytest.raises(LoginRefused):
                quiet.connect()
        finally:
            quiet.close()
    finally:

        async def stop() -> None:
            acceptor.close()
            await acceptor.wait_closed()

        asyncio.run_coroutine_threadsafe(stop(), loop).result(10)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(5)
        loop.close()


# --- FK-06 at the login itself (review round 3) --------------------------


class _ExpiringServer(asyncssh.SSHServer):
    """A server that will not let anyone in until the password is changed, and then takes the new one: what a real server does when a
    password has expired (FK-06). It offers password authentication only, because the SSH library refuses to carry a password change
    over the server's own questions (keyboard-interactive), which is a limit of its own in STATUS.md."""

    taken: list[tuple[str, str]] = []

    @override
    def begin_auth(self, username: str) -> bool:
        return True

    @override
    def password_auth_supported(self) -> bool:
        return True

    @override
    def kbdint_auth_supported(self) -> bool:
        return False

    @override
    def validate_password(self, username: str, password: str) -> bool:
        raise asyncssh.PasswordChangeRequired("Your password has expired.")

    @override
    def change_password(self, username: str, old_password: str, new_password: str) -> bool:
        if old_password != PASSWORD:
            return False
        _ExpiringServer.taken.append((username, new_password))
        return True


def expiring_server(root: Path, with_sftp: bool) -> tuple[int, asyncssh.SSHKey, asyncio.AbstractEventLoop, threading.Thread, asyncssh.SSHAcceptor]:
    """A server of this test that asks for a password change. Without SFTP the login gets through and the channel then fails, which is
    how a server command that is not there behaves."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()

    class Sftp(asyncssh.SFTPServer):
        def __init__(self, channel: asyncssh.SSHServerChannel[bytes]) -> None:
            super().__init__(channel, chroot=str(root) if sys.platform == "win32" else str(root).encode())  # the type asyncssh asks for on each system

    async def listening() -> asyncssh.SSHAcceptor:
        if with_sftp:
            return await asyncssh.listen("127.0.0.1", 0, server_host_keys=[key], server_factory=_ExpiringServer, sftp_factory=Sftp)
        return await asyncssh.listen("127.0.0.1", 0, server_host_keys=[key], server_factory=_ExpiringServer)

    acceptor = asyncio.run_coroutine_threadsafe(listening(), loop).result(10)
    port = acceptor.get_port()
    trust.remember_host_key(f"[127.0.0.1]:{port} {key.export_public_key('openssh').decode('ascii').strip()}")
    return port, key, loop, thread, acceptor


def end_it(loop: asyncio.AbstractEventLoop, thread: threading.Thread, acceptor: asyncssh.SSHAcceptor) -> None:
    async def stop() -> None:
        acceptor.close()
        await acceptor.wait_closed()

    asyncio.run_coroutine_threadsafe(stop(), loop).result(10)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)
    loop.close()


def test_a_connection_that_was_not_told_to_change_an_expired_password_is_refused_as_it_always_was(root: Path) -> None:
    """The standard of every SSH option is what Chrono FTP did before it existed. With this one off, a server that wants the password
    changed refuses the login, and the person gets the login window they always got — not a window asking for a new password that
    nothing was going to do anything with (FK-06, review round 4)."""
    port, _key, loop, thread, acceptor = expiring_server(root, True)
    try:
        made = SshConnection(Connection(name="old", host="127.0.0.1", port=port, user=USER), PASSWORD)
        try:
            with pytest.raises(LoginRefused) as raised:
                made.connect()
            assert not isinstance(raised.value, PasswordExpired)
        finally:
            made.close()
    finally:
        end_it(loop, thread, acceptor)


def test_a_connection_told_to_change_an_expired_password_says_the_server_wants_it_changed(root: Path) -> None:
    """With the box ticked and no way to ask the person, the login is refused with a sentence of its own, so the window knows to ask."""
    port, _key, loop, thread, acceptor = expiring_server(root, True)
    try:
        asking = Connection(name="old", host="127.0.0.1", port=port, user=USER, ssh=SshOptions(change_expired_password=True))
        made = SshConnection(asking, PASSWORD)
        try:
            with pytest.raises(PasswordExpired):
                made.connect()
        finally:
            made.close()
    finally:
        end_it(loop, thread, acceptor)


@pytest.mark.parametrize("sftp_works", [True, False])
def test_a_password_the_server_took_becomes_the_connections_password_either_way(root: Path, sftp_works: bool) -> None:
    """The server holds the new password from the moment it takes it. Where the login then fails for another reason — a server command
    that is not there — the person's new password must still be theirs, or it is lost and the next login is refused (review round 3)."""
    _ExpiringServer.taken.clear()
    port, _key, loop, thread, acceptor = expiring_server(root, sftp_works)
    try:
        connection = Connection(name="old", host="127.0.0.1", port=port, user=USER, ssh=SshOptions(change_expired_password=True))
        made = SshConnection(connection, PASSWORD, new_password=lambda _prompt: "the-new-one")
        try:
            if sftp_works:
                made.connect()
            else:
                with pytest.raises(ChronoFtpError):
                    made.connect()  # the login went through and the file transfer did not
            assert _ExpiringServer.taken == [(USER, "the-new-one")]  # the server took it
            assert made.password_changed_at_login  # and the window is told, so it can keep it
            assert made.password == "the-new-one"  # another login of this connection uses the one the server now holds
        finally:
            made.close()
    finally:
        end_it(loop, thread, acceptor)


# --- the whole login through a proxy (FK-03, review round 7) -------------


def through_a_proxy(server: SshServer, proxy_port: int, extra: SshOptions = SshOptions()) -> Connection:
    options = replace(extra, proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=proxy_port, proxy_looks_up_names=True)
    return Connection(name="through", host="127.0.0.1", port=server.port, user=USER, ssh=options)


def test_a_whole_login_goes_through_the_proxy_and_nowhere_else(root: Path) -> None:
    """The one thing that must never break: a connection told to go through a proxy goes through it, all of it. Without this nothing
    stops a later change from sending the login straight out (FK-03, OR-19)."""
    with ssh_server(root) as server, forwarding_proxy() as carrier:
        trusted(server)
        for made in opened(through_a_proxy(server, carrier.port)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert carrier.asked == [("127.0.0.1", server.port)]  # the proxy was asked for the server, and the login really went over it


def test_the_look_at_an_unknown_servers_key_goes_through_the_proxy_too(root: Path) -> None:
    """A key fetched straight out would be a key from another network, and the server's name would have left this computer outside the
    proxy (FK-03, FK-08, OR-19)."""
    with ssh_server(root) as server, forwarding_proxy() as carrier:
        made = SshConnection(through_a_proxy(server, carrier.port), PASSWORD)  # the server is not trusted yet
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == server.key.get_fingerprint("sha256")
        assert carrier.asked.count(("127.0.0.1", server.port)) >= 2  # the login, and the look at the key, both over the proxy


def test_the_login_to_a_jump_host_goes_through_the_proxy_and_the_server_behind_it_through_the_jump_host(root: Path, tmp_path: Path) -> None:
    """Whatever leaves this computer goes through the proxy, and with a jump host that is the jump host; the server behind it is reached
    by the jump host itself and must never be asked of the proxy (FK-03, FK-04, OR-19)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate, forwarding_proxy() as carrier:
        trusted(server)
        trusted(gate)
        connection = through_a_proxy(server, carrier.port, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER))
        for made in opened(connection, jump_password=PASSWORD):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert carrier.asked == [("127.0.0.1", gate.port)]  # only the jump host was asked of the proxy
        assert gate.carried == [("127.0.0.1", server.port)]  # and the jump host carried the connection to the server


def test_a_connection_through_a_jump_host_closes_that_login_when_it_closes(root: Path, tmp_path: Path) -> None:
    """A login to a jump host that outlived the connection it carried would be a live SSH session nobody can see or end (FK-04)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)
        trusted(gate)
        connection = login(server, SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER))
        made = SshConnection(connection, PASSWORD, jump_password=PASSWORD)
        made.connect()
        carried = made._jump
        assert carried is not None and not carried.is_closed()
        made.close()
        for _ in range(100):  # the close runs on the connection's own loop; it is given a moment to finish
            if carried.is_closed():
                break
            time.sleep(0.05)
        assert carried.is_closed()  # the login that carried this one went with it
        assert made._jump is None


def test_a_jump_host_is_told_the_address_to_go_out_from(root: Path, tmp_path: Path) -> None:
    """The jump host is what leaves this computer, so the address the connection goes out from is its own to use (FK-02, FK-04)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)
        trusted(gate)
        held = SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER, bind_address="127.0.0.1")
        for made in opened(login(server, held), jump_password=PASSWORD):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        wrong = SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER, bind_address="192.0.2.254")
        refused = SshConnection(login(server, wrong), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(ConnectionFailed):
                refused.connect()  # it cannot go out from that address, so the jump host is never reached
        finally:
            refused.close()


def test_a_key_pinned_for_another_address_says_so_instead_of_blaming_the_server(root: Path) -> None:
    """A person who moves a server to another name or port would otherwise be told their server showed another key, which is what an
    eavesdropper looks like and is not what happened (FK-08, OR-23, review round 8)."""
    with ssh_server(root) as server:
        kept_for_elsewhere = key_line(server).replace("[127.0.0.1]", "[old.example.com]")
        made = SshConnection(login(server, SshOptions(pinned_host_key=kept_for_elsewhere)), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "was kept for" in said and "old.example.com" in said
        assert "showed another" not in said  # the server showed nothing that was compared


def test_a_key_pinned_for_this_very_server_is_used_as_it_stands(root: Path) -> None:
    with ssh_server(root) as server:
        for made in opened(login(server, SshOptions(pinned_host_key=key_line(server)))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
    assert sshlogin.pin_fits(SshOptions(pinned_host_key="a.example.com ssh-rsa AAAA"), "a.example.com", 22)
    assert not sshlogin.pin_fits(SshOptions(pinned_host_key="a.example.com ssh-rsa AAAA"), "b.example.com", 22)
    assert not sshlogin.pin_fits(SshOptions(pinned_host_key="a.example.com ssh-rsa AAAA"), "a.example.com", 2222)
    assert sshlogin.pin_fits(SshOptions(pinned_host_key="[a.example.com]:2222 ssh-rsa AAAA"), "a.example.com", 2222)
    assert sshlogin.pin_fits(SshOptions(pinned_host_key="|1|hashed|name ssh-rsa AAAA"), "anything.example.com", 22)  # only the library can read that
    assert sshlogin.pin_fits(SshOptions(), "a.example.com", 22)  # no pin at all stands in nobody's way


def test_a_settings_file_of_the_persons_own_never_sends_a_login_out_beside_its_proxy(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The SSH library reads ~/.ssh/config by itself unless it is told not to, and applies that file's own way in. A connection told to
    go through a proxy would then dial that file's jump host straight out from this computer, outside the proxy, and fail with a
    sentence about something else (FK-03, OR-19, review round 10)."""
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "config").write_text("Host 127.0.0.1\n  ProxyJump nowhere.invalid\n  BindAddress 192.0.2.254\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    with ssh_server(root) as server, forwarding_proxy() as carrier:
        trusted(server)
        for made in opened(through_a_proxy(server, carrier.port)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        assert carrier.asked == [("127.0.0.1", server.port)]  # the proxy carried it, and nothing went to the file's own jump host


def test_a_settings_file_of_the_persons_own_does_not_decide_where_a_connection_goes(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A connection's own pages are the whole truth about how it logs in: a Hostname in that file would otherwise send it elsewhere
    while its pages said one thing and it did another (OR-22, review round 10)."""
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "config").write_text("Host 127.0.0.1\n  Hostname nowhere.invalid\n  Compression yes\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    with ssh_server(root) as server:
        trusted(server)
        for made in opened(login(server)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
            assert dict(made.server_info().encryption).get("Compression", "none") == "none"  # the file's own settings reach nothing


def test_a_jump_host_can_be_trusted_whatever_algorithms_the_connection_names(root: Path, tmp_path: Path) -> None:
    """The algorithm lists are this connection's own and reach its own server's login alone. Used for the look at a jump host's key as
    well, they would hide that key behind algorithms the jump host's own login never asks for, and the person could never trust it and
    so never connect at all (FK-04, FK-07, review round 11)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root, two_keys=True) as server, ssh_server(gate_root, carries=True) as gate:
        other = server.other_key
        assert other is not None
        # the server behind it is trusted under the very key this connection is held to, so only the jump host is still to be asked about
        trust.remember_host_key(f"[127.0.0.1]:{server.port} {other.export_public_key('openssh').decode('ascii').strip()}")
        held = SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER, host_key_types=other.get_algorithm())
        made = SshConnection(login(server, held), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()  # the jump host is not trusted yet, so it is asked about
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == gate.key.get_fingerprint("sha256")  # its own key, which it really shows
        trust.remember_host_key(raised.value.to_remember)
        for opened_now in opened(login(server, held), jump_password=PASSWORD):
            assert [entry.name for entry in opened_now.list_folder(".")] == ["note.txt"]  # and the connection goes through


def test_a_server_command_that_starts_no_file_transfer_names_that_command(root: Path) -> None:
    """The likeliest mistake with a server command is a typo in it, or a sudo the account may not use. The login goes through and the
    file transfer does not: telling the person to check the host and the port sends them to the one thing that is right (OR-23,
    review round 12)."""
    with ssh_server(root, sftp_over_command=True) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(server_command="/usr/lib/openssh/sftp-sevrer")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "sftp-sevrer" in said and "File transfer page" in said
        assert "check the host and the port" not in said.casefold()


def test_a_jump_host_that_refuses_the_login_says_which_server_refused(root: Path, tmp_path: Path) -> None:
    """Handled as the target's own refusal, the window asks for the target's user and password, which can never mend a jump host that
    said no, and nothing names the jump host at all (OR-23, review round 12)."""
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True) as gate:
        trusted(server)
        trusted(gate)
        wrong = SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user="nobody")
        made = SshConnection(login(server, wrong), PASSWORD, jump_password="not-the-password")
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        # never a LoginRefused: the window answers that by asking for the login of the server behind it, which cannot help here
        assert not isinstance(raised.value, LoginRefused)
        said = str(raised.value)
        assert "goes through" in said and "Jump host page" in said


def test_a_server_held_to_another_kind_of_key_is_asked_about_and_not_called_changed(root: Path) -> None:
    """A person who sets "Host key types" on a connection that already works is shown a key of that kind for the first time. Telling
    them their server's key has changed would alarm them over something they did themselves, and leave them no way on: the question
    window would never come up (FK-07, FK-08, OR-23, review round 15)."""
    with ssh_server(root, two_keys=True) as server:
        other = server.other_key
        assert other is not None
        trusted(server)  # the server was trusted earlier, with the kind of key the SSH software picks by itself
        held = SshOptions(host_key_types=other.get_algorithm())
        made = SshConnection(login(server, held), PASSWORD)
        try:
            with pytest.raises(UnknownServer) as raised:
                made.connect()  # a key of that kind is new to Chrono FTP, so it is asked about
        finally:
            made.close()
        assert raised.value.fingerprints[0][1] == other.get_fingerprint("sha256")
        trust.remember_host_key(raised.value.to_remember)
        for opened_now in opened(login(server, held)):
            assert [entry.name for entry in opened_now.list_folder(".")] == ["note.txt"]


def test_a_server_whose_key_of_that_kind_really_differs_is_still_called_changed(root: Path, tmp_path: Path) -> None:
    """The warning must still come where it belongs: a key of the very kind that is trusted, and not the one that was trusted."""
    other_root = tmp_path / "other"
    other_root.mkdir()
    with ssh_server(root) as server, ssh_server(other_root) as elsewhere:
        # a key of the same kind is trusted for this server, and it is another server's key
        trust.remember_host_key(f"[127.0.0.1]:{server.port} {elsewhere.key.export_public_key('openssh').decode('ascii').strip()}")
        made = SshConnection(login(server), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        assert not isinstance(raised.value, UnknownServer)  # no question is put: this is the one case that must alarm
        assert "has changed since you trusted it" in str(raised.value)


# --- asyncssh 2.25: host key types and old servers (D-127) --------------


def refused(connection: Connection, password: str | None = PASSWORD) -> ChronoFtpError:
    """What a login that must not go through says."""
    made = SshConnection(connection, password)
    try:
        with pytest.raises(ChronoFtpError) as raised:
            made.connect()
    finally:
        made.close()
    return raised.value


def test_a_server_held_to_several_kinds_of_key_is_asked_about_the_first_that_is_new(root: Path) -> None:
    """The person put a kind that is not trusted yet before the one that is. The server has both, so it shows the first."""
    with ssh_server(root, two_keys=True) as server:
        other = server.other_key
        assert other is not None
        trusted(server)
        said = refused(login(server, SshOptions(host_key_types=f"{other.get_algorithm()}, {server.key.get_algorithm()}")))
        assert isinstance(said, UnknownServer) and said.fingerprints[0][1] == other.get_fingerprint("sha256")


def test_a_trusted_key_of_the_named_kind_lets_the_login_through(root: Path) -> None:
    with ssh_server(root, two_keys=True) as server:
        trusted(server)
        for made in opened(login(server, SshOptions(host_key_types=server.key.get_algorithm()))):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_a_changed_key_of_the_named_kind_is_still_refused(root: Path, tmp_path: Path) -> None:
    other_root = tmp_path / "other"
    other_root.mkdir()
    with ssh_server(root) as server, ssh_server(other_root) as elsewhere:
        trust.remember_host_key(f"[127.0.0.1]:{server.port} {elsewhere.key.export_public_key('openssh').decode('ascii').strip()}")
        said = refused(login(server, SshOptions(host_key_types=server.key.get_algorithm())))
        assert not isinstance(said, UnknownServer) and "has changed since you trusted it" in str(said)


def test_a_key_of_the_named_kind_that_is_not_the_pinned_one_is_still_refused(root: Path) -> None:
    with ssh_server(root, two_keys=True) as server:
        other = server.other_key
        assert other is not None
        said = refused(login(server, SshOptions(host_key_types=other.get_algorithm(), pinned_host_key=key_line(server))))
        assert not isinstance(said, UnknownServer) and str(said) == ssh.NOT_THE_PINNED_KEY


def test_a_revoked_key_of_the_named_kind_never_lets_the_login_through(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        trust.remember_host_key(f"@revoked {key_line(server)}")
        refused(login(server, SshOptions(host_key_types=server.key.get_algorithm())))


def test_the_trusted_authorities_are_kept_beside_the_named_kinds() -> None:
    authority = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    stranger = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    client = sshlogin.LoginClient()
    given = client.host_keys_for(b"@cert-authority a.example.com " + authority.export_public_key("openssh"), ["ssh-ed25519"])
    cast(Callable[[str, str, int | None], object], given)("a.example.com", "", None)
    assert client.validate_host_ca_key("a.example.com", "", 22, authority)
    assert not client.validate_host_ca_key("a.example.com", "", 22, stranger)
    assert not client.validate_host_public_key("a.example.com", "", 22, authority)  # an authority is no host key


def test_a_server_that_knows_only_the_old_form_of_rsa_is_asked_about_and_then_let_through(root: Path) -> None:
    with ssh_server(root, old=True) as server:
        said = refused(login(server))
        assert isinstance(said, UnknownServer) and said.fingerprints[0][1] == server.key.get_fingerprint("sha256")
        trust.remember_host_key(said.to_remember)
        for made in opened(login(server)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


def test_a_jump_host_that_knows_only_the_old_form_of_rsa_carries_the_connection(root: Path, tmp_path: Path) -> None:
    gate_root = tmp_path / "gate"
    gate_root.mkdir()
    with ssh_server(root) as server, ssh_server(gate_root, carries=True, old=True) as gate:
        trusted(server)
        trusted(gate)
        through = SshOptions(jump_host="127.0.0.1", jump_port=gate.port, jump_user=USER)
        for made in opened(login(server, through), jump_password=PASSWORD):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


@pytest.fixture
def rsa_key(tmp_path: Path) -> tuple[asyncssh.SSHKey, str]:
    """An RSA login key, and the file it is in."""
    key = asyncssh.generate_private_key("ssh-rsa", key_size=2048)
    file = tmp_path / "id_rsa"
    key.write_private_key(str(file))
    file.chmod(0o600)
    return key, str(file)


@pytest.mark.parametrize("says_what_it_takes", [False, True])
def test_an_rsa_key_logs_in_on_a_server_that_knows_only_the_old_form(root: Path, rsa_key: tuple[asyncssh.SSHKey, str], says_what_it_takes: bool) -> None:
    key, file = rsa_key
    with ssh_server(root, old=True, lets_in=key, says_what_it_takes=says_what_it_takes) as server:
        trusted(server)
        made = SshConnection(replace(login(server), key_file=file))
        try:
            made.connect()
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        finally:
            made.close()


def test_an_rsa_key_logs_in_on_a_newer_server_in_the_newer_form(root: Path, rsa_key: tuple[asyncssh.SSHKey, str], monkeypatch: pytest.MonkeyPatch) -> None:
    key, file = rsa_key
    signed: list[bytes] = []
    real = type(key).sign

    def noted(self: asyncssh.SSHKey, data: bytes, sig_algorithm: bytes) -> bytes:
        signed.append(sig_algorithm)
        return real(self, data, sig_algorithm)

    with ssh_server(root, lets_in=key) as server:
        trusted(server)
        monkeypatch.setattr(type(key), "sign", noted)
        made = SshConnection(replace(login(server), key_file=file))
        try:
            made.connect()
        finally:
            made.close()
    assert signed and b"ssh-rsa" not in signed


@contextmanager
def agent_with(keys: Sequence[asyncssh.SSHKey], folder: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """An SSH agent of this test alone, holding these keys; it ends with its block."""
    with tempfile.TemporaryDirectory() as short:  # a socket's path has a short limit
        socket_file = f"{short}/agent"
        agent = subprocess.Popen(["ssh-agent", "-D", "-a", socket_file], stdout=subprocess.DEVNULL)
        try:
            until = time.monotonic() + 5
            while not Path(socket_file).exists() and time.monotonic() < until:
                time.sleep(0.01)
            monkeypatch.setenv("SSH_AUTH_SOCK", socket_file)
            for number, key in enumerate(keys):
                file = folder / f"agent-key-{number}"
                key.write_private_key(str(file))
                file.chmod(0o600)
                subprocess.run(["ssh-add", "-q", str(file)], check=True, capture_output=True)
                file.unlink()  # only the agent has it now
            yield
        finally:
            agent.terminate()
            agent.wait(5)


needs_an_agent = pytest.mark.skipif(shutil.which("ssh-agent") is None or sys.platform == "win32", reason="needs an SSH agent of its own")


@needs_an_agent
def test_an_rsa_key_in_the_agent_logs_in_on_a_server_that_knows_only_the_old_form(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = asyncssh.generate_private_key("ssh-rsa", key_size=2048)
    with agent_with([key], tmp_path, monkeypatch), ssh_server(root, old=True, lets_in=key) as server:
        trusted(server)
        made = SshConnection(login(server))
        try:
            made.connect()
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]
        finally:
            made.close()


@needs_an_agent
@pytest.mark.parametrize("old", [True, False])
def test_several_rsa_keys_the_server_does_not_know_still_leave_room_for_the_password(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: bool) -> None:
    """A server ends the login after a few refused tries, six on most. Four keys offered twice would never reach the password."""
    keys = [asyncssh.generate_private_key("ssh-rsa", key_size=2048) for _each in range(4)]
    with agent_with(keys, tmp_path, monkeypatch), ssh_server(root, old=old, lets_in=asyncssh.generate_private_key("ssh-ed25519")) as server:
        trusted(server)
        for made in opened(login(server)):
            assert [entry.name for entry in made.list_folder(".")] == ["note.txt"]


# --- review round 17: every failure names the thing that failed ----------


def test_a_file_this_connection_names_that_cannot_be_read_says_which_one(root: Path) -> None:
    """These fail inside the SSH library as "the server could not be reached", which sends the person to the host and the port — the
    two things that are right (OR-23, review round 17)."""
    with ssh_server(root) as server:
        trusted(server)
        for options, said in (
            (SshOptions(jump_host="127.0.0.1", jump_key_file="/no/such/key"), "the key file for the server this connection goes through"),
            (replace(SshOptions(certificate_file="/no/such/certificate"), server_command=""), "the certificate file of this connection"),
        ):
            connection = replace(login(server, options), key_file="/dev/null")  # a key file that is there, so only the other fails
            made = SshConnection(connection, PASSWORD)
            try:
                with pytest.raises(ConnectionFailed) as raised:
                    made.connect()
            finally:
                made.close()
            assert said in str(raised.value), options
            assert "check the host and the port" not in str(raised.value).casefold()


def test_a_certificate_with_no_key_file_says_there_is_nothing_for_it_to_sign(root: Path) -> None:
    """Left alone the SSH library simply ignores it, and the person believes their certificate is in use (review round 17)."""
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(certificate_file="/dev/null")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        assert "nothing for it to sign" in str(raised.value)


def test_an_address_no_card_of_this_computer_has_says_that_and_not_that_the_server_is_away(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(bind_address="192.0.2.254")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "could not go out from the address" in said and "192.0.2.254" in said
        assert "check the host and the port" not in said.casefold()


def test_a_proxy_command_that_carries_nothing_says_so_and_names_the_command(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(proxy_kind="command", proxy_command="/no/such/program %h %p")), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "proxy command of this connection did not carry" in said and "/no/such/program" in said


def test_a_jump_host_that_is_not_there_names_the_jump_host(root: Path) -> None:
    with ssh_server(root) as server:
        trusted(server)
        made = SshConnection(login(server, SshOptions(jump_host="127.0.0.1", jump_port=1, jump_user=USER)), PASSWORD, jump_password=PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
        said = str(raised.value)
        assert "the server this connection goes through" in said and "Jump host page" in said


def test_a_server_that_lets_the_login_in_but_starts_no_file_transfer_says_that(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The login got through, so neither the host and port nor the login are in question: the file transfer service is (D-111)."""

    async def refused(*_args: object, **_named: object) -> asyncssh.SFTPClient:
        raise asyncssh.ChannelOpenError(asyncssh.OPEN_ADMINISTRATIVELY_PROHIBITED, "subsystem request failed")

    with ssh_server(root) as server:
        trusted(server)
        monkeypatch.setattr(asyncssh.SSHClientConnection, "start_sftp_client", refused)
        made = SshConnection(login(server), PASSWORD)
        try:
            with pytest.raises(ConnectionFailed) as raised:
                made.connect()
        finally:
            made.close()
    assert str(raised.value) == ssh.SFTP_REFUSED_TEXT.format(said="subsystem request failed")
