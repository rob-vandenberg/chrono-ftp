"""One tab of the main window: a connection with its own local and remote folder, and the files of it open for editing (OR-4)."""

import subprocess
from dataclasses import dataclass, field

from chrono_ftp.connections.base import Capabilities, RemoteConnection, RemoteEntry
from chrono_ftp.core.connection import Connection
from chrono_ftp.engine.jobs import Worker
from chrono_ftp.transfers.queue import Job
from chrono_ftp.ui.sidebar import FolderHistory
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "session.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: An edited file knows its temporary folder, the program Chrono FTP started for it, and its copy as last seen (FN-02)
# v1.0.72: lost_at and by_itself: a connection lost while idle logs in again by itself until its time limit (FL-04)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: A tab holds every host key the person trusted for this run only, and a new password for a server that says the old one has
#          expired (FK-06, FK-08)
# v0.0.47: A tab of a pasted address knows it is in no list, so nothing of it is ever written (FJ-11)
# v0.0.47: Review round 6: the mark of a tab that is in no list sits on its connection, so every copy of that tab carries it (FJ-11)
# v0.0.47: Review round 1: one place answers whether anything of a tab may be kept on this computer, and every writer asks it (FJ-03)
# v0.0.45: What Ctrl+C copied, and a copy from one server to another that goes through this computer (FI-03)
# v0.0.41: Each tab keeps the filter of the left side too (FD-06)
# v0.0.40: Each tab can pause its automatic refresh (FG-15)
# v0.0.39: Each tab keeps whether each side shows thumbnails (FQ-02)
# v0.0.38: Each tab can keep its own sort order and column widths, and knows whether an automatic refresh is on its way (FP-01)
# v0.0.34: Each tab keeps whether synchronized browsing is on, and the folder a step of it asked for on the server (FH-05); the folder
#          each side fell back to while the person has not moved it (FH-06)
# v0.0.13: An edited file knows the last save sent, so a retry of it in the queue counts as its save again
# v0.0.11: Moved here from mainwindow.py, unchanged; the helpers lost their leading underscore (D-041)


MAY_NOT_KEEP_TEXT: str = N_("This tab was opened from an address, so it is in no connection list and nothing of it is kept on this computer.")


def may_keep_connection(connection: Connection) -> bool:
    """The same question of a connection alone, for the places that have one and no tab (FJ-11)."""
    return not connection.not_saved


def may_keep(session: "Session | None") -> bool:
    """Whether anything may be written on this computer under this tab's name: its password, the user name a server accepted, the
    connection that was last live, its place in the tab row, a workspace, a bookmark. False for a tab opened from a pasted address,
    which is saved nowhere (FJ-11, OR-19). Every writer asks this one question, so no new writer can forget it. The mark sits on the
    connection, so a copy of a tab carries it and the connection layer keeps such a tab's log apart (FJ-11)."""
    return session is not None and not session.connection.not_saved


@dataclass(eq=False)
class EditedFile:
    """A file of the server, open in a program here: its copy goes back when the program saves it."""

    session: "Session"
    folder: str
    name: str
    unsent: bool = False  # saved, and not yet on its way to the server
    job: Job | None = None  # on its way now; only its end says the save reached the server
    last_job: Job | None = None  # the last one sent: a retry of it in the queue is on its way again (EditPart._relink_edit)
    waited: int = 0  # how often the copy was not there
    saves: int = 0  # how many saves were noticed: a fresh copy that started before one of them is out of date
    held: bool = False  # stopped or refused: it goes only with a new save of this file
    after_reconnect: bool = False  # refused: a new connection may also send it
    temporary: str = ""  # the temporary folder of the copy, which mirrors the server's path below it (FN-02)
    process: "subprocess.Popen[bytes] | None" = None  # the program Chrono FTP started for it, where it follows that program's end
    started: float = 0.0  # when that program started (time.monotonic)
    saves_at_start: int = 0  # the saves noticed before it started: a program that adds none handed the file on, or only looked
    closed: bool = False  # that program ended: once the last save is on the server, the copy goes
    seen: tuple[int, int] | None = None  # the copy's time and size when it was last seen: a save the watcher has not told yet differs

    @property
    def pending(self) -> bool:
        return self.unsent or self.job is not None


