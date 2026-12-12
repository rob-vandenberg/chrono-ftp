import hashlib
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import BinaryIO, cast

from chrono_ftp.connections.passwordchange import PasswordAnswer
from chrono_ftp.connections.sessionlog import QUIET, SessionLog
from chrono_ftp.core.hashes import CHECKSUM_ALGORITHMS as CHECKSUM_ALGORITHMS
from chrono_ftp.core.hashes import CHECKSUM_HEX_LENGTHS
from chrono_ftp.core.logrules import DETAILED
from chrono_ftp.core.errors import ChronoFtpError, ConnectionLost, LocalActionFailed, LocalReadFailed, LocalWriteFailed, NameTaken, RemoteActionFailed
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "base.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: The recycle folder on the server: a delete and an overwrite move what was there into it, the folder made where missing and
#          the time added to a name that is taken there; the commands after login, run and logged the same way on SSH and FTP (FO-05)
# v1.0.74: run_streamed: a command whose output comes record by record; server_time: a time of find as the listings show it (FN-01)
# v1.0.72: follows_folder_links: whether a download and a folder size go into a link to a folder (FL-07)
# v1.0.72: keep_alive: what the window asks of an idle connection now and then; it says something only when its keepalive is due (FL-03)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Its texts are marked for translation, and the kind of a new key is named in the person's own language (D-112)
# v0.0.53: An unknown server carries every form of its fingerprint and the host it belongs to, and the kinds of identity a server can
#          show stand here, so one place says what each is (FK-04, FK-08)
# v0.0.42: The checksums a connection's protocol computes on the server without a shell, and the checksum of one file there (FE-01);
#          a command that stops as soon as it is told to, for long counts and checksums on the server; review round 1: the checksum
#          of one file stops when told to, and a connection that does one thing at a time gives long requests a login of their own
# v0.0.39: A small file read into memory, never onto the disk, that stops as soon as it is told to: the thumbnails (FQ-02)
# v0.0.38: Every connection has its session log, a quiet one unless it makes its own (FP-02); what a connection tells about itself for
#          the server information window, and the free space of a folder where the server tells it (FP-03)
# v0.0.37: What a connection can do without a shell: copy a file on the server, make a symbolic or hard link; a link made, a file
#          copied on the server, and the password changed on the server, each raising its calm reason where the connection can't (FM-05,
#          FM-06, FM-10); a rename that replaces in one step, where the server offers it; the text for a half copy that stays; a command that
#          should answer at once is ended after a few seconds
# v0.0.13: A speed limit may be a function, asked again for every block, so a new limit takes effect while a file is on its way; the
#          pauses it asks for are cut in short steps; one range of a file, for a file split over several connections, and another login
#          of the same connection for such a part (FC-05)
# v0.0.12: What a connection can do for a transfer (resume, dates, rights); a transfer can continue at an offset or append; dates, rights,
#          the size of a file (None when unknown), the details of one file, and the removal of an empty folder; whether a size is known;
#          a server path in its one form, .. left to the server; cutting a file back; a size is unknown where the folder can't be read;
#          the texts for a local read or write problem; asking the server to put a file on its disk; LocalFile, shared by SFTP and FTP;
#          swap_in moves the old file aside to a free name it is given and never removes what was there before, and says when the old
#          file stayed; place_new gives a new file its name only while nothing has it; fresh_details for every check of a change; the
#          text for a server without room, shared; whether the server confirms a file is on its disk; a transfer may make its file only
#          where nothing is (exclusive); a listing with the names it leaves out; whether a name is taken this moment; whether an entry
#          is neither a file nor a folder; what swap_in moved aside is removed only while it is still the old file; own_name keeps a
#          name of our own within the length a folder holds; details_or_refusal tells a name that is not there from one the server
#          won't tell about
# v0.0.6: shown_name: a name that is not valid UTF-8 keeps its real bytes and only its display is replaced
# v0.0.5: Initial: the common connection layer: panes, tabs and colours see only this (D-009)

