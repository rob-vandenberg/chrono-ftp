import os
from pathlib import Path

from PySide6.QtCore import QDir, QFileSystemWatcher, QModelIndex, Qt, QTimer, Signal
from PySide6.QtWidgets import QFileSystemModel, QHBoxLayout, QSplitter, QTreeView, QVBoxLayout, QWidget

from chrono_ftp.config.settings import TREE_ABOVE, TREE_HIDDEN
from chrono_ftp.connections.base import RemoteEntry, shown_name
from chrono_ftp.engine import localfiles
from chrono_ftp.engine.browsing import typed_local_path
from chrono_ftp.ui import languageswitch, rowicons
from chrono_ftp.ui.sidebar import FolderHistory, NavigationBar, SideStatus, action_bar, button_row
from chrono_ftp.ui.filelist import FROM_LOCAL, FROM_REMOTE, LOCAL_COLUMN_COUNT, FileList, status_text
from chrono_ftp.ui.pathbar import FilterMark, PathBar
from chrono_ftp.core.language import _, N_
from chrono_ftp.ui.scaling import scale_spacing

# --- Version ------------------------------------------------------------
__version__ = "localside.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: The folder tree has the program's own folder icon, in the colour of its text (D-126)
# v0.0.66: Its status line is written again from _ after a change of language (D-115)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.61: Its sizes follow the UI scaling (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.57: Two spellings of one folder are one folder: the tree's own spelling, which on Windows may differ in case, no longer
#          moves the side or adds a step to its history (D-107)
# v0.0.57: The home folder is the one the rest of the program uses (Path.home), not a second answer from Qt (D-107)
# v0.0.54: The left side shows a path the way this computer writes one (FW-05)
# v0.0.46: The folder tree is sorted by name; it showed folders in the order the file system handed them over, which was not always by
#          name and left the tree jumbled
# v0.0.41: The active filter shows next to the path; a click changes it, its button clears it (FD-06)
# v0.0.40: The status line shows the selection totals, or what was typed to find a name, with the hidden and filtered counts (FG-01,
#          FG-09, FG-13); Back and Forward go several steps from their drop-down, which leaves out folders removed since (FG-10); a folder
#          chosen in the drop-down of the path field opens (FG-16)
# v0.0.34: The path is a row of clickable folder parts; a click on its empty part or Ctrl+L types a path, read as Ctrl+O reads it, and
#          one that is no folder is told; a click on a part gives this side the focus (FH-01); the path bar keeps the real path; a move
#          up because the folder went away is marked as the side's own (moved_by_itself), no step of the person
# v0.0.12: The count line is shown as written, never read as HTML
# v0.0.7: One row of buttons
# v0.0.6: The shared file list, read with os, so a name that is not valid UTF-8 shows too; sorting, drops, hidden files
# v0.0.5: Several entries can be selected; the folder shown is told to the window
# v0.0.3: Initial: the left side, always this computer: folder tree and file list, neutral (OR-1, OR-2, D-019)

NO_ACCESS_TEXT: str = N_("no access")
PATH_TIP: str = N_("This computer. Click a folder to open it; click the empty part, or press Ctrl+L, to type a path.")
TREE_WIDTH: int = 180
LIST_WIDTH: int = 420
SETTLE_MILLISECONDS: int = 150  # a copy into this folder changes it thousands of times: it is read once things settle


def local_parts(folder: str) -> list[tuple[str, str]]:
    """The folder parts of a path on this computer, each with the path it opens; from the root down."""
    found: list[tuple[str, str]] = []
    walked: Path | None = None
    for part in Path(folder).parts:
        walked = Path(part) if walked is None else walked / part
        found.append((shown_name(part), str(walked)))
    return found



def one_folder(first: str, second: str) -> bool:
    """Whether two paths of this computer name one folder: on Windows case and the slash do not matter, on Linux they do."""
    return bool(first) and bool(second) and os.path.normcase(os.path.normpath(first)) == os.path.normcase(os.path.normpath(second))

