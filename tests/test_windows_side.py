"""What this computer itself can do, asked of the computer and never assumed: the file manager, the terminal, and a symbolic link on
this computer. What it cannot do is greyed out with its reason, never failed after the click (OR-7, OR-20, FW-04)."""

import builtins
import os
import tempfile
import threading
import time
from pathlib import Path

import pytest

from chrono_ftp.core import platforms
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.language import _
from chrono_ftp.engine import hold, localfiles, terminal
from chrono_ftp.transfers.filebyfile import durable
from tests import conftest

# --- Version ------------------------------------------------------------
__version__ = "test_windows_side.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: A text put together from texts is read with _, as the program reads it (D-115)
# v0.0.57: ssh runs under the hold, so a Windows window starts with the program itself (D-109)
# v0.0.56: The terminal of this computer, which on Windows is ssh in a console window of its own, with no shell of this computer in
#          between (D-108); a file is put on the disk the way this computer flushes one, a file nobody may write included (FW-11);
#          a test that takes too long is stopped where there is no alarm to fire
# v0.0.54: Initial: the file manager and the terminal of this computer, and whether it makes a symbolic link (FW-04)


def test_the_file_manager_is_the_one_this_computer_has() -> None:
    assert localfiles.FILE_MANAGER == ("explorer" if platforms.WINDOWS else "xdg-open")


def test_the_reason_the_file_manager_can_not_be_opened_names_what_is_missing() -> None:
    """The person reads which program this computer has not, so the greyed button says something they can act on (OR-22)."""
    from chrono_ftp.ui.windowproperties import NO_FILE_MANAGER_TEXT

    assert localfiles.FILE_MANAGER in _(NO_FILE_MANAGER_TEXT)


def test_the_reason_the_terminal_can_not_be_opened_names_the_program_that_is_missing() -> None:
    """Either computer can open a terminal, so what the person reads is which program this one has not: the one thing they can do
    something about (OR-22, OR-23)."""
    assert terminal.TERMINAL_PROGRAM in _(terminal.NO_TERMINAL_TEXT)
    assert terminal.TERMINAL_PROGRAM == ("ssh" if platforms.WINDOWS else "konsole")


def test_the_terminal_of_this_computer_runs_ssh_either_way() -> None:
    """Windows brings a terminal and the ssh of OpenSSH, so Chrono FTP starts ssh in a console window of its own; elsewhere konsole
    brings the window and ssh runs inside it. Both reach the same server, in the same folder (D-108)."""
    connection = Connection(name="T", host="host.example.com", user="anna", port=2022)
    arguments = terminal.terminal_arguments(connection, "/srv/my site")
    assert arguments[0] == (hold.hold_command()[0] if platforms.WINDOWS else "konsole")  # ssh under the hold (D-109)
    assert arguments[arguments.index("ssh"):].count("-p") == 1 and "2022" in arguments
    assert "anna@host.example.com" in arguments
    assert "'/srv/my site'" in arguments[-1]  # the folder is quoted for the server's own shell, which is a POSIX one


def test_no_shell_of_this_computer_stands_between_chrono_ftp_and_ssh_on_windows() -> None:
    """The command for the server holds spaces, quotes and a semicolon. A cmd or a Windows Terminal in between would read those as
    its own, and the person would land in the wrong folder or in a second tab; ssh is started directly, so nothing reads them twice."""
    arguments = terminal.terminal_arguments(Connection(name="T", host="host.example.com"), "/srv/a b")
    assert not any(part in ("cmd", "cmd.exe", "wt", "wt.exe", "powershell", "powershell.exe") for part in arguments)
    assert ";" in arguments[-1]  # the very thing such a shell would have split on