OLD_SUFFIX: str = ".chrono-ftp-old"
NAME_TAKEN_TEXT: str = N_("Something has taken this name meanwhile.")
NO_RIGHTS_TEXT: str = N_("This server can't set permissions.")
NO_TIME_TEXT: str = N_("This server can't set the date of a file.")
GONE_TEXT: str = N_("This file is no longer on the server.")
NOT_EMPTY_TEXT: str = N_("This folder is not empty, so it stays.")
NO_CUT_TEXT: str = N_("This server can't cut a file back to its earlier length.")
SHORT_TEXT: str = N_("The source ended earlier than its size said while it was being copied, so the copy was not put in place. Please transfer it once more.")
NO_ROOM_TEXT: str = N_("The server has no room for this file ({reply}). The other files go on; you can send this one again once there is room.")
LOCAL_READ_TEXT: str = N_("This computer could not read the file it was sending: {reason}.")
LOCAL_WRITE_TEXT: str = N_("This computer could not write what arrived: {reason}.")
NO_SPLIT_TEXT: str = N_("This connection sends a file in one piece.")
NO_LINKS_TEXT: str = N_("This server can't make links over this connection.")
NO_HARD_LINKS_TEXT: str = N_("This server makes symbolic links only.")
NO_COPY_TEXT: str = N_("This server can't copy a file on itself. You can download it and upload it under the new name instead.")
HALF_COPY_LEFT_TEXT: str = N_("The unfinished copy {path} could not be removed; you can delete it once the connection is back.")
NO_ATOMIC_TEXT: str = N_("This server can't replace a name in one step.")
NO_PASSWORD_TEXT: str = N_("The password can be changed only on an SFTP connection with a shell.")
NO_READ_TEXT: str = N_("This connection can't read a file into memory.")
TOO_LARGE_TEXT: str = N_("This file is larger than {most} bytes, so it was not read.")
NO_CHECKSUM_TEXT: str = N_("This server computes no checksums over this connection.")
FIND_PRINTF: str = "find-printf"  # the tool name of a find that prints the size of each file (GNU), detected with the tools (FE-02)
KeepGoing = Callable[[], bool]  # asked before every block: False stops the work at once
Progress = Callable[[int], None]  # bytes done since the last call; it may raise to stop the transfer
Limit = int | Callable[[], int]  # KB per second, 0 for none; a function is asked again for every block, so a change takes effect at once
RECYCLE_STAMP: str = "%Y-%m-%d %H-%M-%S"  # added to a name the recycle folder holds already (FO-05)
HOLDS_RECYCLE_TEXT: str = N_("This folder holds the recycle folder {folder}, so it can't be moved into it. Delete what is in it, or choose another recycle folder on the Server page of the connection.")
LIMIT_STEP_SECONDS: float = 0.2  # a pause for the limit is cut in steps this long, so a stop or a new limit is never kept waiting


def limit_now(limit: Limit) -> int:
    """The limit at this moment, in KB per second; 0 for none. A number from input is never below 0."""
    return max(0, limit() if callable(limit) else limit)


def limit_pauses(limit: Limit, amount: int) -> Iterator[float]:
    """The pauses after amount bytes that keep the transfer within the limit, each at most LIMIT_STEP_SECONDS. The limit is asked again
    before each, so a raised limit shortens the rest and none ends it. After each pause the caller asks progress with 0 bytes, which raises
    when the transfer was stopped meanwhile."""
    owed = float(amount)
    while owed > 0:
        now = limit_now(limit)
        if not now:
            return
        step = min(LIMIT_STEP_SECONDS, owed / (now * 1024))
        yield step
        owed -= step * now * 1024


@dataclass(frozen=True)
class RemoteEntry:
    name: str
    is_folder: bool
    size: int = 0
    modified: float | None = None
    permissions: str = ""
    owner: str = ""
    group: str = ""
    is_link: bool = False
    link_target: str = ""
    size_known: bool = True  # False when the server gave no size, or one that is no number: size is then 0 and means nothing
    kind_known: bool = True  # False when only its being there is known (a folder that can't be read): file or folder, nobody knows
    special: bool = False  # neither a file nor a folder (a pipe, a socket or a device), as far as the server tells: nothing to fetch


class Swapped(Enum):
    """What became of the old file once a new one took its place."""

    REMOVED = "removed"
    NOT_REMOVED = "not removed"  # it could not be removed: it stays under its aside name
    CHANGED = "changed"  # it changed after it was agreed to be replaced: it stays under its aside name, never removed


