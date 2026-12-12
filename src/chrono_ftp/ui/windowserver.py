"""The actions of the main window on the server: rename, move, delete, find and the terminal."""

import os
import subprocess
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import override

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QMessageBox

from chrono_ftp.connections.base import in_recycle_folder, recycle_folder_path, joined, parent_of, RemoteConnection, RemoteEntry, safe_name, shown_name
from chrono_ftp.core import platforms
from chrono_ftp.core import masks
from chrono_ftp.core.errors import ConnectionLost, RemoteActionFailed
from chrono_ftp.engine import commands, finding
from chrono_ftp.engine.finding import Found
from chrono_ftp.engine.terminal import NEW_CONSOLE, terminal_arguments
from chrono_ftp.ui.findwindow import FindWindow
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.windowbase import NOT_A_NAME_TEXT, WindowBase
from chrono_ftp.ui.plaintext import box_text, fitting
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "windowserver.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: With a recycle folder a delete moves what was chosen there, and the question says so (FO-05)
# v1.0.74: Find Files on every connection, in the new find window: masks with sizes and dates, results as they come, Stop, and Go
#          to, Download, Edit and Delete for what was found (FN-01)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.56: The terminal opens on Windows as well: ssh is given a console window of its own, since Chrono FTP has none (D-108)
# v0.0.43: Synchronize moved to windowsynchronize.py, where it became the checklist window of block FF (FF-04, D-041)
# v0.0.42: Compare Contents in Synchronize: the checksum step through the best way the connection offers, also without a shell where
#          the server computes checksums, on a thread of its own and stoppable (FE-01, D-027); review round 1: each run on a thread
#          of its own, stopped when the main window closes; a note on the way shows in the window
# v0.0.41: The rows ticked in Compare go byte for byte under their own names, whatever the transfer settings say of masks, text and names (FD-01 to FD-03)
# v0.0.38: Delete asks first unless the person switched that question off (FP-01)
# v0.0.37: New folder, copy, and owner and permissions moved to windowproperties.py (block FM); the terminal opens in the folder on the
#          screen (FM-12)
# v0.0.12: Synchronize does exactly the ticked rows: no overwrite question and no "only newer", with the dates, rights and resume of
#          Settings; names in message boxes are shown as plain text, long ones shortened in their middle; a Synchronize whose connection
#          was lost meanwhile queues nothing and says so in a box
# v0.0.11: Initial: moved here from mainwindow.py, unchanged (D-041)


MOST_NAMED: int = 20  # found items named in the question before a delete, at most
MORE_NAMED_TEXT: str = N_("and {count} more")
RECYCLE_QUESTION_TEXT: str = N_("Move to the recycle folder {recycle} on the server, from {folder}: {names}?")
REALLY_DELETED_TEXT: str = N_("Deleted for real, as they are the recycle folder or in it: {names}")
RECYCLE_FOUND_QUESTION_TEXT: str = N_("Move to the recycle folder {recycle} on the server: {names}?")

class _SearchRelay(QObject):
    """What a search finds, on its way from the tab's thread to the Find Files window, for as long as that window is there (FN-01)."""

    found_more = Signal(list)
    search_ended = Signal(bool, str)

