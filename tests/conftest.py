import ctypes
import faulthandler
import os
import shutil
import signal
import sys
import tempfile
import threading
from collections.abc import Generator
from pathlib import Path
from types import FrameType

import pytest

from chrono_ftp.connections import sessionlog
from chrono_ftp.core import credentials, platforms
from chrono_ftp.core.logrules import LogRules
from tests.fakeservers import POSIX_SHELL, end_the_servers

# --- Version ------------------------------------------------------------
__version__ = "conftest.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: The places windows kept in memory never reach the next test; program_style gives a test the program's own style (D-114)
# v0.0.57: set_home: a test gives this computer a home folder under every name it reads it by
# v0.0.56: A test that takes too long is stopped on Windows as well, so one test fails with where it waited and the run goes on
# v0.0.55: The settings, data and state folders of a test stand beside the folder it works in, never inside it, so nothing the program
#          keeps shows up in the file list the test looks at
# v0.0.54: The home folder and the settings folders of a run are set under the names this computer reads, so no test on Windows
#          looked at the person's own; a file that goes away while a folder is looked at no longer stops the run (FW-03, OR-15)
# v0.0.38: The state folder (the session logs) of the run and of each test is a folder of its own, and the run fails when the real one
#          changed; every test starts and ends with the session log off
# v0.0.13: A fake SSH server whose block ended while a window still held a connection to it ends once the test is over
# v0.0.12: The whole run has settings folders of its own, so a thread that outlives its test never reaches the real ones; the run fails
#          when the real settings folder of Chrono FTP gained or changed anything; nor the real data folder, also when it appears; each
#          test has a home folder of the run, so no test reads this computer's own known hosts
# v0.0.6: Nor the real data folder
# v0.0.5: No test touches the real connection list or credential store
# v0.0.3: The window tests get their plugin (tests/ui/uiplugin.py)
# v0.0.1: Initial: no test may take longer than 20 seconds (AGENTS.md 4.4.4)

pytest_plugins = ["tests.ui.uiplugin"]

# Qt runs without a screen in the tests; set before anything creates the application object.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# The real settings and data folders of Chrono FTP, as this computer names them: only looked at, never written.
REAL_HOME: Path = Path.home()
REAL_SETTINGS: Path = platforms.config_folder()
REAL_DATA: Path = platforms.data_folder() / platforms.FOLDER_NAME
REAL_STATE: Path = platforms.state_folder()
THERE: tuple[int, int] = (-1, -1)  # what a snapshot notes for the folder itself, so a folder that appears, even empty, is a change


def _snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """The folder itself and every file under it with its size and change time; empty when the folder is not there."""
    found: dict[str, tuple[int, int]] = {".": THERE} if os.path.lexists(folder) else {}
    for path in sorted(folder.rglob("*")) if folder.is_dir() else []:
        try:
            details = path.lstat()
        except OSError:
            continue  # it went between the listing and the look at it, or cannot be looked at: no reason to stop the whole run
        found[str(path.relative_to(folder))] = (details.st_size, details.st_mtime_ns)
    return found


# The person's own ~/.ssh is deliberately not watched here: their own ssh, in another terminal, writes known_hosts and leaves sockets
# in it while a run is going on, and a guard that fails from that is a guard that cries wolf (AGENTS.md 4.4.4). What keeps the tests
# out of it is the home folder of the run (home_of_the_run) and the test that checks it, not a snapshot after the fact.
REAL_FOLDERS_BEFORE: dict[Path, dict[str, tuple[int, int]]] = {folder: _snapshot(folder) for folder in (REAL_SETTINGS, REAL_DATA, REAL_STATE)}

