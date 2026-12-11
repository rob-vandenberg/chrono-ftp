import calendar
import re
import time

from chrono_ftp.connections.base import RemoteEntry, safe_name

# --- Version ------------------------------------------------------------
__version__ = "ftplisting.py 1.0.72"

# --- Version history ----------------------------------------------------
# v1.0.72: Initial: the lines of a LIST reply, for a server without MLSD or a connection set to leave it (FL-02, D-119). Every line is
#          input: one that can't be read is left out and named, never a crash (OR-15)

MONTHS: dict[str, int] = {name: number for number, name in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
UNIX_LINE: re.Pattern[str] = re.compile(
    r"(?P<mode>[-bcdlps][-rwxsStTL+.@]{9}[+.@]?)\s+(?P<links>\d+)\s+(?:(?P<owner>\S+)\s+)?(?:(?P<group>\S+)\s+)?(?P<size>\d{1,18})\s+"
    r"(?P<month>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+(?:(?P<hour>\d{1,2}):(?P<minute>\d{2})|(?P<year>\d{4}))\s(?P<name>.+)"
)
DOS_LINE: re.Pattern[str] = re.compile(
    r"(?P<month>\d{2})-(?P<day>\d{2})-(?P<year>\d{2,4})\s+(?P<hour>\d{1,2}):(?P<minute>\d{2})\s*(?P<half>[AaPp][Mm])?\s+"
    r"(?:(?P<folder><DIR>)|(?P<size>\d{1,18}))\s+(?P<name>.+)"
)
TOTAL_LINE: re.Pattern[str] = re.compile(r"total\s+\d+", re.IGNORECASE)
LINK_ARROW: str = " -> "
FUTURE_SLACK_SECONDS: float = 86400.0  # a date without a year more than a day ahead is last year's


def _moment(year: int, month: int, day: int, hour: int, minute: int) -> float | None:
    """The moment as the server's clock gave it, read as UTC; the time difference of the connection is added later (FL-05)."""
    try:
        return float(calendar.timegm((year, month, day, hour, minute, 0, 0, 0, 0)))
    except (OverflowError, ValueError):
        return None


def _unix(found: re.Match[str], now: float) -> RemoteEntry | None:
    mode = found.group("mode")
    month = MONTHS.get(found.group("month").lower())
    if month is None:
        return None
    day = int(found.group("day"))
    if not 1 <= day <= 31:
        return None
    if found.group("year") is not None:
        modified = _moment(int(found.group("year")), month, day, 0, 0)
    else:
        hour, minute = int(found.group("hour")), int(found.group("minute"))
        if hour > 23 or minute > 59:
            return None
        this_year = time.gmtime(now).tm_year
        modified = _moment(this_year, month, day, hour, minute)
        if modified is not None and modified > now + FUTURE_SLACK_SECONDS:
            modified = _moment(this_year - 1, month, day, hour, minute)  # "Dec 31 23:00" read in January: last year's
    name = found.group("name")
    kind = mode[0]
    target = ""
    if kind == "l" and LINK_ARROW in name:
        name, _arrow, target = name.partition(LINK_ARROW)
    if name in (".", "..") or not safe_name(name):
        return None
    return RemoteEntry(
        name,
        kind == "d",
        int(found.group("size")),
        modified,
        mode[1:10],
        found.group("owner") or "",
        found.group("group") or "",
        kind == "l",
        target,
        special=kind in "bcps",  # a link is shown as one to a file until what it leads to is asked, where links are resolved (FL-07)
    )


def _dos(found: re.Match[str]) -> RemoteEntry | None:
    year = int(found.group("year"))
    if year < 100:
        year += 2000 if year < 70 else 1900
    month, day = int(found.group("month")), int(found.group("day"))
    hour, minute = int(found.group("hour")), int(found.group("minute"))
    half = (found.group("half") or "").lower()
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "pm" else 0)
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour <= 23 and minute <= 59):
        return None
    name = found.group("name")
    if name in (".", "..") or not safe_name(name):
        return None
    folder = found.group("folder") is not None
    return RemoteEntry(name, folder, 0 if folder else int(found.group("size")), _moment(year, month, day, hour, minute))


def entry_of_line(line: str, now: float) -> RemoteEntry | None:
    """One line of a LIST reply, in the Unix form or the DOS form; None for a line that is none of these, or names "." or "..". now is
    the server's moment, to place a date without a year."""
    text = line.rstrip("\r\n")
    unix = UNIX_LINE.fullmatch(text)
    if unix is not None:
        return _unix(unix, now)
    dos = DOS_LINE.fullmatch(text)
    if dos is not None:
        return _dos(dos)
    return None


def read_listing(lines: list[str], now: float) -> tuple[list[RemoteEntry], list[str]]:
    """The entries of a LIST reply, and the lines that could not be read (OR-15). A "total" line and an empty one are no entries."""
    entries: list[RemoteEntry] = []
    unread: list[str] = []
    for line in lines:
        text = line.rstrip("\r\n")
        if not text.strip() or TOTAL_LINE.fullmatch(text.strip()):
            continue
        entry = entry_of_line(text, now)
        if entry is not None:
            entries.append(entry)
        elif not text.endswith((" .", " ..")):
            unread.append(text)
    return entries, unread


def has_time_of_day(line: str) -> bool:
    """Whether a Unix LIST line gives the hour and minute, so it can be held against the UTC of MDTM to find the time difference."""
    found = UNIX_LINE.fullmatch(line.rstrip("\r\n"))
    return found is not None and found.group("hour") is not None
