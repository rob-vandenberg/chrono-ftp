"""Block FO without a screen: the custom commands and their patterns, the commands after login, the recycle folder on the server, and
what keeping a remote folder up to date sends for a change."""

import json
import os
import sys
import shlex
from dataclasses import replace
from pathlib import Path

import pytest

from chrono_ftp.config import connections as store
from chrono_ftp.config import settings as saved_settings
from chrono_ftp.connections.base import recycled_name
from chrono_ftp.connections.ftp import FtpConnection
from chrono_ftp.connections.ssh import SshConnection
from chrono_ftp.core.connection import FTP, Connection
from chrono_ftp.core.customcommands import COPY, CustomCommand, command_lines, needs_names, problem, questions, quoted_for_here
from chrono_ftp.core.serveroptions import STANDARD
from chrono_ftp.engine import keeping
from chrono_ftp.engine.keeping import Change, Kind
from chrono_ftp.engine.terminal import console_command, console_line
from tests.fakeservers import PASSWORD, USER, ftp_server, ssh_server
from tests.test_connections import trusted_ssh

# --- Version ------------------------------------------------------------
__version__ = "test_shell_tools.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the patterns of a custom command, the commands after login, the recycle folder, and keeping a folder up to date (FO)


def ftp(port: int, recycle: str = "", login: tuple[str, ...] = ()) -> FtpConnection:
    connection = FtpConnection(Connection(name="T", host="127.0.0.1", port=port, user=USER, protocol=FTP, server=replace(STANDARD, recycle_folder=recycle, login_commands=login)), PASSWORD)
    connection.connect()
    return connection


# --- the patterns of a custom command (FO-04) ---------------------------------


def test_a_command_with_an_exclamation_mark_runs_once_for_each_name_and_every_name_is_one_quoted_word() -> None:
    lines = command_lines("wc -l !", ["a b.txt", "x;rm -rf ~"], "/w", "h", "u", [])
    assert lines == ["wc -l 'a b.txt'", "wc -l 'x;rm -rf ~'"]
    assert shlex.split(lines[1]) == ["wc", "-l", "x;rm -rf ~"]


def test_all_names_the_folder_the_host_and_the_user_go_in_once_and_quoted() -> None:
    lines = command_lines("tar czf !?Name?all.tgz! !& # !/ !@ !u !!", ["a", "b c"], "/my folder", "example.org", "rob", ["out.tgz"])
    assert lines == ["tar czf out.tgz a 'b c' # '/my folder' example.org rob !"]


def test_a_question_is_found_and_its_answer_used_and_an_open_one_is_a_problem() -> None:
    assert [(question.question, question.default) for question in questions("grep !?Look for?error! !")] == [("Look for", "error")]
    assert problem("grep !?Look for !") == "open question"
    assert problem("ls\nrm x") == "line break"
    assert problem("ls -l") == ""
    assert needs_names("ls !&") and not needs_names("df -h")


def test_a_name_on_windows_is_quoted_for_cmd() -> None:
    assert quoted_for_here("my file.txt", True) == '"my file.txt"'
    assert quoted_for_here("my file.txt", False) == "'my file.txt'"


def test_the_commands_are_kept_in_their_order_and_a_damaged_one_is_left_out(tmp_path: Path) -> None:
    commands = (CustomCommand("Count", "wc -l !", True, COPY), CustomCommand("Here", "ls !&", False))
    saved_settings.save(replace(saved_settings.Settings(), commands=commands, keep_most_folders=5))
    assert saved_settings.load().commands == commands
    assert saved_settings.load().keep_most_folders == 5
    path = saved_settings.config_folder() / saved_settings.FILE_NAME
    data = json.loads(path.read_text(encoding="utf-8"))
    data["commands"].insert(1, {"name": "Broken", "line": "x !?open", "on_server": True, "output": "show"})
    data["keep_most_folders"] = 0
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = saved_settings.load()
    assert loaded.commands == commands
    assert loaded.keep_most_folders == saved_settings.KEEP_MOST_FOLDERS


