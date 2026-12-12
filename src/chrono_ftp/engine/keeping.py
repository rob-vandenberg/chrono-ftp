"""Keeping a remote folder up to date (FO-06): what a local folder and its subfolders hold, looked at again where the watcher says
something changed, and what has to go to the server for it: uploads for what is new or changed, deletes for what is gone. The watching
itself is the window's (Qt's own watcher, no new library: the owner, Q161); this part needs no screen."""

import os
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from chrono_ftp.connections.base import joined

# --- Version ------------------------------------------------------------
__version__ = "keeping.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the look at a local tree, limited in folders, and the uploads and deletes a change of it asks for (FO-06)


@dataclass(frozen=True)
class Seen:
    """One name in a local folder as it was last seen: a folder, or a file with its size and time."""

    is_folder: bool
    size: int = 0
    modified_ns: int = 0


class Kind(Enum):
    UPLOAD = "upload"  # a new or changed file, or a new folder with all it holds
    DELETE = "delete"  # gone here, so gone there


@dataclass(frozen=True)
class Change:
    kind: Kind
    local: str
    remote: str
    is_folder: bool


Tree = dict[str, dict[str, Seen]]  # each folder, with what it holds


class TooManyFolders(Exception):
    """The tree holds more folders than the person allowed to be watched."""


def look(folder: str) -> dict[str, Seen]:
    """What one folder holds now, empty where it can't be read. A link to a file counts as the file it leads to; a link to a folder is
    left out, so nothing outside the folder is ever watched or sent."""
    return look_if_readable(folder) or {}


def look_if_readable(folder: str) -> dict[str, Seen] | None:
    """As look, but None where the folder is gone or can't be read: that tells nothing about what it holds, so it never counts as
    everything deleted (a drive unplugged, a share gone for a moment)."""
    found: dict[str, Seen] = {}
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return None
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                found[entry.name] = Seen(True)
            elif entry.is_file(follow_symlinks=True):
                details = entry.stat(follow_symlinks=True)
                found[entry.name] = Seen(False, details.st_size, details.st_mtime_ns)
        except OSError:
            continue  # gone meanwhile: the next look tells
    return found


def look_at_tree(root: str, most_folders: int) -> Tree:
    """Every folder of the tree, root first, each with what it holds; TooManyFolders where it holds more than most_folders."""
    tree: Tree = {}
    waiting = [root]
    while waiting:
        folder = waiting.pop()
        if len(tree) >= most_folders:
            raise TooManyFolders()
        tree[folder] = look(folder)
        waiting.extend(os.path.join(folder, name) for name, seen in sorted(tree[folder].items(), reverse=True) if seen.is_folder)
    return tree


def remote_path(root: str, remote_root: str, local: str) -> str:
    """Where a local path lies on the server: the same place below the remote folder."""
    relative = os.path.relpath(local, root)
    return remote_root if relative == os.curdir else joined(remote_root, relative.replace(os.sep, "/"))


def changes(root: str, remote_root: str, folder: str, before: dict[str, Seen], now: dict[str, Seen]) -> list[Change]:
    """What one folder's change asks of the server: a name that is new or whose file changed is uploaded, a name that is gone is deleted.
    A name that turned from a file into a folder, or back, is deleted there first and then uploaded."""
    found: list[Change] = []
    for name in sorted(before.keys() - now.keys()):
        path = os.path.join(folder, name)
        found.append(Change(Kind.DELETE, path, remote_path(root, remote_root, path), before[name].is_folder))
    for name in sorted(now):
        path = os.path.join(folder, name)
        seen, earlier = now[name], before.get(name)
        if earlier is not None and earlier == seen:
            continue
        if earlier is not None and earlier.is_folder and seen.is_folder:
            continue  # a folder that is still a folder: what changed in it is told for it itself
        if earlier is not None and earlier.is_folder != seen.is_folder:
            found.append(Change(Kind.DELETE, path, remote_path(root, remote_root, path), earlier.is_folder))
        found.append(Change(Kind.UPLOAD, path, remote_path(root, remote_root, path), seen.is_folder))
    return found


def folders_below(tree: Tree, folder: str) -> list[str]:
    """The folder and every folder of the tree below it, for a folder that is gone or new."""
    prefix = folder.rstrip(os.sep) + os.sep
    return [each for each in tree if each == folder or each.startswith(prefix)]


def files_of(tree: Tree) -> Iterable[str]:
    """Every file of the tree, for the watcher: Qt tells a file changed in place only for a file it watches itself."""
    for folder, held in tree.items():
        for name, seen in held.items():
            if not seen.is_folder:
                yield os.path.join(folder, name)
