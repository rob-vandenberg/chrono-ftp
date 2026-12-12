"""The FTP and server options of a connection: what the connection file keeps of them, the LIST reader, and what an FTP connection does
with them against a real FTP server on this computer (FL-01 to FL-07, D-118, D-119)."""

import calendar
import json
import os
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, cast

import pytest

from chrono_ftp.config import connections as store
from chrono_ftp.connections import ftplisting, trust
from chrono_ftp.connections.base import RemoteEntry
from chrono_ftp.connections.ftp import FtpConnection, _LoggedFtp
from chrono_ftp.core import serveroptions
from chrono_ftp.core.connection import FTP, SFTP, Connection
from chrono_ftp.core.errors import ConnectionFailed, ConnectionLost, NoTlsOffered, RemoteActionFailed
from chrono_ftp.core.serveroptions import STANDARD, ServerOptions
from chrono_ftp.engine import sizes
from chrono_ftp.transfers import filebyfile
from tests.fakeservers import PASSWORD, USER, ftp_server, self_signed_certificate

# --- Version ------------------------------------------------------------
__version__ = "test_server_options.py 1.0.73"

# --- Version history ----------------------------------------------------
# v1.0.73: Keepalive Off still checks every 30 seconds (Q150); MLSD links are resolved (Q151)
# v1.0.72: Initial: the standards of the file reader held to those of ServerOptions, the file, the LIST reader, encryption, LIST
#          instead of MLSD, the time difference, the keepalive and links to folders (FL-01 to FL-07)


def settings(port: int, options: ServerOptions = STANDARD) -> Connection:
    return Connection(name="T", host="127.0.0.1", port=port, user=USER, protocol=FTP, server=options)


# --- the file ----------------------------------------------------------------


def test_every_standard_of_the_file_reader_is_the_standard_of_the_option_itself() -> None:
    for name, (_choices, standard) in store._SERVER_CHOICES.items():
        assert standard == getattr(STANDARD, name), name
    for name, (_lowest, _highest, _spare, standard) in store._SERVER_NUMBERS.items():
        assert standard == getattr(STANDARD, name), name
    for name, standard in store._SERVER_MARKS.items():
        assert standard == getattr(STANDARD, name), name
    named = set(store._SERVER_TEXTS) | set(store._SERVER_CHOICES) | set(store._SERVER_NUMBERS) | set(store._SERVER_MARKS)
    assert named | {"login_commands"} == set(STANDARD.__dataclass_fields__)  # the list of commands is read on its own (FO-05)


def test_a_connection_without_options_of_its_own_writes_none_and_one_with_them_comes_back_as_it_was() -> None:
    plain = Connection(name="plain", host="h", protocol=FTP, port=21)
    own = Connection(name="own", host="h", protocol=FTP, port=990, server=replace(STANDARD, encryption=serveroptions.IMPLICIT_TLS, passive=False, time_automatic=False, time_minutes=-90, utf8=serveroptions.OFF, keepalive=serveroptions.KEEPALIVE_OFF))
    store.save([plain, own])
    written = json.loads(store.list_path().read_text(encoding="utf-8"))["connections"]
    assert "server" not in written[0]
    assert written[1]["server"] == {"encryption": "implicit", "passive": False, "keepalive": "off", "time_automatic": False, "time_minutes": -90, "utf8": "off"}
    assert store.load().connections == (plain, own)


@pytest.mark.parametrize("bad", [{"encryption": "maybe"}, {"time_minutes": 99999}, {"passive": "yes"}, {"active_port_lowest": 70000}, {"account": "x" * 300}, "server"])
def test_an_option_the_file_cant_hold_sets_the_file_aside_and_leaves_the_connection_out(bad: object) -> None:
    store.list_path().parent.mkdir(parents=True, exist_ok=True)
    store.list_path().write_text(json.dumps({"connections": [{"name": "a", "host": "h", "protocol": "ftp", "server": bad}]}), encoding="utf-8")
    loaded = store.load()
    assert loaded.connections == ()
    assert loaded.set_aside is not None


