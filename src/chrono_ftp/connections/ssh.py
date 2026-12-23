import asyncio
import math
import re
import shlex
import socket
import struct
import time
import threading
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from concurrent.futures import CancelledError
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
from typing import BinaryIO, cast, override

import asyncssh
import asyncssh.sftp
from asyncssh.constants import FXP_EXTENDED_REPLY, FXP_STATUS
from asyncssh.packet import SSHPacket, String, UInt32, UInt64

from chrono_ftp.connections import proxy, sessionlog, sshlogin, trust
from chrono_ftp.connections.passwordchange import PASSWD_COMMAND, AskedTooOften, PasswordAnswer, PasswordTalk, shown_answer
from chrono_ftp.connections.base import HOST_KEY_KIND, JUMP_HOST_KIND, FIND_PRINTF, CHECKSUM_ALGORITHMS, NO_CHECKSUM_TEXT, TOO_LARGE_TEXT, FreeSpace, KeepGoing, ServerInfo, log_listing, size_from, HALF_COPY_LEFT_TEXT, NO_ATOMIC_TEXT, NO_COPY_TEXT, NO_HARD_LINKS_TEXT, NO_PASSWORD_TEXT, LOCAL_READ_TEXT, LOCAL_WRITE_TEXT, LocalFile, NAME_TAKEN_TEXT, NO_ROOM_TEXT, NO_TIME_TEXT, NOT_EMPTY_TEXT, SHORT_TEXT, Capabilities, CommandResult, Limit, Progress, RemoteConnection, RemoteEntry, UnknownServer, joined, limit_now, limit_pauses, run_login_commands, safe_name
from chrono_ftp.core import serveroptions, sshoptions
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.addresses import shortened
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.hashes import CHECKSUM_HEX_LENGTHS
from chrono_ftp.core.logrules import DEBUG, NORMAL
from chrono_ftp.core.errors import ChronoFtpError, ConnectionFailed, ConnectionLost, ContinuationRefused, LocalActionFailed, LocalReadFailed, LocalWriteFailed, LoginRefused, NameTaken, NotReached, PasswordExpired, RefusedForNow, RemoteActionFailed
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "ssh.py 1.0.79"

# --- Version history ----------------------------------------------------
# v1.0.79: Ready for asyncssh 2.25: the host key types a connection names and the old form of RSA, through sshlogin.LoginClient (D-127)
# v1.0.75: The commands after login run in the shell on every login, and the recycle folder is known (FO-05)
# v1.0.74: run_streamed hands every record of a find over as it comes; server_time shifts its times as the listings (FN-01)
# v1.0.72: The keepalive of the connection (off, keepalive messages or a dummy command, at its interval), links resolved or not, and the
#          time difference the person set added to every time the server gives and taken off a time set there (FL-03, FL-05, FL-07)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.58: A server that answered and then ended the login is never told as one that could not be reached: its own reason, that it
#          stopped answering, or that it ended the connection without a reason, with the algorithm lists as a possibility (D-111)
# v0.0.53: Every SSH option of the connection is used: the login is built by connections/sshlogin.py, a proxy socket by
#          connections/proxy.py, a jump host is a login of its own whose key is checked under its own name, the SFTP channel is opened
#          by Chrono FTP itself where a server command or a size of the person's own asks for it, a password the server says has
#          expired is changed at the login, and an unknown server is told with all three forms of its fingerprint (FK, D-106)
# v0.0.47: A connection that is in no list logs under a name of its own, so a tab from a pasted address never writes into the log of a
#          connection that carries the name that tab was given (FJ-11)
# v0.0.42: The checksum of a file through SFTP's check-file extension, where the server names it in its hello; the checksum tools, awk
#          and a find that prints sizes are detected with the other tools; a long command on the server is ended when told to stop
#          (FE-01, FE-02, FE-03); review round 1: a check-file request stops as soon as it is told to; checksums run on an SFTP channel
#          of their own over the same login, which a stop closes, so the tab's requests never wait behind the server's hashing; review
#          round 2: a stop ends the whole command on the server, its process group, not only its shell; a channel closed after its
#          connection leaves nothing behind; review round 3: the group is ended only where the shell printed itself as its leader, a
#          plain number above 1, in the kill form dash, bash and busybox take
# v0.0.39: A small file read into memory block by block, stopped as soon as it is told to, for the thumbnails (FQ-02)
# v0.0.38: The session log: the login, every SFTP request and command with the server's answer, transfers, and at the debug level the
#          encryption agreed and what the server offers; the passwords of the connection and of passwd are never written (FP-02); what
#          the connection tells about itself, and the free space of a folder through statvfs@openssh.com or df (FP-03)
# v0.0.37: Symbolic and hard links and a copy of a file on the server itself through SFTP, where the server offers them (copy-data,
#          hardlink@openssh.com); the password changed by the server's passwd in a terminal of its own, never written anywhere;
#          whether passwd is there is detected (FM-05, FM-06, FM-10); posix-rename and ln detected, for a link led elsewhere in one step;
#          a copy that fails removes the half copy it made; a name is taken also by a link that leads nowhere (lstat); passwd that
#          never says it is done, or a talk that breaks off, gives a calm and true message, never "no shell"; a line lost after both new
#          passwords were typed says the server may have taken the new one; a command that should answer at once is ended after a few
#          seconds, and the connection goes on; passwd gets 60 seconds per answer
# v0.0.13: The speed limit is asked again for every block, also in a copy that started without one, so a new limit takes effect at
#          once; its pauses are short steps, so a stop is never kept waiting; one range of a file and another login of its own, for a file
#          split over several connections (FC-05)
# v0.0.12: A transfer can continue at an offset or append; dates, rights, sizes and empty folders over SFTP (FB-02, FB-05, FB-06, FB-08);
#          a date SFTP can't carry is a refusal, not a failure of the transfer; a link to a file is listed with the size and date of
#          the file it leads to, which is what a transfer reads; every transfer goes block by block, so what progress counted is there
#          in order, and a continued file is first cut to where it continues; the details of one file; a refused rmdir says why.
#          Without a limit many requests travel at once again, as fast as asyncssh's own copy; only the bytes with no gap before them
#          count, and on a failure or a stop the file is cut to them; a copy is complete only when they reach the whole size; an append
#          is cut back on a failure or a stop (an upload's by its caller, only where nothing but it can be in the file); a file can be
#          cut back; a local read or write problem is this computer's; resolved lets a lost
#          connection through; every operation on this computer's file in a copy is this computer's problem (LocalFile, now in base.py);
#          a file is put on the server's disk by fsync where the server offers it, with no answer limit while the connection lives; a
#          new file never replaces what took its name meanwhile; a server without room refuses that one file for now; whether it can put
#          a file on its disk on request is known from the start; a temporary file is made only where nothing is (exclusive); a listing
#          says which names it left out; only a refused exclusive making of the file means its name is taken, never a failure while
#          writing; a part the server won't cut is a refused continuation; a failure it does not explain keeps the part; a download
#          asks for nothing more once the source ended, and every request that ended is a moment to see a Stop; a pipe, socket or
#          device is marked as such; a refusal to tell about a name is told apart from a name that is not there
# v0.0.6: Names that are not valid UTF-8 keep their real bytes, in paths and in commands
# v0.0.5: Initial: browse over SFTP and run commands over the same login (D-010); capabilities are detected (D-016)

CONNECT_SECONDS: float = 20.0
ANSWER_SECONDS: float = 60.0
CLOSE_SECONDS: float = 3.0
KEEPALIVE_SECONDS: float = 20.0
KEEPALIVE_TRIES: int = 3
COMMAND_SECONDS: float = 3600.0  # a recursive change on a big tree runs long
BLOCK_SIZE: int = 64 * 1024
HIGHEST_TIME: int = 2**32  # SFTP carries a date as an unsigned 32-bit number of seconds: from 1970 to 2106
IN_FLIGHT_BYTES: int = 4 * 1024 * 1024  # as asyncssh's own copy: about this much travels at once, in 16 to 128 requests
FEWEST_REQUESTS: int = 16
MOST_REQUESTS: int = 128
TOOLS: tuple[str, ...] = ("rsync", "find", "chown", "chmod", "cp", "mv", "rm", "sha256sum", "passwd", "ln", "df", "md5sum", "sha1sum", "sha224sum", "sha384sum", "sha512sum", "awk")
PROBE_MARK: str = "chrono-ftp-probe"
PROBE: str = f"echo {PROBE_MARK}; uname -s; id -u; for tool in " + " ".join(TOOLS) + f"; do command -v $tool >/dev/null 2>&1 && echo tool:$tool; done; find . -maxdepth 0 -printf '' >/dev/null 2>&1 && echo tool:{FIND_PRINTF}; exit 0"
PROBE_SECONDS: float = 15.0
FINGERPRINT_FORMS: tuple[str, ...] = ("sha256", "sha1", "md5")  # every form the window shows of a host key, newest first (FK-08)
DEFAULT_SSH_PORT: int = 22  # the port a known_hosts line leaves out
NO_PROXY_NAMED_TEXT: str = N_("This connection is set to go through a proxy, and no proxy is named. Chrono FTP did not connect, because nothing may go out beside the proxy you asked for. Name the proxy on the Proxy page of this connection.")
JUMP_KEY_WHAT: str = N_("the key file for the server this connection goes through")
CERTIFICATE_WHAT: str = N_("the certificate file of this connection")
FILE_NOT_READ: str = N_("Chrono FTP could not read {what} ({path}): {reason}. Put it right on the SSH pages of this connection, or clear it.")
CERTIFICATE_WITHOUT_KEY: str = N_("This connection names a certificate file and no key file. A certificate signs a key, so there is nothing for it to sign: name the key file it belongs to, or clear the certificate.")
CANNOT_GO_OUT_FROM: str = N_("Chrono FTP could not go out from the address {what} of this computer, so it did not connect. No network card of this computer has that address; change or clear it on the Network page of this connection.")
PROXY_COMMAND_FAILED: str = N_("The proxy command of this connection did not carry the connection: {said}. Put that command right on the Proxy page of this connection, or choose another way through.")
JUMP_NOT_REACHED: str = N_("Chrono FTP could not reach {where}, the server this connection goes through, so it did not reach the server behind it either. Check it on the Jump host page of this connection.")
SERVER_COMMAND_FAILED: str = N_("Chrono FTP logged in to this server, and the server command of this connection started no file transfer: {said}. Put that command right on the File transfer page of this connection, or clear it to use the server's own file transfer.")
JUMP_LOGIN_REFUSED: str = N_("The server this connection goes through, {where}, did not accept its login. Check the user, the key file and the password for it on the Jump host page of this connection.")
NO_PROXY_PORT_TEXT: str = N_("This connection is set to go through the proxy {where}, and no port is named for it. Chrono FTP did not connect, because nothing may go out beside the proxy you asked for. The usual port is 1080 for a SOCKS proxy and 3128 for an HTTP one; the people who run the proxy know which it uses.")
NO_PROXY_COMMAND_TEXT: str = N_("This connection is set to go through a command on this computer, and no command is named. Chrono FTP did not connect, because nothing may go out beside the proxy you asked for. Name the command on the Proxy page of this connection.")
PIN_FOR_ANOTHER_ADDRESS: str = N_("This connection trusts one host key of its own, and that key was kept for {said}, not for the server this connection now reaches. Use the remembered keys again on the Host key page of this connection, and Chrono FTP will ask you about this server once.")
NOT_THE_PINNED_KEY: str = N_("This connection trusts one host key of its own, and this server showed another one, so Chrono FTP did not connect. If you know why the server's key changed, use the remembered keys again on the Host key page of this connection.")
JUMP_NEW_TEXT: str = N_("The host key of the server this connection goes through is new to Chrono FTP.")
JUMP_CHANGED_TEXT: str = N_("The host key of the server this connection goes through has changed since you trusted it, so Chrono FTP did not connect. If you know why, remove its line from known_hosts.")
SFTP_SUBSYSTEM: str = "sftp"  # what an SSH server calls its own file transfer service
NO_OWN_CHANNEL_TEXT: str = N_("Chrono FTP can't open the file transfer the way this connection asks for it with the SSH software on this computer. Clear its server command and its packet and queue sizes to connect as every other connection does.")
BAD_KNOWN_HOSTS: str = N_("Chrono FTP could not read the trusted host keys in {path} ({reason}), so it did not connect: without them it can't tell whether this server is the one you trusted. Put that file right, or remove the line that is wrong.")
NO_SHARED_ALGORITHM_OURS: str = N_("This server accepts none of the algorithms this connection names. Clear the lists on the Algorithms page of this connection, and Chrono FTP will use the order the SSH software picks.")
NO_SHARED_ALGORITHM: str = N_("This server and Chrono FTP have no way of encrypting in common, so they could not agree on one. The server is probably set to allow only algorithms the SSH software on this computer does not have.")
BAD_SETTING_TEXT: str = N_("One of the SSH options of this connection can't be used: {said}. Change it on the SSH pages of this connection, or clear it to connect as every other connection does.")
EXPIRED_TEXT: str = N_("This server will not let you in until the password is changed.")
NEW_PASSWORD_REFUSED_TEXT: str = N_("The server did not take the new password, so your old one still stands. It may be too short or too much like the old one.")
CHANGED_TEXT: str = N_("This server's host key has changed since you trusted it, so Chrono FTP did not connect. If you know why, remove its line from known_hosts.")
NOT_REACHED_TEXT: str = N_("The server could not be reached. Please check the host and the port.")
# The server answered, so the host and the port are right; what is known is said, and nothing more (D-111, OR-23)
CLOSED_TEXT: str = N_("The server ended the connection during the login without saying why.")
CLOSED_SAID_TEXT: str = N_("The server ended the connection during the login: {said}")
STOPPED_TEXT: str = N_("The server answered, then stopped answering during the login.")
SFTP_REFUSED_TEXT: str = N_("The server accepted the login, but did not start its file transfer service (SFTP): {said}")
LISTS_HINT_TEXT: str = N_(" This connection names its own algorithms; if the server accepts none of them it may end the connection this way. Clearing the lists on the Algorithms page lets Chrono FTP use the order the SSH software picks.")
LOGIN_TEXT: str = N_("The server did not accept this login. Please check the user, password or key file.")


