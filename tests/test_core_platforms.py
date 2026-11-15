"""The one place that knows which computer Chrono FTP runs on: its folders, the form of a path there, and keeping a file to its
owner. Every test runs on both kinds of computer and asks what this one promises, never what the other would (FW-01 to FW-03)."""

import os
import stat
import subprocess
import sys
from pathlib import Path, PureWindowsPath

import pytest

from chrono_ftp.core import platforms

# --- Version ------------------------------------------------------------
__version__ = "test_core_platforms.py 0.0.56"

# --- Version history ----------------------------------------------------
# v0.0.56: Asking whether a process runs is asking, never ending it (FW-10)
# v0.0.54: Initial: the folders of this computer, a path in its own form, and a file kept to its owner (FW-01 to FW-03)


def test_the_settings_folder_is_the_one_this_computer_keeps_settings_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    name = "APPDATA" if platforms.WINDOWS else "XDG_CONFIG_HOME"
    monkeypatch.setenv(name, str(tmp_path / "said"))
    assert platforms.config_folder() == tmp_path / "said" / platforms.FOLDER_NAME


def test_the_state_folder_stays_on_this_computer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """What is written between runs is this computer's own: on Windows the folder that is not carried to another computer."""
    name = "LOCALAPPDATA" if platforms.WINDOWS else "XDG_STATE_HOME"
    monkeypatch.setenv(name, str(tmp_path / "said"))
    assert platforms.state_folder() == tmp_path / "said" / platforms.FOLDER_NAME


def test_a_folder_this_computer_does_not_name_still_has_a_place(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nothing in the environment: each folder still has one place, under the person's own home folder, and never the working folder."""
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("USERPROFILE" if platforms.WINDOWS else "HOME", str(tmp_path))
    for folder in (platforms.config_folder(), platforms.state_folder(), platforms.data_folder()):
        assert folder.is_absolute(), folder
        assert folder.is_relative_to(tmp_path), folder


def test_the_folders_are_three_different_places(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Settings, state and other programs' data are three places: settings a person keeps, state the program may clear, and the data
    folder is not Chrono FTP's at all but where it looks for what another program left."""
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("USERPROFILE" if platforms.WINDOWS else "HOME", str(tmp_path))
    found = [platforms.config_folder(), platforms.state_folder(), platforms.data_folder()]
    assert len(set(found)) == 3, found


def test_a_path_from_a_settings_file_comes_out_in_this_computers_own_form(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file written for OpenSSH holds forward slashes wherever it was written, and the home folder before them is this computer's: on
    Windows the two must not reach a login mixed (FW-02). Both answers are checked on either computer, so neither half can rot."""
    text = "/home/anna/.ssh/id_ed25519"
    monkeypatch.setattr(platforms, "WINDOWS", True)
    assert platforms.native_path(text) == str(PureWindowsPath(text))
    assert "/" not in platforms.native_path(text)
    monkeypatch.setattr(platforms, "WINDOWS", False)
    assert platforms.native_path(text) == text  # a POSIX computer writes it exactly as the file does


def test_nothing_is_made_of_an_empty_path() -> None:
    assert platforms.native_path("") == ""


@pytest.mark.posix_rights
def test_a_file_of_this_person_is_kept_to_them_by_its_rights(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a POSIX computer the file's own rights do it, and nothing else may be left open."""
    monkeypatch.setattr(platforms, "WINDOWS", False)
    path = tmp_path / "secret"
    path.write_text("x", encoding="utf-8")
    path.chmod(0o666)
    platforms.protect(path)
    assert stat.S_IMODE(path.stat().st_mode) == platforms.OWNER_ONLY


@pytest.mark.posix_rights
def test_windows_sets_no_rights_because_it_has_none_to_set(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows has no such rights, so nothing is set and nothing pretends to have been: what keeps the file to the person there is
    where it stands, which is asked separately."""
    monkeypatch.setattr(platforms, "WINDOWS", True)
    path = tmp_path / "secret"
    path.write_text("x", encoding="utf-8")
    path.chmod(0o666)
    platforms.protect(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o666


def test_a_file_in_the_persons_own_place_is_told_apart_from_one_outside_it(tmp_path: Path) -> None:
    """What keeps a file to one person on Windows is its place inside their own profile; a file elsewhere is not theirs alone."""
    assert platforms.in_the_persons_own_place(Path.home() / "AppData" / "Roaming" / "Chrono FTP" / "connections.json")
    assert not platforms.in_the_persons_own_place(Path(os.sep) / "ProgramData" / "shared" / "connections.json")


def test_a_place_that_can_not_be_looked_at_counts_as_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    """A path the system refuses to work out is never taken for the person's own (OR-15)."""

    def refuses(self: Path, strict: bool = False) -> Path:
        raise OSError("no")

    monkeypatch.setattr(Path, "resolve", refuses)
    assert not platforms.in_the_persons_own_place(Path.home() / "file")


def test_asking_whether_a_process_runs_never_ends_it() -> None:
    """The one thing this must never do. `os.kill` on Windows ends a process whatever signal it is given, so asking that way about a
    number read out of a file name would end whatever process carries that number now (FW-10, OR-15)."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert platforms.process_runs(child.pid)
        assert child.poll() is None  # still running: it was asked about, not ended
    finally:
        child.terminate()
        child.wait(timeout=10)
    assert not platforms.process_runs(child.pid) or child.poll() is not None  # once it has gone, it is no longer said to run


def test_a_number_no_process_has_does_not_run() -> None:
    assert not platforms.process_runs(2**22 + 12345)  # higher than any process number this computer hands out


def test_this_program_itself_runs() -> None:
    assert platforms.process_runs(os.getpid())