def test_the_encryption_chosen_is_kept_with_its_port() -> None:
    store.save([Connection(name="a", host="h", protocol=FTP, port=21)])
    kept = store.remember_encryption("a", serveroptions.IMPLICIT_TLS, 990)
    assert kept is not None and kept.port == 990 and kept.server.encryption == serveroptions.IMPLICIT_TLS
    assert store.load().connections == (kept,)
    assert store.remember_encryption("gone", serveroptions.NO_TLS, 21) is None


# --- the LIST reader ---------------------------------------------------------

NOW: float = float(calendar.timegm((2026, 12, 11, 12, 0, 0, 0, 0, 0)))  # 11 December 2026, noon UTC


def test_a_unix_line_gives_its_name_kind_size_rights_owner_and_time() -> None:
    entry = ftplisting.entry_of_line("-rw-r--r--   1 anna  staff     1234 Dec 10 09:30 a file.txt", NOW)
    assert entry is not None
    assert (entry.name, entry.is_folder, entry.size, entry.permissions, entry.owner, entry.group) == ("a file.txt", False, 1234, "rw-r--r--", "anna", "staff")
    assert entry.modified == float(calendar.timegm((2026, 12, 10, 9, 30, 0, 0, 0, 0)))


def test_a_date_without_a_year_that_would_lie_ahead_is_last_years() -> None:
    entry = ftplisting.entry_of_line("-rw-r--r-- 1 anna staff 5 Dec 30 23:00 late", NOW)
    assert entry is not None and entry.modified is not None and time.gmtime(entry.modified).tm_year == 2025


def test_a_link_line_gives_its_name_and_target_and_a_folder_line_a_folder() -> None:
    link = ftplisting.entry_of_line("lrwxrwxrwx 1 anna staff 7 Jan  2  2024 latest -> release", NOW)
    folder = ftplisting.entry_of_line("drwxr-xr-x 2 anna staff 4096 Jan  2  2024 photos", NOW)
    assert link is not None and link.is_link and link.name == "latest" and link.link_target == "release"
    assert folder is not None and folder.is_folder and folder.name == "photos"


def test_a_dos_line_is_read_too() -> None:
    folder = ftplisting.entry_of_line("12-10-26  09:30PM       <DIR>          Old stuff", NOW)
    file = ftplisting.entry_of_line("12-10-26  09:30AM                 1234 report.doc", NOW)
    assert folder is not None and folder.is_folder and folder.name == "Old stuff"
    assert file is not None and file.size == 1234 and file.modified is not None and time.gmtime(file.modified).tm_hour == 9


def test_a_line_that_cant_be_read_is_left_out_and_named_and_dot_folders_are_no_entries() -> None:
    entries, unread = ftplisting.read_listing(["total 12", "drwxr-xr-x 2 a b 4096 Jan  1  2024 .", "this is no listing", "-rw-r--r-- 1 a b 1 Jan  1  2024 ok", ""], NOW)
    assert [entry.name for entry in entries] == ["ok"]
    assert unread == ["this is no listing"]


# --- an FTP connection with its options ---------------------------------------


def test_explicit_tls_on_a_server_without_it_fails_and_never_sends_the_password(tmp_path: Path) -> None:
    heard: list[str] = []
    with ftp_server(tmp_path, trusted=True, command_heard=heard.append) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, encryption=serveroptions.EXPLICIT_TLS)), PASSWORD)
        with pytest.raises(ConnectionFailed) as failed:
            connection.connect()
    assert not isinstance(failed.value, NoTlsOffered)
    assert "AUTH" in heard and "PASS" not in heard


def test_none_connects_without_tls_and_without_asking(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path, trusted=False) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, encryption=serveroptions.NO_TLS)), PASSWORD)
        connection.connect()
        assert not connection.encrypted
        assert {entry.name for entry in connection.list_folder("/")} == {"a.txt"}
        connection.close()
    assert trust.lines_for(f"127.0.0.1:{port} ") == []  # the person's choice is the connection's, not a trusted server


def test_a_server_without_tls_for_a_connection_whose_encryption_is_not_chosen_asks(tmp_path: Path) -> None:
    with ftp_server(tmp_path, trusted=False) as port:
        with pytest.raises(NoTlsOffered):
            FtpConnection(settings(port), PASSWORD).connect()


