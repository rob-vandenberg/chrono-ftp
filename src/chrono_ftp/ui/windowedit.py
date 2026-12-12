"""Edit in the main window: a server file opens in the person's own program, and every save goes back to the server."""

import os
import shutil
import time
from collections.abc import Callable
from dataclasses import replace
from typing import override

from PySide6.QtWidgets import QMessageBox

from chrono_ftp.connections.base import joined, RemoteConnection, shown_name
from chrono_ftp.core.transferoptions import plain
from chrono_ftp.core.editors import SYSTEM_DEFAULT, command_for, program_name
from chrono_ftp.engine.editing import HANDED_OVER_SECONDS, mirrored_copy, start_program
from chrono_ftp.transfers.queue import Job, State
from chrono_ftp.ui.session import EditedFile, is_at_or_below, login_of, no_progress, same_server, Session
from chrono_ftp.ui.windowbase import EDIT_WAIT_TRIES, NOT_OPENABLE_TEXT, NOT_STARTED_TEXT, WINDOW_TITLE, WindowBase
from chrono_ftp.ui.plaintext import asked, box_text, fitting, told, wrapped
from chrono_ftp.core.language import _

# --- Version ------------------------------------------------------------
__version__ = "windowedit.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Edit opens the copy with the editor of Settings, Editors that fits, or the program chosen in Edit With and Open With; the
#          copy's folder mirrors the server path; the end of a program Chrono FTP started ends the editing once the last save is on
#          the server (FN-02, FN-03)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.41: A save goes byte for byte under its own name, whatever the transfer settings say of masks, text and names (FD-01 to FD-03)
# v0.0.38: The name of the edit folders comes from engine/cleanup.py, which finds the leftover ones (FP-04); a double-click on a
#          server file reaches Edit through windowprogram.py, which knows what the double-click does (FP-01)
# v0.0.37: The edit of a server file is declared in the base, so a new empty file opens in it (FM-07)
# v0.0.13: A save starts by itself also when queue items wait to be started; a paused save has not ended; a stopped or refused save
#          retried or resumed from the queue is the edit's save again
# v0.0.12: A save goes with the default transfer options, never asks the overwrite question, is never skipped as not newer, and never
#          changes the rights of the file on the server; names in message boxes are shown as written; a pending edit whose copy is gone
#          leaves no empty folder behind; long names in its message boxes are shortened in their middle, but the path of a copy with
#          unsent changes is shown whole, over several lines, and unbroken in the box's details, to copy
# v0.0.11: Initial: moved here from mainwindow.py, unchanged (D-041)



def _stamp(path: str) -> tuple[int, int] | None:
    """A file's time and size, to see whether it changed; None where it is not there."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime_ns, status.st_size


def _remove_empty_folders(folder: str, top: str) -> None:
    """The empty folders from folder up to top, top included: something else in one, perhaps the program's own copy, keeps it."""
    while True:
        try:
            os.rmdir(folder)
        except OSError:
            return
        if os.path.normpath(folder) == os.path.normpath(top):
            return
        folder = os.path.dirname(folder)


