"""Find Files on every connection (FN-01), the editors per file type (FN-03) and what editing needs outside the window (FN-02): the
find record, the walk of the listings, find on the server as it comes and its stop, the editors and their command lines, the programs
of the desktop, and the copy's folder."""

import asyncio
import os
import sys
import threading
import time
from dataclasses import replace
from collections.abc import Callable
from pathlib import Path

import asyncssh
import pytest

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.connections.base import FIND_PRINTF
from chrono_ftp.connections.ftp import FtpConnection
from chrono_ftp.core import editors, masks, serveroptions
from chrono_ftp.core.connection import FTP, Connection
from chrono_ftp.core.editors import SYSTEM_DEFAULT, Editor
from chrono_ftp.engine import desktopapps, editing, finding
from chrono_ftp.engine.finding import Found
from tests.fakeservers import PASSWORD, PROBE_ANSWER, USER, ftp_server, ssh_server
from tests.test_server_actions import connected_ssh

# --- Version ------------------------------------------------------------
__version__ = "test_finding.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial (FN-01, FN-02, FN-03)


def ftp(port: int, follow: bool = False) -> FtpConnection:
    options = replace(serveroptions.STANDARD, follow_folder_links=follow)
    connection = FtpConnection(Connection(name="F", host="127.0.0.1", port=port, user=USER, protocol=FTP, server=options), PASSWORD)
    connection.connect()
    return connection


def everything(connection: object, folder: str, mask: str = "*") -> list[Found]:
    found: list[Found] = []
    assert finding.search(connection, folder, masks.parse(mask), lambda: True, found.extend)  # type: ignore[arg-type]
    return found


# --- the record of find ---------------------------------------------------------


def test_a_record_of_find_gives_its_folder_name_kind_size_and_time() -> None:
    found = finding.found_of("f\tf\t1234\t1700000000.5\t/srv/www/index.html", "/srv")
    assert found is not None and found.folder == "/srv/www" and found.path == "/srv/www/index.html"
    assert found.entry.name == "index.html" and not found.entry.is_folder and found.entry.size == 1234 and found.entry.modified == 1700000000.5
    link = finding.found_of("l\td\t7\t1.0\t/srv/current", "/srv")
    assert link is not None and link.entry.is_link and link.entry.is_folder and link.entry.size == 0


@pytest.mark.parametrize("record", ["", "f\tf\t12", "f\tf\tbig\t1.0\t/a/b", "f\tf\t1\t1.0\t/a/..", "f\tf\t1\t1.0\t/a/back\\slash"])
def test_a_record_that_cant_be_read_or_names_no_safe_file_is_left_out(record: str) -> None:
    assert finding.found_of(record, "/a") is None


def test_a_folder_that_starts_with_a_hyphen_comes_back_without_the_dot_slash_find_needed() -> None:
    found = finding.found_of("f\tf\t1\t1.0\t./-x/a.txt", "-x")
    assert found is not None and found.folder == "-x"


# --- the walk of the listings, as on FTP ------------------------------------------


def test_ftp_finds_by_walking_with_sizes_and_dates_in_the_mask(tmp_path: Path) -> None:
    (tmp_path / "deep" / "deeper").mkdir(parents=True)
    (tmp_path / "a.txt").write_text("x" * 10, encoding="utf-8")
    (tmp_path / "deep" / "b.txt").write_text("x" * 5000, encoding="utf-8")
    (tmp_path / "deep" / "deeper" / "c.log").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        connection = ftp(port)
        names = {found.path for found in everything(connection, "/", "*.txt")}
        large = {found.path for found in everything(connection, "/", "*.txt >1K")}
        folders = {found.path for found in everything(connection, "/", "deep*/")}
        connection.close()
    assert names == {"/a.txt", "/deep/b.txt"} and large == {"/deep/b.txt"} and folders == {"/deep", "/deep/deeper"}