def _same_file(now: RemoteEntry, old: RemoteEntry) -> bool:
    """now is still old as far as the server tells: a file, of the same size and date where both are known."""
    if now.is_folder or not now.kind_known:
        return False
    if now.size_known and old.size_known and now.size != old.size:
        return False
    return now.modified is None or old.modified is None or now.modified == old.modified


@dataclass(frozen=True)
class Capabilities:
    """What this connection can do, found out on connecting (D-016). Nothing is assumed."""

    shell: bool = False  # POSIX commands can run on the server
    system: str = ""
    tools: frozenset[str] = field(default_factory=frozenset[str])
    is_root: bool = False
    resume: bool = False  # a file can be continued at an offset (FB-02)
    timestamps: bool = False  # the date of a file can be set (FB-05)
    rights: bool = False  # the permissions of a file can be set (FB-06)
    cut: bool = False  # a file on the server can be cut back to a length, so a broken-off append can be undone (FB-03)
    durable: bool = False  # the server confirms on request that a file is on its disk (SFTP's fsync@openssh.com)
    server_copy: bool = False  # a file can be copied on the server without a shell: SFTP's copy-data, or FTP's SITE CPFR and CPTO (FM-06)
    symlinks: bool = False  # a symbolic link can be made through the protocol (FM-05)
    hardlinks: bool = False  # a hard link can be made through the protocol (SFTP's hardlink@openssh.com or version 6)
    atomic_rename: bool = False  # a rename replaces its target in one step (SFTP's posix-rename@openssh.com)
    checksums: frozenset[str] = field(default_factory=frozenset[str])  # what the protocol hashes on the server without a shell (FE-01)

    def has(self, tool: str) -> bool:
        return self.shell and tool in self.tools


@dataclass(frozen=True)
class CommandResult:
    status: int
    output: str
    errors: str


@dataclass(frozen=True)
class ServerInfo:
    """What a connection tells about itself (FP-03): each value as label and text, in the order shown; a value that can't be known is
    left out here and said as unknown by the window."""

    protocol: str = ""  # "SFTP version 3", "FTP over TLS", "FTP"
    software: str = ""  # what the server says it is: the SSH banner, or the FTP greeting and SYST
    encryption: tuple[tuple[str, str], ...] = ()  # cipher, MAC, key exchange, compression, TLS version
    identity: tuple[tuple[str, str], ...] = ()  # the host key and its fingerprint, or the TLS certificate
    offers: tuple[str, ...] = ()  # the extensions or features the server offers, as it names them


@dataclass(frozen=True)
class FreeSpace:
    """The room in a folder of the server, in bytes, as the server tells it; None where it does not."""

    available: int | None
    total: int | None
    how: str  # how it was found: "statvfs@openssh.com", "df", "AVBL"


def checksum_from(text: str, algorithm: str) -> str | None:
    """A checksum a server sent is input (OR-15): only hex digits of the length the algorithm gives are one; it is kept in lower case."""
    found = text.strip().lower()
    length = CHECKSUM_HEX_LENGTHS.get(algorithm)
    if length is None or len(found) != length or any(character not in "0123456789abcdef" for character in found):
        return None
    return found


def size_from(value: object) -> int | None:
    """A number of bytes from a server is input: only a whole number from 0 up is one (OR-15)."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**63 else None


HOST_KEY_KIND: str = "host key"  # the key of the server a connection is for
JUMP_HOST_KIND: str = "jump host key"  # the key of the server it goes through (FK-04)
CERTIFICATE_KIND: str = "certificate"  # the certificate of an FTP server over TLS
CONNECTION_KIND: str = "connection"  # an FTP connection that is not encrypted at all
KIND_WORDS: dict[str, str] = {HOST_KEY_KIND: N_("host key"), JUMP_HOST_KIND: N_("jump host key"), CERTIFICATE_KIND: N_("certificate"), CONNECTION_KIND: N_("connection")}  # as the person reads them
HOST_KEY_KINDS: frozenset[str] = frozenset({HOST_KEY_KIND, JUMP_HOST_KIND})  # the kinds that are written among the known hosts (FK-04)


class UnknownServer(ChronoFtpError):
    """The server's identity is not known yet: the person decides (OR-19). It holds what to show and what to remember."""

    def __init__(self, kind: str, fingerprint: str, to_remember: str, text: str = "", fingerprints: Sequence[tuple[str, str]] = (), where: str = "") -> None:
        super().__init__(text or _("This server's {kind} is new to Chrono FTP.").format(kind=_(KIND_WORDS[kind]) if kind in KIND_WORDS else kind))
        self.kind: str = kind
        self.where: str = where  # the host this key belongs to, as the person reads it: not always the server of the connection (FK-04)
        self.fingerprint: str = fingerprint
        self.to_remember: str = to_remember
        self.fingerprints: tuple[tuple[str, str], ...] = tuple(fingerprints) or ((kind.title(), fingerprint),)  # every form of it, each with its name (FK-08)


