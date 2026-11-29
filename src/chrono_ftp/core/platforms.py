"""The one place that knows which computer Chrono FTP runs on, and what that computer calls things: its folders for settings, for
state and for data, the form a path takes there, and how a file of this person's own is kept to themselves. Everything else asks here
and never looks at the platform itself, so there is one answer per question and one place to change it (OR-17).

A server of Chrono FTP is always a POSIX one; this file is about the computer the program runs on."""

import os
import sys
from pathlib import Path, PureWindowsPath

# --- Version ------------------------------------------------------------
__version__ = "platforms.py 0.0.60"

# --- Version history ----------------------------------------------------
# v0.0.60: The name of the settings file is kept here, beside its folder, for the language that is read before the settings module (D-112)
# v0.0.56: Whether a process still runs is asked of this computer, because os.kill on Windows ends it instead of asking; and a
#          file is flushed to the disk the way this computer flushes one (FW-10, FW-11)
# v0.0.54: Initial: the platform, its folders for settings, state and data, a path in this computer's own form, and keeping a file to
#          its owner (FW-01, FW-02, FW-03)

WINDOWS: bool = sys.platform == "win32"

FOLDER_NAME: str = "Chrono FTP" if WINDOWS else "chrono-ftp"  # what the person sees the folder called, in the way their system names one

OWNER_ONLY: int = 0o600  # a file only its owner may read or write
OWNER_ONLY_FOLDER: int = 0o700
SETTINGS_FILE_NAME: str = "settings.json"  # in config_folder()


def _windows_folder(name: str, under: str) -> Path:
    """A folder of Windows's own, with the place it stands when the system does not name it."""
    said = os.environ.get(name)
    return Path(said) if said else Path.home() / "AppData" / under


def config_folder() -> Path:
    """Where the person's settings are kept: %APPDATA% on Windows, the XDG settings folder elsewhere."""
    if WINDOWS:
        return _windows_folder("APPDATA", "Roaming") / FOLDER_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / FOLDER_NAME


def state_folder() -> Path:
    """Where what the program keeps between runs is written, a session log among it: this computer's own folder, never one that is
    carried to another computer (%LOCALAPPDATA% on Windows)."""
    if WINDOWS:
        return _windows_folder("LOCALAPPDATA", "Local") / FOLDER_NAME
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / FOLDER_NAME


def data_folder() -> Path:
    """Where data of programs on this computer stands, which Chrono FTP reads to find what another program keeps there."""
    if WINDOWS:
        return _windows_folder("LOCALAPPDATA", "Local")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def native_path(text: str) -> str:
    """A path in the form this computer itself writes one. A file of settings written for OpenSSH holds forward slashes wherever it was
    written, and a path half in one form and half in the other would reach a login that way. Empty stays empty. The Windows form is
    named outright rather than left to whichever form this computer happens to use, so both answers can be checked on either."""
    return str(PureWindowsPath(text)) if WINDOWS and text else text


def protect(path: Path) -> None:
    """Keep this file to the person it belongs to. On a POSIX computer that is the file's own rights; Windows has no such rights, and
    what keeps the file to them there is where it stands: inside their own profile, which another person who uses the computer cannot
    read. So nothing is set there, and nothing pretends to have been (OR-19)."""
    if not WINDOWS:
        path.chmod(OWNER_ONLY)


def protect_folder(path: Path) -> None:
    """The same for a folder the program makes for its own files."""
    if not WINDOWS:
        path.chmod(OWNER_ONLY_FOLDER)


def process_runs(number: int) -> bool:
    """Whether a process with this number is still running. Windows must be asked with care: `os.kill` there does not ask at all, it
    ends the process, whatever signal it is given, so asking that way about a number read out of a file name would end whatever
    process happens to carry that number now. A number that cannot be looked at counts as running, because ending something that is
    still there, or throwing away what it is still using, is the worse of the two mistakes (OR-15)."""
    if sys.platform == "win32":
        import ctypes  # noqa: PLC0415 - of Windows alone, and this file is read on both computers

        access_denied, has_ended = 5, 0  # ERROR_ACCESS_DENIED, WAIT_OBJECT_0
        if not 0 < number < 2**32:
            return False  # no number a process of this computer can have, so nothing of ours is still using it
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # its own last error, which no other call of ours can overwrite
        kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int32, ctypes.c_uint32)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, 0, number)  # SYNCHRONIZE: enough to ask, never enough to end it
        if not handle:
            return ctypes.get_last_error() == access_denied  # there, and not ours to look at; any other answer means gone
        try:
            return kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) != has_ended  # only a plain "it ended" says it has
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(number, 0)  # POSIX: signal 0 asks and sends nothing
    except ProcessLookupError:
        return False
    except (OSError, OverflowError):
        return True  # there and not ours to look at, or no number a process could have
    return True


def flush_file(path: str) -> None:
    """The file's bytes on the disk, not only in a cache. Windows flushes only a handle that may write, and answers "bad file
    descriptor" to one that may not; a POSIX computer flushes a handle that may only read, which is also the only way a file nobody
    may write can be flushed there at all. So each computer is asked the way it answers (OR-17)."""
    with open(path, "r+b" if WINDOWS else "rb") as file:
        os.fsync(file.fileno())


def in_the_persons_own_place(path: Path) -> bool:
    """Whether this file stands somewhere only this person reaches. On Windows that is their own profile folder; on a POSIX computer a
    file is kept by its rights instead, and this says nothing about those."""
    try:
        return path.resolve().is_relative_to(Path.home().resolve())
    except OSError:
        return False
