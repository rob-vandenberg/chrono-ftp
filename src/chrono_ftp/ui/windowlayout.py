"""The right-click menus, the filter, the settings and the remembered sizes of the main window."""

import os
from dataclasses import replace
from collections.abc import Callable
from typing import override

from PySide6.QtCore import QByteArray, QPoint
from PySide6.QtWidgets import QDialog, QMenu

from chrono_ftp.core.language import _
from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config.bookmarks import LOCAL, REMOTE
from chrono_ftp.config.settings import remember_mask
from chrono_ftp.ui.filelist import FileList
from chrono_ftp.ui.maskdialog import FILTER, MaskDialog
from chrono_ftp.ui.menus import open_menu
from chrono_ftp.ui.openwith import add_open_menus
from chrono_ftp.ui.queueview import LOWEST_HEIGHT
from chrono_ftp.ui import windowkinds
from chrono_ftp.ui.settingsdialog import SettingsDialog
from chrono_ftp.ui.windowbase import CONNECTION_LIST_PARTS, HIGHEST_QUEUE_HEIGHT, LOCAL_MENU, REMOTE_MENU, SETTINGS_NOT_KEPT_TEXT, WindowBase

# --- Version ------------------------------------------------------------
__version__ = "windowlayout.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Commands ▸ in both right-click menus (FO-04)
# v1.0.74: Edit With and Open With at the end of the right-click menu of both sides (FN-03)
# v0.0.65: Every other window's size and place are kept in window.json with the main window's, the connections window's too; texts looked
#          up where they are shown (D-114, D-115)
# v0.0.63: Every setting takes effect the moment it is changed in the settings window; anything but OK puts them all back
# v0.0.61: The settings window shows the theme, the UI scaling and the row height at once; anything but OK puts the kept ones back (D-113)
# v0.0.50: OK in the Settings window changes only what that window shows, so no setting it does not show is lost
# v0.0.41: The filter is a window with the mask field and its history, and Clear; each tab keeps the filter of both sides; the button
#          next to the path clears it (FD-06)
# v0.0.40: The menu of a list also moves to the other side and has This File Only, Select and Copy to Clipboard (block FG); it opens
#          and goes again after use; the settings also apply block FG
# v0.0.39: The settings also apply the looks: file colours, thumbnails and toolbars (block FQ)
# v0.0.38: The settings also apply the session log and the automatic refresh (FP-01, FP-02); the settings window can open Clean Up
#          Stored Data, and window places removed there are not written back on closing (FP-04)
# v0.0.31: The settings window keeps the last connection, which it does not show (D-053)
# v0.0.29: The menus of the file lists open through open_menu, which lets go of the keyboard (D-052)
# v0.0.16: Also the splitter of the connections window
# v0.0.15: The size and place of the connections window are kept, also when it was not opened this time
# v0.0.13: The settings of the queue apply at once (FC-02, FC-03)
# v0.0.11: Initial: moved here from mainwindow.py, unchanged (D-041)