NOT_CUT_TEXT: str = N_("The server would not cut the unfinished copy back to where it was to be continued.")
STOPPED_TAKING_TEXT: str = N_("The server stopped this file ({reply}) and does not say why; perhaps it has no room. The other files go on; you can send this one again later.")
LOST_TEXT: str = N_("The connection to the server was lost.")
SLOW_COMMAND_TEXT: str = N_("it did not answer within {seconds} seconds")
PASSWORD_READ_BYTES: int = 4096
PASSWORD_ANSWER_SECONDS: float = 60.0  # per answer of passwd: a slow PAM or LDAP check may take a while
PASSWORD_REFUSED_TEXT: str = N_("The server did not change the password and gave no reason. The old password still works.")
PASSWORD_NO_ANSWER_TEXT: str = N_("The server did not answer in time, so the password was left as it was.")
PASSWORD_NO_SESSION_TEXT: str = N_("The server opened no session to run passwd, so the password was left as it was.")
PASSWORD_FAILED_TEXT: str = N_("The talk with passwd broke off ({reason}), so the server did not confirm a change; your stored password was left as it was.")
PASSWORD_UNKNOWN_TEXT: str = N_("The server did not say whether the password changed, and it may have taken the new one. Your stored password was left as it was; if the old password is refused at the next login, type the new one there.")
LOST_ERRORS: tuple[type[BaseException], ...] = (asyncssh.ConnectionLost, asyncssh.SFTPConnectionLost, asyncssh.SFTPNoConnection, ConnectionError)
CHECK_FILE_EXTENSIONS: frozenset[str] = frozenset({"check-file", "check-file-name"})  # the draft names the first; some servers the second
CHECK_FILE_REQUEST: bytes = b"check-file-name"
HELLO_EXTENSIONS: str = "_chrono_ftp_hello_extensions"  # where a client handler keeps every extension name of the server's hello
STOP_STEP_SECONDS: float = 0.2  # a long command looks this often whether it is to stop
PID_MARK: str = "chrono-ftp-pid:"  # the first line of a stoppable command: the number of its shell and of that shell's process group
GROUP_LINE: str = (  # the shell's own number ($$) and its process group, by ps or else /proc; the group may be empty where neither tells
    'chrono_ftp_group=$(ps -o pgid= -p $$ 2>/dev/null); [ -n "$chrono_ftp_group" ] || chrono_ftp_group=$(cut -d" " -f5 /proc/$$/stat 2>/dev/null); '
    f'printf \'{PID_MARK}%s %s\\n\' "$$" "$chrono_ftp_group"; '
)
PROCESS_NUMBER: re.Pattern[str] = re.compile(r"[1-9][0-9]{0,9}")
ODD_CHECKSUM_TEXT: str = N_("The server's answer to the checksum request was not a checksum.")
OTHER_CHECKSUM_TEXT: str = N_("This server computes {used} checksums over SFTP, not {wanted}.")
NO_CHANNEL_TEXT: str = N_("The server opened no further SFTP channel.")


DF_LINE: re.Pattern[str] = re.compile(r"\s([0-9]{1,18})\s+([0-9]{1,18})\s+([0-9]{1,18})\s+[0-9]{1,3}%\s")  # blocks, used, available, capacity
DF_BLOCK: int = 1024  # df -k counts in blocks of this size
EXTENSIONS: tuple[tuple[str, str], ...] = (  # what asyncssh learnt from the server's hello, by the name the server gave it
    ("_supports_posix_rename", "posix-rename@openssh.com"),
    ("_supports_statvfs", "statvfs@openssh.com"),
    ("_supports_fstatvfs", "fstatvfs@openssh.com"),
    ("_supports_hardlink", "hardlink@openssh.com"),
    ("_supports_fsync", "fsync@openssh.com"),
    ("_supports_lsetstat", "lsetstat@openssh.com"),
    ("_supports_limits", "limits@openssh.com"),
    ("_supports_copy_data", "copy-data"),
)


def space_from_df(output: str) -> FreeSpace | None:
    """The room df -Pk tells: the last line holds the numbers, whatever the name of the file system before them. Input (OR-15)."""
    lines = [line for line in output.splitlines() if line.strip()]
    found = DF_LINE.search(lines[-1] + " ") if len(lines) >= 2 else None
    if found is None:
        return None
    total, available = int(found.group(1)), int(found.group(3))
    return FreeSpace(size_from(available * DF_BLOCK), size_from(total * DF_BLOCK), "df")


def _remember_hello_extensions() -> None:
    """asyncssh reads every extension the server names in its hello and keeps only those it uses itself; check-file is not among them.
    Each name passes its log step, so that step also keeps the names on the handler, where connect reads them (FE-01, D-016). Where a
    later asyncssh has no such step, no extension beyond its own is seen as offered: nothing is assumed."""
    handler_class = asyncssh.sftp.SFTPClientHandler
    original = cast("Callable[[object, list[tuple[bytes, bytes]]], None] | None", getattr(handler_class, "_log_extensions", None))
    if original is None or getattr(original, HELLO_EXTENSIONS, False):
        return

    def remembering(handler: object, extensions: list[tuple[bytes, bytes]]) -> None:
        setattr(handler, HELLO_EXTENSIONS, tuple(name.decode("ascii", "replace") for name, _data in extensions))
        original(handler, extensions)

    setattr(remembering, HELLO_EXTENSIONS, True)
    setattr(handler_class, "_log_extensions", remembering)


_remember_hello_extensions()


def hello_extensions(sftp: object) -> tuple[str, ...]:
    """The extension names of the server's hello, as the server wrote them."""
    names: object = getattr(getattr(sftp, "_handler", None), HELLO_EXTENSIONS, ())
    return tuple(name for name in cast(tuple[object, ...], names) if isinstance(name, str)) if isinstance(names, tuple) else ()


def group_kill_command(line: str) -> str:
    """The command that ends every process of a stopped command on the server, from the first line its shell printed: only where that
    shell is the leader of its own process group (its number and its group are one), and that number is a plain decimal above 1, so
    the stop never reaches another group, every process of the login (-1) or the group of the killing shell (0). Empty otherwise: the
    stop then sends the SSH signal and closes the channel alone (NEVER DAMAGE A SERVER). `kill -TERM -N` is the form dash, bash and
    busybox all take."""
    if not line.startswith(PID_MARK):
        return ""
    parts = line.removeprefix(PID_MARK).split()
    if len(parts) != 2 or parts[0] != parts[1] or PROCESS_NUMBER.fullmatch(parts[0]) is None or int(parts[0]) <= 1:
        return ""
    return f"kill -TERM -{parts[0]} 2>/dev/null"


def _operation(work: object) -> str:
    """The name of an SFTP request, as asyncssh names its call: readdir, stat, rename."""
    return str(getattr(work, "__qualname__", "request")).rsplit(".", 1)[-1]


def _answer_of(result: object) -> str:
    if isinstance(result, list):
        return f"{len(cast(list[object], result))} names"
    if isinstance(result, (str, bytes)):
        return _text(result)
    return "done"


SPECIAL_TYPES: frozenset[int] = frozenset({asyncssh.FILEXFER_TYPE_FIFO, asyncssh.FILEXFER_TYPE_SOCKET, asyncssh.FILEXFER_TYPE_CHAR_DEVICE, asyncssh.FILEXFER_TYPE_BLOCK_DEVICE, asyncssh.FILEXFER_TYPE_SPECIAL})


def _special(attributes: asyncssh.SFTPAttrs) -> bool:
    """Neither a file nor a folder: a pipe, a socket or a device. Reading one could wait forever, so it is never fetched."""
    return attributes.type in SPECIAL_TYPES


def _modes(permissions: int | None) -> str:
    return "" if permissions is None else format(permissions & 0o7777, "04o")


def sendable(command: str) -> str:
    """A command travels as strict UTF-8. One with a name that is not valid UTF-8 goes as plain digits, and the shell makes the real bytes."""
    try:
        command.encode("utf-8")
        return command
    except UnicodeEncodeError:
        digits = "".join(f"\\0{byte:03o}" for byte in command.encode("utf-8", "surrogateescape"))
        return f"eval \"$(printf '%b' '{digits}')\""


def _text(value: bytes | str | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "surrogateescape")
    return value or ""


class Prefix:
    """The bytes confirmed written in order from start. Requests travel together and may end in any order: a range that ends early waits
    until every range before it has ended too, so progress only ever counts bytes with no gap before them."""

    def __init__(self, start: int, progress: Progress) -> None:
        self.end: int = start
        self.progress: Progress = progress
        self.waiting: dict[int, int] = {}

    def written(self, place: int, length: int) -> None:
        self.waiting[place] = length
        grown = 0
        while self.end in self.waiting:
            length = self.waiting.pop(self.end)
            if length == 0:
                break  # the source ended earlier than its size said: nothing after this is in order
            self.end += length
            grown += length
        self.progress(grown)  # also 0: every request that ended is a moment to see a Stop, not only one that grew the bytes in order


async def _cut_to(remote: asyncssh.SFTPClientFile, offset: int) -> None:
    """A part cut to where it is continued. A server that won't cut it refuses the continuation: the file starts again from the
    beginning, and the part goes."""
    try:
        await remote.truncate(offset)
    except (asyncssh.SFTPOpUnsupported, asyncssh.SFTPFailure, asyncssh.SFTPPermissionDenied) as error:
        raise ContinuationRefused(_(NOT_CUT_TEXT)) from error

class CreateRefused(Exception):
    """The server refused to make a file only where nothing is: the name may be taken, or making it there is not allowed."""


async def _opened(sftp: asyncssh.SFTPClient, target: str, mode: str) -> asyncssh.SFTPClientFile:
    """A file of the server opened in mode; with x (made only where nothing is) a refusal is told apart from any later failure."""
    try:
        return await sftp.open(target, mode)
    except (asyncssh.SFTPFailure, asyncssh.SFTPFileAlreadyExists, asyncssh.SFTPPermissionDenied) as error:
        if "x" in mode:
            raise CreateRefused() from error
        raise


KEX: str = "key exchange"  # what asyncssh calls the choice of the key exchange


def _closed(carried: object) -> None:
    """A socket a proxy opened that nothing took over, closed. Nothing is ever left hanging on a failure (OR-15)."""
    if isinstance(carried, socket.socket):
        carried.close()


@dataclass
class _Way:
    """How one host is reached for a look at its key: exactly the path the login itself takes (FK-03, FK-04)."""

    family: int | None = None
    local_addr: tuple[str, int] | None = None
    tunnel: asyncssh.SSHClientConnection | None = None
    proxy_command: list[str] | None = None
    sock: socket.socket | None = None