@pytest.mark.posix_rights
def test_a_folder_that_cant_be_read_is_passed_by_and_the_rest_is_found(tmp_path: Path) -> None:
    (tmp_path / "closed").mkdir()
    (tmp_path / "closed" / "hidden.txt").write_text("x", encoding="utf-8")
    (tmp_path / "open.txt").write_text("x", encoding="utf-8")
    (tmp_path / "closed").chmod(0)
    try:
        with ftp_server(tmp_path) as port:
            connection = ftp(port)
            found = {found.path for found in everything(connection, "/", "*.txt")}
            connection.close()
    finally:
        (tmp_path / "closed").chmod(0o755)
    assert found == {"/open.txt"}


@pytest.mark.posix_rights
@pytest.mark.parametrize("follow", [False, True])
def test_a_link_back_up_is_walked_at_most_once_and_only_where_links_are_followed(tmp_path: Path, follow: bool) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "inside.txt").write_text("x", encoding="utf-8")
    (tmp_path / "real" / "up").symlink_to("..")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "far.txt").write_text("x", encoding="utf-8")
    (tmp_path / "real" / "there").symlink_to("../other")
    with ftp_server(tmp_path, links_as_links=True) as port:
        connection = ftp(port, follow)
        found = sorted(found.path for found in everything(connection, "/real", "*.txt"))
        connection.close()
    assert found == (["/real/inside.txt", "/real/there/far.txt"] if follow else ["/real/inside.txt"])


def test_a_stop_ends_the_walk_before_the_next_folder(tmp_path: Path) -> None:
    for number in range(5):
        (tmp_path / f"f{number}").mkdir()
        (tmp_path / f"f{number}" / "a.txt").write_text("x", encoding="utf-8")
    batches: list[list[Found]] = []
    with ftp_server(tmp_path) as port:
        connection = ftp(port)
        complete = finding.search(connection, "/", masks.parse("*.txt"), lambda: not batches, batches.append)
        connection.close()
    assert not complete and len(batches) == 1


# --- find on the server, as it comes ----------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="the fake server's shell runs on this computer: find is there on Linux only")
def test_ssh_finds_with_find_on_the_server(tmp_path: Path) -> None:
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "big.bin").write_bytes(b"x" * 3000)
    (tmp_path / "small.bin").write_bytes(b"x")
    with ssh_server(tmp_path) as server:
        connection = connected_ssh(server.port)
        try:
            assert connection.capabilities.has(FIND_PRINTF)
            found = everything(connection, str(tmp_path), "*.bin >2K")  # the shell of this fake server works on real paths
        finally:
            connection.close()
    assert [(item.path, item.entry.size) for item in found] == [(str(tmp_path / "deep" / "big.bin"), 3000)]


class StreamingFind:
    """A server whose find gives one record, waits until the first was seen (or 5 seconds), then gives the second; nothing runs here."""

    def __init__(self, hold_seconds: float = 5.0) -> None:
        self.seen = threading.Event()
        self.hold_seconds = hold_seconds

    async def __call__(self, process: asyncssh.SSHServerProcess[str]) -> None:
        command = process.command or ""
        if command.startswith("echo chrono-ftp-probe"):
            process.stdout.write(PROBE_ANSWER + "tool:find\ntool:find-printf\n")
            process.exit(0)
            return
        process.stdout.write("chrono-ftp-pid:4242 \n")
        process.stdout.write("f\tf\t1\t1.0\t/srv/one.txt\0")
        waited = 0.0
        while not self.seen.is_set() and waited < self.hold_seconds:
            await asyncio.sleep(0.05)
            waited += 0.05
        process.stdout.write("f\tf\t2\t1.0\t/srv/two.txt\0")
        process.exit(0)


def test_what_find_found_arrives_before_find_ends(tmp_path: Path) -> None:
    server_find = StreamingFind()
    arrived: list[str] = []

    def report(batch: list[Found]) -> None:
        arrived.extend(found.path for found in batch)
        server_find.seen.set()

    with ssh_server(tmp_path, commands=server_find) as server:
        connection = connected_ssh(server.port)
        try:
            started = time.monotonic()
            assert finding.search(connection, "/srv", masks.parse("*"), lambda: True, report)
            took = time.monotonic() - started
        finally:
            connection.close()
    assert arrived == ["/srv/one.txt", "/srv/two.txt"] and took < 4.0  # the second came because the first was seen, never by waiting