def test_whether_a_symbolic_link_can_be_made_is_asked_of_this_computer_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """A POSIX computer always makes one; Windows asks for a right not every person has, so it is tried, and the answer is kept for
    the run instead of trying again before every link."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    tries = 0
    real = os.symlink

    def counted(target: str, path: str, **rest: object) -> None:
        nonlocal tries
        tries += 1
        real(target, path)

    monkeypatch.setattr(os, "symlink", counted)
    assert localfiles.symbolic_links_available() is True
    assert localfiles.symbolic_links_available() is True
    assert tries == (1 if platforms.WINDOWS else 0)


def test_the_reason_no_symbolic_link_can_be_made_tells_the_person_what_still_works() -> None:
    """It reassures instead of alarming: a hard link this computer does make (OR-23)."""
    assert "hard link" in _(localfiles.NO_SYMBOLIC_LINKS_TEXT)


def test_a_computer_that_could_not_be_tried_is_never_told_it_lacks_the_right(monkeypatch: pytest.MonkeyPatch) -> None:
    """A disk with no room to try on is not a missing right, and the person must not be sent to Developer Mode over it (OR-22, OR-23)."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)

    def refuses(prefix: str | None = None, **rest: object) -> str:
        raise OSError(28, "There is not enough space on the disk")

    monkeypatch.setattr(localfiles.tempfile, "mkdtemp", refuses)
    assert localfiles.why_no_symbolic_link() == localfiles.NOT_TRIED
    for text in (localfiles.no_new_link_text(), localfiles.no_link_change_text()):
        assert "could not be tried" in text
        assert localfiles.HOW_TO_GET_SYMBOLIC_LINKS not in text  # nothing says they lack a right that was never tested


def test_a_computer_that_really_refuses_the_link_is_told_how_to_get_the_right(monkeypatch: pytest.MonkeyPatch) -> None:
    """That one was found out, so it is said, with what the person can do about it."""
    monkeypatch.setattr(localfiles, "_symbolic_links", False)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)
    assert localfiles.why_no_symbolic_link() == localfiles.REFUSED
    assert localfiles.no_new_link_text() == _(localfiles.NO_SYMBOLIC_LINKS_TEXT)
    assert localfiles.no_link_change_text() == _(localfiles.NO_LINK_CHANGE_TEXT)