class _OurClient(sshlogin.LoginClient):
    """What the SSH library asks of Chrono FTP during a login to the server itself. Two things beside what every login asks:

    It notes the key exchange the connection agrees on, because asyncssh forgets it once the keys are made and the server information
    shows it (FP-03); a version of asyncssh that chooses another way leaves it unknown, and nothing else changes.

    And where the connection says so, it answers a server that will not let the person in until the password is changed: the new one
    comes from whoever opened the connection, never from this module, which has no window to ask in (FK-06, AGENTS.md 4.3)."""

    def __init__(self, new_password: Callable[[str], str | None] | None = None) -> None:
        super().__init__()
        self.kex: str = ""
        self.new_password: Callable[[str], str | None] | None = new_password
        self.old_password: str = ""
        self.change_was_asked: bool = False
        self.password_was_changed: bool = False
        self.password_change_was_refused: bool = False
        self.conn: asyncssh.SSHClientConnection | None = None  # the login under way, to ask afterwards whether the server answered

    def server_answered(self) -> bool:
        """Whether the server's own greeting arrived: then it was reached, whatever ended the login after (D-111)."""
        return self.conn is not None and bool(self.conn.get_extra_info("server_version"))

    @override
    def password_change_requested(self, prompt: str, lang: str) -> tuple[str, str] | Awaitable[tuple[str, str]]:
        """The server says this password has expired. With no way to ask the person, or with the person saying no, the login is refused
        as it always was (FK-06). NotImplemented is what the SSH library's own documents ask for to refuse here, though its own
        annotation of this method does not name it, which is why it is cast."""
        self.change_was_asked = True
        if self.new_password is None:
            return cast(tuple[str, str], NotImplemented)
        wanted = self.new_password(prompt)
        if wanted is None:
            return cast(tuple[str, str], NotImplemented)
        return (self.old_password, wanted)

    @override
    def password_changed(self) -> None:
        self.password_was_changed = True

    @override
    def password_change_failed(self) -> None:
        self.password_change_was_refused = True

    @override
    def connection_made(self, conn: asyncssh.SSHClientConnection) -> None:
        super().connection_made(conn)
        self.conn = conn

    @override
    def algorithm_chosen(self, conn: asyncssh.SSHClientConnection, kind: str, chosen: bytes, offered: Sequence[bytes]) -> None:
        super().algorithm_chosen(conn, kind, chosen, offered)
        if kind == KEX:
            self.kex = chosen.decode("ascii", "replace")


