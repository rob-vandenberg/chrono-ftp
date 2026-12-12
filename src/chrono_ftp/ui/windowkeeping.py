"""Keep Remote Folder Up to Date (FO-06): the local folder on the screen is watched, subfolders included, and each change goes to the
remote folder on the screen through the queue, where it can be seen, and the session log: new and changed files are uploaded, what is
gone is deleted there (into the recycle folder, where the connection has one). The tab shows that it is watching, with a Stop."""

import os
from dataclasses import replace
from typing import override

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox, QPushButton, QSpinBox, QVBoxLayout

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.connections.base import parent_of, shown_name
from chrono_ftp.core.language import _, N_
from chrono_ftp.engine.keeping import Change, Kind, TooManyFolders, look
from chrono_ftp.transfers.job import Job, State
from chrono_ftp.transfers.sidework import SideJob, SideWork, Step
from chrono_ftp.ui.keeper import TOO_MANY_FOLDERS_TEXT, CantWatch, Keeper
from chrono_ftp.ui.plaintext import box_text
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.windowbase import WindowBase

# --- Version ------------------------------------------------------------
__version__ = "windowkeeping.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: Keep Remote Folder Up to Date, with its options, its mark in the status bar, its Stop, and its changes through the
#          queue (FO-06)

KEEP_TITLE: str = N_("Keep Remote Folder Up to Date")
LOCAL_LABEL: str = N_("Local folder")
REMOTE_LABEL: str = N_("Remote folder")
START_TEXT: str = N_("Start")
SYNCHRONIZE_FIRST_TEXT: str = N_("Synchronize first")
SYNCHRONIZE_FIRST_TIP: str = N_("Before watching, every file that is new or newer here is uploaded. Nothing is deleted on the server for it.")
CONTINUE_TEXT: str = N_("Continue on error")
CONTINUE_TIP: str = N_("A change that can't be sent stays in the queue as failed, and watching goes on. Off: watching stops at the first one.")
MOST_FOLDERS_LABEL: str = N_("Most folders to watch")
KEEPING_TEXT: str = N_("Keeping {remote} up to date")
STOP_KEEPING_TEXT: str = N_("Stop")
STOP_KEEPING_TIP: str = N_("Stop keeping the remote folder up to date")
STOPPED_ON_ERROR_TEXT: str = N_("A change could not be sent to the server, so keeping {remote} up to date stopped. The queue shows what failed.")


