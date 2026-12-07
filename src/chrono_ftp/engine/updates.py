"""Updates of Chrono FTP (D-117, the application requirements, section 7). Each installed copy is updated by the installer it came from:
the Windows setup, or the Linux .deb or .rpm. A check reads GitHub's list of releases and offers the newest version above this one that
carries that installer. The download is checked against GitHub's SHA-256 fingerprint; Linux installs it through the system's own software
installer, Windows runs the setup once Chrono FTP has closed. Nothing here waits for a window: the window runs these on a thread."""

import functools
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from chrono_ftp.config.connections import config_folder, write_whole
from chrono_ftp.config.settings import DAILY, MONTHLY, WEEKLY
from chrono_ftp.connections.releases import (
    RELEASES_ADDRESS, Release, ReleaseFile, UpdateFailed, download, fetch_releases, interrupter, parse_version, version_text,
)
from chrono_ftp.core.appinfo import program_version
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "updates.py 1.0.69"

# --- Version history ----------------------------------------------------
# v1.0.69: Restart starts /usr/bin/chrono-ftp, the program the .deb and the .rpm install: in the packaged program sys.executable names a
#          Python that is not there, so nothing started (D-117)
# v1.0.67: Initial: how this copy was installed, the check, the skip, the download with its fingerprint, the install through the system's
#          own installer or the Windows setup, and the restart; when the automatic check is due (D-117)

DEB: str = "deb"
RPM: str = "rpm"
WINDOWS: str = "windows"
PACKAGE_NAME: str = "chrono-ftp"
INSTALLED_PROGRAM: str = "/usr/bin/chrono-ftp"  # what the .deb and the .rpm install (packaging/nfpm.yaml); the new version after an update
FILE_NAMES: dict[str, tuple[str, str]] = {  # the installer of each kind, as (before the version, after it)
    WINDOWS: ("chrono-ftp-", "-x64-setup.exe"),
    DEB: ("chrono-ftp-", "-amd64.deb"),
    RPM: ("chrono-ftp-", "-x86_64.rpm"),
}
STATE_FILE_NAME: str = "updates.json"  # in the settings folder: when GitHub last answered a check, and the version skipped
INTERVAL_SECONDS: dict[str, float] = {DAILY: 86_400.0, WEEKLY: 7 * 86_400.0, MONTHLY: 30 * 86_400.0}
PACKAGEKIT: str = "org.freedesktop.PackageKit"
PACKAGEKIT_SUCCESS: int = 1  # PackageKit's exit code of a transaction that ended well
PACKAGEKIT_WAIT_SECONDS: float = 900.0  # no word from the system's installer for this long (its password window included): it has stalled
RESTART_WAIT: str = 'i=0; while kill -0 "$1" 2>/dev/null; do i=$((i+1)); [ "$i" -gt 600 ] && exit 0; sleep 0.2; done; exec "$2"'
NOT_INSTALLED_TEXT: str = N_("This copy was not installed with an installer, so it can't be updated here.")
DAMAGED_TEXT: str = N_("The update was damaged on the way, so it was removed. Please try again later.")
NOT_SAVED_TEXT: str = N_("The update could not be saved in {folder}: {reason}")
GONE_TEXT: str = N_("Chrono FTP {version} is no longer on GitHub.")
CHANGED_TEXT: str = N_("The update has changed since it was checked, so it was not installed.")
NOT_READ_TEXT: str = N_("The update could not be read: {reason}")
NOT_THIS_COMPUTER_TEXT: str = N_("This is not an update of Chrono FTP for this computer.")
INSTALLER_FAILED_TEXT: str = N_("The system's software installer could not install the update.")
INSTALLER_SAID_TEXT: str = N_("The system's software installer could not install the update: {reason}")


class UpdateProblem(UpdateFailed):
    """What went wrong, in the person's language and in calm words (OR-23); the window shows it as it is."""