def test_a_stop_ends_find_on_the_server_at_once(tmp_path: Path) -> None:
    server_find = StreamingFind(hold_seconds=15.0)
    arrived: list[str] = []
    with ssh_server(tmp_path, commands=server_find) as server:
        connection = connected_ssh(server.port)
        try:
            started = time.monotonic()
            complete = finding.search(connection, "/srv", masks.parse("*"), lambda: not arrived, lambda batch: arrived.extend(found.path for found in batch))
            took = time.monotonic() - started
        finally:
            connection.close()
    assert not complete and arrived == ["/srv/one.txt"] and took < 4.0


@pytest.mark.skipif(sys.platform == "win32", reason="GNU find of this computer")
def test_a_link_to_a_folder_stays_a_link_where_find_follows_links(tmp_path: Path) -> None:
    import subprocess

    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "a.txt").write_text("x", encoding="utf-8")
    (tmp_path / "link").symlink_to("real")
    output = subprocess.run(["sh", "-c", finding.find_command(str(tmp_path), True)], capture_output=True, text=True, check=True).stdout
    found = {item.path: item.entry for record in output.split(finding.RECORD_END) if record and (item := finding.found_of(record, str(tmp_path)))}
    link = found[str(tmp_path / "link")]
    assert link.is_link and link.is_folder  # deleting it deletes the link, never what is in the folder it leads to
    assert not found[str(tmp_path / "real")].is_link and str(tmp_path / "link" / "a.txt") in found


class ManyFound:
    """A server whose find gives count files at once."""

    def __init__(self, count: int) -> None:
        self.count = count

    def follows_folder_links(self) -> bool:
        return False

    def server_time(self, moment: float | None) -> float | None:
        return moment

    def run_streamed(self, command: str, keep_going: object, each: Callable[[str], None], separator: str = "\n") -> bool:
        for number in range(self.count):
            each(f"f\tf\t1\t1.0\t/srv/{number}.txt")
        return True


def test_a_large_result_comes_in_batches_never_one_by_one() -> None:
    batches: list[list[Found]] = []
    assert finding._by_find(ManyFound(1200), "/srv", masks.parse("*"), lambda: True, batches.append)  # type: ignore[arg-type]
    assert sum(len(batch) for batch in batches) == 1200 and all(len(batch) <= finding.BATCH_SIZE for batch in batches) and len(batches) <= 12


# --- the editors per file type -----------------------------------------------------


def test_the_first_editor_whose_mask_fits_opens_the_file_and_the_system_opens_the_rest() -> None:
    chosen = (Editor("*.md", "ghostwriter"), Editor("*.md; *.txt", "kate"))
    assert editors.command_for(chosen, "README.MD") == "ghostwriter"
    assert editors.command_for(chosen, "notes.txt") == "kate"
    assert editors.command_for(chosen, "photo.jpg") == SYSTEM_DEFAULT


def test_chrono_ftp_ships_text_and_images_both_with_the_systems_default_program() -> None:
    assert [editor.command for editor in editors.STANDARD_EDITORS] == [SYSTEM_DEFAULT, SYSTEM_DEFAULT]
    assert editors.editor_for(editors.STANDARD_EDITORS, "index.html") == editors.STANDARD_EDITORS[0]
    assert editors.editor_for(editors.STANDARD_EDITORS, "logo.PNG") == editors.STANDARD_EDITORS[1]


@pytest.mark.skipif(sys.platform == "win32", reason="the command lines of Linux")
@pytest.mark.parametrize(("command", "words"), [
    ("kate", ["kate", "/tmp/a b.txt"]),
    ("code --wait %f", ["code", "--wait", "/tmp/a b.txt"]),
    ("'/opt/My Editor/editor' --file=%f", ["/opt/My Editor/editor", "--file=/tmp/a b.txt"]),
    ("vim 'unclosed", None),
    ("", None),
])
def test_the_file_is_one_word_where_percent_f_stands_or_at_the_end(command: str, words: list[str] | None) -> None:
    assert editors.arguments(command, "/tmp/a b.txt") == words


