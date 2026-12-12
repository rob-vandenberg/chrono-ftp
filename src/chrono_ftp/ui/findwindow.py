"""The window that finds files on the server (FN-01, D-120): a mask with sizes and dates, results as they come, a stop, and what can be
done with what was found."""

from typing import override

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHBoxLayout, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from chrono_ftp.connections.base import shown_name
from chrono_ftp.engine.finding import Found
from chrono_ftp.engine.listing import size_text
from chrono_ftp.ui.filelist import date_text
from chrono_ftp.ui.maskfield import MaskField
from chrono_ftp.ui.plaintext import plain_label
from chrono_ftp.ui.scaling import scaled_size
from chrono_ftp.core.language import _, N_, Plural

# --- Version ------------------------------------------------------------
__version__ = "findwindow.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: in place of searchdialog.py; a mask with sizes and dates, results as they come in a table, Stop, and Go to,
#          Select All, Download, Edit, Delete and Copy for what was found (FN-01)

WINDOW_TITLE: str = N_("Find Files")
WIDTH: int = 760
HEIGHT: int = 480
NAME, FOLDER, SIZE, CHANGED = range(4)
COLUMNS: tuple[str, ...] = (N_("Name"), N_("Folder"), N_("Size"), N_("Changed"))
BELOW_TEXT: str = N_("Finds below {folder}")
SEARCHING_TEXT: str = N_("Searching on the server…")
STOPPED_TEXT: str = N_("Stopped.")
FOUND_TEXTS: Plural = Plural("{count} found", "{count} found")
MASK_PLACEHOLDER: str = N_("*.txt or >1M or >7D")


class _Row(QTreeWidgetItem):
    """A row that sorts sizes and dates by their values, never by their text."""

    def __init__(self, texts: list[str], found: Found, index: int) -> None:
        super().__init__(texts)
        self.found = found
        self.index = index

    @override
    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        column = tree.sortColumn() if tree is not None else NAME
        if isinstance(other, _Row) and column in (SIZE, CHANGED):
            mine, theirs = self.found.entry, other.found.entry
            if column == SIZE:
                return (-1 if mine.is_folder else mine.size) < (-1 if theirs.is_folder else theirs.size)
            return (mine.modified or 0.0) < (theirs.modified or 0.0)
        return self.text(column).casefold() < other.text(column).casefold()  # Qt's own comparison would come back here


