"""Edit With and Open With in the right-click menus of both sides (FN-03, D-121): every program of Settings, Editors, or one picked now;
and the programs the desktop names for the file's type (on Windows, Windows' own Open With window)."""

import os
import shlex
import sys
from collections.abc import Callable, Sequence

from PySide6.QtCore import QMimeDatabase
from PySide6.QtWidgets import QFileDialog, QMenu, QWidget

from chrono_ftp.connections.base import shown_name
from chrono_ftp.core.editors import SYSTEM_DEFAULT, Editor, program_name
from chrono_ftp.engine import desktopapps
from chrono_ftp.engine.editing import WINDOWS_OPEN_WITH
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "openwith.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: Edit With (the programs of Settings, Editors, and Choose a Program) and Open With (the desktop's programs for the
#          type, or Windows' own window), greyed with their reason where one file is not selected (FN-03)

Run = Callable[[str, bool], None]  # the command line to open the file with ("" the system's default), and whether to follow its end

EDIT_WITH_TEXT: str = N_("Edit With")
OPEN_WITH_TEXT: str = N_("Open With")
DEFAULT_TEXT: str = N_("The System's Default Program")
CHOOSE_TEXT: str = N_("Choose a Program…")
NO_PROGRAM_TEXT: str = N_("No program found for this type of file")
ONE_FILE_TIP: str = N_("Select one file first")


def edit_programs(editors: Sequence[Editor]) -> list[str]:
    """The programs of the editors, each once, in their order; the system's default program first."""
    commands: list[str] = [SYSTEM_DEFAULT]
    for editor in editors:
        if editor.command not in commands:
            commands.append(editor.command)
    return commands


def file_types(name: str) -> list[str]:
    """The type of a file by its name, and the types it is a kind of (a Python file is text as well): what a program may say it opens."""
    found = QMimeDatabase().mimeTypeForFile(name, QMimeDatabase.MatchMode.MatchExtension)
    return [found.name(), *found.allAncestors()]


def add_open_menus(menu: QMenu, editors: Sequence[Editor], name: str | None, run: Run, parent: QWidget) -> None:
    """Edit With and Open With at the end of a right-click menu. name: the one file selected; None greys both, with the reason (OR-20)."""
    menu.addSeparator()
    edit_with = menu.addMenu(_(EDIT_WITH_TEXT))
    if name is None:
        edit_with.setEnabled(False)
        edit_with.menuAction().setToolTip(_(ONE_FILE_TIP))
    else:
        for command in edit_programs(editors):
            label = _(DEFAULT_TEXT) if command == SYSTEM_DEFAULT else shown_name(program_name(command))
            edit_with.addAction(label, lambda chosen=command: run(chosen, True))
        edit_with.addSeparator()
        edit_with.addAction(_(CHOOSE_TEXT), lambda: _choose(parent, run))
    if sys.platform == "win32":
        open_with = menu.addAction(_(OPEN_WITH_TEXT) + "…", lambda: run(WINDOWS_OPEN_WITH, False))
        open_with.setEnabled(name is not None)
        open_with.setToolTip("" if name is not None else _(ONE_FILE_TIP))
        return
    open_menu = menu.addMenu(_(OPEN_WITH_TEXT))
    if name is None:
        open_menu.setEnabled(False)
        open_menu.menuAction().setToolTip(_(ONE_FILE_TIP))
    else:
        _add_desktop_programs(open_menu, name, run)


def _add_desktop_programs(open_menu: QMenu, name: str, run: Run) -> None:
    """The programs the desktop names for the file's type; a line that says so where it names none."""
    programs = desktopapps.programs_for(file_types(name))
    for program in programs:
        open_menu.addAction(shown_name(program.name), lambda chosen=program.command: run(chosen, True))
    if not programs:
        nothing = open_menu.addAction(_(NO_PROGRAM_TEXT))
        nothing.setEnabled(False)


def _choose(parent: QWidget, run: Run) -> None:
    path, _filter = QFileDialog.getOpenFileName(parent, _(CHOOSE_TEXT).removesuffix("…"))
    if path:
        run(f'"{path}"' if os.name == "nt" else shlex.quote(path), True)  # one word, whatever the path holds