class LocalFile:
    """A file on this computer in a copy: whatever fails in it (opening, reading, writing, moving the position, cutting, closing) is this
    computer's problem, never a refusal of the server nor a refused continuation, and the text says so. SFTP and FTP both use it."""

    def __init__(self, path: str, mode: str, writing: bool) -> None:
        self.writing: bool = writing
        try:
            self.file: BinaryIO = cast(BinaryIO, Path(path).open(mode))
        except FileExistsError as error:
            raise NameTaken(_(NAME_TAKEN_TEXT)) from error  # made only where nothing was (mode x): something has that name now
        except OSError as error:
            raise self._problem(error) from error

    def _problem(self, error: OSError) -> LocalActionFailed:
        reason = error.strerror or str(error)
        return LocalWriteFailed(_(LOCAL_WRITE_TEXT).format(reason=reason)) if self.writing else LocalReadFailed(_(LOCAL_READ_TEXT).format(reason=reason))

    def read(self, size: int = -1, /) -> bytes:
        try:
            return self.file.read(size)
        except OSError as error:
            raise self._problem(error) from error

    def write(self, data: bytes) -> None:
        try:
            self.file.write(data)
        except OSError as error:
            raise self._problem(error) from error

    def seek(self, offset: int, whence: int = 0) -> int:
        try:
            return self.file.seek(offset, whence)
        except OSError as error:
            raise self._problem(error) from error

    def truncate(self, size: int) -> None:
        try:
            self.file.truncate(size)
        except OSError as error:
            raise self._problem(error) from error

    def __enter__(self) -> "LocalFile":
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: object) -> None:
        try:
            self.file.close()  # also writes what is still in the buffer
        except OSError as problem:
            if kind is None:
                raise self._problem(problem) from problem  # with another error under way, that one is what happened


NAME_BYTES: int = 255  # the longest name a folder holds, in bytes, here and on the servers (as UTF-8, with the real bytes kept)
HASH_LENGTH: int = 8  # hex digits of the full name's hash in a shortened name of our own


def own_name(name: str, extra: str) -> str:
    """A name of our own made from a real one (a part file, an aside copy, a kept version): name with extra after it, which ends in our
    suffix. Where that would be longer than a folder can hold, only the part taken from the real name is shortened, at a whole
    character, and the first digits of the full name's hash keep it its own: two long names that start alike never share it."""
    whole = name + extra
    if len(_stored(whole)) <= NAME_BYTES:
        return whole
    mark = "~" + hashlib.sha256(_stored(name)).hexdigest()[:HASH_LENGTH]
    room = NAME_BYTES - len(_stored(mark + extra))
    kept, used = "", 0
    for character in name:
        size = len(_stored(character))
        if used + size > room:
            break
        kept, used = kept + character, used + size
    return kept + mark + extra


def _stored(text: str) -> bytes:
    """A name as a folder stores it: UTF-8, and a byte that is no UTF-8 as itself (it was kept through surrogates)."""
    return text.encode("utf-8", "surrogateescape")


def safe_name(name: str) -> bool:
    """A name from a server is input: one with a slash or a parent step could write outside the folder it is copied to."""
    return bool(name) and name not in (".", "..") and "/" not in name and "\\" not in name and "\0" not in name