@dataclass(eq=False)
class Session:
    """One tab: a connection with its own local and remote folder (OR-4)."""

    connection: Connection
    worker: Worker
    local_folder: str
    remote_folder: str = ""
    remote: RemoteConnection | None = None
    entries: tuple[RemoteEntry, ...] = ()
    alive: bool = False
    connecting: bool = False
    lost_at: float | None = None  # when the connection was found lost while idle; None: not lost, or the person took over (FL-04)
    by_itself: bool = False  # the login under way is Chrono FTP's own, after a loss while idle: a plain failure of it is tried again quietly
    password: str | None = None
    typed_password: bool = False  # stored only once the server accepted it
    typed_user: bool = False  # saved with the connection only once the server accepted it
    user_before: str = ""  # what Cancel goes back to
    wanted_folder: str = ""  # the last folder asked for: an older answer is left out
    home_folder: str = ""
    connected_at: float = 0.0
    remote_history: FolderHistory = field(default_factory=FolderHistory)
    local_history: FolderHistory = field(default_factory=FolderHistory)
    name_mask: str = ""  # the filter of the right side
    local_name_mask: str = ""  # the filter of the left side while this tab is shown (FD-06)
    sync_browsing: bool = False  # synchronized browsing, per tab (FH-05)
    local_fallback: str = ""  # the home folder the left side opened as its starting folder was gone; empty once the person moved it
    remote_fallback: str = ""  # the same on the server
    sync_asked: str = ""  # the folder synchronized browsing asked the server for: its arrival is no step of the person
    leftovers: dict[str, tuple[float, int]] = field(default_factory=dict[str, tuple[float, int]])  # see tidy; only the session's thread uses it
    local_columns: bytes = b""  # the sort order and column widths of each side while another tab is shown, where they are kept per tab (FP-01)
    remote_columns: bytes = b""
    auto_refreshing: bool = False  # an automatic refresh is on its way: the next waits for it (FP-01)
    local_thumbnails: bool = False  # the thumbnail view of each side, per tab (FQ-02)
    remote_thumbnails: bool = False
    refresh_problem: str = ""  # what the last automatic refresh could not do: said once, not at every refresh
    refresh_paused: bool = False  # Pause Automatic Refresh, from the menu of the tab (FG-15)
    wanted_start: str = ""  # the folder on the server this tab is to open in, from the workspace it came from (FI-02)
    trusted_keys: tuple[str, ...] = ()  # every host key the person trusted for this run only; written nowhere. A connection through a
    # jump host meets two servers, and the person may trust both for this run (FK-04, FK-08)
    new_password: str = ""  # a new password for a server that says the old one has expired; used at the next login only (FK-06)

    @property
    def capabilities(self) -> Capabilities:
        return self.remote.capabilities if self.remote is not None and self.alive else Capabilities()


@dataclass(eq=False)
class CopiedFiles:
    """What Ctrl+C copied: where the files are, so Ctrl+V in another tab knows what to fetch (FI-03). text is exactly what was put on
    the clipboard: once the clipboard holds something else, this copy is no longer what the person would paste."""

    session: "Session | None"  # None: the left side, this computer
    folder: str
    entries: tuple[RemoteEntry, ...]  # exactly what the person saw and chose
    text: str

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(entry.name for entry in self.entries)


@dataclass(eq=False)
class Relay:
    """A copy from one server to another that goes through this computer: first the download, then the upload of what arrived (FI-03)."""

    target: "Session"
    folder: str  # where it goes on the target server
    name: str
    copy: str  # the copy on this computer
    temporary: str  # the folder that holds it; it goes when the relay ends
    uploading: bool = False  # the download is done and the upload runs


def no_progress(_amount: int) -> None:
    pass


def login_of(session: Session) -> tuple[str, int, str]:
    return session.connection.host, session.connection.port, session.connection.user


def same_server(first: Session, second: Session) -> bool:
    return login_of(first) == login_of(second)


def is_at_or_below(path: str, top: str) -> bool:
    return path == top or path.startswith(top.rstrip("/") + "/")