class ServerPart(WindowBase):
    """The actions of the main window on the server: rename, move, delete, find and the terminal."""

    def rename(self) -> None:
        screen = self._on_screen()
        if screen is None or len(screen[2]) != 1:
            return
        session, folder, chosen = screen
        name = self._ask_text(_("Rename"), _("New name"), shown_name(chosen[0].name))
        if name == shown_name(chosen[0].name).strip():
            return
        if name and not safe_name(name):
            QMessageBox.information(self, _("Rename"), box_text(_(NOT_A_NAME_TEXT)))
            return
        if name and name in {entry.name for entry in session.entries}:
            QMessageBox.information(self, _("Rename"), box_text(_(commands.TARGET_EXISTS_TEXT)))
            return
        if name:
            old, new = joined(folder, chosen[0].name), joined(folder, name)
            self._ask(session, lambda remote: remote.rename(old, new), self._gone_and_refresh(session, folder, [chosen[0].name]))

    def move_on_server(self) -> None:
        screen = self._on_screen()
        if screen is None or not screen[2]:
            return
        session, folder, chosen = screen
        target = self._ask_text(_("Move"), _("Folder on the server to move to"), shown_name(folder))
        if target:
            self._move_into(session, folder, chosen, target)

    @override
    def _move_into(self, session: Session, folder: str, chosen: list[RemoteEntry], target: str) -> None:
        paths = [joined(folder, entry.name) for entry in chosen]
        finished: list[str] = []  # a refusal halfway: what went before it has moved all the same

        def work(remote: RemoteConnection) -> None:
            for path in paths:
                destination = joined(target, Path(path).name)
                if remote.capabilities.has("mv"):
                    commands.run_checked(remote, commands.without_overwriting(destination, commands.move_command(path, destination)))
                elif Path(path).name in {entry.name for entry in remote.list_folder(target)}:
                    raise RemoteActionFailed(_(commands.TARGET_EXISTS_TEXT))
                else:
                    remote.rename(path, destination)
                finished.append(Path(path).name)

        self._ask(session, work, self._gone_and_refresh(session, folder, finished), refresh_after_failure=True, on_failure=lambda: self._stop_editing(session, folder, finished))

    def delete(self) -> None:
        screen = self._on_screen()
        if screen is None or not screen[2]:
            return
        session, folder, chosen = screen
        names = ", ".join(fitting(shown_name(entry.name), self) for entry in chosen)
        recycle = recycle_folder_path(session.connection.server.recycle_folder, session.home_folder)
        moved = [entry.name for entry in chosen if recycle and not in_recycle_folder(joined(folder, entry.name), recycle)]
        if moved:  # FO-05: what is in the recycle folder itself, or is that folder, is deleted for real, and the question says which
            really = [entry.name for entry in chosen if entry.name not in moved]
            question = _(RECYCLE_QUESTION_TEXT).format(folder=fitting(shown_name(folder), self), names=", ".join(fitting(shown_name(name), self) for name in moved), recycle=fitting(shown_name(recycle), self))
            if really:
                question += "\n\n" + _(REALLY_DELETED_TEXT).format(names=", ".join(fitting(shown_name(name), self) for name in really))
        else:
            question = _("Delete in {folder} on the server: {names}?").format(folder=fitting(shown_name(folder), self), names=names)
        if self.settings.confirm_delete and QMessageBox.question(self, _("Delete"), box_text(question)) != QMessageBox.StandardButton.Yes:
            return  # asked unless the person switched it off in Settings, Confirmations (FP-01)

        finished: list[str] = []  # a refusal halfway: what went before it is gone all the same

        def work(remote: RemoteConnection) -> None:
            for entry in chosen:
                if not remote.recycle(joined(folder, entry.name)):  # into the recycle folder, where the connection has one (FO-05)
                    remote.delete(joined(folder, entry.name), entry.is_folder and not entry.is_link)
                finished.append(entry.name)

        self._ask(session, work, self._gone_and_refresh(session, folder, finished), refresh_after_failure=True, on_failure=lambda: self._stop_editing(session, folder, finished))

    def search(self) -> None:
        """Find Files below the folder on the screen, on every connection (FN-01): the search runs on the tab's thread, stoppable, and
        what it finds shows as it comes. What the person does with the results goes the usual ways: the queue, the edit, the delete."""
        screen = self._on_screen()
        if screen is None:
            return
        session, folder, _chosen = screen
        window = FindWindow(folder, self.settings.mask_history, self.settings.size_format, self)
        window.setWindowModality(Qt.WindowModality.ApplicationModal)  # it belongs to this tab: no other tab can come up meanwhile
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        stop = threading.Event()
        relay = _SearchRelay(self)  # the search thread speaks to this, never to the window, which a close deletes: Qt then cuts the line
        relay.found_more.connect(window.found_more)
        relay.search_ended.connect(window.search_ended)
        state = {"running": False, "closed": False}

        def let_go_of_relay() -> None:
            if state["closed"] and not state["running"]:
                relay.deleteLater()

        def window_gone() -> None:
            state["closed"] = True
            let_go_of_relay()

        window.destroyed.connect(window_gone)

        def find(text: str) -> None:
            remote = session.remote
            if remote is None or not session.alive:
                window.search_done(True, _("The connection is closed."))
                return
            mask = masks.parse(text)
            self.remember_mask(text)
            stop.clear()
            state["running"] = True

            def work() -> bool:
                return finding.search(remote, folder, mask, lambda: not stop.is_set(), relay.found_more.emit)

            def ended(complete: object) -> None:
                state["running"] = False
                relay.search_ended.emit(bool(complete), "")
                let_go_of_relay()

            def failed(error: Exception) -> None:
                state["running"] = False
                relay.search_ended.emit(True, str(error))
                let_go_of_relay()
                if isinstance(error, ConnectionLost):
                    self._failed(session, error)

            session.worker.submit(work, ended, failed)

        def go_to(found: Found) -> None:
            window.close()
            self.load_folder(session, found.folder, when_shown=lambda: self.remote_side.file_list.select_names({found.entry.name}))

        def download(chosen: list[Found]) -> None:
            folders = [found.path.rstrip("/") + "/" for found in chosen if found.entry.is_folder and not found.entry.is_link]
            wanted = [found.path for found in chosen if not found.path.startswith(tuple(folders))]  # what is in a chosen folder comes with it
            if wanted:
                self._offer(session, wanted, self.local_side.folder, False)

        def edit(found: Found) -> None:
            self._edit_entry(session, found.folder, found.entry.name)

        def forget(paths: set[str], folders: set[str]) -> None:
            if not state["closed"]:  # a delete may end after the window was closed: the tab is reloaded all the same
                window.forget(paths, folders)

        def delete(chosen: list[Found]) -> None:
            self._delete_found(session, chosen, window, forget)

        window.find_requested.connect(find)
        window.stop_requested.connect(stop.set)
        window.go_to_requested.connect(go_to)
        window.download_requested.connect(download)
        window.edit_requested.connect(edit)
        window.delete_requested.connect(delete)
        window.show()

    @staticmethod
    def _named(paths: list[str], window: FindWindow) -> str:
        """At most MOST_NAMED of them by name, so the box of a large result stays readable."""
        names = ", ".join(fitting(shown_name(path), window) for path in paths[:MOST_NAMED])
        if len(paths) > MOST_NAMED:
            names += " " + _(MORE_NAMED_TEXT).format(count=len(paths) - MOST_NAMED)
        return names

    def _delete_found(self, session: Session, chosen: list[Found], window: FindWindow, forget: Callable[[set[str], set[str]], None]) -> None:
        """Found items deleted, from whatever folders they are in: asked first as every delete is (FP-01), then gone from the results."""
        if not chosen:
            return
        recycle = recycle_folder_path(session.connection.server.recycle_folder, session.home_folder)
        moved = [found.path for found in chosen if recycle and not in_recycle_folder(found.path, recycle)]
        really = [found.path for found in chosen if found.path not in moved]
        if moved:  # FO-05: what is in the recycle folder itself is deleted for real, and the question says which
            question = _(RECYCLE_FOUND_QUESTION_TEXT).format(names=self._named(moved, window), recycle=fitting(shown_name(recycle), window))
            if really:
                question += "\n\n" + _(REALLY_DELETED_TEXT).format(names=self._named(really, window))
        else:
            question = _("Delete on the server: {names}?").format(names=self._named(really, window))
        if self.settings.confirm_delete and QMessageBox.question(window, _("Delete"), box_text(question)) != QMessageBox.StandardButton.Yes:
            return
        finished: list[Found] = []  # a refusal halfway: what went before it is gone all the same
        folders: set[str] = set()  # the folders deleted: what was found below them went with them

        def below_deleted(path: str) -> bool:
            return any(path.startswith(folder.rstrip("/") + "/") for folder in folders)

        def work(remote: RemoteConnection) -> None:
            for found in sorted(chosen, key=lambda item: item.path.count("/")):  # a folder before what is in it
                whole_folder = found.entry.is_folder and not found.entry.is_link
                if not below_deleted(found.path) and not remote.recycle(found.path):  # FO-05
                    remote.delete(found.path, whole_folder)
                if whole_folder:
                    folders.add(found.path)
                finished.append(found)

        def gone() -> None:
            forget({found.path for found in finished}, folders)
            for folder in {found.folder for found in finished}:
                self._stop_editing(session, folder, [found.entry.name for found in finished if found.folder == folder])
            self._reload(session)

        self._ask(session, work, lambda _result: gone(), refresh_after_failure=True, on_failure=gone)

    def open_terminal(self) -> None:
        session = self.current()
        if session is not None:
            folder = self.remote_side.folder or session.remote_folder  # the folder on the screen (FM-12)
            arguments = terminal_arguments(session.connection, folder)
            if platforms.WINDOWS:  # Chrono FTP has no console of its own there, so ssh is given one to show itself in (D-108)
                subprocess.Popen(arguments, creationflags=NEW_CONSOLE)
            else:
                subprocess.Popen(arguments, start_new_session=True)