def shown_name(name: str) -> str:
    """What the screen shows. Names keep the bytes of the server through surrogates, so an action reaches the real file; Qt can't hold those."""
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def log_listing(log: SessionLog, entries: list[RemoteEntry], left_out: list[str]) -> None:
    """Every entry of a listing in the session log, at the detailed level (FP-02)."""
    if not log.wanted(DETAILED):
        return
    lines: list[str] = []
    for entry in entries:
        kind = "folder" if entry.is_folder else "special" if entry.special else "file"
        size = str(entry.size) if entry.size_known else "?"
        link = f" -> {entry.link_target}" if entry.is_link else ""
        lines.append(f"{entry.name}{link}  {kind}  {size}  {entry.permissions or '-'}  {entry.owner or '-'}:{entry.group or '-'}  {entry.modified if entry.modified is not None else '-'}")
    lines.extend(f"{name}  left out: a name that can't be handled safely" for name in left_out)
    log.answered_lines(lines)


def joined(folder: str, name: str) -> str:
    return str(PurePosixPath(folder) / name)


def normalized(path: str) -> str:
    """A server path as typed, in its one form: /a/, /a//, /a/./ are all /a. A .. is left to the server: through a link it may lead
    elsewhere than the text before it says."""
    parts = [part for part in path.split("/") if part not in ("", ".")]
    joined_parts = "/".join(parts)
    return "/" + joined_parts if path.startswith("/") else joined_parts or "."


def recycled_name(name: str, taken: Callable[[str], bool], moment: float) -> str:
    """The name a file gets in the recycle folder: its own, or, where that is taken, with the time added before its extension (FO-05)."""
    if not taken(name):
        return name
    stamp = time.strftime(RECYCLE_STAMP, time.localtime(moment))
    stem, dot, extension = name.rpartition(".")
    stem, extension = (stem, dot + extension) if dot and stem else (name, "")
    candidate, number = f"{stem} ({stamp}){extension}", 2
    while taken(candidate):  # two in the same second
        candidate, number = f"{stem} ({stamp} {number}){extension}", number + 1
    return candidate


def recycle_folder_path(typed: str, home: str) -> str:
    """The recycle folder as a full path: one typed without a slash first lies in the home folder; empty where there is none (FO-05)."""
    folder = typed.strip()
    if not folder:
        return ""
    return normalized(folder if folder.startswith("/") else joined(home or "/", folder))


def in_recycle_folder(path: str, folder: str) -> bool:
    """Whether path is the recycle folder or lies in it: deleting there deletes for real, which is how the folder is emptied (FO-05)."""
    path = normalized(path)
    return bool(folder) and (path == folder or path.startswith(folder.rstrip("/") + "/"))


def run_login_commands(log: SessionLog, commands: Sequence[str], run_one: Callable[[str], str]) -> None:
    """The commands after login, in their order (FO-05). run_one gives the server's complaint, empty when it agreed; a command that fails
    is written to the session log and stops nothing, not the login and not the commands after it."""
    for command in commands:
        log.asked(f"command after login: {command}")
        try:
            complaint = run_one(command)
        except (ChronoFtpError, OSError, EOFError, ValueError) as error:
            complaint = str(error) or type(error).__name__
        if complaint:
            log.failed(f"the command after login failed: {complaint}")


def parent_of(path: str) -> str:
    return str(PurePosixPath(path).parent)