@pytest.mark.parametrize("mlsd", [serveroptions.AUTO, serveroptions.OFF])
def test_a_server_without_mlsd_or_a_connection_that_leaves_it_is_listed_with_list(tmp_path: Path, mlsd: str) -> None:
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "folder").mkdir()
    heard: list[str] = []
    without = ("MLSD", "MLST") if mlsd == serveroptions.AUTO else ()
    with ftp_server(tmp_path, without=without, command_heard=heard.append) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, mlsd=mlsd)), PASSWORD)
        connection.connect()
        found = {entry.name: entry for entry in connection.list_folder("/")}
        connection.close()
    assert set(found) == {"a.txt", "folder"}
    assert found["folder"].is_folder and found["a.txt"].size == 5
    assert "LIST" in heard and "MLSD" not in heard


def test_a_time_difference_of_ones_own_is_added_to_the_times_shown_and_taken_off_a_time_set(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        plain = FtpConnection(settings(port), PASSWORD)
        plain.connect()
        before = {entry.name: entry for entry in plain.list_folder("/")}["a.txt"].modified
        plain.close()
        shifted = FtpConnection(settings(port, replace(STANDARD, time_automatic=False, time_minutes=120)), PASSWORD)
        shifted.connect()
        after = {entry.name: entry for entry in shifted.list_folder("/")}["a.txt"].modified
        shifted.set_time("/a.txt", 1_700_000_000.0 + 7200.0)
        shifted.close()
    assert before is not None and after == before + 7200.0
    assert int(file.stat().st_mtime) == 1_700_000_000


def test_an_ftp_keepalive_says_nothing_before_it_is_due_and_off_only_checks_every_30_seconds(tmp_path: Path) -> None:
    noops: list[bool] = []
    with ftp_server(tmp_path, noop_heard=lambda: noops.append(True)) as port:
        off = FtpConnection(settings(port, replace(STANDARD, keepalive=serveroptions.KEEPALIVE_OFF, keepalive_seconds=5)), PASSWORD)
        off.connect()
        assert isinstance(off._ftp, _LoggedFtp)
        off._ftp.last_said = time.monotonic() - 10
        off.keep_alive()  # off: no keepalive after its 5 seconds, only the check after 30 (Q150)
        assert noops == []
        off._ftp.last_said = time.monotonic() - 31
        off.keep_alive()
        off.close()
        assert noops == [True]
        noops.clear()
        due = FtpConnection(settings(port, replace(STANDARD, keepalive_seconds=60)), PASSWORD)
        due.connect()
        due.keep_alive()  # it just logged in: not due yet
        assert noops == []
        assert isinstance(due._ftp, _LoggedFtp)
        due._ftp.last_said = time.monotonic() - 61
        due.keep_alive()
        due.close()
        assert noops == [True]


def test_the_keepalive_a_connection_uses_is_its_protocols_standard_unless_it_has_its_own() -> None:
    assert serveroptions.keepalive_of(STANDARD, True) == serveroptions.FTP_KEEPALIVE
    assert serveroptions.keepalive_of(STANDARD, False) == serveroptions.SSH_KEEPALIVE
    assert serveroptions.keepalive_of(replace(STANDARD, keepalive=serveroptions.KEEPALIVE_LISTING), False) == serveroptions.SSH_KEEPALIVE  # SSH has none such
    assert serveroptions.keepalive_of(replace(STANDARD, keepalive=serveroptions.KEEPALIVE_OFF, keepalive_seconds=90), True) == (serveroptions.KEEPALIVE_OFF, 90)


def test_links_to_folders_are_walked_for_a_size_only_where_the_connection_follows_them() -> None:
    link = RemoteEntry("latest", True, is_link=True)
    assert not sizes.walked(link)
    assert sizes.walked(link, True)
    assert "find -L " in sizes.count_command(["/a"], True)
    assert "find -L " not in sizes.count_command(["/a"])


def test_an_ssh_connection_keeps_the_ftp_options_but_uses_only_its_own() -> None:
    connection = Connection(name="s", host="h", protocol=SFTP, server=replace(STANDARD, utf8=serveroptions.OFF))
    store.save([connection])
    assert store.load().connections == (connection,)


def test_a_client_certificate_whose_key_needs_a_passphrase_is_refused_calmly_and_never_asked_on_a_terminal(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import serialization

    plain = self_signed_certificate(tmp_path).read_bytes()
    key = serialization.load_pem_private_key(plain.split(b"-----BEGIN CERTIFICATE-----")[0], password=None)
    locked = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(b"secret"))
    path = tmp_path / "locked.pem"
    path.write_bytes(locked + b"-----BEGIN CERTIFICATE-----" + plain.split(b"-----BEGIN CERTIFICATE-----")[1])
    connection = FtpConnection(settings(21, replace(STANDARD, client_certificate=str(path))), PASSWORD)
    with pytest.raises(ConnectionFailed, match="passphrase"):
        connection._context()


def test_a_first_folder_without_a_file_to_compare_leaves_the_time_difference_to_be_found_in_the_next(tmp_path: Path) -> None:
    (tmp_path / "only folders").mkdir()
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "a.txt").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path, without=("MLSD", "MLST")) as port:
        connection = FtpConnection(settings(port), PASSWORD)
        connection.connect()
        connection.list_folder("/only folders")
        assert connection._list_difference is None
        connection.list_folder("/files")
        assert connection._list_difference is not None
        connection.close()


