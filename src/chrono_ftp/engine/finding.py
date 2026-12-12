"""Find files on the server (FN-01, D-120): by one find on the server where a shell with GNU find is there, else by walking the listings
folder by folder, so it works on every connection. What it finds goes to the window as it comes, in batches; a stop ends it at once.
Names are matched with the program's one mask engine (FD-01), sizes and dates included."""

import shlex
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from chrono_ftp.connections.base import FIND_PRINTF, KeepGoing, RemoteConnection, RemoteEntry, joined, parent_of, safe_name
from chrono_ftp.core import masks, serveroptions
from chrono_ftp.core.errors import ConnectionLost, RemoteActionFailed
from chrono_ftp.transfers.filebyfile import leads_above

# --- Version ------------------------------------------------------------
__version__ = "finding.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: find on the server with find, or by walking the listings, matched with the mask engine, live and stoppable (FN-01)

RECORD_END: str = "\0"  # find ends each record with a NUL: a name may hold a line break, never a NUL
FIELDS: int = 5  # kind, kind it leads to, size, time, path
BATCH_SIZE: int = 500  # found items handed to the window at once, at most
BATCH_SECONDS: float = 0.25  # and at least this often while find gives some


@dataclass(frozen=True)
class Found:
    """One file or folder found: where it is, and the entry its folder's listing would give."""

    folder: str
    entry: RemoteEntry

    @property
    def path(self) -> str:
        return joined(self.folder, self.entry.name)


Report = Callable[[list[Found]], None]


def find_command(folder: str, follow_links: bool) -> str:
    """One find below the folder, everything in it but the folder itself: per item its kind, the kind it leads to (a link), its size, its
    time and its path, NUL-ended. The path goes through shlex.quote (OR-19); one that starts with a hyphen gets ./ before it, as find has
    no --. -L only where the connection follows links to folders; find itself steps over a loop of links. Under -L, find gives a link
    the kind it leads to: -xtype l still knows it, so a link stays a link, and a delete of it never reaches through it."""
    start = shlex.quote(f"./{folder}" if folder.startswith("-") else folder)
    fields = "\\t%Y\\t%s\\t%T@\\t%p\\0"
    if not follow_links:
        return f"find {start} -mindepth 1 -printf '%y{fields}' 2>/dev/null"
    return f"find -L {start} -mindepth 1 \\( -xtype l -printf 'l{fields}' -o -printf '%y{fields}' \\) 2>/dev/null"


def found_of(record: str, folder: str) -> Found | None:
    """One record of find_command; None for one that can't be read or a name that can't be handled safely (OR-15)."""
    parts = record.split("\t", FIELDS - 1)
    if len(parts) != FIELDS:
        return None
    kind, leads_to, size_text, time_text, path = parts
    if folder.startswith("-") and path.startswith("./"):
        path = path[2:]
    name = path.rsplit("/", 1)[-1]
    if not safe_name(name) or not size_text.isdigit():
        return None
    try:
        modified: float | None = float(time_text)
    except ValueError:
        modified = None
    is_link = kind == "l"
    is_folder = (leads_to if is_link else kind) == "d"
    entry = RemoteEntry(name, is_folder, 0 if is_folder else int(size_text), modified, is_link=is_link, special=kind in ("p", "s", "b", "c"))
    return Found(parent_of(path) or "/", entry)


def _wanted(mask: masks.Mask, found: Found, now: float) -> bool:
    entry = found.entry
    size = None if entry.is_folder else entry.size
    return masks.named(mask, entry.name, entry.is_folder, found.folder, size, entry.modified, now)


def search(connection: RemoteConnection, folder: str, mask: masks.Mask, keep_going: KeepGoing, report: Report) -> bool:
    """Every file and folder below folder that the mask names, handed to report as it is found; False when keep_going said stop. A
    folder that can't be read is passed by; a lost connection is raised."""
    if connection.capabilities.shell and connection.capabilities.has(FIND_PRINTF):
        return _by_find(connection, folder, mask, keep_going, report)
    return _by_walking(connection, folder, mask, keep_going, report)


def _by_find(connection: RemoteConnection, folder: str, mask: masks.Mask, keep_going: KeepGoing, report: Report) -> bool:
    """What find gives, gathered and handed on every BATCH_SIZE items or BATCH_SECONDS, so a large result fills the table in steps."""
    now = time.time()
    batch: list[Found] = []
    handed = time.monotonic()

    def hand_on() -> None:
        nonlocal handed
        if batch:
            report(list(batch))
            batch.clear()
        handed = time.monotonic()

    def each(record: str) -> None:
        found = found_of(record, folder)
        if found is None:
            return
        entry = found.entry
        found = Found(found.folder, RemoteEntry(entry.name, entry.is_folder, entry.size, connection.server_time(entry.modified), is_link=entry.is_link, special=entry.special))
        if _wanted(mask, found, now):
            batch.append(found)
        if len(batch) >= BATCH_SIZE or (batch and time.monotonic() - handed >= BATCH_SECONDS):
            hand_on()

    def going() -> bool:
        if batch and time.monotonic() - handed >= BATCH_SECONDS:
            hand_on()  # find is quiet a while: what it found so far shows meanwhile
        return keep_going()

    complete = connection.run_streamed(find_command(folder, connection.follows_folder_links()), going, each, RECORD_END)
    hand_on()  # the last ones
    return complete


def _real(connection: RemoteConnection, path: str) -> str | None:
    """Where a folder really is, as the server says; None where it can't say (a refusal is no answer)."""
    try:
        return connection.resolved(path)
    except ConnectionLost:
        raise
    except RemoteActionFailed:
        return None


def _by_walking(connection: RemoteConnection, folder: str, mask: masks.Mask, keep_going: KeepGoing, report: Report) -> bool:
    """Folder by folder, nearest first. A link to a folder is walked only where the connection follows them, never into a folder the walk
    has already reached (by where the server says it really is), and no deeper than DEEPEST_FOLLOWED where it can't say (FL-07)."""
    now = time.time()
    following = connection.follows_folder_links()
    start_real = _real(connection, folder) if following else None
    reached: set[str] = {start_real or folder}
    waiting: deque[tuple[str, str, int]] = deque([(folder, start_real or folder, 0)])
    while waiting:
        if not keep_going():
            return False
        here, here_real, depth = waiting.popleft()
        try:
            entries, _left_out = connection.list_folder_all(here)
        except ConnectionLost:
            raise
        except RemoteActionFailed:
            continue  # a folder that can't be read is passed by, as find passes it by
        batch: list[Found] = []
        for entry in entries:
            found = Found(here, entry)
            if _wanted(mask, found, now):
                batch.append(found)
            if not entry.is_folder or entry.special:
                continue
            path = joined(here, entry.name)
            if not entry.is_link:
                real = joined(here_real, entry.name)
            elif following and depth < serveroptions.DEEPEST_FOLLOWED and not (entry.link_target and leads_above(here, entry.link_target)):
                real = _real(connection, path) or path  # a server that gives the path as typed: the link's own target and the depth guard
            else:
                continue
            if real in reached:
                continue
            reached.add(real)
            waiting.append((path, real, depth + 1))
        if batch:
            report(batch)
    return True