class FindWindow(QDialog):
    """Asks for a search with find_requested(mask) and a stop with stop_requested; shows what arrives with add_found and search_done. What
    the person does with the results goes out as signals with the Found items, so the window does the work on the server, never this."""

    find_requested = Signal(str)
    stop_requested = Signal()
    go_to_requested = Signal(object)
    download_requested = Signal(list)
    edit_requested = Signal(object)
    delete_requested = Signal(list)
    found_more = Signal(list)  # from the thread that searches: Qt hands it to this window's thread
    search_ended = Signal(bool, str)  # whether it ran to its end, and a failure's text

    def __init__(self, folder: str, history: tuple[str, ...], size_style: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_(WINDOW_TITLE))
        self.resize(scaled_size(WIDTH, HEIGHT))
        self.size_style = size_style
        self.found: list[Found] = []
        self.searching = False
        self.mask_field = MaskField(history, _(MASK_PLACEHOLDER))
        self.find_button = QPushButton(_("Find"))
        self.find_button.setDefault(True)
        self.stop_button = QPushButton(_("Stop"))
        self.status = plain_label(_(BELOW_TEXT).format(folder=shown_name(folder)))
        self.results = QTreeWidget()
        self.results.setHeaderLabels([_(text) for text in COLUMNS])
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results.setSortingEnabled(True)
        self.results.sortByColumn(FOLDER, Qt.SortOrder.AscendingOrder)
        self.go_button = QPushButton(_("Go to File"))
        self.all_button = QPushButton(_("Select All"))
        self.download_button = QPushButton(_("Download"))
        self.edit_button = QPushButton(_("Edit"))
        self.delete_button = QPushButton(_("Delete"))
        self.copy_button = QPushButton(_("Copy Paths"))
        top = QHBoxLayout()
        top.addWidget(self.mask_field, 1)
        top.addWidget(self.find_button)
        top.addWidget(self.stop_button)
        actions = QHBoxLayout()
        for button in (self.go_button, self.all_button, self.download_button, self.edit_button, self.delete_button, self.copy_button):
            actions.addWidget(button)
        actions.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.status)
        layout.addWidget(self.results, 1)
        layout.addLayout(actions)
        self.find_button.clicked.connect(self._find)
        self.stop_button.clicked.connect(self.stop_requested)
        self.mask_field.changed.connect(self._update_buttons)
        self.results.itemSelectionChanged.connect(self._update_buttons)
        self.results.itemActivated.connect(self._activated)
        self.go_button.clicked.connect(self._go_to)
        self.all_button.clicked.connect(self.results.selectAll)
        self.download_button.clicked.connect(lambda: self.download_requested.emit(self.chosen()))
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(lambda: self.delete_requested.emit(self.chosen()))
        self.copy_button.clicked.connect(self._copy)
        self.found_more.connect(self.add_found)
        self.search_ended.connect(self.search_done)
        self._update_buttons()

    def _find(self) -> None:
        if self.searching:
            return
        if not self.mask_field.acceptable():
            self.mask_field.show_fault()
            return
        self.searching = True
        self.found.clear()
        self.results.clear()
        self.status.setText(_(SEARCHING_TEXT))
        self._update_buttons()
        self.find_requested.emit(self.mask_field.text() or "*")

    def add_found(self, batch: list[Found]) -> None:
        """What the search found since the last batch, added at once."""
        self.results.setSortingEnabled(False)  # rows added while sorted would jump about one by one
        for found in batch:
            entry = found.entry
            item = _Row([shown_name(entry.name), shown_name(found.folder), "" if entry.is_folder else size_text(entry.size, self.size_style), date_text(entry.modified)], found, len(self.found))
            self.found.append(found)
            self.results.addTopLevelItem(item)
        self.results.setSortingEnabled(True)
        if self.searching:
            self.status.setText(f"{_(SEARCHING_TEXT)} {FOUND_TEXTS.of(len(self.found)).format(count=len(self.found))}")

    def search_done(self, complete: bool, failure: str = "") -> None:
        """The search ended: by itself, by Stop, or with a failure the person reads here."""
        self.searching = False
        count = FOUND_TEXTS.of(len(self.found)).format(count=len(self.found))
        self.status.setText(failure or (count if complete else f"{_(STOPPED_TEXT)} {count}"))
        self._update_buttons()

    def chosen(self) -> list[Found]:
        return [item.found for item in self.results.selectedItems() if isinstance(item, _Row)]

    def _activated(self, _item: QTreeWidgetItem, _column: int) -> None:
        self._go_to()

    def _go_to(self) -> None:
        chosen = self.chosen()
        if len(chosen) == 1:
            self.go_to_requested.emit(chosen[0])

    def _edit(self) -> None:
        chosen = self.chosen()
        if len(chosen) == 1 and not chosen[0].entry.is_folder:
            self.edit_requested.emit(chosen[0])

    def _copy(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText("\n".join(found.path for found in self.chosen()))

    def forget(self, paths: set[str], folders: set[str] | None = None) -> None:
        """Rows of what is no longer there (deleted from here) leave the table, and so do the rows below a deleted folder."""
        tops = [folder.rstrip("/") + "/" for folder in folders or set()]
        for row in reversed(range(self.results.topLevelItemCount())):
            item = self.results.topLevelItem(row)
            if isinstance(item, _Row) and (item.found.path in paths or item.found.path.startswith(tuple(tops))):
                self.results.takeTopLevelItem(row)
        self._update_buttons()

    def _update_buttons(self) -> None:
        """Greyed where it can't act, never hidden (OR-20)."""
        chosen = self.chosen()
        self.find_button.setEnabled(not self.searching)
        self.stop_button.setEnabled(self.searching)
        self.go_button.setEnabled(len(chosen) == 1 and not self.searching)  # these three need the tab's connection, busy while it searches
        self.all_button.setEnabled(self.results.topLevelItemCount() > 0)
        self.download_button.setEnabled(bool(chosen))
        self.edit_button.setEnabled(len(chosen) == 1 and not chosen[0].entry.is_folder and not chosen[0].entry.special and not self.searching)
        self.delete_button.setEnabled(bool(chosen) and not self.searching)
        self.copy_button.setEnabled(bool(chosen))

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        if self.searching:
            self.stop_requested.emit()  # a closed window searches no more
        super().closeEvent(event)

    @override
    def reject(self) -> None:
        if self.searching:
            self.stop_requested.emit()  # Escape closes it, and ends the search as well
        super().reject()
