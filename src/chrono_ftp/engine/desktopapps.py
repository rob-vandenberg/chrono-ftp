"""The programs the desktop names for a type of file, for Open With (FN-03, D-121): read from the .desktop files of the XDG data folders,
as a Linux desktop does. Each file is input: one that can't be read is left out, never a failure (OR-15)."""

import configparser
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import override

from chrono_ftp.core.editors import FILE_FIELD

# --- Version ------------------------------------------------------------
__version__ = "desktopapps.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: the programs for a type of file from the .desktop files, with their command lines (FN-03)

ENTRY: str = "Desktop Entry"
FILE_CODES: re.Pattern[str] = re.compile(r"%[fFuU]")  # the file, or files, or their addresses: here always the one file
OTHER_CODES: re.Pattern[str] = re.compile(r"%[a-zA-Z]")  # the icon, the name and the rest: left out, as the desktop does without them
MOST_FILES: int = 5000  # a desktop has a few hundred; more is no desktop's folder


@dataclass(frozen=True)
class Program:
    name: str
    command: str  # with %f where the file goes


class _CaseKeeping(configparser.ConfigParser):
    """The keys keep their case, as the desktop reads them."""

    @override
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def data_folders() -> list[str]:
    """The XDG data folders, the person's own first, as the desktop looks there."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    others = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [home, *[folder for folder in others.split(":") if folder]]


def command_of(exec_line: str) -> str:
    """The Exec line of a .desktop file as a command line of Chrono FTP: the file where it asks for one (else at the end), %% as %, and
    the other codes left out."""
    line = exec_line.replace("%%", "\0")
    line = FILE_CODES.sub("\x01", line, count=1)  # held aside while the other codes go
    line = OTHER_CODES.sub("", line)
    return " ".join(line.replace("\x01", FILE_FIELD).replace("\0", "%").split())


def program_of(path: str, types: Iterable[str]) -> Program | None:
    """The program of one .desktop file where it opens one of the types and wants to be shown; None otherwise."""
    reader = _CaseKeeping(interpolation=None, strict=False)
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            reader.read_file(file)
    except (OSError, configparser.Error):
        return None
    if not reader.has_section(ENTRY):
        return None
    entry = reader[ENTRY]
    if entry.get("Type", "") != "Application" or entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
        return None
    offered = {kind.strip() for kind in entry.get("MimeType", "").split(";") if kind.strip()}
    name, exec_line = entry.get("Name", "").strip(), entry.get("Exec", "").strip()
    if not name or not exec_line or not offered & set(types):
        return None
    return Program(name, command_of(exec_line))


def programs_for(types: Iterable[str], folders: Iterable[str] | None = None) -> list[Program]:
    """Every program for one of the types (the file's own type and the types it is a kind of), by name; a .desktop file of the same name
    in an earlier folder hides a later one, as on the desktop."""
    wanted = list(types)
    seen: set[str] = set()
    found: dict[str, Program] = {}
    count = 0
    for folder in folders if folders is not None else data_folders():
        applications = os.path.join(folder, "applications")
        for root, _folders, files in os.walk(applications):
            for name in sorted(files):
                count += 1
                if count > MOST_FILES:
                    return sorted(found.values(), key=lambda program: program.name.casefold())
                if not name.endswith(".desktop"):
                    continue
                key = os.path.relpath(os.path.join(root, name), applications).replace(os.sep, "-")
                if key in seen:
                    continue
                seen.add(key)
                program = program_of(os.path.join(root, name), wanted)
                if program is not None and program.command not in {known.command for known in found.values()}:
                    found[key] = program
    return sorted(found.values(), key=lambda program: program.name.casefold())