class LocalSide(QWidget):
    """The left side. A folder that can't be opened is shown as closed: its list is empty and the path line says so, so the tree, the list
    and the path line always agree (OR-15). When the folder shown or one above it is removed or renamed, the side moves to the nearest
    folder above it that is still there."""

    folder_changed = Signal(object)  # a str; object, because Qt would change a name that is not valid UTF-8
    selection_changed = Signal()
    file_opened = Signal(object)
    filter_wanted = Signal()
    filter_cleared = Signal()
    path_not_found = Signal(object)  # a typed path that is no folder here: the window says so

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        languageswitch.notifier().changed.connect(self._show_count)  # its status line is put together: written again from _ (D-115)
        self.navigation = NavigationBar()
        self.actions_bar = action_bar()
        self.path_bar = PathBar(separator=os.sep)  # the left side is this computer, which writes its paths its own way (OR-1, FW-05)
        self.path_bar.setToolTip(_(PATH_TIP))
        self.path_line = self.path_bar.line  # the field to type a path in
        self.status = SideStatus()
        self.count_label = self.status.count_label
        self.history = FolderHistory()
        self.tree_model = QFileSystemModel(self)
        self.tree_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Hidden)
        self.tree_model.setRootPath(QDir.rootPath())
        self.tree = QTreeView()
        self.tree.setModel(self.tree_model)
        self.tree.setItemDelegate(rowicons.ComputerRowIcons(self.tree))
        self.tree.setSortingEnabled(True)  # without this the tree shows folders in the order the file system hands them over, which is not always by name
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)  # by name, the order a person expects and the order the file list uses
        self.tree.setRootIndex(self.tree_model.index(QDir.rootPath()))
        self.tree.setHeaderHidden(True)
        for column in range(1, self.tree_model.columnCount()):
            self.tree.hideColumn(column)
        self.file_list = FileList(LOCAL_COLUMN_COUNT, FROM_LOCAL, frozenset({FROM_REMOTE}))
        self.path_bar.next_focus = self.file_list
        self.filter_mark = FilterMark()
        self.file_list.setAlternatingRowColors(True)
        self.parts = QSplitter(Qt.Orientation.Horizontal)
        self.parts.setChildrenCollapsible(False)
        self.parts.addWidget(self.tree)
        self.parts.addWidget(self.file_list)
        self.parts.setStretchFactor(1, 1)
        self.parts.setSizes([TREE_WIDTH, LIST_WIDTH])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        scale_spacing(layout, 1)
        layout.addLayout(button_row(self.navigation, self.actions_bar))
        path_row = QHBoxLayout()
        path_row.setContentsMargins(0, 0, 0, 0)
        scale_spacing(path_row, 2)
        path_row.addWidget(self.path_bar, 1)
        path_row.addWidget(self.filter_mark)
        layout.addLayout(path_row)
        layout.addWidget(self.parts, 1)  # all the height goes to the lists
        layout.addWidget(self.status)
        selection = self.tree.selectionModel()
        if selection is not None:
            selection.currentChanged.connect(self._tree_moved)  # a click and the arrow keys alike
        self.file_list.opened.connect(self._entry_opened)  # a double click and Return alike
        self.file_list.selection_changed.connect(self.selection_changed)
        self.file_list.selection_changed.connect(self._show_count)
        self.file_list.typing_changed.connect(self._show_count)
        self.navigation.history_of = self._history_of
        self.navigation.history_chosen.connect(self._history_chosen)
        self.status.filtered_clicked.connect(self.filter_wanted)
        self.filter_mark.change_wanted.connect(self.filter_wanted)
        self.filter_mark.clear_wanted.connect(self.filter_cleared)
        self.navigation.wanted.connect(self._button_pressed)
        self.path_line.returnPressed.connect(self._path_typed)
        self.path_bar.folder_chosen.connect(self._part_chosen)
        self.watcher = QFileSystemWatcher(self)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(SETTLE_MILLISECONDS)
        self.settle.timeout.connect(self._folder_changed)
        self.watcher.directoryChanged.connect(self._folder_touched)
        self.folder: str = ""
        self.moved_by_itself: bool = False  # the side moves up because its folder went away: no step of the person
        self._walking: bool = False  # Back and Forward move through the history, they don't add to it
        if not self.go_to(str(Path.home())):
            self.go_to(QDir.rootPath())

    def go_to(self, path: str) -> bool:
        clean = os.path.normpath(path)
        if not os.path.isdir(clean):
            return False
        same = one_folder(clean, self.folder)
        if same:
            clean = self.folder  # one folder keeps one spelling: Windows answers C:\Users\rob and C:\Users\Rob for the same one
        if self.folder and not same and not self._walking:
            self.history.left(self.folder)
        self.folder = clean
        self.file_list.folder = clean
        self._watch()
        self._read(same)
        if not same:
            self.file_list.setCurrentIndex(QModelIndex())  # an entry of the folder before is not on screen any more
        if shown_name(clean) == clean:  # the tree can't reach a folder whose name Qt can't hold
            index = self.tree_model.index(clean)
            self.tree.setCurrentIndex(index)
            self.tree.scrollTo(index)
        self.navigation.show_state(self.history, clean != os.path.dirname(clean), True)
        self.folder_changed.emit(clean)
        return True

    def walk_to(self, folder: str) -> None:
        """A move that adds nothing to the history: Back, Forward and a change of tab."""
        self._walking = True
        self.go_to(folder)
        self._walking = False
        self.navigation.show_state(self.history, self.folder != os.path.dirname(self.folder), True)

    def _button_pressed(self, name: str) -> None:
        self.history.behind = [folder for folder in self.history.behind if os.path.isdir(folder)]  # one removed since is no step
        self.history.ahead = [folder for folder in self.history.ahead if os.path.isdir(folder)]
        if name == "back" and self.history.behind:
            self.walk_to(self.history.back(self.folder))
        elif name == "forward" and self.history.ahead:
            self.walk_to(self.history.forward(self.folder))
        elif name == "parent":
            self.go_to(os.path.dirname(self.folder))
        elif name == "root":
            self.go_to(QDir.rootPath())
        elif name == "home":
            self.go_to(str(Path.home()))
        elif name == "refresh":
            self.refresh()
        elif name == "filter":
            self.filter_wanted.emit()

    def _path_typed(self) -> None:
        """Enter in the path field: read as Ctrl+O reads it; a folder that isn't there leaves the side where it was and is told."""
        typed = self.path_bar.typed_path()
        path = typed_local_path(self.folder, typed) if typed else self.folder
        self.path_bar.stop_typing()
        if not self.go_to(path):
            self.path_not_found.emit(path)

    def _part_chosen(self, path: object) -> None:
        """A click on a folder part opens it, and this side takes the keyboard focus, as with a click in its list."""
        self.file_list.setFocus(Qt.FocusReason.MouseFocusReason)
        if isinstance(path, str) and path != self.folder:
            self.go_to(path)

    def _show_count(self) -> None:
        view = self.file_list
        self.count_label.setText(status_text(view))
        self.status.show_counts(view.hidden_count, view.dot_count, view.show_hidden, view.filtered_count, view.name_mask)
        self.filter_mark.show_mask(view.name_mask)

    def _history_of(self, name: str) -> list[str]:
        """The folders Back or Forward lead to; one removed since is no step, and goes from the history (FG-10)."""
        self.history.behind = [folder for folder in self.history.behind if os.path.isdir(folder)]
        self.history.ahead = [folder for folder in self.history.ahead if os.path.isdir(folder)]
        return list(self.history.behind if name == "back" else self.history.ahead)

    def _history_chosen(self, name: str, steps: int) -> None:
        self._history_of(name)
        if name == "back" and self.history.behind:
            self.walk_to(self.history.back(self.folder, steps))
        elif name == "forward" and self.history.ahead:
            self.walk_to(self.history.forward(self.folder, steps))

    def refresh(self) -> None:
        self._read(True)

    def set_tree_place(self, place: str) -> None:
        self.tree.setVisible(place != TREE_HIDDEN)
        self.parts.setOrientation(Qt.Orientation.Vertical if place == TREE_ABOVE else Qt.Orientation.Horizontal)

    def set_show_hidden(self, show: bool) -> None:
        self.file_list.set_show_hidden(show)
        hidden = QDir.Filter.Hidden if show else QDir.Filter(0)
        self.tree_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | hidden)

    def selected_entries(self) -> list[RemoteEntry]:
        """What an action works on: the marked entries, or the focused one where that applies (FG-03, FG-05)."""
        return self.file_list.acting_entries()

    def selected_paths(self) -> list[str]:
        return [os.path.join(self.folder, entry.name) for entry in self.file_list.acting_entries()]

    def _read(self, same_folder: bool) -> None:
        entries = localfiles.read_folder(self.folder)
        shown = shown_name(self.folder) if entries is not None else f"{shown_name(self.folder)} ({_(NO_ACCESS_TEXT)})"
        self.path_bar.show_path(self.folder, local_parts(self.folder), "" if entries is not None else _(NO_ACCESS_TEXT), shown)
        self.file_list.show_entries(entries or [], entries is not None and self.folder != os.path.dirname(self.folder), same_folder)

    def _watch(self) -> None:
        """The folder and every folder above it: a removal or rename higher up shows only there."""
        place = Path(self.folder)
        wanted = {str(place), *(str(parent) for parent in place.parents)}
        wanted = {folder for folder in wanted if shown_name(folder) == folder}
        watched = set(self.watcher.directories())
        if watched - wanted:
            self.watcher.removePaths(sorted(watched - wanted))
        if wanted - watched:
            self.watcher.addPaths(sorted(wanted - watched))

    def _folder_touched(self, _folder: str) -> None:
        self.settle.start()

    def _tree_moved(self, index: QModelIndex) -> None:
        path = self.tree_model.filePath(index)
        if path and not one_folder(path, self.folder) and os.path.isdir(self.folder):  # when the folder shown goes away, the tree moves to a neighbour by itself
            self.go_to(path)

    def _folder_changed(self) -> None:
        self._watch()  # a folder removed and made again has left the watcher
        if os.path.isdir(self.folder):
            self._read(True)
            return
        place = Path(self.folder)
        self.moved_by_itself = True  # the folder went away: no step of the person
        try:
            while not self.go_to(str(place)) and place != place.parent:
                place = place.parent
        finally:
            self.moved_by_itself = False

    def _entry_opened(self, entry: RemoteEntry | None) -> None:
        if entry is None:
            self.go_to(os.path.dirname(self.folder))
        elif entry.is_folder:
            self.go_to(os.path.join(self.folder, entry.name))
        else:
            self.file_opened.emit(os.path.join(self.folder, entry.name))