class KeepingPart(WindowBase):
    """The keepers of the tabs: at most one per tab."""

    def _build_keeping(self) -> None:
        self.keeping_label = QLabel()
        self.keeping_stop = QPushButton(_(STOP_KEEPING_TEXT))
        self.keeping_stop.setToolTip(_(STOP_KEEPING_TIP))
        self.keeping_stop.clicked.connect(self.stop_keeping)
        self.status.addPermanentWidget(self.keeping_label)
        self.status.addPermanentWidget(self.keeping_stop)
        self.keeping_jobs: dict[int, Session] = {}
        self.keeping_waiting: dict[Session, list[Change]] = {}
        self._update_keeping()

    @override
    def _update_keeping(self) -> None:
        """The mark of the tab on the screen: shown while it keeps its remote folder up to date. What changed while a connection was being
        made again goes now that it is back."""
        for waiting in [each for each in self.keeping_waiting if each.alive and each.remote is not None and each in self.keepers]:
            self._send_changes(waiting, self.keeping_waiting.pop(waiting))
        session = self.current()
        keeper = self.keepers.get(session) if session is not None else None
        self.keeping_label.setVisible(keeper is not None)
        self.keeping_stop.setVisible(keeper is not None)
        if keeper is not None:
            self.keeping_label.setText(_(KEEPING_TEXT).format(remote=shown_name(keeper.remote_root)))
            self.keeping_label.setToolTip(f"{keeper.root} → {keeper.remote_root}")

    def keep_up_to_date(self) -> None:
        session = self.current()
        local, remote = self.local_side.folder, self.remote_side.folder
        if session is None or not session.alive or not local or not remote or session in self.keepers:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(_(KEEP_TITLE))
        form = QFormLayout()
        for label, text in ((LOCAL_LABEL, local), (REMOTE_LABEL, shown_name(remote))):
            shown = QLabel(text)
            shown.setTextFormat(Qt.TextFormat.PlainText)
            form.addRow(_(label), shown)
        first = QCheckBox(_(SYNCHRONIZE_FIRST_TEXT))
        first.setToolTip(_(SYNCHRONIZE_FIRST_TIP))
        first.setChecked(self.settings.keep_synchronize_first)
        going_on = QCheckBox(_(CONTINUE_TEXT))
        going_on.setToolTip(_(CONTINUE_TIP))
        going_on.setChecked(self.settings.keep_continue_on_error)
        most = QSpinBox()
        most.setRange(saved_settings.FEWEST_KEPT_FOLDERS, saved_settings.MOST_KEPT_FOLDERS)
        most.setValue(self.settings.keep_most_folders)
        form.addRow("", first)
        form.addRow("", going_on)
        form.addRow(_(MOST_FOLDERS_LABEL), most)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton(_(START_TEXT), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addLayout(form)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings = replace(self.settings, keep_synchronize_first=first.isChecked(), keep_continue_on_error=going_on.isChecked(), keep_most_folders=most.value())
        try:
            saved_settings.save(self.settings)
        except OSError:
            pass  # the options apply now all the same
        if session not in self.sessions or not session.alive:
            return
        keeper = Keeper(local, remote, most.value(), going_on.isChecked(), lambda found: self._send_changes(session, found), self)
        try:
            keeper.start()
        except TooManyFolders:
            keeper.deleteLater()
            QMessageBox.information(self, _(KEEP_TITLE), box_text(_(TOO_MANY_FOLDERS_TEXT).format(folder=local, most=most.value())))
            return
        except CantWatch as refused:
            keeper.deleteLater()
            QMessageBox.information(self, _(KEEP_TITLE), box_text(str(refused)))
            return
        def ended(why: str) -> None:
            self._keeping_ended(session, why)

        keeper.ended.connect(ended)
        self.keepers[session] = keeper
        if first.isChecked():
            self._synchronize_first(session, local, remote)
        self._update_keeping()
        self.update_actions()

    def _synchronize_first(self, session: Session, local: str, remote: str) -> None:
        """Whatever is new or newer here goes up first; nothing is deleted on the server for it."""
        options = replace(self.settings.transfer_options, ask_before_replacing=False, only_newer=True)
        for name in sorted(look(local)):
            self._add_job(session, os.path.join(local, name), remote, True, name, options)

    def _send_changes(self, session: Session, found: list[Change]) -> None:
        if session not in self.sessions:
            return
        if not session.alive or session.remote is None:  # the connection is being made again: what changed waits for it
            self.keeping_waiting.setdefault(session, []).extend(found)
            return
        options = replace(self.settings.transfer_options, ask_before_replacing=False, only_newer=False)  # what changed here goes, as it is
        deletes = [Step(change.remote, is_folder=change.is_folder) for change in found if change.kind == Kind.DELETE]
        if deletes:
            job = self._add_side_job(session, SideJob(SideWork.DELETE, True, tuple(deletes)))
            if job is not None:
                self.keeping_jobs[id(job)] = session
        for change in found:
            if change.kind == Kind.UPLOAD and os.path.lexists(change.local):
                job = self._add_job(session, change.local, parent_of(change.remote), True, os.path.basename(change.local), options)
                if job is not None:
                    self.keeping_jobs[id(job)] = session

    @override
    def _keeping_job_changed(self, job: Job) -> None:
        """A change that failed stops the keeping, unless the person chose to go on."""
        session = self.keeping_jobs.get(id(job))
        if session is None or job.state not in (State.DONE, State.FAILED, State.STOPPED):
            return
        del self.keeping_jobs[id(job)]
        keeper = self.keepers.get(session)
        if job.state == State.FAILED and keeper is not None and not keeper.continue_on_error:
            self._keeping_ended(session, _(STOPPED_ON_ERROR_TEXT).format(remote=shown_name(keeper.remote_root)))

    def _keeping_ended(self, session: Session, why: str) -> None:
        self._end_keeping_of(session)
        if why:
            QMessageBox.information(self, _(KEEP_TITLE), box_text(why))

    def stop_keeping(self) -> None:
        session = self.current()
        if session is not None:
            self._end_keeping_of(session)

    @override
    def _end_keeping_of(self, session: Session) -> None:
        keeper = self.keepers.pop(session, None)
        self.keeping_waiting.pop(session, None)
        if keeper is not None:
            keeper.stop()
            keeper.deleteLater()
            self._update_keeping()
            self.update_actions()
