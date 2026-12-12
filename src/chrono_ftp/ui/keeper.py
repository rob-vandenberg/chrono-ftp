"""The watcher of Keep Remote Folder Up to Date (FO-06): Qt's own watcher on every folder and file of the local folder (no new library,
the owner, Q161), half a second of quiet before anything is sent, and the changes handed to the window, which puts them in the queue."""

import os
from collections.abc import Callable

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from chrono_ftp.core.language import _, N_
from chrono_ftp.engine.keeping import Change, Seen, TooManyFolders, Tree, changes, files_of, folders_below, look_at_tree, look_if_readable

# --- Version ------------------------------------------------------------
__version__ = "keeper.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the watcher of a local folder whose changes go to the server after half a second of quiet (FO-06)

SETTLE_MILLISECONDS: int = 500  # the reference program's wait: a program writes a file in steps
TOO_MANY_FOLDERS_TEXT: str = N_("The folder {folder} holds more than {most} folders, the most that are watched. Keeping it up to date stopped; you can raise the number when you start it again.")
ROOT_GONE_TEXT: str = N_("The folder {folder} can no longer be read, so keeping it up to date stopped. Nothing was deleted on the server for it.")
CANT_WATCH_TEXT: str = N_("This computer can't watch any more files or folders, so {folder} is no longer kept up to date. Close other programs that watch files, or keep a smaller folder up to date.")


class CantWatch(Exception):
    """The system refused to watch every folder and file of the tree."""


class Keeper(QObject):
    """One local folder kept up to date with one remote folder, for one tab."""

    ended = Signal(str)  # why it stopped by itself, in plain words

    def __init__(self, root: str, remote_root: str, most_folders: int, continue_on_error: bool, send: Callable[[list[Change]], None], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.root: str = root
        self.remote_root: str = remote_root
        self.most_folders: int = most_folders
        self.continue_on_error: bool = continue_on_error
        self.send: Callable[[list[Change]], None] = send
        self.tree: Tree = {}
        self.waiting: set[str] = set()  # the folders to look at again once it is quiet
        self.running: bool = False
        self.watcher = QFileSystemWatcher(self)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(SETTLE_MILLISECONDS)
        self.watcher.directoryChanged.connect(self._folder_changed)
        self.watcher.fileChanged.connect(self._file_changed)
        self.settle.timeout.connect(self._settled)

    def start(self) -> None:
        """Every folder and file of the tree is watched from now; TooManyFolders where it holds more than allowed, CantWatch where the
        system refuses to watch them all, so the window never shows a keeping that is not there."""
        self.tree = look_at_tree(self.root, self.most_folders)
        self.running = True
        self._watch(list(self.tree), list(files_of(self.tree)))
        if not self.running:
            raise CantWatch(_(CANT_WATCH_TEXT).format(folder=self.root))

    def stop(self) -> None:
        self.running = False
        self.settle.stop()
        watched = self.watcher.files() + self.watcher.directories()
        if watched:
            self.watcher.removePaths(watched)

    def failed(self) -> None:
        """A change it sent could not be done: it stops, unless the person chose to go on."""
        if self.running and not self.continue_on_error:
            self.stop()

    def _watch(self, folders: list[str], files: list[str]) -> None:
        known = set(self.watcher.files()) | set(self.watcher.directories())
        wanted = [path for path in folders + files if path not in known]
        refused = self.watcher.addPaths(wanted) if wanted else []
        if self.running and any(os.path.lexists(path) for path in refused):  # the system's limit on watches: said, never missed (G-2)
            self._end(_(CANT_WATCH_TEXT).format(folder=self.root))

    def _end(self, why: str) -> None:
        self.stop()
        self.ended.emit(why)

    def _folder_changed(self, folder: str) -> None:
        if self.running:
            self.waiting.add(folder)
            self.settle.start()  # each change waits for quiet again

    def _file_changed(self, path: str) -> None:
        if self.running:
            self.waiting.add(os.path.dirname(path))
            self.settle.start()

    def _settled(self) -> None:
        if not self.running:
            return
        found: list[Change] = []
        for folder in sorted(self.waiting):
            if folder not in self.tree:
                continue  # gone with a folder above it, which said so already
            before = self.tree[folder]
            now = look_if_readable(folder)
            if now is None and folder == self.root:  # the folder itself is gone or can't be read: nothing is sent for it (G-2)
                self._end(_(ROOT_GONE_TEXT).format(folder=self.root))
                return
            if now is None:
                continue  # gone: the folder above tells it; unreadable for a moment: it tells nothing, and nothing is deleted for it
            found += changes(self.root, self.remote_root, folder, before, now)
            self.tree[folder] = now
            self._follow(folder, before, now)
            if not self.running:
                return
        self.waiting.clear()
        if found:
            self.send(found)

    def _follow(self, folder: str, before: dict[str, Seen], now: dict[str, Seen]) -> None:
        """New folders are watched with all they hold, gone ones no longer; new and changed files are watched (again: a file replaced by
        a rename loses its watch)."""
        unwatched: list[str] = []
        for name, earlier in before.items():
            if name in now and now[name].is_folder == earlier.is_folder:
                continue
            path = os.path.join(folder, name)  # gone, or a file turned folder or the other way round
            unwatched.append(path)
            if earlier.is_folder:
                for gone in folders_below(self.tree, path):
                    unwatched += [gone, *(os.path.join(gone, held) for held, seen in self.tree[gone].items() if not seen.is_folder)]
                    del self.tree[gone]
        watched = set(self.watcher.files()) | set(self.watcher.directories())
        stale = [path for path in unwatched if path in watched]
        if stale:  # Qt on Windows keeps a path that is gone among its own: one made again under that name would never be watched
            self.watcher.removePaths(stale)
        new_folders: list[str] = []
        for name, seen in now.items():
            path = os.path.join(folder, name)
            if seen.is_folder and path not in self.tree:
                try:
                    below = look_at_tree(path, self.most_folders - len(self.tree))
                except TooManyFolders:
                    self._end(_(TOO_MANY_FOLDERS_TEXT).format(folder=self.root, most=self.most_folders))
                    return
                self.tree.update(below)
                new_folders += list(below)
        files = [os.path.join(folder, name) for name, seen in now.items() if not seen.is_folder]
        files += list(files_of({each: self.tree[each] for each in new_folders}))
        self._watch([folder, *new_folders], files)