def test_a_lowest_tls_version_above_the_highest_is_said_as_it_is() -> None:
    connection = FtpConnection(settings(21, replace(STANDARD, tls_lowest="1.3", tls_highest="1.2")), PASSWORD)
    with pytest.raises(ConnectionFailed, match="lowest"):
        connection._context()


def test_a_file_changed_just_now_keeps_this_years_date_whatever_the_time_difference(tmp_path: Path) -> None:
    """A server whose clock runs a day ahead lists a file changed just now a day ahead of this computer's clock: that is this year."""
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    ahead = time.time() + 20 * 3600
    os.utime(file, (ahead, ahead))
    with ftp_server(tmp_path) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, mlsd=serveroptions.OFF, time_automatic=False, time_minutes=-serveroptions.MOST_MINUTES)), PASSWORD)
        connection.connect()
        found = {entry.name: entry for entry in connection.list_folder("/")}["a.txt"]
        connection.close()
    assert found.modified is not None and abs(found.modified + serveroptions.MOST_MINUTES * 60 - ahead) < 3 * 86400


def test_active_mode_with_no_free_port_in_its_range_says_so(tmp_path: Path) -> None:
    import socket

    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    port_taken = taken.getsockname()[1]
    try:
        with ftp_server(tmp_path) as port:
            connection = FtpConnection(settings(port, replace(STANDARD, passive=False, active_port_lowest=port_taken, active_port_highest=port_taken)), PASSWORD)
            connection.connect()
            with pytest.raises(RemoteActionFailed, match="ports"):
                connection.list_folder("/")
            connection.close()
    finally:
        taken.close()


@pytest.mark.parametrize(("folder", "target", "loops"), [("/a/b", ".", True), ("/a/b", "..", True), ("/a/b", "/a", True), ("/a/b", "/", True), ("/a/b", "c", False), ("/a/b", "../c", False), ("/a/b", "/other", False)])
def test_a_link_to_the_folder_it_is_in_or_one_above_is_never_walked_into(folder: str, target: str, loops: bool) -> None:
    assert filebyfile.leads_above(folder, target) is loops


@pytest.mark.posix_rights
def test_ftp_tells_where_a_link_to_a_folder_leads(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    with ftp_server(tmp_path) as port:
        connection = FtpConnection(settings(port), PASSWORD)
        connection.connect()
        assert connection.resolved("/link") in ("/real", "/link")  # a server gives the real path or the path as typed
        assert connection.resolved("/nothing here") is None
        connection.close()


def test_a_port_range_upside_down_is_said_as_it_is(tmp_path: Path) -> None:
    with ftp_server(tmp_path) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, passive=False, active_port_lowest=60001, active_port_highest=60000)), PASSWORD)
        connection.connect()
        with pytest.raises(RemoteActionFailed, match="no range"):
            connection.list_folder("/")
        connection.close()