class RemoteConnection(ABC):
    """One login on one server. Every method blocks, so the window calls them from a worker (D-019)."""

    capabilities: Capabilities = Capabilities()
    encrypted: bool = True  # False only for FTP without TLS, which the person chose (OR-19)
    log: SessionLog = QUIET  # what is asked and answered, where the person switched the log on (FP-02)
    password_changed_at_login: bool = False  # the server said the password had expired and took the new one at the login (FK-06)
    recycle_folder: str = ""  # as the person typed it on the Server page; empty: a delete deletes (FO-05)

    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def home(self) -> str: ...

    @abstractmethod
    def list_folder(self, path: str) -> list[RemoteEntry]: ...

    @abstractmethod
    def rename(self, old: str, new: str) -> None: ...

    @abstractmethod
    def make_folder(self, path: str) -> None: ...

    @abstractmethod
    def delete(self, path: str, is_folder: bool) -> None: ...

    @abstractmethod
    def download(self, remote: str, local: str, progress: Progress, limit: Limit = 0, offset: int = 0, append: bool = False, exclusive: bool = False) -> None:
        """One file; limit is in KB per second, 0 for no limit. progress is called only for bytes written in order from the start (or from
        offset), so their sum is a length that is known to be there. offset: a resume: the target keeps its first offset bytes, anything
        after them goes, and the source from offset on is written there. append: the whole source is written after the end of the target."""

    @abstractmethod
    def upload(self, local: str, remote: str, progress: Progress, limit: Limit = 0, offset: int = 0, append: bool = False, exclusive: bool = False) -> None: ...

    @abstractmethod
    def check(self) -> None:
        """Raises ConnectionLost when the connection is gone (D-029)."""

    def follows_folder_links(self) -> bool:
        """Whether a download and a folder size go into a link to a folder (FL-07): the connection's own setting."""
        return False

    def keep_alive(self) -> None:
        """Asked of an idle connection every few seconds: it keeps itself alive as its keepalive says, and raises ConnectionLost when it
        finds itself gone (FL-03)."""
        self.check()

    def run(self, command: str) -> CommandResult:
        raise NotImplementedError

    def run_streamed(self, command: str, keep_going: KeepGoing, each: Callable[[str], None], separator: str = "\n") -> bool:
        """A command whose output is handed to each, one record (ended by separator) at a time, as it comes where the connection can
        (FN-01); False when keep_going said stop. Where a connection can't hand it over as it comes, it comes when the command ends."""
        result = self.run_stoppable(command, keep_going)
        if result is None:
            return False
        for record in result.output.split(separator):
            if record:
                each(record)
        return True

    def server_time(self, moment: float | None) -> float | None:
        """A time the server gave as UTC outside a listing (find), as this connection shows the times of its listings (FL-05)."""
        return moment

    def run_stoppable(self, command: str, keep_going: KeepGoing) -> CommandResult | None:
        """A command that may run long (a count or checksums of a large tree): None when keep_going said stop before it ended, and the
        command is then ended on the server where the connection can. Where a connection can't end a command early, it is run."""
        return self.run(command)

    def run_briefly(self, command: str, seconds: float) -> CommandResult:
        """A command that should answer at once (a list of names); one that takes longer than seconds is ended and refused
        (RemoteActionFailed), while the connection itself goes on. Where a connection can't end a command early, it is run."""
        return self.run(command)

    def resolved(self, path: str) -> str | None:
        """Where a link really leads; None when the protocol can't tell."""
        return None

    def set_mode(self, path: str, mode: str) -> None:
        """Gives a file back its permissions; a server that can't do this is left as it is."""

    def set_rights(self, path: str, mode: str) -> None:
        """The rights the person chose (FB-06); a refusal is raised, so the person's choice to ignore it decides."""
        raise RemoteActionFailed(_(NO_RIGHTS_TEXT))

    def set_time(self, path: str, modified: float) -> None:
        """The date of a file or folder (FB-05); a refusal is raised."""
        raise RemoteActionFailed(_(NO_TIME_TEXT))

    def file_size(self, path: str) -> int | None:
        """The size of a file as the server has it now; None when the server can't tell it, also when its folder can't be read."""
        try:
            found = self.fresh_details(path)
        except ConnectionLost:
            raise
        except RemoteActionFailed:
            return None
        if found is None or found.is_folder:
            raise RemoteActionFailed(_(GONE_TEXT))
        return found.size if found.size_known else None

    def name_taken(self, path: str) -> bool:
        """Whether something has this name this moment, for a name about to be used."""
        return self.fresh_details(path) is not None

    def list_folder_all(self, path: str) -> tuple[list[RemoteEntry], list[str]]:
        """The listing, and the names it leaves out because they can't be handled safely (a slash, a backslash, a NUL): a transfer fails
        each of those on its own, never in silence."""
        return self.list_folder(path), []

    def fresh_details(self, path: str) -> RemoteEntry | None:
        """As details, read from the server this moment, never from a listing kept earlier: for every check of whether something changed."""
        return self.details(path)

    def details_or_refusal(self, path: str) -> RemoteEntry | None:
        """As details, but None only where the server says the name is not there; a server that refuses to tell raises
        RemoteActionFailed. Where a connection can't tell the two apart, this is details."""
        return self.details(path)

    def details(self, path: str) -> RemoteEntry | None:
        """One file or folder as the server has it now; None when it is not there."""
        parent, name = path.rsplit("/", 1) if "/" in path else ("", path)
        return next((entry for entry in self.list_folder(parent or "/") if entry.name == name), None)

    def revive(self) -> None:
        """Makes sure the login still works, logging in again where that needs nothing from the person; raises ConnectionLost when it is
        gone for good. A connection that can't drop on its own (SSH keeps itself alive) does nothing."""

    def make_durable(self, path: str) -> None:
        """Asks the server to put this file on its disk, where the protocol offers it; elsewhere nothing happens. A refusal is raised."""

    def cut(self, path: str, length: int) -> None:
        """The file is cut back to length; only where capabilities.cut says the server can."""
        raise RemoteActionFailed(_(NO_CUT_TEXT))

    def remove_empty_folder(self, path: str) -> None:
        """Only an empty folder: one that still holds something is refused, never emptied (FB-08)."""
        raise RemoteActionFailed(_(NOT_EMPTY_TEXT))

    def swap_in(self, temporary: str, target: str, old: RemoteEntry, kept: str = "") -> Swapped:
        """A finished temporary file takes the place of the target. The old file is only moved aside, to kept (a free name the caller
        chose), until the new one stands, so at every moment one of them is there under a name, and the new file keeps the old one's
        permissions. Nothing that was there before under kept is ever touched: the caller makes sure the name is free. What was moved
        aside is removed only while it is still old (its size and date, where the server tells them): something else may have saved
        the target between the caller's last look and the move, and that version is never removed."""
        kept = kept or joined(parent_of(target), own_name(target.rsplit("/", 1)[-1], OLD_SUFFIX))
        if old.permissions:
            self.set_mode(temporary, old.permissions)  # before it has the real name, so it is never there with other permissions
        self.rename(target, kept)
        try:
            self.rename(temporary, target)
        except RemoteActionFailed:
            self.rename(kept, target)
            raise
        try:
            aside = self.fresh_details(kept)
            if aside is not None and not _same_file(aside, old):
                return Swapped.CHANGED
            if not self.recycle(kept, target.rsplit("/", 1)[-1]):  # the old file goes to the recycle folder, where there is one (FO-05)
                self.delete(kept, False)
        except RemoteActionFailed:  # also a connection that broke off just now: the new file stands all the same
            return Swapped.NOT_REMOVED
        return Swapped.REMOVED

    def recycle_path(self) -> str:
        """The recycle folder as a full path, empty where there is none (FO-05)."""
        return recycle_folder_path(self.recycle_folder, self.home() if self.recycle_folder.strip() and not self.recycle_folder.strip().startswith("/") else "")

    def recycle(self, path: str, name: str = "") -> bool:
        """What is at path moves into the recycle folder, under name (its own where none is given), with the time added where that is
        taken there; the folder is made where it is missing. False: there is no recycle folder, or path is in it, so the caller deletes
        for real; that is how the recycle folder is emptied (FO-05)."""
        folder = self.recycle_path()
        path = normalized(path)
        if not folder or in_recycle_folder(path, folder):
            return False
        if folder.startswith(path.rstrip("/") + "/"):
            raise RemoteActionFailed(_(HOLDS_RECYCLE_TEXT).format(folder=shown_name(folder)))
        missing: list[str] = []
        probe = folder
        while probe not in ("", "/") and self.fresh_details(probe) is None:
            missing.append(probe)
            probe = parent_of(probe)
        for making in reversed(missing):
            self.make_folder(making)
        kept = recycled_name(name or path.rsplit("/", 1)[-1], lambda candidate: self.name_taken(joined(folder, candidate)), time.time())
        self.rename(path, joined(folder, kept))
        return True

    def place_new(self, temporary: str, target: str) -> None:
        """A finished temporary file takes a name nothing has, and never replaces what took that name meanwhile (NameTaken). This
        server's rename would replace it, so the name is looked up right before; something that takes it in that last moment is
        replaced all the same, a limit only a server that refuses to rename onto a name can close."""
        if self.details(target) is not None:
            raise NameTaken(_(NAME_TAKEN_TEXT))
        self.rename(temporary, target)

    def for_a_transfer(self) -> "RemoteConnection":
        """A connection for the transfer queue, so browsing goes on during a transfer."""
        return self

    def can_split(self, upload: bool) -> bool:
        """Whether one file can go in ranges, each over its own login (FC-05): download_range, upload_range and another_login work."""
        return False

    def another_login(self) -> "RemoteConnection":
        """A login of its own, with what this one logged in with, for one range of a split file. Raises ConnectionFailed (NoMoreLogins
        where the server takes no more at the moment)."""
        raise RemoteActionFailed(_(NO_SPLIT_TEXT))

    def download_range(self, remote: str, local: str, start: int, end: int, progress: Progress, limit: Limit = 0) -> None:
        """The bytes [start, end) of the server's file written at the same place in the file here, which exists already; nothing else of
        it is touched. progress is called only for bytes written in order from start."""
        raise RemoteActionFailed(_(NO_SPLIT_TEXT))

    def upload_range(self, local: str, remote: str, start: int, end: int, progress: Progress, limit: Limit = 0) -> None:
        """The bytes [start, end) of the file here written at the same place in the server's file, which exists already; as download_range."""
        raise RemoteActionFailed(_(NO_SPLIT_TEXT))

    def make_empty(self, remote: str) -> None:
        """An empty file made only where nothing is (NameTaken otherwise): the part a split upload writes its ranges into, and a new
        empty file (FM-07)."""
        raise RemoteActionFailed(_(NO_SPLIT_TEXT))

    def make_link(self, target: str, path: str, hard: bool = False) -> None:
        """A link at path that leads to target, only where nothing is: symbolic, or hard where capabilities.hardlinks says so (FM-05)."""
        raise RemoteActionFailed(_(NO_LINKS_TEXT))

    def replace_atomically(self, source: str, target: str) -> None:
        """source takes the name of target in one step, replacing it; only where capabilities.atomic_rename says so."""
        raise RemoteActionFailed(_(NO_ATOMIC_TEXT))

    def copy_file(self, source: str, target: str) -> None:
        """A copy of one file made by the server itself, only where nothing is (NameTaken otherwise); nothing travels through this
        computer (FM-06, D-027). Only where capabilities.server_copy says so."""
        raise RemoteActionFailed(_(NO_COPY_TEXT))

    def change_password(self, old: str, new: str) -> PasswordAnswer:
        """The password of this login changed on the server, by its own passwd (FM-10). Neither password is ever written anywhere."""
        raise RemoteActionFailed(_(NO_PASSWORD_TEXT))

    def read_file(self, path: str, most: int, keep_going: KeepGoing) -> bytes | None:
        """A small file read into memory, never onto the disk (FQ-02): its bytes, or None when keep_going said stop before the end. A file
        larger than most bytes is refused (RemoteActionFailed) once that many have come, whatever the listing said of its size."""
        raise RemoteActionFailed(_(NO_READ_TEXT))

    def checksum(self, path: str, algorithm: str, keep_going: KeepGoing = lambda: True) -> str | None:
        """The checksum of one file, computed by the server itself through the protocol, without a shell (FE-01), as lower-case hex;
        None when keep_going said stop before the server answered, which ends the request at once. Only for an algorithm in
        capabilities.checksums; a refusal, or an answer that is no checksum, is raised (RemoteActionFailed)."""
        raise RemoteActionFailed(_(NO_CHECKSUM_TEXT))

    def login_of_its_own(self) -> "RemoteConnection | None":
        """A login of its own for long requests (checksums), where this connection does one thing at a time, so the tab never waits for
        them; the caller closes it. None where long requests can run beside the others on this login. Raises ConnectionFailed
        (NoMoreLogins where the server takes no further login now)."""
        return None

    def server_info(self) -> ServerInfo:
        """What the connection tells about itself (FP-03); a connection that knows nothing of it tells nothing."""
        return ServerInfo()

    def free_space(self, path: str) -> FreeSpace | None:
        """The room in this folder, where the server tells it; None where it can't be known. Raises only ConnectionLost."""
        return None