class SshConnection(RemoteConnection):
    def __init__(
        self,
        connection: Connection,
        password: str | None = None,
        known_hosts: str | None = None,
        trusted_now: Sequence[str] = (),
        proxy_password: str | None = None,
        jump_password: str | None = None,
        new_password: Callable[[str], str | None] | None = None,
    ) -> None:
        self.connection: Connection = connection
        self.password: str | None = password
        self.known_hosts: str = known_hosts or str(trust.known_hosts_path())
        self.trusted_now: tuple[str, ...] = tuple(trusted_now)  # every host key the person trusted for this run only; never written (FK-08)
        self.proxy_password: str | None = proxy_password
        self.jump_password: str | None = jump_password
        self._jump: asyncssh.SSHClientConnection | None = None
        self.log = sessionlog.log_for(connection.name, connection.not_saved)
        self.log.hide(password)  # never written, whatever the level (OR-19)
        self.capabilities = Capabilities()
        self.recycle_folder = connection.server.recycle_folder  # FO-05
        self._loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
        self._thread: threading.Thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._closed: bool = False
        self._client: asyncssh.SSHClientConnection | None = None
        self._sftp: asyncssh.SFTPClient | None = None
        self._witness: _OurClient = _OurClient(new_password)
        self._last_kept_alive: float = time.monotonic()  # when the dummy command of the keepalive last went (FL-03)
        self._witness.old_password = password or ""
        self._own_channel: bool = False  # an SFTP channel of its own for long requests (SftpChannel): a stop closes it
        self._logged_in: bool = False  # the login under way got through, so a failure after it is the file transfer's (D-111)

    def _await[T](self, work: Coroutine[object, object, T], seconds: float | None = ANSWER_SECONDS) -> T:
        if self._closed:
            work.close()
            raise ConnectionLost(_(LOST_TEXT))
        try:
            future = asyncio.run_coroutine_threadsafe(work, self._loop)
        except RuntimeError as error:  # the loop of the login is closed: a channel that outlived its connection
            work.close()
            raise ConnectionLost(_(LOST_TEXT)) from error
        try:
            return future.result(seconds)
        except (TimeoutError, FutureTimeout) as error:
            future.cancel()
            raise ConnectionLost(_("The server did not answer in time.")) from error
        except CancelledError as error:
            raise ConnectionLost(_(LOST_TEXT)) from error

    def _host_key_files(self) -> list[str]:
        files = [self.known_hosts]
        users = Path.home() / ".ssh" / "known_hosts"
        return [name for name in [*files, str(users)] if Path(name).exists()]

    def _host_key_setting(self) -> object:
        """What this login checks the server's key against: the key pinned to this connection, or the trusted files, plus a key the
        person trusted for this run only (FK-08)."""
        return sshlogin.host_key_setting(self.connection.ssh, self._host_key_files(), self.trusted_now)

    async def _open_jump(self) -> asyncssh.SSHClientConnection:
        """The login to the jump host, which carries the login to the server itself. Its own key is checked against the trusted files
        under its own name, and the server behind it under its own, so neither stands in for the other (FK-04)."""
        ssh = self.connection.ssh
        options = sshlogin.jump_options(self.connection, self.jump_password, self._jump_key_setting(), CONNECT_SECONDS, self._keepalive_seconds(), KEEPALIVE_TRIES)
        if sshoptions.reaches_a_proxy(ssh):  # whatever leaves this computer goes through the proxy, and with a jump host that is the jump host
            options["sock"] = await proxy.connected_socket(ssh, ssh.jump_host, ssh.jump_port, self.proxy_password, sshlogin.wait_seconds(ssh, CONNECT_SECONDS))
        await self._close_the_jump()  # a second look at a key must not leave the first login to the jump host open (review round 2)
        self.log.asked(f"connect to the jump host {ssh.jump_host} port {ssh.jump_port} as {ssh.jump_user or '(no user)'}")
        try:
            self._jump = await sshlogin.connected(options)
        except asyncssh.PermissionDenied as error:
            _closed(options.get("sock"))
            self.log.failed("the jump host did not accept the login")
            # a ConnectionFailed, never a LoginRefused: the window would otherwise ask for the login of the server behind it, which
            # can never mend this, and the person would be sent to the wrong fields (review round 12)
            raise ConnectionFailed(_(JUMP_LOGIN_REFUSED).format(where=ssh.jump_host)) from error
        except asyncssh.HostKeyNotVerifiable as error:
            _closed(options.get("sock"))
            self.log.failed("the jump host's own host key is not trusted yet")
            raise await self._asked_about_the_jump() from error  # its own key, under its own name (FK-04)
        except (OSError, asyncssh.Error) as error:
            _closed(options.get("sock"))
            self.log.failed(f"the jump host could not be reached ({error})")
            raise ConnectionFailed(_(JUMP_NOT_REACHED).format(where=ssh.jump_host)) from error
        except BaseException:
            _closed(options.get("sock"))  # the login never took the socket the proxy opened (OR-15)
            raise
        return self._jump

    async def _asked_about_the_jump(self) -> ChronoFtpError:
        """The same for the server this connection goes through, under its own name (FK-04)."""
        ssh = self.connection.ssh
        try:
            return await self._unknown_server(ssh.jump_host, ssh.jump_port, JUMP_HOST_KIND)
        except ChronoFtpError as error:
            return error
        except (OSError, asyncssh.Error, ValueError) as error:
            self.log.failed(f"the jump host's key could not be read ({error})")
            return NotReached(_(NOT_REACHED_TEXT))

    def _no_file_transfer(self, ssh: SshOptions) -> ConnectionFailed:
        """Why no file transfer started although the login went through. With a server command of the person's own that command is by
        far the likeliest cause, and it is the one thing they can put right, so it is named (OR-23, review round 12)."""
        if ssh.server_command:
            self.log.failed(f"the server command started no file transfer: {ssh.server_command}")
            return ConnectionFailed(_(SERVER_COMMAND_FAILED).format(said=shortened(ssh.server_command)))
        self.log.failed("no file transfer started on this login")
        return ConnectionFailed(_(NO_CHANNEL_TEXT))

    async def _own_sftp(self, client: asyncssh.SSHClientConnection) -> asyncssh.SFTPClient:
        """The SFTP channel opened by Chrono FTP itself, for a connection that names a server command of its own or a packet or queue
        size of its own; every other connection goes the SSH library's own one way (FK-01).

        The library has no call of its own for this, so the channel and the SFTP client are put together here out of the two parts it
        does offer. tests/test_ssh_login.py holds the library to the shape this uses, so a version of it that changes that shape fails
        a test here instead of a person's connection."""
        ssh = self.connection.ssh
        asked: dict[str, object] = {"encoding": None}
        if ssh.server_command:
            asked["command"] = ssh.server_command
        else:
            asked["subsystem"] = SFTP_SUBSYSTEM
        if ssh.packet_bytes != sshoptions.LIBRARY_CHOICE:
            asked["max_pktsize"] = ssh.packet_bytes
        if ssh.queue_bytes != sshoptions.LIBRARY_CHOICE:
            asked["window"] = ssh.queue_bytes
        writer, reader, _errors = await client.open_session(**asked)
        try:
            return await asyncssh.sftp.start_sftp_client(
                client, asyncio.get_running_loop(), str(getattr(client, "_utf8_decode_errors", "strict")), reader, writer, "utf-8", "surrogateescape", ssh.sftp_version
            )
        except TypeError as error:  # a version of the SSH library that puts this together another way
            raise ConnectionFailed(_(NO_OWN_CHANNEL_TEXT)) from error

    def _check_the_proxy(self) -> None:
        """A connection that names a way through but not what to go through refuses to connect: nothing may ever go out beside the
        proxy or the jump host the person asked for, so this fails closed (FK-03, OR-19)."""
        ssh = self.connection.ssh
        if ssh.proxy_kind in sshoptions.PROXY_SERVERS and not ssh.proxy_host:
            raise ConnectionFailed(_(NO_PROXY_NAMED_TEXT))
        if ssh.proxy_kind in sshoptions.PROXY_SERVERS and not ssh.proxy_port:
            raise ConnectionFailed(_(NO_PROXY_PORT_TEXT).format(where=ssh.proxy_host))
        if ssh.proxy_kind == sshoptions.PROXY_COMMAND and not ssh.proxy_command:
            raise ConnectionFailed(_(NO_PROXY_COMMAND_TEXT))

    def _check_the_pinned_key(self) -> None:
        """A key pinned to this connection that was pinned for another address cannot say anything about this server, and is told as
        what it is: the person moved their server, or changed its port (FK-08, OR-23, review round 8)."""
        ssh = self.connection.ssh
        if ssh.pinned_host_key and not sshlogin.pin_fits(ssh, self.connection.host, self.connection.port):
            raise ConnectionFailed(_(PIN_FOR_ANOTHER_ADDRESS).format(said=sshlogin.pinned_for(ssh)))

    def _check_the_files(self) -> None:
        """The files this connection's own options name, read before the login. A file that can't be read fails inside the SSH library
        with nothing but "the server could not be reached", which sends the person to the host and the port — the two things that are
        right (OR-23, review round 17)."""
        ssh = self.connection.ssh
        if ssh.certificate_file and not self.connection.key_file:
            raise ConnectionFailed(_(CERTIFICATE_WITHOUT_KEY))  # a certificate signs a key, and there is no key for it to sign
        for path, said in ((ssh.jump_key_file, _(JUMP_KEY_WHAT)), (ssh.certificate_file, _(CERTIFICATE_WHAT))):
            if not path:
                continue
            try:
                Path(path).read_bytes()
            except OSError as error:
                raise ConnectionFailed(_(FILE_NOT_READ).format(what=said, path=path, reason=error.strerror or str(error))) from error

    def _check_the_bind_address(self) -> None:
        """The address this connection goes out from, tried before the login: an address no card of this computer has fails inside the
        SSH library as an unreachable server, which it is not (FK-02, OR-23, review round 17)."""
        where = self.connection.ssh.bind_address
        if not where:
            return
        for family in (socket.AF_INET, socket.AF_INET6):
            try:
                with socket.socket(family, socket.SOCK_STREAM) as trying:
                    trying.bind((where, 0))
                return
            except OSError:
                continue
        raise ConnectionFailed(_(CANNOT_GO_OUT_FROM).format(what=where))

    async def _open(self) -> None:
        self._check_the_proxy()
        self._check_the_pinned_key()
        self._check_the_trusted_files()
        self._check_the_files()
        self._check_the_bind_address()
        ssh = self.connection.ssh
        trusted = self._witness.host_keys_for(self._host_key_setting(), sshoptions.names_in(ssh.host_key_types))
        options = sshlogin.asyncssh_options(self.connection, self.password, trusted, lambda: self._witness, CONNECT_SECONDS, self._keepalive_seconds(), KEEPALIVE_TRIES)
        if sshoptions.goes_through_a_jump_host(ssh):
            options["tunnel"] = await self._open_jump()
        elif sshoptions.reaches_a_proxy(ssh):
            options["sock"] = await proxy.connected_socket(ssh, self.connection.host, self.connection.port, self.proxy_password, sshlogin.wait_seconds(ssh, CONNECT_SECONDS))
        try:
            self._client = await sshlogin.connected(options)
            self._logged_in = True  # the login itself got through: what fails from here is the file transfer, not the login (D-111)
        except (OSError, asyncssh.Error) as error:
            _closed(options.get("sock"))
            if sshoptions.runs_a_proxy_command(ssh) and not isinstance(error, (asyncssh.PermissionDenied, asyncssh.HostKeyNotVerifiable)):
                self.log.failed(f"the proxy command failed ({error})")  # the detail belongs in the log (review round 17)
                raise ConnectionFailed(_(PROXY_COMMAND_FAILED).format(said=shortened(ssh.proxy_command))) from error
            raise
        except BaseException:
            _closed(options.get("sock"))  # the login never took the socket the proxy opened: nothing is left hanging (OR-15)
            raise
        if self._witness.password_was_changed:  # the server took the new one: from here on it is this connection's password, so
            self.password_changed_at_login = True  # another login of it uses that one, and the window keeps it even if what follows fails
            if self._witness.new_password is not None:
                wanted = self._witness.new_password("")
                if wanted:
                    self.password = wanted
                    self.log.hide(wanted)  # never written, whatever the level (OR-19)
        if sshoptions.needs_its_own_channel(ssh):
            try:
                self._sftp = await self._own_sftp(self._client)
            except (OSError, asyncssh.Error) as error:  # the login went through and what it was told to run did not (review round 12)
                raise self._no_file_transfer(ssh) from error
        else:
            # a name that is not valid UTF-8 stays reachable (OR-15); the version the connection asks for is asked for here too (FK-01)
            self._sftp = await self._client.start_sftp_client(path_errors="surrogateescape", sftp_version=ssh.sftp_version)

    async def _close_the_jump(self) -> None:
        """The login to the jump host, closed and forgotten. Called before another is opened and after a look at a key, so there is
        never more than one of them and none is left behind (FK-04)."""
        carried = self._jump
        self._jump = None
        if carried is not None:
            carried.close()
            await carried.wait_closed()

    def _jump_key_setting(self) -> object:
        """What the login to the jump host checks its key against: the trusted files and a key trusted for this run, never the key
        pinned to this connection, which is the key of the server behind it (FK-04, FK-08)."""
        without_the_pin = replace(self.connection.ssh, pinned_host_key="")
        return sshlogin.host_key_setting(without_the_pin, self._host_key_files(), self.trusted_now)

    def _known_keys(self, host: str, port: int) -> list[asyncssh.SSHKey]:
        found: list[asyncssh.SSHKey] = []
        for name in self._host_key_files():
            found.extend(self._keys_in(name).match(host, "", port)[0])
        return found

    def _keys_in(self, name: str) -> asyncssh.SSHKnownHosts:
        """One file of trusted host keys, read. A line in it that is no host key line says so, naming the file: these files decide
        whether a server is trusted, so one that can't be read is never passed over in silence (OR-15, OR-19, review round 3)."""
        try:
            return asyncssh.read_known_hosts(name)
        except (ValueError, UnicodeDecodeError) as error:
            raise ConnectionFailed(_(BAD_KNOWN_HOSTS).format(path=name, reason=shortened(str(error) or type(error).__name__))) from error
        except OSError as error:
            raise ConnectionFailed(_(BAD_KNOWN_HOSTS).format(path=name, reason=error.strerror or str(error))) from error

    def _check_the_trusted_files(self) -> None:
        """Every file of trusted host keys read before the login, so a line that is no host key line is told as what it is and never as
        a setting of this connection (review round 3)."""
        for name in self._host_key_files():
            self._keys_in(name)

    async def _the_way_to(self, host: str, port: int, its_own: bool) -> "_Way":
        """How to reach one host for a look at its key alone: the same way the login itself goes, so nothing leaves this computer
        outside the proxy and nothing is asked about over a path the login will not use (FK-03, FK-04, OR-19). What it opens for that
        is the caller's to close."""
        ssh = self.connection.ssh
        way = _Way()
        if ssh.addresses in sshlogin.FAMILIES:
            way.family = sshlogin.FAMILIES[ssh.addresses]
        if ssh.bind_address:
            way.local_addr = (ssh.bind_address, 0)
        if its_own and sshoptions.goes_through_a_jump_host(ssh):
            way.tunnel = await self._open_jump()  # the server behind a jump host is reached through it, and the proxy carried that
            return way
        if sshoptions.runs_a_proxy_command(ssh):
            way.proxy_command = sshlogin.proxy_arguments(ssh.proxy_command, host, port)
        elif sshoptions.reaches_a_proxy(ssh):
            way.sock = await proxy.connected_socket(ssh, host, port, self.proxy_password, sshlogin.wait_seconds(ssh, CONNECT_SECONDS))
        return way

    def _key_changed(self, shown: asyncssh.SSHKey, host: str, port: int) -> bool:
        """Whether this server's key really changed: a key of this very kind is trusted for it, and the key it showed is not that one.
        A key of another kind than any that is trusted is no change at all — it is a server this connection has not been shown before,
        which is what happens the first time it is held to one kind of host key, and saying "your key has changed" there would alarm
        the person over something they did themselves and leave them no way on (FK-07, FK-08, OR-23, review round 15)."""
        kind = shown.get_algorithm()
        of_that_kind = [other for other in self._known_keys(host, port) if other.get_algorithm() == kind]
        if not of_that_kind:
            return False
        return all(other.export_public_key("openssh") != shown.export_public_key("openssh") for other in of_that_kind)

    async def _unknown_server(self, host: str = "", port: int = 0, kind: str = HOST_KEY_KIND) -> UnknownServer:
        """The question to put to the person about one host whose key is not trusted: every form of its fingerprint, and the line that
        would be remembered. A key that is not what this connection already trusts is no question at all: it says so and connects to
        nothing (FK-08, OR-19)."""
        host = host or self.connection.host
        port = port or self.connection.port
        own = kind == HOST_KEY_KIND and host == self.connection.host and port == self.connection.port
        if own and self.connection.ssh.pinned_host_key:
            raise ConnectionFailed(_(NOT_THE_PINNED_KEY))  # this connection trusts one key of its own and the server showed another
        self._check_the_proxy()
        way = await self._the_way_to(host, port, own)
        try:
            # the lists are this connection's own and reach its own server's login alone, so the look at a jump host's key uses none
            # either: a key shown over other algorithms than the login uses is a key the login never sees (review rounds 4 and 11)
            wanted_keys = sshoptions.names_in(self.connection.ssh.host_key_types) if own else []
            wanted_kex = sshoptions.names_in(self.connection.ssh.key_exchange) if own else []
            key = await asyncssh.get_server_host_key(
                host,
                port,
                config=sshlogin.NO_CONFIG_FILE,  # this connection's own options decide, never a settings file of the person's own
                tunnel=way.tunnel if way.tunnel is not None else (),
                proxy_command=way.proxy_command if way.proxy_command is not None else (),
                family=way.family if way.family is not None else (),
                local_addr=way.local_addr if way.local_addr is not None else (),
                sock=way.sock,
                server_host_key_algs=wanted_keys if wanted_keys else sshlogin.WITH_OLD_RSA,
                kex_algs=wanted_kex if wanted_kex else (),
            )
        except BaseException:
            _closed(way.sock)  # the look never took the socket the proxy opened
            raise
        finally:
            if way.tunnel is not None:  # the jump host was opened for this one look
                await self._close_the_jump()
        if key is None:
            raise NotReached(_(NOT_REACHED_TEXT))
        if self._key_changed(key, host, port):
            raise ConnectionFailed(_(CHANGED_TEXT) if own else _(JUMP_CHANGED_TEXT))
        where = host if port == DEFAULT_SSH_PORT else f"[{host}]:{port}"
        line = f"{where} {key.export_public_key('openssh').decode('ascii').strip()}"
        forms = tuple((name.upper().replace("SHA", "SHA-"), key.get_fingerprint(name)) for name in FINGERPRINT_FORMS)
        said = "" if own else _(JUMP_NEW_TEXT)
        return UnknownServer(kind, key.get_fingerprint(), line, said, fingerprints=forms, where=where if port == DEFAULT_SSH_PORT else f"{host} port {port}")

    async def _asked_about(self) -> ChronoFtpError:
        """The question to put to the person, or the plain sentence that says why there is none. Whatever goes wrong while the key is
        looked at is this computer's or the network's problem and reads as one sentence, never as a raw failure (OR-15, OR-23)."""
        try:
            return await self._unknown_server()
        except ChronoFtpError as error:
            return error
        except (OSError, asyncssh.Error, ValueError) as error:
            self.log.failed(f"the server's key could not be read ({error})")  # the detail belongs in the log, not in front of the person
            return NotReached(_(NOT_REACHED_TEXT))

    @override
    def connect(self) -> None:
        ssh = self.connection.ssh
        how = f"the key file {self.connection.key_file}" if self.connection.key_file else _("a password") if self.password else _("no password")
        self.log.asked(f"connect to {self.connection.host} port {self.connection.port} as {self.connection.user or '(no user)'} with {how}")
        self._witness.conn = None  # an earlier login of this connection says nothing about this one (D-111)
        self._logged_in = False
        try:
            self._await(self._open(), sshlogin.wait_seconds(self.connection.ssh, CONNECT_SECONDS) * 2)  # a timeout of the person's own is waited out (FK-02)
        except asyncssh.HostKeyNotVerifiable as error:
            self.log.failed("the server's host key is not trusted yet")
            raise self._await(self._asked_about()) from error
        except ConnectionFailed as error:
            self.log.failed(str(error))
            raise
        except asyncssh.PermissionDenied as error:
            if self._witness.password_change_was_refused:
                self.log.failed("the server refused the new password")
                raise LoginRefused(_(NEW_PASSWORD_REFUSED_TEXT)) from error
            if self._witness.change_was_asked and self._witness.new_password is None and self.connection.ssh.change_expired_password:
                self.log.failed("the server wants the password changed")
                raise PasswordExpired(_(EXPIRED_TEXT)) from error  # only where this connection says so: with the box off it is refused as it always was (FK-06)
            self.log.failed(_(LOGIN_TEXT))
            raise LoginRefused(_(LOGIN_TEXT)) from error
        except ValueError as error:  # a setting of this connection the SSH software will not take: an algorithm name that is no algorithm (FK-07)
            self.log.failed(f"a setting of this connection was refused: {error}")
            raise ConnectionFailed(_(BAD_SETTING_TEXT).format(said=shortened(str(error) or type(error).__name__))) from error
        except (asyncssh.KeyExchangeFailed, asyncssh.MACError, asyncssh.ProtocolNotSupported, asyncssh.CompressionError) as error:
            # the server answered and the two could agree on nothing: with lists of this connection's own, those are the likely cause
            self.log.failed(f"the server and Chrono FTP agreed on no algorithm ({error})")
            named = any(sshoptions.names_in(said) for said in (ssh.key_exchange, ssh.ciphers, ssh.macs, ssh.host_key_types))
            raise ConnectionFailed(_(NO_SHARED_ALGORITHM_OURS) if named else _(NO_SHARED_ALGORITHM)) from error
        except (OSError, asyncssh.Error, RemoteActionFailed) as error:
            if self._logged_in:
                said = _(SFTP_REFUSED_TEXT).format(said=shortened(str(error).strip() or type(error).__name__))
            elif self._witness.server_answered():
                said = self._why_it_ended(error)
            else:
                said = _(NOT_REACHED_TEXT)
            self.log.failed(f"{said} ({type(error).__name__}: {error})")
            raise (ConnectionFailed if self._logged_in else NotReached)(said) from error  # a later try may get through (FL-04)
        if self.log.wanted(NORMAL):
            try:
                info = self.server_info()
            except (ChronoFtpError, ValueError, AttributeError):
                info = ServerInfo()  # only the log misses it: the login stands
            self.log.answered(f"logged in: {info.software or 'SSH'}, {info.protocol}")
            for label, value in (*info.encryption, *info.identity):
                self.log.note(f"{label}: {value}", DEBUG)
            if info.offers:
                self.log.note(f"the server offers {', '.join(info.offers)}", DEBUG)
        handler = getattr(self._sftp, "_handler", None)  # asyncssh learns from the server's hello what it offers, and tells some only here
        durable = bool(getattr(handler, "_supports_fsync", False))
        hardlinks = bool(getattr(handler, "_supports_hardlink", False)) or self._sftp_now().version >= 6
        copies = bool(getattr(handler, "_supports_copy_data", False))
        atomic = bool(getattr(handler, "_supports_posix_rename", False))
        hashes = frozenset(CHECKSUM_ALGORITHMS) if CHECK_FILE_EXTENSIONS & set(hello_extensions(self._sftp)) else frozenset[str]()  # the server says which it used
        # SFTP itself can do these, with or without a shell
        self.capabilities = replace(self._detect(), resume=True, timestamps=True, rights=True, cut=True, durable=durable, server_copy=copies, symlinks=True, hardlinks=hardlinks, atomic_rename=atomic, checksums=hashes)
        if self.connection.server.login_commands:
            run_login_commands(self.log, self.connection.server.login_commands, self._login_command)  # FO-05

    def _login_command(self, command: str) -> str:
        """One command after login, in the shell of the server; without a shell it can't run, which the log says (FO-05)."""
        if not self.capabilities.shell:
            return _("This server has no shell to run it in.")
        result = self.run(command)
        return "" if result.status == 0 else result.errors.strip() or f"exit status {result.status}"

    def _why_it_ended(self, error: Exception) -> str:
        """The server answered and the login ended all the same. It is said as it is known: the server's own reason where it gave one,
        that it stopped answering where it did, and otherwise that it ended the connection without a reason, with the one setting of
        this connection that can make a server do that named as a possibility, never as the cause (D-111, OR-23)."""
        if isinstance(error, TimeoutError) or isinstance(error.__cause__, TimeoutError):  # also this connection's own wait running out
            return _(STOPPED_TEXT)
        if isinstance(error, asyncssh.DisconnectError) and not isinstance(error, asyncssh.ConnectionLost) and error.reason.strip():
            return _(CLOSED_SAID_TEXT).format(said=shortened(error.reason.strip()))
        ssh = self.connection.ssh
        named = any(sshoptions.names_in(said) for said in (ssh.key_exchange, ssh.ciphers, ssh.macs, ssh.host_key_types))
        return _(CLOSED_TEXT) + (_(LISTS_HINT_TEXT) if named else "")

    def _detect(self) -> Capabilities:
        try:
            result = self._run(PROBE, PROBE_SECONDS)
        except RemoteActionFailed:
            self.log.note("no shell for this login: SFTP only")
            return Capabilities()  # SFTP without a shell
        lines = result.output.splitlines()
        lines = lines[lines.index(PROBE_MARK) + 1 :] if PROBE_MARK in lines else []  # a login banner may come first
        if result.status != 0 or len(lines) < 2 or not lines[1].isdigit():
            return Capabilities()  # a shell that is not POSIX: nothing can be assumed
        tools = frozenset(line.removeprefix("tool:") for line in lines[2:] if line.startswith("tool:"))
        return Capabilities(shell=True, system=lines[0], tools=tools, is_root=lines[1] == "0")

    @override
    def close(self) -> None:
        if self._closed:
            return
        client = self._client
        if client is not None:
            self.log.note("disconnect")
        jump = self._jump
        self._client = None
        self._sftp = None
        self._jump = None

        async def finish() -> None:
            if client is not None:
                client.close()
                await client.wait_closed()
            if jump is not None:  # the login that carried this one goes with it (FK-04)
                jump.close()
                await jump.wait_closed()
            pending = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

        try:
            self._await(finish(), CLOSE_SECONDS)
        except (RemoteActionFailed, asyncssh.Error, OSError):
            pass  # it was gone already
        self._closed = True
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(CLOSE_SECONDS)
        if not self._loop.is_running():
            self._loop.close()

    @override
    def check(self) -> None:
        client = self._client
        if client is None or client.is_closed():
            raise ConnectionLost(_(LOST_TEXT))

    def _keepalive_seconds(self) -> float:
        """The interval of SSH's own keepalive messages; 0, none, where the connection's keepalive is off or a dummy command (FL-03)."""
        kind, seconds = serveroptions.keepalive_of(self.connection.server, False)
        return float(seconds) if kind == serveroptions.KEEPALIVE_PACKET else 0.0

    @override
    def follows_folder_links(self) -> bool:
        return self.connection.server.follow_folder_links

    @override
    def keep_alive(self) -> None:
        """Keepalive messages go by themselves; a dummy command asks the server for the home folder once the interval passed (FL-03)."""
        self.check()
        kind, seconds = serveroptions.keepalive_of(self.connection.server, False)
        if kind != serveroptions.KEEPALIVE_COMMAND or time.monotonic() - self._last_kept_alive < seconds:
            return
        self._last_kept_alive = time.monotonic()
        try:
            self._sftp_call(self._sftp_now().realpath("."), ".")
        except ConnectionLost:
            raise
        except RemoteActionFailed:
            pass  # an answer, so the server is there

    def _shifted(self, modified: float | None) -> float | None:
        """A time the server gives, with the time difference the person set (FL-05); SFTP gives UTC, so automatic adds nothing."""
        options = self.connection.server
        if modified is None or options.time_automatic:
            return modified
        return modified + options.time_minutes * 60.0

    def _client_now(self) -> asyncssh.SSHClientConnection:
        if self._client is None:
            raise RemoteActionFailed(_("The connection is closed."))
        return self._client

    def _sftp_now(self) -> asyncssh.SFTPClient:
        if self._sftp is None:
            raise RemoteActionFailed(_("The connection is closed."))
        return self._sftp

    def _sftp_call[T](self, work: Coroutine[object, object, T], *paths: str) -> T:
        """One SFTP request, written to the session log with the paths it names and the server's answer (FP-02)."""
        self.log.asked(" ".join((_operation(work), *paths)))
        try:
            result = self._await(work)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            text = str(error) or _("The server refused this action.")
            self.log.failed(text)
            raise RemoteActionFailed(text) from error
        except ConnectionLost as error:
            self.log.failed(str(error))
            raise
        self.log.answered(_answer_of(result))
        return result

    @override
    def home(self) -> str:
        return _text(self._sftp_call(self._sftp_now().realpath("."), "."))

    @override
    def list_folder(self, path: str) -> list[RemoteEntry]:
        return self.list_folder_all(path)[0]

    @override
    def list_folder_all(self, path: str) -> tuple[list[RemoteEntry], list[str]]:
        names = self._sftp_call(self._sftp_now().readdir(path), path)
        entries: list[RemoteEntry] = []
        left_out: list[str] = []
        for item in names:
            name = _text(item.filename)
            if name in (".", ".."):
                continue
            if not safe_name(name):
                left_out.append(name)
                continue
            attributes = item.attrs
            kind = attributes.type
            is_link = kind == asyncssh.FILEXFER_TYPE_SYMLINK
            is_folder = kind == asyncssh.FILEXFER_TYPE_DIRECTORY
            target = ""
            if is_link and self.connection.server.resolve_links:  # off: a link is shown as one, without asking where it leads (FL-07)
                try:
                    attributes = self._sftp_call(self._sftp_now().stat(joined(path, name)), joined(path, name))  # what the link leads to: that is what a transfer reads
                    is_folder = attributes.type == asyncssh.FILEXFER_TYPE_DIRECTORY
                except RemoteActionFailed as error:
                    if isinstance(error, ConnectionLost):
                        raise
                    is_folder = False  # a broken link is shown as a file, with the link's own details
                try:
                    target = _text(self._sftp_call(self._sftp_now().readlink(joined(path, name)), joined(path, name)))
                except RemoteActionFailed as error:
                    if isinstance(error, ConnectionLost):
                        raise
            size_known = isinstance(attributes.size, int) and attributes.size >= 0
            size = attributes.size if isinstance(attributes.size, int) and attributes.size >= 0 else 0
            owner = _text(attributes.owner) or ("" if attributes.uid is None else str(attributes.uid))
            group = _text(attributes.group) or ("" if attributes.gid is None else str(attributes.gid))
            modified = self._shifted(None if attributes.mtime is None else float(attributes.mtime))
            entries.append(RemoteEntry(name, is_folder, size, modified, _modes(attributes.permissions), owner, group, is_link, target, size_known, special=_special(attributes)))
        log_listing(self.log, entries, left_out)
        return entries, left_out

    @override
    def rename(self, old: str, new: str) -> None:
        self._sftp_call(self._sftp_now().rename(old, new), old, new)

    @override
    def can_split(self, upload: bool) -> bool:
        return True  # SFTP reads and writes at any place, both ways

    @override
    def another_login(self) -> "SshConnection":
        """A login of its own (an SSH connection of its own, with what this one logged in with): one SSH connection shares one line, so
        a range over it would gain nothing."""
        other = SshConnection(self.connection, self.password, self.known_hosts, self.trusted_now, self.proxy_password, self.jump_password)
        try:
            other.connect()
        except BaseException:
            other.close()
            raise
        return other

    @override
    def download_range(self, remote: str, local: str, start: int, end: int, progress: Progress, limit: Limit = 0) -> None:
        self._run_copy(self._copy_range(remote, local, False, start, end, progress, limit), f"download {remote} bytes {start} to {end} into {local}")

    @override
    def upload_range(self, local: str, remote: str, start: int, end: int, progress: Progress, limit: Limit = 0) -> None:
        self._run_copy(self._copy_range(local, remote, True, start, end, progress, limit), f"upload {local} bytes {start} to {end} to {remote}")

    @override
    def make_empty(self, remote: str) -> None:
        async def make() -> None:
            async with await _opened(self._sftp_now(), remote, "xb"):
                pass

        try:
            self._run_copy(make(), f"make the empty file {remote}")
        except CreateRefused as refused:
            if self.details(remote) is not None:
                raise NameTaken(_(NAME_TAKEN_TEXT)) from refused.__cause__
            raise RemoteActionFailed(str(refused.__cause__) or _("The server refused to make the file.")) from refused.__cause__

    async def _copy_range(self, source: str, target: str, to_server: bool, start: int, end: int, progress: Progress, limit: Limit) -> None:
        """The bytes [start, end) of source written at the same place in target, which exists: many requests at once, as a whole copy
        (D-010). Prefix counts only bytes with no gap before them; on a failure nothing is cut back, as other ranges of the file may lie
        after this one: what is past the counted bytes is written again by the next try."""
        sftp = self._sftp_now()
        block = BLOCK_SIZE if limit_now(limit) else max(BLOCK_SIZE, min(sftp.limits.max_read_len, sftp.limits.max_write_len))  # with a limit
        depth = max(FEWEST_REQUESTS, min(IN_FLIGHT_BYTES // block, MOST_REQUESTS))  # small blocks, so it holds from the first one
        prefix = Prefix(start, progress)

        async def nothing() -> None:
            return None

        if to_server:
            async with sftp.open(target, "r+b") as remote:
                with LocalFile(source, "rb", False) as local:

                    async def write_at(place: int, data: bytes) -> tuple[int, int]:
                        await remote.write(data, place)
                        return place, len(data)

                    def next_request(place: int) -> asyncio.Task[tuple[int, int]] | None:
                        if place >= end:
                            return None
                        local.seek(place)
                        data = local.read(min(block, end - place))
                        return asyncio.create_task(write_at(place, data)) if data else None

                    await self._pipeline(next_request, start, block, depth, prefix, nothing, progress, limit)
        else:
            async with sftp.open(source, "rb") as remote:
                with LocalFile(target, "r+b", True) as local:
                    ended: list[bool] = []

                    async def read_at(place: int, length: int) -> tuple[int, int]:
                        got = b""
                        while len(got) < length:  # a server may answer a read with less than was asked
                            data = cast(bytes, await remote.read(length - len(got), place + len(got)))
                            if not data:
                                ended.append(True)  # the source ended before this range did
                                break
                            got += data
                        local.seek(place)  # no await between: no other request writes in between
                        local.write(got)
                        return place, len(got)

                    def next_request(place: int) -> asyncio.Task[tuple[int, int]] | None:
                        if place >= end or ended:
                            return None
                        return asyncio.create_task(read_at(place, min(block, end - place)))

                    await self._pipeline(next_request, start, block, depth, prefix, nothing, progress, limit)
        if prefix.end != end:
            raise RemoteActionFailed(_(SHORT_TEXT))  # the source ended earlier than its size said

    def _run_copy(self, work: Coroutine[object, object, None], what: str) -> None:
        """A copy of a range, or the making of a file, with the server's answers in this program's words; what: for the session log."""
        self.log.asked(what)
        try:
            self._await(work, None)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except CreateRefused as error:
            self.log.failed(str(error.__cause__) or "refused")
            raise
        except (asyncssh.SFTPNoSpaceOnFilesystem, asyncssh.SFTPQuotaExceeded) as error:
            self.log.failed(str(error) or "no room")
            raise RefusedForNow(_(NO_ROOM_TEXT).format(reply=str(error) or _("no room"))) from error
        except asyncssh.SFTPFailure as error:
            self.log.failed(str(error) or "Failure")
            raise RefusedForNow(_(STOPPED_TAKING_TEXT).format(reply=str(error) or "Failure")) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "The transfer did not finish.")
            raise RemoteActionFailed(str(error) or _("The transfer did not finish.")) from error
        except ChronoFtpError as error:
            self.log.failed(str(error))
            raise
        self.log.answered("done")

    @override
    def place_new(self, temporary: str, target: str) -> None:
        """SFTP's rename never replaces: its refusal, when the name was taken meanwhile, is that and nothing else."""
        try:
            self.rename(temporary, target)
        except ConnectionLost:
            raise
        except RemoteActionFailed as error:
            if self.details(target) is not None:
                raise NameTaken(_(NAME_TAKEN_TEXT)) from error
            raise

    @override
    def resolved(self, path: str) -> str | None:
        try:
            return _text(self._sftp_call(self._sftp_now().realpath(path), path))
        except ConnectionLost:
            raise
        except RemoteActionFailed:
            return None

    @override
    def set_mode(self, path: str, mode: str) -> None:
        try:
            self._sftp_call(self._sftp_now().chmod(path, int(mode, 8)), path, mode)
        except (RemoteActionFailed, ValueError):
            pass  # the file is there; only its permissions could not be set

    @override
    def make_folder(self, path: str) -> None:
        self._sftp_call(self._sftp_now().mkdir(path), path)

    @override
    def delete(self, path: str, is_folder: bool) -> None:
        if not is_folder:
            self._sftp_call(self._sftp_now().remove(path), path)
        elif self.capabilities.has("rm"):
            result = self.run(f"rm -rf -- {shlex.quote(path)}")
            if result.status != 0:
                raise RemoteActionFailed(result.errors.strip() or _("The server refused this action."))
        else:
            self._sftp_call(self._sftp_now().rmtree(path), path)

    async def _copy_pipelined(self, source: str, target: str, to_server: bool, progress: Progress, offset: int, append: bool, exclusive: bool = False, limit: Limit = 0) -> None:
        """Without a limit many requests travel at once, as deep as asyncssh's own copy, which is much faster on a distant server (D-010).
        They may end in any order, so a failed one can leave a gap with written bytes after it. Prefix counts only the bytes with no gap
        before them; on a failure or a stop the target is cut to exactly those, so a kept part never holds a gap. The copy is complete
        only when those bytes reach the whole size. With offset the target is first cut to offset and written on from there; with
        append the whole source goes after the target's end; on a failure or a stop a download is cut back to what it was, and an upload
        is left for its caller to set back, which knows what else may be in that file. A limit set meanwhile (limit) is kept from then on:
        one request at a time, with a pause after each."""
        sftp = self._sftp_now()
        block = max(BLOCK_SIZE, min(sftp.limits.max_read_len, sftp.limits.max_write_len))
        depth = max(FEWEST_REQUESTS, min(IN_FLIGHT_BYTES // block, MOST_REQUESTS))
        if to_server:
            async with await _opened(sftp, target, "r+b" if append or offset else "xb" if exclusive else "wb") as remote:
                if offset:
                    await _cut_to(remote, offset)
                start = ((await remote.stat()).size or 0) if append else offset
                prefix = Prefix(start, progress)
                read_up_to = start
                with LocalFile(source, "rb", False) as local:
                    local.seek(0 if append else offset)

                    async def write_at(place: int, data: bytes) -> tuple[int, int]:
                        await remote.write(data, place)
                        return place, len(data)

                    def next_request(place: int) -> asyncio.Task[tuple[int, int]] | None:
                        nonlocal read_up_to
                        data = local.read(block)
                        if not data:
                            return None
                        read_up_to = place + len(data)  # the end of what was read so far: what the server must hold, gap-free
                        return asyncio.create_task(write_at(place, data))

                    async def undo() -> None:
                        if not append:  # an append is set back by the caller, only where nothing but it can be in the file
                            await remote.truncate(prefix.end)

                    await self._pipeline(next_request, start, block, depth, prefix, undo, progress, limit)
                    if prefix.end != read_up_to:
                        await undo()
                        raise RemoteActionFailed(_(SHORT_TEXT))
        else:
            async with sftp.open(source, "rb") as remote:
                size = (await remote.stat()).size
                if size is None:
                    await self._copy_blocks(source, target, False, progress, limit, offset, append, exclusive)  # no size to plan requests by: one by one
                    return
                with LocalFile(target, "r+b" if append or offset else "xb" if exclusive else "wb", True) as local:
                    if offset:
                        local.truncate(offset)
                    shift = local.seek(0, 2) if append else 0  # where remote byte 0 lands here
                    start = 0 if append else offset
                    prefix = Prefix(start, progress)
                    ended: list[bool] = []  # the source ended before its size said: no more requests

                    async def read_at(place: int, length: int) -> tuple[int, int]:
                        got = b""
                        while len(got) < length:  # a server may answer a read with less than was asked
                            data = cast(bytes, await remote.read(length - len(got), place + len(got)))
                            if not data:
                                ended.append(True)  # the end of the source: a size that said more was wrong, or the file shrank
                                break
                            got += data
                        local.seek(place + shift)  # no await between: no other request writes in between
                        local.write(got)
                        return place, len(got)

                    def next_request(place: int) -> asyncio.Task[tuple[int, int]] | None:
                        if place >= size or ended:
                            return None
                        return asyncio.create_task(read_at(place, min(block, size - place)))

                    async def undo() -> None:
                        local.truncate((start if append else prefix.end) + shift)

                    await self._pipeline(next_request, start, block, depth, prefix, undo, progress, limit)
                    if prefix.end != size:
                        await undo()  # the source ended earlier than its size said: never a copy with a gap put in place
                        raise RemoteActionFailed(_(SHORT_TEXT))

    async def _pipeline(self, next_request: Callable[[int], "asyncio.Task[tuple[int, int]] | None"], start: int, block: int, depth: int, prefix: Prefix, undo: Callable[[], Coroutine[object, object, None]], progress: Progress, limit: Limit = 0) -> None:
        pending: set[asyncio.Task[tuple[int, int]]] = set()
        place = start
        more = True
        try:
            while True:
                while more and len(pending) < (1 if limit_now(limit) else depth):
                    task = next_request(place)
                    if task is None:
                        more = False
                        break
                    pending.add(task)
                    place += block
                if not pending:
                    return
                finished, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                failures = [error for task in finished if (error := task.exception()) is not None]
                for task in finished:
                    if task.exception() is None:
                        prefix.written(*task.result())  # every request that ended well counts, also one that ended with a failed one
                if failures:
                    raise failures[0]
                for pause in limit_pauses(limit, sum(task.result()[1] for task in finished)):
                    await asyncio.sleep(pause)
                    progress(0)  # a stop meanwhile ends it now
        except BaseException:
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            try:
                await undo()  # nothing after the bytes with no gap stays (an appended download: nothing of it stays)
            except (asyncssh.Error, OSError, LocalActionFailed):
                pass  # the connection is gone: a part keeps its tail, which the next try cuts before it goes on
            raise

    async def _copy_blocks(self, source: str, target: str, to_server: bool, progress: Progress, limit: Limit, offset: int, append: bool, exclusive: bool = False) -> None:
        """With a limit: block after block, with a pause after each, so progress is always the bytes written in order. With offset the
        target is first cut to offset and written on from there; with append the whole source goes after the target's end; on a failure
        or a stop a download is cut back to what it was, and an upload is left for its caller to set back."""
        sftp = self._sftp_now()
        size = BLOCK_SIZE
        if to_server:
            async with await _opened(sftp, target, "r+b" if append or offset else "xb" if exclusive else "wb") as remote:
                if offset:
                    await _cut_to(remote, offset)
                place = ((await remote.stat()).size or 0) if append else offset
                with LocalFile(source, "rb", False) as local:
                    local.seek(0 if append else offset)
                    while block := local.read(size):
                        await remote.write(block, place)
                        place += len(block)
                        progress(len(block))
                        await self._keep_to(limit, len(block), progress)
        else:
            async with sftp.open(source, "rb") as remote:
                with LocalFile(target, "r+b" if append or offset else "xb" if exclusive else "wb", True) as local:
                    if offset:
                        local.truncate(offset)
                    before = local.seek(0, 2)
                    place = 0 if append else offset
                    try:
                        while block := cast(bytes, await remote.read(size, place)):
                            local.write(block)
                            place += len(block)
                            progress(len(block))
                            await self._keep_to(limit, len(block), progress)
                    except BaseException:
                        if append:
                            try:
                                local.truncate(before)  # an append is all or nothing
                            except LocalActionFailed:
                                pass  # the first problem is the one to tell
                        raise

    @staticmethod
    async def _keep_to(limit: Limit, amount: int, progress: Progress) -> None:
        """The pause after a block that keeps to the limit as it is now; a stop meanwhile ends it at once."""
        await asyncio.sleep(0)  # also without a limit, other work of this connection gets its turn
        for pause in limit_pauses(limit, amount):
            await asyncio.sleep(pause)
            progress(0)

    def _transfer(self, source: str, target: str, to_server: bool, progress: Progress, limit: Limit, offset: int, append: bool, exclusive: bool = False) -> None:
        """exclusive: the file is made only where nothing is; only a refusal of that very making can mean the name is taken. A failure
        while writing is that, whatever the server calls it: never a taken name. A limit may change on the way: it is asked again for every
        block."""
        if limit_now(limit):
            work = self._copy_blocks(source, target, to_server, progress, limit, offset, append, exclusive)
        else:
            work = self._copy_pipelined(source, target, to_server, progress, offset, append, exclusive, limit)
        how = " (appended)" if append else f" (from byte {offset})" if offset else ""
        self.log.asked(f"{'upload' if to_server else 'download'} {source} to {target}{how}")
        self.log.note(f"speed limit {limit_now(limit)} KB/s" if limit_now(limit) else "no speed limit: many requests at once", DEBUG)
        try:
            self._await(work, None)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except CreateRefused as refused:
            error = refused.__cause__
            self.log.failed(str(error) or "refused to make the file")
            if self.details(target) is not None:
                raise NameTaken(_(NAME_TAKEN_TEXT)) from error  # made only where nothing was: something has that name now
            raise RemoteActionFailed(str(error) or _("The server refused to make the file.")) from error  # not allowed here
        except (asyncssh.SFTPNoSpaceOnFilesystem, asyncssh.SFTPQuotaExceeded) as error:
            self.log.failed(str(error) or "no room")
            raise RefusedForNow(_(NO_ROOM_TEXT).format(reply=str(error) or _("no room"))) from error
        except asyncssh.SFTPFailure as error:  # what OpenSSH answers also for a full disk: it says no more; what arrived is still good
            self.log.failed(str(error) or "Failure")
            raise RefusedForNow(_(STOPPED_TAKING_TEXT).format(reply=str(error) or "Failure")) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "The transfer did not finish.")
            raise RemoteActionFailed(str(error) or _("The transfer did not finish.")) from error
        except ChronoFtpError as error:
            self.log.failed(str(error))  # this computer's file, or a stop
            raise
        self.log.answered("done")

    @override
    def download(self, remote: str, local: str, progress: Progress, limit: Limit = 0, offset: int = 0, append: bool = False, exclusive: bool = False) -> None:
        self._transfer(remote, local, False, progress, limit, offset, append, exclusive)

    @override
    def upload(self, local: str, remote: str, progress: Progress, limit: Limit = 0, offset: int = 0, append: bool = False, exclusive: bool = False) -> None:
        self._transfer(local, remote, True, progress, limit, offset, append, exclusive)

    @override
    def set_rights(self, path: str, mode: str) -> None:
        self._sftp_call(self._sftp_now().chmod(path, int(mode, 8)), path, mode)

    @override
    def set_time(self, path: str, modified: float) -> None:
        """A date SFTP can't carry is refused like any refusal of the server, so the file still arrives with the server's own date."""
        options = self.connection.server
        if not options.time_automatic:
            modified -= options.time_minutes * 60.0  # the server's own clock (FL-05)
        if not math.isfinite(modified) or not 0 <= modified < HIGHEST_TIME:
            raise RemoteActionFailed(_(NO_TIME_TEXT))
        try:
            self._sftp_call(self._sftp_now().utime(path, (modified, modified)), path)
        except (OverflowError, ValueError, struct.error) as error:
            raise RemoteActionFailed(_(NO_TIME_TEXT)) from error

    @override
    def file_size(self, path: str) -> int | None:
        size = self._sftp_call(self._sftp_now().stat(path), path).size
        return size if isinstance(size, int) and size >= 0 else None

    @override
    def details(self, path: str) -> RemoteEntry | None:
        """One file through a link as the listing shows it: what a transfer reads."""
        try:
            return self.details_or_refusal(path)
        except ConnectionLost:
            raise
        except RemoteActionFailed:
            return None

    @override
    def name_taken(self, path: str) -> bool:
        """Whether anything has this name: the name itself (lstat), so a link that leads nowhere has it too. A refusal to tell is raised."""
        try:
            self._sftp_call(self._sftp_now().lstat(path), path)
        except ConnectionLost:
            raise
        except RemoteActionFailed as error:
            if isinstance(error.__cause__, asyncssh.SFTPNoSuchFile):
                return False
            raise
        return True

    @override
    def details_or_refusal(self, path: str) -> RemoteEntry | None:
        """None only where the server says there is no such file; a refusal (no permission to look) is raised as one."""
        try:
            attributes = self._sftp_call(self._sftp_now().stat(path), path)
        except ConnectionLost:
            raise
        except RemoteActionFailed as error:
            if isinstance(error.__cause__, asyncssh.SFTPNoSuchFile):
                return None
            raise
        size = attributes.size if isinstance(attributes.size, int) and attributes.size >= 0 else 0
        modified = self._shifted(None if attributes.mtime is None else float(attributes.mtime))
        name = path.rsplit("/", 1)[-1]
        return RemoteEntry(name, attributes.type == asyncssh.FILEXFER_TYPE_DIRECTORY, size, modified, _modes(attributes.permissions), size_known=isinstance(attributes.size, int) and attributes.size >= 0, special=_special(attributes))

    @override
    def make_durable(self, path: str) -> None:
        """fsync@openssh.com where the server offers it; a server without it can't be asked, which is no refusal."""

        async def flush() -> None:
            async with self._sftp_now().open(path, "rb") as file:
                await file.fsync()

        try:
            self._await(flush(), None)  # a large file may take a while to reach the disk: no answer limit while the connection lives
        except asyncssh.SFTPOpUnsupported:
            return
        except LOST_ERRORS as error:
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            raise RemoteActionFailed(str(error) or _("The server could not confirm that the file is on its disk.")) from error

    @override
    def cut(self, path: str, length: int) -> None:
        self._sftp_call(self._sftp_now().truncate(path, length), path, str(length))

    @override
    def remove_empty_folder(self, path: str) -> None:
        try:
            self._sftp_call(self._sftp_now().rmdir(path), path)
        except ConnectionLost:
            raise
        except RemoteActionFailed as error:
            raise RemoteActionFailed(_(NOT_EMPTY_TEXT)) from error

    @override
    def run(self, command: str) -> CommandResult:
        return self._run(command, COMMAND_SECONDS)

    @override
    def make_link(self, target: str, path: str, hard: bool = False) -> None:
        sftp = self._sftp_now()
        if self.name_taken(path):
            raise NameTaken(_(NAME_TAKEN_TEXT))  # a link never replaces what has its name
        if hard:
            if not self.capabilities.hardlinks:
                raise RemoteActionFailed(_(NO_HARD_LINKS_TEXT))
            self._sftp_call(sftp.link(target, path), target, path)
        else:
            self._sftp_call(sftp.symlink(target, path), target, path)

    @override
    def replace_atomically(self, source: str, target: str) -> None:
        if not self.capabilities.atomic_rename:
            raise RemoteActionFailed(_(NO_ATOMIC_TEXT))
        self._sftp_call(self._sftp_now().posix_rename(source, target), source, target)

    @override
    def copy_file(self, source: str, target: str) -> None:
        """The server copies the file itself (copy-data): nothing travels through this computer. The copy is made only where nothing is,
        and keeps the rights of the original."""
        if not self.capabilities.server_copy:
            raise RemoteActionFailed(_(NO_COPY_TEXT))
        sftp = self._sftp_now()

        made_here: list[bool] = []  # the copy this call made itself: only that one is removed after a failure

        async def copy() -> None:
            async with await sftp.open(source, "rb", block_size=0) as original:
                rights = (await original.stat()).permissions
                async with await _opened(sftp, target, "xb") as made:
                    made_here.append(True)
                    await sftp.remote_copy(original, made)
            if rights is not None:
                try:
                    await sftp.chmod(target, rights & 0o7777)
                except asyncssh.SFTPError:
                    pass  # the copy is whole; only the rights of the original could not be given to it

        try:
            self._run_copy(copy(), f"copy-data {source} to {target}")
        except CreateRefused as refused:
            if self.name_taken(target):
                raise NameTaken(_(NAME_TAKEN_TEXT)) from refused.__cause__
            raise RemoteActionFailed(str(refused.__cause__) or _("The server refused to make the copy.")) from refused.__cause__
        except RemoteActionFailed as error:
            if made_here:
                self._remove_half_copy(target, error)
            raise

    def _remove_half_copy(self, target: str, error: RemoteActionFailed) -> None:
        """A copy that failed halfway goes again; when it can't, because the connection is gone, the message says it is still there."""
        try:
            self._sftp_call(self._sftp_now().remove(target), target)
        except RemoteActionFailed as problem:
            text = f"{error} {_(HALF_COPY_LEFT_TEXT).format(path=target)}"
            raise (ConnectionLost(text) if isinstance(problem, ConnectionLost) or isinstance(error, ConnectionLost) else RemoteActionFailed(text)) from error

    @override
    def change_password(self, old: str, new: str) -> PasswordAnswer:
        """passwd asks in a terminal of its own; each question is answered as it comes, and the talk ends when passwd asks more than it
        does when all goes well. The passwords go to passwd only: they are never in what is returned, nor written anywhere."""
        if not self.capabilities.has("passwd"):
            raise RemoteActionFailed(_(NO_PASSWORD_TEXT))
        self.log.hide(old)  # neither is ever written, whatever passwd or the server answers (OR-19)
        self.log.hide(new)
        self.log.asked(PASSWD_COMMAND)
        talk = PasswordTalk(old, new)

        async def go() -> PasswordAnswer:
            process = await self._client_now().create_process(PASSWD_COMMAND, term_type="dumb", encoding="utf-8", errors="replace")
            heard: list[str] = []
            screen = ""
            try:
                while True:
                    chunk = await asyncio.wait_for(process.stdout.read(PASSWORD_READ_BYTES), PASSWORD_ANSWER_SECONDS)
                    if not chunk:
                        break
                    heard.append(chunk)
                    screen += chunk
                    answer = talk.reply(screen)
                    if answer is not None:
                        process.stdin.write(answer + "\n")
                        screen = ""
            except AskedTooOften:
                process.terminate()
                return PasswordAnswer(False, shown_answer("".join(heard), (old, new)) or _(PASSWORD_REFUSED_TEXT))
            except TimeoutError:
                process.terminate()
                unknown = _(PASSWORD_UNKNOWN_TEXT) if talk.new_given == 2 else _(PASSWORD_NO_ANSWER_TEXT)  # both asked: it may have changed
                return PasswordAnswer(False, shown_answer("".join(heard), (old, new)) or unknown)
            try:
                done = await asyncio.wait_for(process.wait(), PASSWORD_ANSWER_SECONDS)
            except TimeoutError:
                process.terminate()
                return PasswordAnswer(False, _(PASSWORD_UNKNOWN_TEXT))  # it never said it was done: the stored password stays
            text = shown_answer("".join(heard), (old, new))
            return PasswordAnswer(done.exit_status == 0, text if text or done.exit_status == 0 else _(PASSWORD_REFUSED_TEXT))

        try:
            answer = self._await(go(), PASSWORD_ANSWER_SECONDS * 4)
            self.log.answered("the password was changed" if answer.changed else "the password was not changed")
            return answer
        except (ConnectionLost, *LOST_ERRORS) as error:
            # both new passwords were typed: the server may have taken the new one before the line went
            lost = str(error) if isinstance(error, ConnectionLost) else _(LOST_TEXT)
            raise ConnectionLost(f"{lost} {_(PASSWORD_UNKNOWN_TEXT)}" if talk.new_given == 2 else lost) from error
        except asyncssh.ChannelOpenError as error:
            raise RemoteActionFailed(_(PASSWORD_NO_SESSION_TEXT)) from error  # the server opened no session for passwd: no shell here
        except (asyncssh.Error, OSError) as error:
            raise RemoteActionFailed(_(PASSWORD_FAILED_TEXT).format(reason=str(error) or type(error).__name__)) from error

    @override
    def checksum(self, path: str, algorithm: str, keep_going: KeepGoing = lambda: True) -> str | None:
        """SFTP's check-file-name: the server reads the file and sends its hash; nothing travels through this computer (FE-01). The
        server may answer with another algorithm than the one asked for: that is refused calmly, never shown as the one asked for."""
        if algorithm not in self.capabilities.checksums:
            raise RemoteActionFailed(_(NO_CHECKSUM_TEXT))
        sftp = self._sftp_now()
        handler = getattr(sftp, "_handler", None)
        send = cast("Callable[[bytes, Sequence[bytes], asyncio.Future[tuple[int, SSHPacket]]], None] | None", getattr(handler, "_send_request", None))
        status = cast("Callable[[SSHPacket], None] | None", getattr(handler, "_process_status", None))
        if send is None or status is None:
            raise RemoteActionFailed(_(NO_CHECKSUM_TEXT))
        request, refusal = send, status

        async def ask() -> tuple[str, bytes] | None:
            waiter: asyncio.Future[tuple[int, SSHPacket]] = asyncio.get_running_loop().create_future()
            request(CHECK_FILE_REQUEST, [String(sftp.encode(path)), String(algorithm), UInt64(0), UInt64(0), UInt32(0)], waiter)
            while not waiter.done():
                await asyncio.wait({waiter}, timeout=STOP_STEP_SECONDS)
                if not waiter.done() and not keep_going():
                    waiter.cancel()  # asyncssh leaves the late answer of a cancelled request aside
                    if self._own_channel:
                        sftp.exit()  # the server hashes on this channel alone: closing it lets the server stop
                    return None
            kind, packet = waiter.result()
            if kind == FXP_STATUS:
                refusal(packet)  # raises the server's refusal
            if kind != FXP_EXTENDED_REPLY:
                raise RemoteActionFailed(_(ODD_CHECKSUM_TEXT))
            used = packet.get_string().decode("ascii", "replace")
            return used, packet.get_remaining_payload()

        self.log.asked(f"check-file-name {algorithm} {path}")
        try:
            answer = self._await(ask(), COMMAND_SECONDS)  # a large file takes the server a while
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError, ValueError) as error:
            text = str(error) or _("The server refused to compute this checksum.")
            self.log.failed(text)
            raise RemoteActionFailed(text) from error
        except ChronoFtpError as error:
            self.log.failed(str(error))
            raise
        if answer is None:
            self.log.note("stopped")
            return None
        used, digest = answer
        if used.lower() != algorithm:
            self.log.failed(f"answered with {used}")
            raise RemoteActionFailed(_(OTHER_CHECKSUM_TEXT).format(used=used, wanted=algorithm))
        if len(digest) * 2 != CHECKSUM_HEX_LENGTHS[algorithm]:
            self.log.failed("an answer of the wrong length")
            raise RemoteActionFailed(_(ODD_CHECKSUM_TEXT))  # input (OR-15): a hash of blocks or of nothing is no checksum of the file
        found = digest.hex()
        self.log.answered(found)
        return found

    @override
    def login_of_its_own(self) -> "SftpChannel":
        """An SFTP channel of its own over this login, for checksums: a server answers one SFTP channel's requests in turn, so the
        tab's own requests would wait behind a large file's hash. No new login is made."""
        client = self._client_now()

        async def opened() -> asyncssh.SFTPClient:
            if sshoptions.needs_its_own_channel(self.connection.ssh):
                return await self._own_sftp(client)  # the server command, and the sizes, hold for every channel of this connection (FK-01)
            return await client.start_sftp_client(path_errors="surrogateescape", sftp_version=self.connection.ssh.sftp_version)

        try:
            sftp = self._await(opened())
        except LOST_ERRORS as error:
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            raise self._no_file_transfer(self.connection.ssh) from error  # the same cause, named the same way (review round 12)
        return SftpChannel(self, sftp)

    @override
    def run_stoppable(self, command: str, keep_going: KeepGoing) -> CommandResult | None:
        """The command runs as run does; every STOP_STEP_SECONDS keep_going is asked. The shell first tells its number and its process
        group: the server's SSH starts it in a session, and so a group, of its own, which holds every process of the command (find, the
        *sum tools, awk); a stop ends that group where the shell is really its leader (group_kill_command), sends the SSH signal and
        closes the channel, so nothing waits for it any more."""
        client = self._client_now()
        end = self._ended

        async def go() -> CommandResult | None:
            process = await client.create_process(sendable(GROUP_LINE + command), stdin=asyncssh.DEVNULL, encoding="utf-8", errors="surrogateescape")
            first = asyncio.ensure_future(process.stdout.readline())
            while not first.done():
                await asyncio.wait({first}, timeout=STOP_STEP_SECONDS)
                if not first.done() and not keep_going():
                    first.cancel()
                    await asyncio.gather(first, return_exceptions=True)
                    await end(client, process, "")
                    return None
            line = first.result()
            killing = group_kill_command(line)
            before = "" if line.startswith(PID_MARK) else line  # a shell that did not tell it: that line is output
            ending = asyncio.ensure_future(process.wait(check=False))
            while not ending.done():
                await asyncio.wait({ending}, timeout=STOP_STEP_SECONDS)
                if not ending.done() and not keep_going():
                    ending.cancel()
                    await asyncio.gather(ending, return_exceptions=True)
                    await end(client, process, killing)
                    return None
            result = ending.result()
            return CommandResult(result.exit_status if result.exit_status is not None else -1, before + _text(cast("bytes | str | None", result.stdout)), _text(cast("bytes | str | None", result.stderr)))

        self.log.asked(f"run {command}")
        try:
            result = self._await(go(), COMMAND_SECONDS)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "no shell")
            raise RemoteActionFailed(str(error) or _("The server has no shell for this login.")) from error
        except ConnectionLost as error:
            self.log.failed(str(error))
            raise
        if result is None:
            self.log.note("stopped")
            return None
        self._log_result(result)
        return result

    @staticmethod
    async def _ended(client: "asyncssh.SSHClientConnection", process: "asyncssh.SSHClientProcess[str]", killing: str) -> None:
        """A stopped command: every process of it ended on the server where killing says how, and its channel closed."""
        if killing:
            try:
                await asyncio.wait_for(client.run(killing, check=False, stdin=asyncssh.DEVNULL), PROBE_SECONDS)
            except (asyncssh.Error, OSError):  # a TimeoutError is an OSError
                pass  # the channel is closed below all the same
        try:
            process.terminate()
        except (asyncssh.Error, OSError):
            pass
        process.close()

    @override
    def run_streamed(self, command: str, keep_going: KeepGoing, each: Callable[[str], None], separator: str = "\n") -> bool:
        """As run_stoppable, but every record goes to each as soon as the server sent it (FN-01): a find shows what it found at once."""
        client = self._client_now()

        async def step[T](reading: "asyncio.Future[T]") -> bool:
            while not reading.done():
                await asyncio.wait({reading}, timeout=STOP_STEP_SECONDS)
                if not reading.done() and not keep_going():
                    reading.cancel()
                    await asyncio.gather(reading, return_exceptions=True)
                    return False
            return True

        async def go() -> bool:
            process = await client.create_process(sendable(GROUP_LINE + command), stdin=asyncssh.DEVNULL, encoding="utf-8", errors="surrogateescape")
            first = asyncio.ensure_future(process.stdout.readline())
            if not await step(first):
                await self._ended(client, process, "")
                return False
            line = first.result()
            killing = group_kill_command(line)
            waiting = "" if line.startswith(PID_MARK) else line  # a shell that did not tell it: that line is output
            while True:
                reading = asyncio.ensure_future(process.stdout.readuntil(separator))
                if not await step(reading):
                    await self._ended(client, process, killing)
                    return False
                try:
                    record = waiting + reading.result()
                except asyncio.IncompleteReadError as error:
                    rest = waiting + cast(str, error.partial)
                    if rest:
                        each(rest)
                    break
                waiting = ""
                each(record.removesuffix(separator))
            await process.wait(check=False)
            return True

        self.log.asked(f"run {command}")
        try:
            done = self._await(go(), COMMAND_SECONDS)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "no shell")
            raise RemoteActionFailed(str(error) or _("The server has no shell for this login.")) from error
        self.log.note("finished" if done else "stopped")
        return done

    @override
    def server_time(self, moment: float | None) -> float | None:
        return self._shifted(moment)

    @override
    def run_briefly(self, command: str, seconds: float) -> CommandResult:
        """The command is ended on the server after seconds, and the connection goes on: a slow directory service never holds the
        tab's thread."""

        async def go() -> CommandResult:
            try:
                result = await asyncio.wait_for(self._client_now().run(sendable(command), check=False, stdin=asyncssh.DEVNULL, encoding="utf-8", errors="surrogateescape"), seconds)
            except TimeoutError as error:
                raise RemoteActionFailed(_(SLOW_COMMAND_TEXT).format(seconds=round(seconds))) from error
            return CommandResult(result.exit_status if result.exit_status is not None else -1, _text(cast("bytes | str | None", result.stdout)), _text(cast("bytes | str | None", result.stderr)))

        self.log.asked(f"run {command}")
        try:
            result = self._await(go(), seconds + CLOSE_SECONDS)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "refused")
            raise RemoteActionFailed(str(error) or _("The server refused this command.")) from error
        except RemoteActionFailed as error:
            self.log.failed(str(error))
            raise
        self._log_result(result)
        return result

    def _run(self, command: str, seconds: float) -> CommandResult:
        async def go() -> CommandResult:
            result = await self._client_now().run(sendable(command), check=False, stdin=asyncssh.DEVNULL, encoding="utf-8", errors="surrogateescape")
            return CommandResult(result.exit_status if result.exit_status is not None else -1, _text(cast("bytes | str | None", result.stdout)), _text(cast("bytes | str | None", result.stderr)))

        self.log.asked(f"run {command}")
        try:
            result = self._await(go(), seconds)
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            self.log.failed(str(error) or "no shell")
            raise RemoteActionFailed(str(error) or _("The server has no shell for this login.")) from error
        except ConnectionLost as error:
            self.log.failed(str(error))
            raise
        self._log_result(result)
        return result

    def _log_result(self, result: CommandResult) -> None:
        if not self.log.wanted(NORMAL):
            return  # a large output is never split for nothing
        self.log.answered(f"exit status {result.status}")
        self.log.answered_lines(result.output.splitlines())
        self.log.answered_lines(result.errors.splitlines())

    @override
    def read_file(self, path: str, most: int, keep_going: KeepGoing) -> bytes | None:
        """Block by block, so a stop waits for one block at most; nothing is written on this computer."""
        sftp = self._sftp_now()

        async def read() -> bytes | None:
            async with sftp.open(path, "rb") as remote:
                parts: list[bytes] = []
                place = 0
                while keep_going():
                    block = cast(bytes, await remote.read(BLOCK_SIZE, place))
                    if not block:
                        return b"".join(parts)
                    place += len(block)
                    if place > most:
                        raise RemoteActionFailed(_(TOO_LARGE_TEXT).format(most=most))
                    parts.append(block)
                return None

        self.log.asked(f"read {path} into memory, at most {most} bytes")
        try:
            found = self._await(read())
        except LOST_ERRORS as error:
            self.log.failed(_(LOST_TEXT))
            raise ConnectionLost(_(LOST_TEXT)) from error
        except (asyncssh.Error, OSError) as error:
            text = str(error) or _("The server refused to read this file.")
            self.log.failed(text)
            raise RemoteActionFailed(text) from error
        except ChronoFtpError as error:
            self.log.failed(str(error))
            raise
        self.log.answered("stopped" if found is None else f"{len(found)} bytes")
        return found

    @override
    def server_info(self) -> ServerInfo:
        """The SSH banner, the encryption agreed and the host key, as asyncssh learnt them on connecting (FP-03)."""
        client = self._client
        sftp = self._sftp
        if client is None or sftp is None:
            raise ConnectionLost(_(LOST_TEXT))

        def extra(name: str) -> str:
            value: object = client.get_extra_info(name)
            return str(value) if value else ""

        def both(sending: str, receiving: str) -> str:
            out, back = extra(sending), extra(receiving)
            return out if out == back else _("{out} to the server, {back} from it").format(out=out or _("none"), back=back or _("none"))

        encryption: list[tuple[str, str]] = [(_("Cipher"), both("send_cipher", "recv_cipher"))]
        mac = both("send_mac", "recv_mac")
        encryption.append(("MAC", mac if mac and mac != "none" else _("part of the cipher")))
        encryption.append((_("Key exchange"), self._witness.kex or _("unknown")))
        encryption.append((_("Compression"), both("send_compression", "recv_compression") or _("none")))
        identity: list[tuple[str, str]] = []
        key = client.get_server_host_key()
        if key is not None:
            identity.append((_("Host key type"), key.get_algorithm()))
            identity.append((_("Fingerprint (SHA-256)"), key.get_fingerprint("sha256")))
            try:
                identity.append((_("Fingerprint (MD5)"), key.get_fingerprint("md5")))
            except ValueError:
                pass  # a Python without MD5: the SHA-256 fingerprint says it all
        handler = getattr(sftp, "_handler", None)
        offers = tuple(name for flag, name in EXTENSIONS if getattr(handler, flag, False))
        offers += tuple(sorted(CHECK_FILE_EXTENSIONS & set(hello_extensions(sftp))))
        return ServerInfo(_("SFTP version {version} over SSH-2").format(version=sftp.version), extra("server_version"), tuple(encryption), tuple(identity), offers)

    @override
    def free_space(self, path: str) -> FreeSpace | None:
        """statvfs@openssh.com where the server offers it, else df where a shell has it; None where neither can tell."""
        handler = getattr(self._sftp, "_handler", None)
        if getattr(handler, "_supports_statvfs", False):
            try:
                found = self._sftp_call(self._sftp_now().statvfs(path), path)
                unit = found.frsize or found.bsize
                if not isinstance(unit, int) or unit <= 0:
                    return None  # an answer without a block size tells nothing (OR-15)
                return FreeSpace(size_from(found.bavail * unit), size_from(found.blocks * unit), "statvfs@openssh.com")
            except ConnectionLost:
                raise
            except (RemoteActionFailed, TypeError):
                pass  # refused for this folder: df may still tell
        if self.capabilities.has("df"):
            try:
                result = self._run(f"df -Pk -- {shlex.quote(path)}", PROBE_SECONDS)
            except ConnectionLost:
                raise
            except RemoteActionFailed:
                return None
            return space_from_df(result.output) if result.status == 0 else None
        return None


class SftpChannel(SshConnection):
    """A second SFTP channel over the login of a connection, for long requests (check-file): it shares that connection's login and
    thread, and closing it ends this channel alone, which also tells the server to stop its work on it."""

    def __init__(self, owner: SshConnection, sftp: asyncssh.SFTPClient) -> None:
        # SshConnection.__init__ is not called on purpose: it would start a thread and a login of its own
        self.connection = owner.connection
        self.password = None
        self.known_hosts = owner.known_hosts
        self.log = owner.log
        self.capabilities = owner.capabilities
        self._loop = owner._loop
        self._thread = owner._thread
        self._closed = False
        self._client = owner._client
        self._sftp = sftp
        self._witness = owner._witness
        self._own_channel = True

    @override
    def close(self) -> None:
        sftp = self._sftp
        if self._closed or sftp is None:
            return
        self._sftp = None

        async def finish() -> None:
            sftp.exit()
            await sftp.wait_closed()

        try:
            self._await(finish(), CLOSE_SECONDS)
        except (RemoteActionFailed, asyncssh.Error, OSError):
            pass  # it was gone already
        self._closed = True