# Settings folders of this run, set before any test or thread can ask for one: a test sets its own on top, and what it puts back when it
# ends is this, never the real one, also for a transfer thread that is still ending after its test.
RUN_SETTINGS: Path = Path(tempfile.mkdtemp(prefix="chrono-ftp-tests-"))
# The names this computer answers folder questions with: Windows has its own, and setting the XDG ones there would leave every test
# looking at the person's own AppData.
FOLDER_NAMES: tuple[tuple[str, str], ...] = (
    (("APPDATA", "config"), ("LOCALAPPDATA", "state"))
    if platforms.WINDOWS
    else (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"))
)
for _name, _under in FOLDER_NAMES:
    os.environ[_name] = str(RUN_SETTINGS / _under)
RUN_HOME: Path = RUN_SETTINGS / "home"  # the home folder of every test but the live ones: no ~/.ssh/known_hosts of this computer
RUN_HOME.mkdir()
# What names the home folder on this platform: Windows reads USERPROFILE and ignores HOME, so a test run there would otherwise look at
# the person's own home folder, their ~/.ssh included.
HOME_NAMES: tuple[str, ...] = ("USERPROFILE", "HOME") if platforms.WINDOWS else ("HOME",)
OTHER_HOME_NAMES: tuple[str, ...] = ("HOMEDRIVE", "HOMEPATH") if platforms.WINDOWS else ()


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """The run fails when a real folder of Chrono FTP appeared, went, or gained, lost or changed a file while it ran."""
    shutil.rmtree(RUN_SETTINGS, ignore_errors=True)
    for folder, before in REAL_FOLDERS_BEFORE.items():
        after = _snapshot(folder)
        if after != before:
            changed = sorted(name for name in set(after) | set(before) if after.get(name) != before.get(name))
            sys.stderr.write(f"\nThe real folder {folder} changed during the tests: {', '.join(changed)}\n")
            session.exitstatus = pytest.ExitCode.TESTS_FAILED

TEST_TIME_LIMIT_SECONDS: int = 20  # no test should ever need longer; a test may never hang


class TestTookTooLong(Exception):  # noqa: N818 - the name says what happened
    pass


def _too_long(signum: int, frame: FrameType | None) -> None:
    _where_it_waits()
    raise TestTookTooLong(f"the test took longer than {TEST_TIME_LIMIT_SECONDS} s")


def _where_it_waits() -> None:
    """Where every thread stands, printed before the test is stopped: without it the stopped test says only that it took too long,
    and the one thing worth knowing is which wait it was sitting in (AGENTS.md 4.4.4)."""
    try:
        faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
    except Exception:  # noqa: BLE001 - a dump that cannot be written may never keep the test from being stopped
        pass


def stop_the_test(thread_id: int) -> None:
    """Prints where every thread waits and then raises TestTookTooLong in the thread the test runs in. This is how a test is stopped
    where there is no alarm to fire (Windows): an alarm breaks into a waiting system call, this waits for the thread to run Python
    again, which a window test or a worker loop does all the time. A test still stuck inside a call of the system is not stopped by
    it, and `faulthandler_timeout` in pyproject.toml ends the run as the last resort it was always meant to be."""
    _where_it_waits()
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread_id), ctypes.py_object(TestTookTooLong))


def clear_a_pending_stop(thread_id: int) -> None:
    """Takes back a stop that was set as the test was ending anyway, so it can never land in the test that follows."""
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread_id), None)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem: pytest.Item | None) -> Generator[None]:
    """Every test, its setup and its clean-up together, within the limit. The run goes on after a test that took too long: one test
    fails and says where it waited, which is the whole point of the limit (AGENTS.md 4.4.4)."""
    if sys.platform == "win32":
        here = threading.get_ident()
        watch = threading.Timer(TEST_TIME_LIMIT_SECONDS, stop_the_test, (here,))
        watch.daemon = True  # the run can always end, whatever a test left waiting
        watch.start()
        try:
            yield
        finally:
            watch.cancel()  # only stops one that has not started
            watch.join()  # one that has started is waited for, so its stop can never be set after the clearing below
            clear_a_pending_stop(here)
    else:
        earlier = signal.signal(signal.SIGALRM, _too_long)
        signal.setitimer(signal.ITIMER_REAL, TEST_TIME_LIMIT_SECONDS)
        try:
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, earlier)