class LayoutPart(WindowBase):
    """The right-click menus, the filter, the settings and the remembered sizes of the main window."""

    @override
    def _apply_settings(self) -> None:
        for side in (self.local_side, self.remote_side):
            side.set_tree_place(self.settings.tree_place)
            side.set_show_hidden(self.settings.show_hidden)
        self._apply_queue_settings()
        self._apply_program_settings()
        self._apply_looks()
        self._apply_selection_settings()

    def _sized_parts(self) -> dict[str, Callable[[], QByteArray]]:
        return {
            "window": self.saveGeometry,
            "sides": self.sides.saveState,
            "local_parts": self.local_side.parts.saveState,
            "remote_parts": self.remote_side.parts.saveState,
            "local_columns": self.local_side.file_list.header().saveState,
            "remote_columns": self.remote_side.file_list.header().saveState,
        }

    def _restore_sizes(self) -> None:
        restorers: dict[str, Callable[[QByteArray], bool]] = {
            "window": self.restoreGeometry,
            "sides": self.sides.restoreState,
            "local_parts": self.local_side.parts.restoreState,
            "remote_parts": self.remote_side.parts.restoreState,
            "local_columns": self.local_side.file_list.header().restoreState,
            "remote_columns": self.remote_side.file_list.header().restoreState,
        }
        state = saved_settings.load_window()
        self.saved_sizes = state
        windowkinds.load(state)  # every other window's size and place (D-114)
        for name, text in state.items():
            if name in restorers:
                restorers[name](QByteArray.fromBase64(text.encode("ascii", "replace")))  # a damaged value is refused by Qt and changes nothing
        height = state.get("queue_height", "")
        if height.isdecimal() and len(height) <= len(str(HIGHEST_QUEUE_HEIGHT)) and int(height) <= HIGHEST_QUEUE_HEIGHT:
            self.queue_height = max(int(height), LOWEST_HEIGHT)
        if state.get("queue_pinned") == "yes":
            self.queue_panel.pin.setChecked(True)
            self._show_queue()

    def _save_sizes(self) -> None:
        if self.sizes_forgotten:
            return  # removed in Clean Up Stored Data: nothing is written back by itself (FP-04)
        state = {name: bytes(read().toBase64().data()).decode("ascii") for name, read in self._sized_parts().items()}
        height = self.queue_panel.height() if self.queue_panel.isVisibleTo(self) else self.queue_height
        state["queue_height"] = str(height)
        state["queue_pinned"] = "yes" if self.queue_panel.pin.isChecked() else "no"
        if self.connection_list is not None:
            state[CONNECTION_LIST_PARTS] = bytes(self.connection_list.parts.saveState().toBase64().data()).decode("ascii")
        elif CONNECTION_LIST_PARTS in self.saved_sizes:
            state[CONNECTION_LIST_PARTS] = self.saved_sizes[CONNECTION_LIST_PARTS]  # not opened this time: what it had stays
        state.update(windowkinds.saved())  # the size and place of every other window, the connections window too (D-114)
        try:
            saved_settings.save_window(state)
        except OSError:
            pass  # the sizes are a convenience: closing never fails on them

    def menu_for(self, names: tuple[str, ...]) -> QMenu:
        menu = QMenu(self)
        for name in names:
            action = self.actions_by_name[name]
            if action.isVisible():
                menu.addAction(action)
        return menu

    def _local_menu_wanted(self, place: QPoint) -> None:
        menu = self.menu_for(LOCAL_MENU)
        self._add_list_items(menu, LOCAL)  # block FG: move to the other side, This File Only, Select, Copy to Clipboard
        paths = self.local_side.selected_paths()
        one = paths[0] if len(paths) == 1 and os.path.isfile(paths[0]) else None
        add_open_menus(menu, self.settings.editors, os.path.basename(one) if one is not None else None, lambda command, _follow: self._open_local_with(one or "", command), self)  # FN-03
        self._add_commands_items(menu, LOCAL)  # FO-04
        open_menu(menu, self.local_side.file_list.mapToGlobal(place))
        menu.deleteLater()

    def _remote_menu_wanted(self, place: QPoint) -> None:
        menu = self.menu_for(REMOTE_MENU)
        self._add_list_items(menu, REMOTE)
        screen = self._on_screen()
        one = screen[2][0] if screen is not None and len(screen[2]) == 1 and not screen[2][0].is_folder and not screen[2][0].special and screen[0].alive else None
        if screen is not None and one is not None:
            session, folder = screen[0], screen[1]
            add_open_menus(menu, self.settings.editors, one.name, lambda command, follow: self._edit_entry(session, folder, one.name, command, follow), self)  # FN-03
        else:
            add_open_menus(menu, self.settings.editors, None, lambda _command, _follow: None, self)
        self._add_commands_items(menu, REMOTE)  # FO-04
        open_menu(menu, self.remote_side.file_list.mapToGlobal(place))
        menu.deleteLater()

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self, self.clean_up_stored_data, self._try_out_settings)
        accepted = dialog.exec() == SettingsDialog.DialogCode.Accepted.value
        dialog.deleteLater()
        if not accepted:  # Cancel, Esc or closing: every setting goes back as the window found it; nothing is written
            if not dialog.settings_removed:  # after Clean Up removed them, the standard settings it put in use stay
                self.settings = dialog.kept(self.settings)
            self._apply_settings()
            return
        self.settings = dialog.chosen(self.settings)  # only what the window shows changes; everything else stays as it is now
        self._apply_settings()
        try:
            saved_settings.save(self.settings)
        except OSError:
            self.status.showMessage(_(SETTINGS_NOT_KEPT_TEXT))

    def _try_out_settings(self, dialog: SettingsDialog) -> None:
        """A setting changed in the settings window takes effect at once; it is written only on OK."""
        self.settings = dialog.chosen(self.settings)
        self._apply_settings()

    def _ask_mask(self, view: FileList) -> None:
        """The filter window of one side (FD-06): the mask field with the masks typed before; Clear shows every file again."""
        dialog = MaskDialog(FILTER, view.name_mask, self.settings.mask_history, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted.value
        mask = dialog.chosen_mask()
        dialog.deleteLater()
        if accepted:
            self._set_filter(view, mask)
            self.remember_mask(mask)

    def _set_filter(self, view: FileList, mask: str) -> None:
        """The filter of one side, kept by the tab shown for that side (FD-06)."""
        view.set_name_mask(mask)
        session = self.current()
        if session is not None and view is self.remote_side.file_list:
            session.name_mask = view.name_mask
        elif session is not None and view is self.local_side.file_list:
            session.local_name_mask = view.name_mask

    @override
    def remember_mask(self, mask: str) -> None:
        """A mask that was used is offered first in every mask field from now on, also after a restart."""
        history = remember_mask(self.settings.mask_history, mask)
        if history == self.settings.mask_history:
            return
        self.settings = replace(self.settings, mask_history=history)
        try:
            saved_settings.save(self.settings)
        except OSError:
            self.status.showMessage(_(SETTINGS_NOT_KEPT_TEXT))