def test_an_empty_first_folder_leaves_list_a_to_the_next_folder(tmp_path: Path) -> None:
    """An empty folder gives nothing with -a and nothing without: that says nothing about -a, so hidden files still show later (FL-02)."""
    (tmp_path / "empty").mkdir()
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / ".hidden").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path, without=("MLSD", "MLST"), takes_list_all=True) as port:
        connection = FtpConnection(settings(port), PASSWORD)
        connection.connect()
        assert connection.list_folder("/empty") == []
        connection.list_folder("/full")
        assert connection._list_all == serveroptions.ON
        connection.close()


def test_active_mode_on_one_port_sends_one_file_after_another(tmp_path: Path) -> None:
    """After an upload this computer closes the data connection first, and its port waits a while: the next transfer takes it all the same."""
    import socket

    finder = socket.socket()
    finder.bind(("127.0.0.1", 0))
    free = finder.getsockname()[1]
    finder.close()
    source = tmp_path / "a.txt"
    source.write_text("x" * 1000, encoding="utf-8")
    served = tmp_path / "served"
    served.mkdir()
    with ftp_server(served) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, passive=False, active_port_lowest=free, active_port_highest=free)), PASSWORD)
        connection.connect()
        for name in ("one.txt", "two.txt", "three.txt"):
            connection.upload(str(source), f"/{name}", lambda _done: None)
        connection.close()
    assert sorted(path.name for path in served.iterdir()) == ["one.txt", "three.txt", "two.txt"]


class _Linked:
    """A server where /jobs/a/x leads to /jobs/b and /jobs/b/y back to /jobs/a: two folders that link to each other."""

    real: ClassVar[dict[str, str]] = {"/jobs": "/jobs", "/jobs/a": "/jobs/a", "/jobs/a/x": "/jobs/b", "/jobs/a/x/y": "/jobs/a", "/jobs/b": "/jobs/b"}

    def follows_folder_links(self) -> bool:
        return True

    def resolved(self, path: str) -> str | None:
        return self.real.get(path)


@pytest.mark.parametrize(("path", "follows"), [("/jobs/a/x", True), ("/jobs/a/x/y", False)])
def test_two_folders_that_link_to_each_other_are_walked_once(path: str, follows: bool) -> None:
    way = SimpleNamespace(job=SimpleNamespace(upload=False, remote_path="/jobs/a"), connection=_Linked())
    assert filebyfile.FileWay._may_follow(cast(filebyfile.FileWay, way), path) is follows


def test_with_keepalive_off_an_idle_ftp_connection_that_dropped_is_found_gone(tmp_path: Path) -> None:
    """Off sends no keepalive, yet the check every 30 seconds still finds a connection the server closed, so the tab turns grey (Q150)."""
    with ftp_server(tmp_path, drops_at_noop=True) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, keepalive=serveroptions.KEEPALIVE_OFF)), PASSWORD)
        connection.connect()
        assert isinstance(connection._ftp, _LoggedFtp)
        connection._ftp.last_said = time.monotonic() - 31
        with pytest.raises(ConnectionLost):
            connection.keep_alive()
        connection.close()


@pytest.mark.posix_rights
@pytest.mark.parametrize("resolve", [True, False])
def test_mlsd_shows_a_link_to_a_folder_as_a_folder_where_links_are_resolved(tmp_path: Path, resolve: bool) -> None:
    """MLSD tells that a name is a link, never where it leads: the connection finds out, as it does for LIST (FL-07, Q151)."""
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to("real")
    with ftp_server(tmp_path, links_as_links=True) as port:
        connection = FtpConnection(settings(port, replace(STANDARD, resolve_links=resolve)), PASSWORD)
        connection.connect()
        link = {entry.name: entry for entry in connection.list_folder("/")}["link"]
        connection.close()
    assert link.is_link and link.is_folder is resolve