@dataclass(frozen=True)
class UpdateState:
    checked_at: float = 0.0  # when GitHub last answered a check (seconds since 1970); 0: never
    skipped: str = ""  # the version the person chose to skip


@dataclass(frozen=True)
class UpdateCheck:
    outcome: str  # AVAILABLE, CURRENT or NOT_INSTALLED; a skipped version found by the automatic check is CURRENT
    running: str
    version: str = ""  # the newer version, when one is available
    page: str = ""  # its page on GitHub
    file_name: str = ""
    size: int = 0  # bytes


AVAILABLE: str = "available"
CURRENT: str = "current"
NOT_INSTALLED: str = "not installed"


@functools.cache
def install_kind() -> str:
    """How this copy was installed: WINDOWS, DEB or RPM; "" when it runs from the source tree or was not installed by an installer."""
    if "__compiled__" not in globals():  # Nuitka puts this name in every module it compiles: only the packaged program is updated here
        return ""
    if sys.platform == "win32":
        return WINDOWS
    if sys.platform.startswith("linux"):
        if Path(f"/var/lib/dpkg/info/{PACKAGE_NAME}.list").is_file():
            return DEB
        try:
            found = subprocess.run(["rpm", "-q", "--quiet", PACKAGE_NAME], capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return RPM if found.returncode == 0 else ""
    return ""


def user_agent() -> str:
    """The only thing a request to GitHub says about this computer: the program and its version (the requirements, section 7.7)."""
    return f"Chrono-FTP/{program_version()}"


def _state_path() -> Path:
    return config_folder() / STATE_FILE_NAME


def read_state() -> UpdateState:
    """What is kept about updates; a missing or damaged file is no state: the next check is due and nothing is skipped (OR-15)."""
    try:
        data: object = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return UpdateState()
    if not isinstance(data, dict):
        return UpdateState()
    fields = cast(dict[str, object], data)
    checked, skipped = fields.get("checked_at"), fields.get("skipped")
    good_time = isinstance(checked, (int, float)) and not isinstance(checked, bool) and 0 <= checked < 1e11
    return UpdateState(float(checked) if good_time and isinstance(checked, (int, float)) else 0.0,
                       skipped if isinstance(skipped, str) and parse_version(skipped) is not None else "")


def _write_state(state: UpdateState) -> None:
    write_whole(_state_path(), {"checked_at": state.checked_at, "skipped": state.skipped}, private=False)


def due(choice: str, now: float, state: UpdateState) -> bool:
    """Whether the automatic check should ask GitHub now: the interval chosen has passed since GitHub last answered (or the clock was
    set back past it); never with Never."""
    interval = INTERVAL_SECONDS.get(choice)
    if interval is None:
        return False
    return not (state.checked_at <= now < state.checked_at + interval)


def _installer(release: Release, kind: str) -> ReleaseFile | None:
    before, after = FILE_NAMES[kind]
    wanted = f"{before}{release.tag}{after}"
    return next((item for item in release.files if item.name == wanted), None)


def installer_version(name: str, kind: str) -> tuple[int, ...] | None:
    """The version in the name of an installer of this kind; None for any other name."""
    before, after = FILE_NAMES[kind]
    if name.startswith(before) and name.endswith(after):
        return parse_version(name.removeprefix(before).removesuffix(after))
    return None


def newest(releases: tuple[Release, ...], kind: str, running: tuple[int, ...]) -> tuple[Release, ReleaseFile] | None:
    """The newest release above the running version that carries this computer's installer."""
    found = [(release, installer) for release in releases if release.version > running for installer in (_installer(release, kind),) if installer is not None]
    return max(found, key=lambda pair: pair[0].version) if found else None


def check(by_hand: bool, clock: Callable[[], float] = time.time, address: str = RELEASES_ADDRESS, kind: str | None = None) -> UpdateCheck:
    """Look on GitHub for a newer version with this computer's installer. By hand (Check for update) a skipped version is offered again;
    the automatic check passes over it. Raises UpdateFailed when GitHub was not reached or gave no list."""
    running_text = program_version()
    running = parse_version(running_text)
    kind = install_kind() if kind is None else kind
    if not kind or running is None:
        return UpdateCheck(NOT_INSTALLED, running_text)
    releases = fetch_releases(address, user_agent())
    state = read_state()
    try:
        _write_state(UpdateState(clock(), state.skipped))
    except OSError:
        pass  # the check itself went well; it is only asked again sooner
    found = newest(releases, kind, running)
    if found is None:
        return UpdateCheck(CURRENT, running_text)
    release, installer = found
    skipped = parse_version(state.skipped)
    if not by_hand and skipped is not None and release.version <= skipped:
        return UpdateCheck(CURRENT, running_text)
    return UpdateCheck(AVAILABLE, running_text, release.tag, release.page, installer.name, installer.size)


def skip(version: str) -> None:
    """Do not offer this version again by the automatic check; a newer one is offered."""
    _write_state(UpdateState(read_state().checked_at, version))


@dataclass(frozen=True)
class Downloaded:
    path: str  # the installer, complete and checked
    version: str
    sha256: str


def fetch(
    version: str, folder: Path, progress: Callable[[int, int], None], stopped: Callable[[], bool], opened: Callable[[Callable[[], None]], None],
    address: str = RELEASES_ADDRESS, kind: str | None = None,
) -> Downloaded:
    """Download the installer of this version for this computer into the folder and check its fingerprint; a file that does not match,
    and what a stopped or failed download saved, is removed. Downloading a skipped version forgets the skip."""
    kind = install_kind() if kind is None else kind
    numbers = parse_version(version)
    if not kind or numbers is None:
        raise UpdateProblem(_(NOT_INSTALLED_TEXT))
    installer = _release_file(kind, numbers, address, lambda sock: opened(interrupter(sock)), stopped)
    target = folder / installer.name
    partial = folder / f"{installer.name}.{secrets.token_hex(4)}.part"  # its own: a download stopped a moment ago never touches it
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(partial, "wb") as sink:
            fingerprint = download(installer, sink, user_agent(), progress, stopped, opened=opened)
            sink.flush()
            os.fsync(sink.fileno())
        if fingerprint != installer.sha256:
            raise UpdateProblem(_(DAMAGED_TEXT))
        os.replace(partial, target)
    except OSError as error:
        _remove(partial)
        raise UpdateProblem(_(NOT_SAVED_TEXT).format(folder=str(folder), reason=error.strerror or str(error))) from None
    except BaseException:
        _remove(partial)
        raise
    state = read_state()
    if state.skipped == version_text(numbers):
        try:
            _write_state(UpdateState(state.checked_at, ""))
        except OSError:
            pass
    return Downloaded(str(target), version_text(numbers), installer.sha256)


def _remove(partial: Path) -> None:
    """What a download saved so far goes; a folder that is not there leaves nothing to remove."""
    try:
        partial.unlink(missing_ok=True)
    except OSError:
        pass


def _release_file(
    kind: str, version: tuple[int, ...], address: str, connected: Callable[[socket.socket | None], None] | None = None,
    stopped: Callable[[], bool] | None = None,
) -> ReleaseFile:
    for release in fetch_releases(address, user_agent(), connected=connected, stopped=stopped):
        installer = _installer(release, kind) if release.version == version else None
        if installer is not None:
            return installer
    raise UpdateProblem(_(GONE_TEXT).format(version=version_text(version)))


def _fingerprint(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as file:
        while piece := file.read(1024 * 1024):
            hasher.update(piece)
    return hasher.hexdigest()


def unchanged(downloaded: Downloaded, kind: str | None = None) -> Path:
    """The installer, only when it is still this computer's installer and exactly the file that was checked."""
    kind = install_kind() if kind is None else kind
    path = Path(downloaded.path)
    if not kind:
        raise UpdateProblem(_(NOT_INSTALLED_TEXT))
    if installer_version(path.name, kind) is None:
        raise UpdateProblem(_(NOT_THIS_COMPUTER_TEXT))
    try:
        matches = _fingerprint(path) == downloaded.sha256
    except OSError as error:
        raise UpdateProblem(_(NOT_READ_TEXT).format(reason=error.strerror or str(error))) from None
    if not matches:
        raise UpdateProblem(_(CHANGED_TEXT))
    return path


def install_package(downloaded: Downloaded) -> None:
    """Linux: install the package through the system's own software installer (PackageKit), which asks for the password itself."""
    path = unchanged(downloaded)
    if sys.platform == "win32":
        raise UpdateProblem(_(NOT_THIS_COMPUTER_TEXT))
    from jeepney import DBusAddress, HeaderFields, MatchRule, new_method_call  # noqa: PLC0415 - Linux only (Q138)
    from jeepney.bus_messages import message_bus  # noqa: PLC0415
    from jeepney.io.blocking import open_dbus_connection  # noqa: PLC0415
    from jeepney.wrappers import DBusErrorResponse, unwrap_msg  # noqa: PLC0415

    try:
        with open_dbus_connection(bus="SYSTEM") as connection:
            packagekit = DBusAddress("/org/freedesktop/PackageKit", bus_name=PACKAGEKIT, interface=PACKAGEKIT)
            transaction_path = str(unwrap_msg(connection.send_and_get_reply(new_method_call(packagekit, "CreateTransaction"), timeout=60))[0])
            transaction = DBusAddress(transaction_path, bus_name=PACKAGEKIT, interface=f"{PACKAGEKIT}.Transaction")
            rule = MatchRule(type="signal", interface=f"{PACKAGEKIT}.Transaction", path=transaction_path)
            unwrap_msg(connection.send_and_get_reply(message_bus.AddMatch(rule), timeout=60))
            with connection.filter(rule, bufsize=1000) as signals:
                unwrap_msg(connection.send_and_get_reply(new_method_call(transaction, "SetHints", "as", (["interactive=true"],)), timeout=60))
                unwrap_msg(connection.send_and_get_reply(new_method_call(transaction, "InstallFiles", "tas", (0, [str(path)])), timeout=60))
                details = ""
                while True:
                    signal = connection.recv_until_filtered(signals, timeout=PACKAGEKIT_WAIT_SECONDS)
                    member = signal.header.fields.get(HeaderFields.member)
                    if member == "ErrorCode" and len(signal.body) > 1:
                        details = str(signal.body[1])
                    elif member == "Finished":
                        if signal.body and signal.body[0] == PACKAGEKIT_SUCCESS:
                            return
                        raise UpdateProblem(_(INSTALLER_SAID_TEXT).format(reason=details) if details else _(INSTALLER_FAILED_TEXT))
    except DBusErrorResponse as error:
        raise UpdateProblem(_(INSTALLER_SAID_TEXT).format(reason=str(error.data[0]) if error.data else str(error.name))) from None
    except (OSError, TimeoutError, KeyError, ValueError) as error:
        raise UpdateProblem(_(INSTALLER_SAID_TEXT).format(reason=str(error))) from None


def start_setup(downloaded: Downloaded) -> None:
    """Windows, once Chrono FTP has closed: the setup without its questions (Windows' own question for an install for all users still
    comes); it opens Chrono FTP again when done."""
    path = unchanged(downloaded)
    if sys.platform == "win32":
        os.startfile(str(path), arguments="/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS")  # noqa: S606 - the checked setup
    else:
        raise UpdateProblem(_(NOT_THIS_COMPUTER_TEXT))


def restart() -> None:
    """Linux, after an update: start the new version as soon as this program has ended. Never sys.executable: in the packaged program
    Nuitka makes it the program folder joined with the name of the Python that built it, a file that is not there."""
    subprocess.Popen(  # noqa: S603 - the shell gets this program's own number and the installed program's path only
        ["/bin/sh", "-c", RESTART_WAIT, "chrono-ftp-restart", str(os.getpid()), INSTALLED_PROGRAM],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