def test_settings_keep_the_editors_in_their_order_and_leave_a_damaged_one_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert saved_settings.Settings().editors == editors.STANDARD_EDITORS
    loaded = saved_settings._editors([{"mask": "*.md", "command": "kate"}, {"mask": ">", "command": ""}, {"mask": "*.x", "command": "vim 'open"}, "nonsense", {"mask": "*.txt"}])
    assert loaded == (Editor("*.md", "kate"), Editor("*.txt", SYSTEM_DEFAULT))
    assert saved_settings._editors([]) == ()  # a list the person emptied stays empty


# --- the programs of the desktop --------------------------------------------------


def desktop_file(folder: Path, name: str, text: str) -> None:
    (folder / "applications").mkdir(parents=True, exist_ok=True)
    (folder / "applications" / name).write_text(text, encoding="utf-8")


def test_the_desktop_names_the_programs_for_a_type_and_for_the_types_it_is_a_kind_of(tmp_path: Path) -> None:
    mine, system = tmp_path / "mine", tmp_path / "system"
    desktop_file(mine, "kate.desktop", "[Desktop Entry]\nType=Application\nName=Kate\nExec=kate -b %U\nMimeType=text/plain;\n")
    desktop_file(system, "kate.desktop", "[Desktop Entry]\nType=Application\nName=Old Kate\nExec=oldkate %f\nMimeType=text/plain;\n")
    desktop_file(system, "gimp.desktop", "[Desktop Entry]\nType=Application\nName=GIMP\nExec=gimp %F\nMimeType=image/png;\n")
    desktop_file(system, "hidden.desktop", "[Desktop Entry]\nType=Application\nName=Hidden\nExec=hidden %f\nNoDisplay=true\nMimeType=text/plain;\n")
    desktop_file(system, "broken.desktop", "this is no desktop file")
    programs = desktopapps.programs_for(["text/x-python", "text/plain"], [str(mine), str(system)])
    assert programs == [desktopapps.Program("Kate", "kate -b %f")]


@pytest.mark.parametrize(("exec_line", "command"), [("gedit %U", "gedit %f"), ("app --icon %i %c %k", "app --icon"), ("viewer %f %F", "viewer %f"), ("echo 100%%", "echo 100%")])
def test_the_codes_of_an_exec_line_become_one_file(exec_line: str, command: str) -> None:
    assert desktopapps.command_of(exec_line) == command


# --- the copy's folder and the program --------------------------------------------


def test_the_copy_lives_in_folders_that_mirror_the_server_path() -> None:
    temporary, copy = editing.mirrored_copy("web.example.com", "/var/www/../html", "index.html")
    try:
        assert copy == os.path.join(temporary, "web.example.com", "var", "www", "html", "index.html")
        assert os.path.isdir(os.path.dirname(copy))
    finally:
        import shutil

        shutil.rmtree(temporary)


def test_a_copy_whose_mirrored_path_windows_would_not_take_goes_straight_into_its_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(editing, "LONGEST_WINDOWS_PATH", 40)
    monkeypatch.setattr(editing.os, "name", "nt")
    temporary, copy = editing.mirrored_copy("host", "/" + "/".join(["deep"] * 30), "a.txt")
    try:
        assert copy == os.path.join(temporary, "a.txt")
    finally:
        import shutil

        shutil.rmtree(temporary)


def test_a_program_is_started_with_the_file_and_its_end_is_seen(tmp_path: Path) -> None:
    target = tmp_path / "it got.txt"
    script = tmp_path / "editor.py"
    script.write_text("import sys\nopen(sys.argv[2], 'w').write(sys.argv[1])\n", encoding="utf-8")
    command = f'"{sys.executable}" "{script}" %f "{target}"'
    process = editing.start_program(command, str(tmp_path / "the file.txt"))
    assert process is not None
    assert process.wait(timeout=15) == 0
    assert target.read_text(encoding="utf-8") == str(tmp_path / "the file.txt")


def test_a_program_that_is_not_there_is_not_started(tmp_path: Path) -> None:
    assert editing.start_program(str(tmp_path / "no-such-editor"), "a.txt") is None