class MemoryStore:
    """The credential store of a test: nothing leaves the process."""

    def __init__(self) -> None:
        self.passwords: dict[str, str] = {}

    def read(self, name: str) -> str | None:
        return self.passwords.get(name)

    def write(self, name: str, password: str) -> None:
        self.passwords[name] = password

    def remove(self, name: str) -> None:
        self.passwords.pop(name, None)


@pytest.fixture
def private_folders(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Where a test's own settings, data and state folders stand: beside the folder the test works in (tmp_path), never inside it. A
    test hands that folder to the program to show, so a folder the program makes there would stand in the very file list the test
    looks at, and the test would be reading the program's own settings folder as if the test had put it there (AGENTS.md 4.4.4)."""
    return tmp_path_factory.mktemp("private")


@pytest.fixture(autouse=True)
def memory_store(monkeypatch: pytest.MonkeyPatch, private_folders: Path) -> MemoryStore:
    store = MemoryStore()
    monkeypatch.setattr(credentials, "store", store)
    for name, under in FOLDER_NAMES:
        monkeypatch.setenv(name, str(private_folders / under))
    return store


@pytest.fixture(autouse=True)
def session_log_off() -> Generator[None]:
    """The session log is off unless a test switches it on, and off again after it (FP-02)."""
    sessionlog.set_rules(LogRules())
    yield
    sessionlog.set_rules(LogRules())


def set_home(monkeypatch: pytest.MonkeyPatch, folder: Path | str) -> None:
    """This computer's home folder is this one for the test, under every name this computer reads it by (USERPROFILE on Windows)."""
    for name in HOME_NAMES:
        monkeypatch.setenv(name, str(folder))


@pytest.fixture(autouse=True)
def home_of_the_run(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Whether a test's server is trusted depends on the test alone, never on this computer's ~/.ssh/known_hosts. The live tests keep
    the real home folder: they reach a real server with this computer's own key and known hosts."""
    if request.node.get_closest_marker("live") is None:
        for name in HOME_NAMES:
            monkeypatch.setenv(name, str(RUN_HOME))
        for name in OTHER_HOME_NAMES:
            monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def a_posix_shell(request: pytest.FixtureRequest) -> None:
    """A test whose server must really run commands: the fake server borrows this computer's shell for them, and a computer that has
    none (Windows) cannot answer them. The program itself is not in question there; a server of Chrono FTP is a POSIX one."""
    if request.node.get_closest_marker("posix_shell") is not None and POSIX_SHELL is None:
        pytest.skip("this computer has no POSIX shell for the fake server to run the commands with")


@pytest.fixture(autouse=True)
def posix_rights(request: pytest.FixtureRequest) -> None:
    """A test whose server must show real file rights: the fake server reads them from this computer, and Windows has none to read."""
    if request.node.get_closest_marker("posix_rights") is not None and sys.platform == "win32":
        pytest.skip("this computer has no POSIX file rights for the fake server to show")


@pytest.fixture(autouse=True)
def fake_servers_end() -> Generator[None]:
    """Set up before the test's own fixtures, so it ends after them: a window has closed its connections by then (AGENTS.md 4.4.4)."""
    yield
    end_the_servers()


@pytest.fixture(autouse=True)
def window_places_forgotten() -> Generator[None]:
    """The sizes and places windows of an earlier test kept in memory never reach this one (AGENTS.md 4.4.4)."""
    windowkinds = sys.modules.get("chrono_ftp.ui.windowkinds")
    if windowkinds is not None:
        windowkinds.forget()
    yield


@pytest.fixture
def program_style() -> Generator[None]:
    """The program's own style, as Chrono FTP starts with it (theme.apply): it sorts windows and dialog boxes and gives buttons their
    icons. The style the tests run with comes back afterwards, so no other test runs with it."""
    from PySide6.QtWidgets import QApplication, QStyleFactory

    from chrono_ftp.core import colours
    from chrono_ftp.ui import theme

    application = QApplication.instance()
    assert isinstance(application, QApplication)
    style_was, palette_was, look_was = application.style().name(), application.palette(), colours.in_use()
    theme.apply(application, look_was)
    yield
    colours.use(look_was)
    application.setStyle(QStyleFactory.create(style_was))
    application.setPalette(palette_was)
