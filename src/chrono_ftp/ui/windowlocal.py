"""The actions of the main window on this computer: open, edit, rename and delete to the Trash."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import cast, override

from PySide6.QtCore import QFile, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from chrono_ftp.connections.base import shown_name
from chrono_ftp.core.errors import LocalActionFailed
from chrono_ftp.core.editors import SYSTEM_DEFAULT, command_for, program_name
from chrono_ftp.engine import localfiles
from chrono_ftp.engine.editing import start_program
from chrono_ftp.ui.windowbase import NOT_OPENABLE_TEXT, NOT_STARTED_TEXT, WINDOW_TITLE, WindowBase
from chrono_ftp.ui.plaintext import box_text, fitting
from chrono_ftp.core.language import _

# --- Version ------------------------------------------------------------
__version__ = "windowlocal.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Edit of a file here opens it with the editor of Settings, Editors that fits; Edit With and Open With (FN-03)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.38: Delete asks first unless the person switched that question off (FP-01)
# v0.0.37: New folder moved to windowproperties.py, where it can set rights (FM-08)
# v0.0.12: Names in message boxes are shown as written, never read as HTML, long ones shortened in their middle
# v0.0.11: Initial: moved here from mainwindow.py, unchanged (D-041)


class LocalPart(WindowBase):
    """The actions of the main window on this computer: open, edit, rename and delete to the Trash."""

    def _on_this_computer(self, work: Callable[[], None]) -> None:
        try:
            work()
        except LocalActionFailed as error:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(str(error)))
        self.local_side.refresh()

    @override
    def _open_local_file(self, path: str) -> None:
        if shown_name(path) != path:  # Qt would change the name, and open another file
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(_(NOT_OPENABLE_TEXT)))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _edit_local(self) -> None:
        paths = self.local_side.selected_paths()
        if len(paths) == 1:
            self._open_local_with(paths[0], None)

    @override
    def _open_local_with(self, path: str, command: str | None) -> None:
        """A file of this computer opens with the editor of Settings, Editors that fits (command None), or the program chosen in Edit
        With and Open With (FN-03). It is the file itself: nothing to send anywhere, so its program's end is not followed."""
        wanted = command_for(self.settings.editors, os.path.basename(path)) if command is None else command
        if wanted == SYSTEM_DEFAULT:
            self._open_local_file(path)
            return
        if start_program(wanted, path) is None:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(_(NOT_STARTED_TEXT).format(program=shown_name(program_name(wanted)))))

    def _rename_local(self) -> None:
        chosen = self.local_side.selected_entries()
        if len(chosen) != 1:
            return
        folder, old = self.local_side.folder, chosen[0].name
        name = self._ask_text(_("Rename"), _("New name"), shown_name(old))
        if name and name != shown_name(old).strip():
            self._on_this_computer(lambda: localfiles.rename(folder, old, name))

    def _delete_local(self) -> None:
        paths = self.local_side.selected_paths()
        if not paths:
            return
        names = ", ".join(fitting(shown_name(Path(path).name), self) for path in paths)
        if self.settings.confirm_delete and QMessageBox.question(self, _("Delete"), box_text(_("Move to the Trash from {folder}: {names}?").format(folder=fitting(shown_name(self.local_side.folder), self), names=names))) != QMessageBox.StandardButton.Yes:
            return  # asked unless the person switched it off in Settings, Confirmations (FP-01)
        left = [fitting(shown_name(Path(path).name), self) for path in paths if not cast(object, QFile.moveToTrash(path)) is True]  # a plain bool, whatever the stub says
        if left:
            QMessageBox.information(self, _("Delete"), box_text(_("These could not go to the Trash and are still here: {names}").format(names=", ".join(left))))
        self.local_side.refresh()