# --- the console (FO-02, FO-03) --------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_the_console_runs_in_its_folder_shows_errors_and_follows_a_cd(tmp_path: Path) -> None:
    (tmp_path / "inner").mkdir()
    with ssh_server(tmp_path) as server:
        connection = trusted_ssh(server)
        said: list[str] = []
        connection.run_streamed(console_command(str(tmp_path), "ls; cd inner; ls missing-file"), lambda: True, said.append)
        connection.close()
    shown = [console_line(line) for line in said]
    assert ("inner", None) in shown
    assert any("missing-file" in text for text, _folder in shown)  # the errors come among the output
    assert shown[-1][1] == str(tmp_path / "inner")


# --- the commands after login (FO-05) -------------------------------------------


def test_the_commands_after_login_go_to_an_ftp_server_and_one_that_fails_stops_nothing(tmp_path: Path) -> None:
    heard: list[str] = []
    with ftp_server(tmp_path, command_heard=heard.append) as port:
        connection = ftp(port, login=("SITE NONSENSE", "NOOP"))
        listed = connection.list_folder("/")
        connection.close()
    assert listed == []
    assert heard.index("SITE") < heard.index("NOOP")


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_the_commands_after_login_run_in_the_shell_of_an_ssh_server(tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    with ssh_server(tmp_path) as server:
        settings = Connection(name="T", host="127.0.0.1", port=server.port, user=USER, server=replace(STANDARD, login_commands=("false", f"touch {shlex.quote(str(marker))}")))
        trusted_ssh(server).close()
        connection = SshConnection(settings, PASSWORD)
        connection.connect()
        connection.close()
    assert marker.exists()


def test_the_commands_after_login_and_the_recycle_folder_are_kept_with_the_connection() -> None:
    connection = Connection(name="Kept", host="example.org", server=replace(STANDARD, login_commands=("SITE UMASK 022",), recycle_folder=".trash"))
    store.save([connection])
    assert store.load().connections[0].server == connection.server
    data = json.loads(store.list_path().read_text(encoding="utf-8"))
    data["connections"][0]["server"]["login_commands"] = ["ok", 5]
    store.list_path().write_text(json.dumps(data), encoding="utf-8")
    assert store.load().connections == ()  # a damaged list refuses the connection, as every damaged option does (OR-15)


# --- the recycle folder (FO-05) -------------------------------------------------


def test_a_name_taken_in_the_recycle_folder_gets_the_time() -> None:
    taken = {"a.txt", "a (2026-12-12 10-00-00).txt"}
    moment = 1781258400.0  # any moment; only its stamp matters
    name = recycled_name("a.txt", lambda candidate: candidate in taken, moment)
    assert name.startswith("a (") and name.endswith(").txt") and name not in taken
    assert recycled_name("b.txt", lambda candidate: candidate in taken, moment) == "b.txt"
    assert recycled_name("README", lambda _candidate: _candidate == "README", moment).startswith("README (")


def test_a_delete_moves_to_the_recycle_folder_which_is_made_and_a_delete_in_it_is_real(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one", encoding="utf-8")
    (tmp_path / "folder").mkdir()
    (tmp_path / "folder" / "a.txt").write_text("two", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        connection = ftp(port, recycle="/old/trash")
        assert connection.recycle("/a.txt")
        assert connection.recycle("/folder/a.txt")
        assert connection.recycle("/folder")
        kept = sorted(entry.name for entry in connection.list_folder("/old/trash"))
        assert not connection.recycle("/old/trash/folder")  # in it: the caller deletes for real
        connection.close()
    assert len(kept) == 3 and "a.txt" in kept and "folder" in kept
    assert sorted(path.read_text(encoding="utf-8") for path in (tmp_path / "old" / "trash").glob("a*.txt")) == ["one", "two"]
    assert not (tmp_path / "a.txt").exists()


def test_a_file_an_upload_replaces_goes_to_the_recycle_folder(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("old", encoding="utf-8")
    (tmp_path / "a.txt.new").write_text("new", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        connection = ftp(port, recycle="trash")
        old = connection.details("/a.txt")
        assert old is not None
        connection.swap_in("/a.txt.new", "/a.txt", old)
        connection.close()
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "new"
    assert (tmp_path / "trash" / "a.txt").read_text(encoding="utf-8") == "old"


def test_a_folder_holding_the_recycle_folder_is_never_deleted_for_it(tmp_path: Path) -> None:
    (tmp_path / "site" / "trash").mkdir(parents=True)
    with ftp_server(tmp_path) as port:
        connection = ftp(port, recycle="/site/trash")
        with pytest.raises(Exception, match="recycle folder"):
            connection.recycle("/site")
        connection.close()
    assert (tmp_path / "site" / "trash").is_dir()


def test_an_upload_with_a_recycle_folder_goes_file_by_file() -> None:
    from chrono_ftp.transfers import rsyncway
    from chrono_ftp.transfers.job import Job

    connection = Connection(name="T", host="h", server=replace(STANDARD, recycle_folder="trash"))
    remote = SshConnection(connection, "")
    remote.capabilities = replace(remote.capabilities, tools=frozenset({"rsync"}))
    try:
        assert not rsyncway.rsync_possible(Job(remote, connection, "/here", "/there", True, "x"))
    finally:
        remote.close()


# --- keeping a remote folder up to date (FO-06) ---------------------------------


def test_new_changed_and_gone_names_give_uploads_and_deletes(tmp_path: Path) -> None:
    before = {"same.txt": keeping.Seen(False, 1, 1), "changed.txt": keeping.Seen(False, 1, 1), "gone.txt": keeping.Seen(False, 1, 1), "was a file": keeping.Seen(False, 1, 1)}
    now = {"same.txt": keeping.Seen(False, 1, 1), "changed.txt": keeping.Seen(False, 2, 2), "new": keeping.Seen(True), "was a file": keeping.Seen(True)}
    found = keeping.changes(str(tmp_path), "/www", str(tmp_path / "sub"), before, now)
    assert found == [
        Change(Kind.DELETE, str(tmp_path / "sub" / "gone.txt"), "/www/sub/gone.txt", False),
        Change(Kind.UPLOAD, str(tmp_path / "sub" / "changed.txt"), "/www/sub/changed.txt", False),
        Change(Kind.UPLOAD, str(tmp_path / "sub" / "new"), "/www/sub/new", True),
        Change(Kind.DELETE, str(tmp_path / "sub" / "was a file"), "/www/sub/was a file", False),
        Change(Kind.UPLOAD, str(tmp_path / "sub" / "was a file"), "/www/sub/was a file", True),
    ]


def test_a_tree_with_more_folders_than_allowed_is_refused(tmp_path: Path) -> None:
    for name in ("a", "b", os.path.join("b", "c")):
        (tmp_path / name).mkdir()
    assert len(keeping.look_at_tree(str(tmp_path), 4)) == 4
    with pytest.raises(keeping.TooManyFolders):
        keeping.look_at_tree(str(tmp_path), 3)


def test_a_link_to_a_folder_is_never_followed(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    assert set(keeping.look(str(tmp_path))) == {"real"}


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: a POSIX shell is there on Linux only")
def test_a_console_folder_that_is_gone_runs_nothing_and_tells_no_folder(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    with ssh_server(tmp_path) as server:
        connection = trusted_ssh(server)
        said: list[str] = []
        connection.run_streamed(console_command(str(tmp_path / "gone"), f"touch {shlex.quote(str(marker))}"), lambda: True, said.append)
        connection.close()
    assert not marker.exists()
    assert all(console_line(line)[1] is None for line in said)
    assert any("gone" in line for line in said)  # the shell's own words say why


def test_a_folder_that_can_not_be_read_tells_nothing(tmp_path: Path) -> None:
    assert keeping.look_if_readable(str(tmp_path / "gone")) is None
    assert keeping.look_if_readable(str(tmp_path)) == {}
