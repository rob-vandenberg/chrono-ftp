"""The terminal's hold around ssh: the window stays open when ssh ends with its own error, and closes as before otherwise (D-109)."""

import subprocess
import sys

import pytest

from chrono_ftp.core.connection import Connection
from chrono_ftp.engine import hold, terminal

# --- Version ------------------------------------------------------------
__version__ = "test_terminal_hold.py 0.0.57"

# --- Version history ----------------------------------------------------
# v0.0.57: Initial (D-109)

SERVER_COMMAND: str = "cd '/srv/a b' || echo 'it can'\"'\"'t'; exec \"$SHELL\" -l"


class Asked:
    """Stands in for the person's Enter and counts how often it was waited for."""

    def __init__(self) -> None:
        self.times = 0

    def __call__(self, *_: object) -> str:
        self.times += 1
        return ""


def ending_with(code: int) -> list[str]:
    return [sys.executable, "-c", f"import sys; sys.exit({code})"]


def held(arguments: list[str], answer: str = "\n") -> subprocess.CompletedProcess[str]:
    """The hold run as the terminal runs it, with the person's Enter on its input."""
    return subprocess.run([*hold.hold_command(), *arguments], input=answer, capture_output=True, text=True, timeout=15, check=False)


def test_a_connection_that_could_not_be_made_leaves_the_window_open_until_enter() -> None:
    """ssh ends with 255 for an error of its own, such as a refused login: the window says so and waits for Enter."""
    result = held(ending_with(hold.SSH_FAILED))
    assert result.returncode == hold.SSH_FAILED
    assert "Press Enter to close this window" in result.stdout


@pytest.mark.parametrize("code", [0, 1, 127])
def test_a_session_that_ended_in_the_usual_way_closes_the_window_at_once(code: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever the last command on the server returned, the person ended the session: nothing waits for Enter."""
    asked = Asked()
    monkeypatch.setattr("builtins.input", asked)
    assert hold.run(ending_with(code)) == code
    assert asked.times == 0


def test_the_window_waits_for_enter_only_when_ssh_could_not_get_through(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = Asked()
    monkeypatch.setattr("builtins.input", asked)
    assert hold.run(ending_with(hold.SSH_FAILED)) == hold.SSH_FAILED
    assert asked.times == 1


def test_an_ssh_that_can_not_be_started_says_so_and_waits(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("builtins.input", Asked())
    assert hold.run(["chrono-ftp-no-such-program"]) == hold.SSH_FAILED
    assert "chrono-ftp-no-such-program could not be started" in capsys.readouterr().out


def test_the_command_for_the_server_reaches_ssh_word_for_word() -> None:
    """Spaces, quotes and the semicolon of the server's command pass through the hold untouched: no shell reads them (D-108)."""
    result = held([sys.executable, "-c", "import sys; print(sys.argv[1])", SERVER_COMMAND], answer="")
    assert result.returncode == 0
    assert result.stdout.rstrip("\r\n") == SERVER_COMMAND


def test_the_terminal_runs_ssh_under_the_hold() -> None:
    arguments = terminal.terminal_arguments(Connection(name="T", host="host.example.com", user="anna"), "/srv/a b")
    command = hold.hold_command()
    start = arguments.index(command[0])
    assert arguments[start : start + len(command)] == command
    assert arguments[start + len(command)] == "ssh"