class EditPart(WindowBase):
    """Edit in the main window: a server file opens in the person's own program, and every save goes back to the server."""

    @override
    def _edits_of(self, session: Session) -> list[str]:
        return [copy for copy, edited in self.edited.items() if edited.session is session]

    @override
    def _unsent_paths(self, copies: list[str]) -> str:
        """The paths of the copies whose changes are not on the server yet, each whole on a line of its own: the box's details."""
        return "\n".join(copy for copy in copies if copy in self.edited and self.edited[copy].pending)

    @override
    def _edits_text(self, copies: list[str]) -> str:
        """What the person should know before these files lose their way back to the server."""
        known = [copy for copy in copies if copy in self.edited]
        waiting = [copy for copy in known if self.edited[copy].pending]
        others = [fitting(shown_name(self.edited[copy].name), self) for copy in known if not self.edited[copy].pending]
        lines: list[str] = []
        if waiting:
            lines.append(_("Saved, but not on the server yet. Your copy stays here:\n{paths}").format(paths="\n".join(wrapped(copy, self) for copy in waiting)))
        if others:
            lines.append(_("Open for editing: {names}. What you save after this no longer goes to the server.").format(names=", ".join(others)))
        return "\n\n".join(lines) + "\n\n"

    @override
    def _forget_edits(self, copies: list[str]) -> None:
        """A copy with changes that never reached the server stays on the disk: it may be the only one. When that copy is gone itself
        (its program removed or moved it), its folder goes once nothing else is in it."""
        for copy in copies:
            edited = self.edited.pop(copy, None)
            self.edit_watcher.removePath(copy)
            temporary = edited.temporary if edited is not None and edited.temporary else os.path.dirname(copy)
            if edited is None or not edited.pending:
                shutil.rmtree(temporary, ignore_errors=True)
            elif not os.path.lexists(copy):
                _remove_empty_folders(os.path.dirname(copy), temporary)

    def edit(self) -> None:
        """A copy goes to a temporary folder and opens in the person's own program; every save goes back to the server."""
        screen = self._on_screen()
        if screen is not None and len(screen[2]) == 1 and not screen[2][0].is_folder:
            self._edit_entry(screen[0], screen[1], screen[2][0].name)

    @override
    def _edit_entry(self, session: Session, folder: str, name: str, command: str | None = None, follow: bool = True) -> None:
        """command: the program to open it with; None: the first editor of Settings, Editors whose mask fits (FN-03). follow: whether
        the end of that program ends the editing (FN-02); never for Windows' own Open With, which ends once a program is chosen."""
        if shown_name(name) != name:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(_(NOT_OPENABLE_TEXT)))
            return
        already = next((copy for copy, edited in self.edited.items() if same_server(edited.session, session) and edited.folder == folder and edited.name == name), None)
        if already is not None and self.edited[already].pending:
            self._open_copy(already, command, follow)  # its changes are not on the server yet: a fresh copy would lose them
            return
        place = (*login_of(session), folder, name)
        if not session.alive or place in self.fetching:
            return
        self.fetching.add(place)
        saves_before = self.edited[already].saves if already is not None else 0
        temporary, copy = mirrored_copy(session.connection.host, folder, name)  # its folders tell the editor where it comes from (FN-02)

        def fetch(connection: RemoteConnection) -> None:
            connection.download(joined(folder, name), copy, no_progress)

        def opened(_nothing: object) -> None:
            self.fetching.discard(place)
            if session not in self.sessions:  # the tab was closed in the meantime: a save could never go back
                shutil.rmtree(temporary, ignore_errors=True)
                return
            if already is not None and already in self.edited:
                if self.edited[already].pending or self.edited[already].saves != saves_before:  # saved during the download: that copy is the newest
                    shutil.rmtree(temporary, ignore_errors=True)
                    self._open_copy(already, command, follow)
                    return
                self._forget_edits([already])  # all of it reached the server, and the file may have changed there since
                self.status.showMessage(_("Fresh copy of {name} opened. A window with the earlier copy no longer sends to the server").format(name=shown_name(name)))
            self.edited[copy] = EditedFile(session, folder, name, temporary=temporary, seen=_stamp(copy))
            self.edit_watcher.addPath(copy)
            self._open_copy(copy, command, follow)

        def not_fetched() -> None:
            self.fetching.discard(place)
            shutil.rmtree(temporary, ignore_errors=True)

        self._ask(session, fetch, opened, on_failure=not_fetched)

    def _open_copy(self, copy: str, command: str | None, follow: bool) -> None:
        """The copy opens in its program: the system's default program, which Chrono FTP can't follow, or a program it starts itself and
        follows, so its end ends the editing once the last save is on the server (FN-02)."""
        edited = self.edited.get(copy)
        name = edited.name if edited is not None else os.path.basename(copy)
        wanted = command_for(self.settings.editors, name) if command is None else command
        if wanted == SYSTEM_DEFAULT:
            self._open_local_file(copy)
            return
        process = start_program(wanted, copy)
        if process is None:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(_(NOT_STARTED_TEXT).format(program=shown_name(program_name(wanted)))))
            return
        if edited is not None and follow:
            edited.process, edited.started, edited.closed, edited.saves_at_start = process, time.monotonic(), False, edited.saves

    @override
    def _editors_ended(self) -> None:
        """Asked every second: a program Chrono FTP started for a copy that has ended ends its editing, once its last save is on the
        server. One that ended at once, or without one save, handed the file to a window of it that was already open: that one is watched
        on, as the system's default program is."""
        for copy, edited in list(self.edited.items()):
            process = edited.process
            if process is None or process.poll() is None:
                continue
            edited.process = None
            if _stamp(copy) != edited.seen:
                self._edited_file_changed(copy)  # saved as it closed, and the watcher has not said so yet: that save goes first
            if time.monotonic() - edited.started < HANDED_OVER_SECONDS or edited.saves == edited.saves_at_start:
                continue  # handed over, perhaps by a slow launcher: the window it went to may still save
            edited.closed = True
            if not edited.pending:
                self._forget_edits([copy])

    def _edited_file_changed(self, copy: str) -> None:
        edited = self.edited.get(copy)
        if edited is not None:
            edited.seen = _stamp(copy)
            edited.unsent = True
            edited.saves += 1
            edited.held = False
            edited.after_reconnect = False
            self.edit_settle.start()

    def _send_edited_files(self) -> None:
        for copy, edited in list(self.edited.items()):
            if not edited.unsent:
                continue
            if not os.path.exists(copy):
                edited.waited += 1
                if edited.waited < EDIT_WAIT_TRIES:
                    self.edit_settle.start()  # a program that saves by moving the old file away: the new one comes in a moment
                else:
                    self.status.showMessage(_("The copy of {name} is gone, so nothing more goes to the server").format(name=shown_name(edited.name)))
                    self._forget_edits([copy])
                continue
            edited.waited = 0
            if copy not in self.edit_watcher.files():
                self.edit_watcher.addPath(copy)  # a file replaced by a save has left the watcher
            if edited.job is not None or edited.held:
                continue  # one on its way: its end looks again
            if edited.session.alive:
                edited.unsent = False
                # The save is what the person wants there: no question, never skipped as not newer, and the file keeps its own rights.
                options = replace(plain(self.settings.transfer_options), ask_before_replacing=False, only_newer=False, set_rights=False)  # byte for byte, never left out by a mask
                edited.job = self._add_job(edited.session, copy, edited.folder, True, edited.name, options, by_itself=True)  # a save never waits to be started
                edited.last_job = edited.job
                self.status.showMessage(_("Sending {name} back to the server").format(name=shown_name(edited.name)))
            else:
                self.status.showMessage(_("{name} goes to the server when the connection is back").format(name=shown_name(edited.name)))

    @override
    def _stop_editing(self, session: Session, folder: str, names: list[str]) -> None:
        """A file that is renamed, moved or deleted here is no longer where its saves would go: they must not make it again."""
        paths = [joined(folder, name) for name in names]
        gone = [copy for copy, edited in self.edited.items() if same_server(edited.session, session) and any(is_at_or_below(joined(edited.folder, edited.name), path) for path in paths)]
        if gone:
            for copy in gone:
                job = self.edited[copy].job
                if job is not None:
                    self.queue.stop(job)
            text = self._edits_text(gone)
            detail = self._unsent_paths(gone)
            self._forget_edits(gone)
            told(self, _(WINDOW_TITLE), (_("This file changed its place on the server, so saving no longer sends it there.") + "\n\n" + text).strip(), detail)

    @override
    def _gone_and_refresh(self, session: Session, folder: str, names: list[str]) -> Callable[[object], None]:
        """Only once the server agreed: a refused rename leaves the file where it is, and its edit goes on."""

        def done(_result: object) -> None:
            self._stop_editing(session, folder, names)
            self._reload(session)

        return done

    @override
    def _relink_edit(self, job: Job) -> None:
        """A save that was stopped or refused, retried or resumed from the queue: it is the edit's save on its way again, so its end
        counts as always (sent, or held again). Only while no newer save was sent meanwhile."""
        edited = next((item for item in self.edited.values() if item.job is None and item.last_job is job), None)
        if edited is not None:
            edited.job = job
            edited.unsent = False
            edited.held = False

    @override
    def _edit_job_ended(self, job: Job) -> None:
        edited = next((item for item in self.edited.values() if item.job is job), None)
        if edited is None or job.state in (State.WAITING, State.RUNNING, State.PAUSED):
            return
        edited.job = None
        if job.state != State.FAILED and edited.unsent:
            self.edit_settle.start()  # saved again in the meantime: that save is a new one, whatever happened to this send
            return
        if job.state == State.DONE:
            if edited.closed:
                self._forget_edits([next(path for path, item in self.edited.items() if item is edited)])  # its program ended: the copy goes
            return
        edited.unsent = True  # closing asks first
        edited.held = True
        edited.after_reconnect = job.state == State.FAILED
        if job.state == State.STOPPED:
            return
        name = fitting(shown_name(edited.name), self)
        self.status.showMessage(_("{name} is not on the server yet").format(name=name))
        copy = next(path for path, item in self.edited.items() if item is edited)
        text = _("{name} could not go to the server: {reason}\n\nYour changes are kept here:\n{path}\n\nTry again now?").format(name=name, reason=shown_name(job.message), path=wrapped(copy, self))
        if asked(self, _(WINDOW_TITLE), text, copy):  # the path also whole, to copy, in the details
            edited.held = False
            self._send_edited_files()