def test_a_computer_that_makes_symbolic_links_has_no_reason_to_give(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(localfiles, "_symbolic_links", True)
    assert localfiles.why_no_symbolic_link() == ""


def test_a_folder_that_will_not_go_away_after_the_link_was_made_is_no_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """The link itself is the answer. A temporary folder that another program holds on to afterwards says nothing about the right, and
    telling the person they cannot make a symbolic link when they can would grey the action for the whole run (FW-04)."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)

    real_rmtree = localfiles.shutil.rmtree

    def refuses_after_clearing_up(path: str, ignore_errors: bool = False) -> None:
        real_rmtree(path, ignore_errors=True)  # the test leaves nothing behind of its own (AGENTS.md 4.4.4.3)
        raise OSError(32, "The process cannot access the file because it is being used by another process")

    monkeypatch.setattr(localfiles.shutil, "rmtree", refuses_after_clearing_up)
    assert localfiles.symbolic_links_available() is True


def test_a_disk_too_full_to_try_on_is_not_remembered_as_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing was tried, so nothing is known: the action is greyed for now, because nothing may fail after the click, but the question
    is asked again instead of greying it for the rest of the run (FW-04, OR-7)."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)
    full = True

    def sometimes_full(prefix: str | None = None, **rest: object) -> str:
        if full:
            raise OSError(28, "There is not enough space on the disk")
        return real_mkdtemp(prefix=prefix)

    real_mkdtemp = localfiles.tempfile.mkdtemp
    monkeypatch.setattr(localfiles.tempfile, "mkdtemp", sometimes_full)
    assert localfiles.symbolic_links_available() is False
    assert localfiles._symbolic_links is None  # nothing was learnt, so nothing is remembered
    full = False
    assert localfiles.symbolic_links_available() is True  # the disk has room again and the answer is the link itself


def test_a_file_that_can_not_be_written_to_try_with_is_not_remembered_either(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same where the folder was made but the file in it could not be written: still nothing was tried."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)

    def refuses(self: Path, data: str, encoding: str | None = None, **rest: object) -> int:
        raise OSError(28, "There is not enough space on the disk")

    monkeypatch.setattr(Path, "write_text", refuses)
    assert localfiles.symbolic_links_available() is False
    assert localfiles._symbolic_links is None


def test_a_computer_that_refuses_the_link_itself_is_not_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """That is an answer, so it is remembered: the person gets it back by starting the program again, which is also when Windows
    hands them the right."""
    monkeypatch.setattr(localfiles, "_symbolic_links", None)
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)
    tries = 0

    def refuses(target: object, path: object, **rest: object) -> None:
        nonlocal tries
        tries += 1
        raise OSError(1314, "A required privilege is not held by the client")

    monkeypatch.setattr(os, "symlink", refuses)
    assert localfiles.symbolic_links_available() is False
    assert localfiles.symbolic_links_available() is False
    assert tries == 1


def test_a_hard_link_can_only_point_at_a_file_that_is_there(tmp_path: Path) -> None:
    """What the window asks before it offers the action, so nothing fails after the click (OR-7, OR-20)."""
    (tmp_path / "a file.txt").write_text("x", encoding="utf-8")
    (tmp_path / "a folder").mkdir()
    assert localfiles.why_no_hard_link(str(tmp_path), "a file.txt") == ""
    assert localfiles.why_no_hard_link(str(tmp_path), "a folder") == localfiles.HARD_LINK_NEEDS_A_FILE
    assert localfiles.why_no_hard_link(str(tmp_path), "gone.txt") == localfiles.HARD_LINK_NEEDS_IT_THERE
    assert localfiles.why_no_hard_link(str(tmp_path), str(tmp_path / "a file.txt")) == ""  # a whole path, not a name in the folder


def test_a_name_this_computer_will_not_look_at_is_nothing_to_point_at(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A name the system refuses outright is answered as "not there", never as a crash (OR-15)."""

    def refuses(path: str) -> bool:
        raise OSError(22, "Invalid argument")

    monkeypatch.setattr(localfiles.os.path, "lexists", refuses)
    assert localfiles.why_no_hard_link(str(tmp_path), "whatever") == localfiles.HARD_LINK_NEEDS_IT_THERE


def test_a_hard_link_can_only_point_at_something_on_the_same_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On Windows a hard link cannot cross disks, which the window must know before it offers the action (FW-04, OR-7)."""
    (tmp_path / "a file.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(platforms, "WINDOWS", True)
    monkeypatch.setattr(localfiles.platforms, "WINDOWS", True)
    drives = {str(tmp_path / "a file.txt"): "D:", str(tmp_path): "C:"}

    def split(path: str) -> tuple[str, str]:
        return drives.get(path, ""), path

    monkeypatch.setattr(localfiles.os.path, "splitdrive", split)
    def itself(path: str) -> str:
        return path

    monkeypatch.setattr(localfiles.os.path, "abspath", itself)
    assert localfiles.why_no_hard_link(str(tmp_path), "a file.txt") == localfiles.HARD_LINK_SAME_DISK
    drives[str(tmp_path / "a file.txt")] = "C:"
    assert localfiles.why_no_hard_link(str(tmp_path), "a file.txt") == ""


def test_a_test_that_takes_too_long_is_stopped_where_there_is_no_alarm() -> None:
    """The limit of AGENTS.md 4.4.4 holds on a computer with no alarm to fire as well: the test that took too long is the one that
    fails, with where it waited, and the run goes on. Before this, `faulthandler` ended the whole run on Windows, so one hanging test
    hid every result after it."""
    here = threading.get_ident()
    watch = threading.Timer(0.2, conftest.stop_the_test, (here,))
    watch.start()
    stopped = False
    try:
        end = time.monotonic() + 10  # well within the limit of the run itself, so this test can never be the one that hangs
        while time.monotonic() < end:
            pass
    except conftest.TestTookTooLong:
        stopped = True
    finally:
        watch.cancel()
        conftest.clear_a_pending_stop(here)
    assert stopped


def test_a_file_is_put_on_the_disk_the_way_this_computer_flushes_one() -> None:
    """A move removes its source only once the copy is really on the disk (FB-08). Windows flushes only a handle that may write and
    answers "bad file descriptor" to one that may not; a POSIX computer flushes a handle that may only read (FW-11)."""
    modes: list[str] = []
    real_open = builtins.open

    def noting(file: object, mode: str = "r", *rest: object, **named: object) -> object:
        modes.append(mode)
        return real_open(file, mode, *rest, **named)  # pyrefly: ignore - the stand-in passes everything on as it was given

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "a.txt"
        path.write_bytes(b"x")
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(builtins, "open", noting)
            durable(str(path))  # it really works on this computer, whichever this is
    assert modes and modes[0] == ("r+b" if platforms.WINDOWS else "rb"), modes


@pytest.mark.posix_rights
def test_a_file_nobody_may_write_is_still_put_on_the_disk_here() -> None:
    """A file that may only be read is flushed all the same on a POSIX computer, so a move of one (an rsync copy keeps the rights it
    had, and a replaced file keeps the rights of the file it replaced) is not refused for a reason that is not there (FW-11)."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "a.txt"
        path.write_bytes(b"x")
        path.chmod(0o444)
        durable(str(path))  # no refusal: the move may go on and remove its source
