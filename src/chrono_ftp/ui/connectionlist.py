
from collections.abc import Callable, Sequence
from pathlib import Path

from dataclasses import dataclass, replace

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from chrono_ftp.config import bookmarks as saved_places
from chrono_ftp.config import connections as saved
from chrono_ftp.config import sessionimport
from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config import workspaces as saved_workspaces
from chrono_ftp.core import colours, credentials, sshsettings
from chrono_ftp.core.addresses import Address, address_text, free_name, read_address
from chrono_ftp.core.connection import DEFAULT_PORTS, FOLDER_SEPARATOR, FTP, HIGHEST_PORT, LONGEST_NOTE, LOWEST_PORT, SFTP, Connection, folder_of, moved_into, own_name, tidy_name
from chrono_ftp.core.errors import CredentialError
from chrono_ftp.core import serveroptions
from chrono_ftp.core.sshoptions import STANDARD
from chrono_ftp.engine.browsing import local_start_folder
from chrono_ftp.ui.addressdialog import OpenAddressDialog, show_address
from chrono_ftp.ui.connectiontree import ConnectionTree
from chrono_ftp.ui.menus import as_drop_down, open_menu
from chrono_ftp.ui.passwordeye import PasswordEye
from chrono_ftp.ui.plaintext import box_text, plain_label, told
from chrono_ftp.ui.sshimportdialog import SshImportDialog
from chrono_ftp.ui.serveroptionspages import ServerOptionsPages
from chrono_ftp.ui.sshoptionspages import SshOptionsPages, scrolled_page
from chrono_ftp.core.language import _, N_, Plural
from chrono_ftp.ui.scaling import at_scale, scaled_size, when_scaled

# --- Version ------------------------------------------------------------
__version__ = "connectionlist.py 1.0.72"

# --- Version history ----------------------------------------------------
# v1.0.72: The pages FTP and Server beside the SSH pages; Implicit TLS takes port 990 where FTP's usual port stood, and back;
#          connection_changed: a choice kept from the window that asks about a server without TLS is followed (FL, D-118)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.62: The Connection tab is in a scroll area as the tabs beside it: the same background, and the window fits a small screen at a large
#          UI scaling
# v0.0.61: Its sizes follow the UI scaling (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.59: The Connection tab has the style's own margins, as the tabs beside it: it kept the zero margin it had beside the splitter
# v0.0.57: Several connections can be selected; Connect, Duplicate, Delete (also the Delete key) and Copy the Address act on all
#          of them, the fields are greyed and say how many are selected (D-110)
# v0.0.53: The SSH options of a connection, on pages of their own beside its own fields, every one of them greyed with its reason on an
#          FTP connection; a password for the proxy and one for the jump host, which follow the connection's name as its own does
#          (FK-01 to FK-08, OR-7, OR-20)
# v0.0.49: The colour blocks drawn again after a change of look (FQ-04)
# v0.0.47: Block FJ: the list is a tree with folders, a connection dragged into a folder or out of one keeps its password, bookmarks and
#          location profiles, and the open folders are kept for next time (FJ-01 to FJ-03); Open Every Connection in This Folder
#          (FJ-04); a note of its own (FJ-05); the settings a new connection starts with (FJ-06); typing jumps to a connection, and
#          what was typed is shown (FJ-07); Import offers the SSH settings of this computer (FJ-08 to FJ-10); Open an Address… and
#          Copy the Address (FJ-11, FJ-12)
# v0.0.47: Review round 9: the greyed Export button says what is true today, and promises no later version (OR-23)
# v0.0.47: Review round 8: deleting a connection leaves nothing of its name behind, and a list that can't be written lets nothing be
#          deleted or copied and says so, in place of a crash (FJ-06, OR-15)
# v0.0.47: Review round 7: a new connection says it was not saved, the cause of a failure stands beside what is left behind, the
#          password store says which call failed, and the leftover copy is said after what happened, never before it (FJ-02)
# v0.0.47: Review round 5: every message about a move or a rename that did not go through says what is true and follows what the
#          person did, a drag or a typed name; a store that can't be put back says what stands on the disk; the sentences about the
#          password store, the bookmarks and a copy left behind say what the person can do (FJ-02)
# v0.0.47: Review round 4: everything that follows a new name is written before the connection list, and put back where one of them
#          can't be written, so a failure leaves nothing renamed; a password the person typed that can't be kept saves nothing; every
#          sentence about a move that did not happen names the file and says what to do (FJ-02)
# v0.0.47: Review round 3: a file that can't be read, one without a connection and one whose connections the list already holds each
#          say their own thing; an import that can't be written adds nothing and says so; a move asks every store whether it can be
#          written before anything is renamed (FJ-02, FJ-08, FJ-14)
# v0.0.47: Review round 2: the list is saved before the old password is removed, and a list that can't be saved moves nothing and
#          leaves the password where the connection is (FJ-02)
# v0.0.47: Review round 1: a move that can't take the password along moves nothing and says so, and a name already taken in that folder
#          says that in its own words (FJ-02); a name with an empty part is refused and the spaces around each part are trimmed
#          (FJ-01); the settings of this computer say apart whether there is no file, no server in it or a file that could not be read
#          (FJ-14); the names follow the program's own style (FJ-17)
# v0.0.45: The name its tab was given is no field of this window: it stays as it is when a connection is saved here, and a tab renamed
#          meanwhile reaches the list (FI-01)
# v0.0.38: The list can be read again, after Clean Up Stored Data (FP-04)
# v0.0.34: A local starting folder next to the remote one, and "Remember the last folders" (FH-06); a renamed connection keeps its
#          bookmarks and location profiles; a saved connection is told to the window, so its open tabs follow; a deleted one too,
#          so its own bookmarks go; a local starting folder is kept absolute, a relative one read from the home folder
# v0.0.32: Connect is the default button: Enter in the list or a field connects the selected connection (D-050)
# v0.0.31: start_on: the window starts on the connection that was last live, in view; the top one when it is gone (D-053)
# v0.0.29: The right-click menu opens through open_menu, which lets go of the keyboard (D-052)
# v0.0.27: select_connection, for Edit in the right-click menu of a tab
# v0.0.25: Connect with unsaved changes asks "Save changes?" first: Save, Don't Save or Cancel
# v0.0.21: An eye in the password field while it holds typed text
# v0.0.20: The labels of the fields keep the style's margin from the splitter again
# v0.0.19: Import… and Export… next to each other on the left
# v0.0.18: The buttons under the list and under the fields stand on one line, as the two sides have the same top and bottom
# v0.0.17: Laid out as the reference program: Import… and Export… under the list; Connect, Duplicate and Delete in the right-click
#          menu of a connection; New, Save and Connect under the fields; Duplicate copies a connection with its password
# v0.0.16: A splitter between the list and the fields of the selected connection
# v0.0.12: Names in message boxes are shown as written, never read as HTML
# v0.0.9: A tick switches the colour of a connection on; off for a new one
# v0.0.8: A user name kept after a login shows here
# v0.0.5: Initial: the saved connections, each with its colour; the fields of the selected one (D-017)

WINDOW_TITLE: str = N_("Connections")
COLOUR_BLOCK_SIZE: int = 16
LIST_WIDTH: int = 240
WINDOW_WIDTH: int = 720
WINDOW_HEIGHT: int = 460
SET_ASIDE_TEXT: str = N_("Part of your connection list could not be read. A copy is kept here, so nothing is lost:")
SAME_NAME_TEXT: str = N_("There is already a connection with this name. Please choose another name.")
DELETE_TEXT: str = N_("Delete the connection {name}?")
DELETE_SEVERAL_TEXT: Plural = Plural("Delete these {count} connection?\n\n{names}", "Delete these {count} connections?\n\n{names}")
MORE_NAMES: str = N_("and {count} more")
LONGEST_NAME_LIST: int = 15  # names shown in a question about several; the rest are counted, so the box always fits on the screen
SEVERAL_SELECTED: Plural = Plural("{count} connection is selected. Connect, Duplicate, Delete and Copy the Address act on all of them; select one to see or change its settings.", "{count} connections are selected. Connect, Duplicate, Delete and Copy the Address act on all of them; select one to see or change its settings.")
USE_FOR_NEW_ONE_TIP: str = N_("Select one connection: New can start with the settings of one connection only.")
NOTHING_CHANGED_SEVERAL: Plural = Plural("Nothing changed: the {count} connection is as it was. {why}", "Nothing changed: the {count} connections are as they were. {why}")
PASSWORDS_LEFT_AFTER_DELETE: str = N_("{names} are deleted. Their passwords are still in your password store, which did not answer; nothing uses them.")
IMPORT_TEXT: str = N_("Import…")
EXPORT_TEXT: str = N_("Export…")
EXPORT_NOT_TEXT: str = N_("Chrono FTP does not write out a connection list.")
COPY_NAME: str = "{name} (copy)"
SAVE_CHANGES_TEXT: str = N_("Save changes to {name}?")
NEXT_COPY_NAME: str = "{name} (copy {number})"
REMEMBER_TEXT: str = N_("Remember the last folders")
REMEMBER_TIP: str = N_("On: when its tab or Chrono FTP closes, the folders open on both sides become the starting folders of this connection.")
LOCAL_START_TIP: str = N_("The folder on this computer that the left side opens with this connection. Empty: the left side stays where it is.")
REMOTE_START_TIP: str = N_("The folder on the server that opens first. Empty: the home folder of the login.")
PROTOCOL_LABELS: dict[str, str] = {SFTP: "SFTP", FTP: "FTP"}
CONNECTION_PAGE: str = N_("Connection")  # the page of the fields every connection has, beside the pages of the SSH options (FK)
NOTE_LABEL: str = N_("Note")
NOTE_TIP: str = N_("Anything you want to remember about this connection. It shows when you rest the mouse on it in the list.")
NAME_TIP: str = N_("A name with a slash in it puts the connection in a folder of the list: Work/Mail server stands in the folder Work.")
FOLDER_OPEN_TEXT: str = N_("Open Every Connection in This Folder")
FOLDER_OPEN_TIP: Plural = Plural("Opens a tab for {count} connection in {folder}, in the order they stand here.", "Opens a tab for {count} connections in {folder}, in the order they stand here.")
FOLDER_EMPTY_TIP: str = N_("There is no connection in this folder.")
COPY_ADDRESS_TEXT: str = N_("Copy the Address")
USE_FOR_NEW_TEXT: str = N_("Use This Connection's Settings for a New One")
EMPTY_FOR_NEW_TEXT: str = N_("Use Empty Settings for a New One")
EMPTY_FOR_NEW_TIP: str = N_("A new connection already starts with empty settings.")
USE_FOR_NEW_TOLD: str = N_("New now starts with the settings of {name}, except its name.")
EMPTY_FOR_NEW_TOLD: str = N_("New starts with empty settings again.")
OPEN_ADDRESS_TEXT: str = N_("Open an Address…")
OPEN_ADDRESS_TIP: str = N_("Opens an address you paste, such as sftp://user@server.example.com/var/log, as a tab. It is not saved in this list.")
IMPORT_SSH_TEXT: str = N_("Read the SSH Settings on This Computer…")
NO_SSH_FILE_TEXT: str = N_("This computer has no SSH settings ({path}), so there is nothing to take over.")
NO_SSH_SERVER_TEXT: str = N_("Your SSH settings name no server, so there is nothing to take over.")
SSH_UNREADABLE_TEXT: str = N_("Your SSH settings could not be read ({path}), so nothing was taken over. Check that you may read that file.")
ADDED_TEXT: Plural = Plural("{count} connection was added to your list.", "{count} connections were added to your list.")
FILE_NOT_READ_TEXT: str = N_("That file could not be read ({reason}), so nothing was taken over. Check that you picked the file you meant and that you may read it.")
NONE_IN_FILE_TEXT: str = N_("That file holds no connection, so there was nothing to take over.")
ALL_THERE_TEXT: str = N_("Your list already holds every connection of that file, so nothing was added.")
TYPING_TEXT: str = N_("Find: {typed}")
TYPING_NEXT_TEXT: str = N_("Find: {typed}   (Tab: the next one)")
MOVE_TAKEN_TEXT: str = N_("The folder {folder} already holds a connection called {name}, so nothing was moved.")
TOP_TAKEN_TEXT: str = N_("Outside every folder there is already a connection called {name}, so nothing was moved.")
# What a person reads when saving or moving a connection went wrong. Three sentences, each built from the facts there are: what the
# connection is called now, what could not be saved, and what is left where. No pairs of near-identical texts, and nothing in them that
# can come out untrue when a name is empty or the same on both sides (the owner, review round 6).
NOTHING_CHANGED: str = N_("Nothing changed: {name} is as it was. {why}")
NEW_NOT_SAVED: str = N_("{name} was not saved. {why}")  # a connection that is new: there is nothing it could be "as it was"
LEFT_BEHIND: str = N_("{name} is as it was, but the name {other} now holds {what}. {why}")  # one verb, right for one part and for three
PASSWORD_LEFT_AFTER_DELETE: str = N_("{name} is deleted. Its password is still in your password store, which did not answer; nothing uses it.")
COPY_LEFT: str = N_("{name} kept its password. A copy of it is left under the name {other} in your password store, where nothing uses it.")
NOT_SAVED_WHY: str = N_("{path} could not be saved: {reason}.")  # the one fact behind most of it: a file and what the system said
STORE_UNREAD_WHY: str = N_("Your password store could not be read.")  # the cause there is: the call that failed, never a guess at why
STORE_UNWRITTEN_WHY: str = N_("Your password store could not be written.")
LIST_ITSELF: str = N_("your connection list")  # what is as it was when an import could not be written: no one connection is involved
PLACES_UNREADABLE_WHY: str = N_("Your bookmarks could not be read in full, and they would have to follow the new name.")
AND: str = N_(" and ")  # between the last two of the parts that are left behind
COMMA: str = ", "
BOOKMARKS_LEFT: str = N_("its bookmarks")  # the parts, as they read in a list of one, two or three
SETTINGS_LEFT: str = N_("its place in the row of tabs")
WORKSPACES_LEFT: str = N_("its workspaces")


@dataclass(frozen=True)
class StoreProblem:
    """What went wrong while the things kept by a connection's name followed it: why, as a whole sentence of facts, and the parts that
    are left under the other name because putting them back failed too."""

    why: str = ""
    left: tuple[str, ...] = ()


@dataclass(frozen=True)
class StoresFollowed:
    """The answer of the window: whether everything that is kept by the name followed it, and the way to put it all back exactly as it
    stood, for when the connection list itself can't be saved afterwards."""

    problem: StoreProblem = StoreProblem()
    put_back: Callable[[], StoreProblem] = lambda: StoreProblem()


def and_joined(parts: Sequence[str]) -> str:
    """The parts of a sentence as a person writes them: "a", "a and b", "a, b and c"."""
    if len(parts) < 2:
        return parts[0] if parts else ""
    return COMMA.join(parts[:-1]) + _(AND) + parts[-1]


def both_said(first: str, second: str) -> str:
    """Two short sentences of facts after one another, the first cause first; one alone where there is only one. A person who reads
    that something is left behind must also read why the whole thing stopped (the owner, review round 7)."""
    return f"{first} {second}".strip() if first != second else first
EMPTY_PART_TEXT: str = N_("A name can't have an empty part. Write it as Work/Mail server, with something in every part.")


def colour_block(colour: str) -> QIcon:
    pixmap = QPixmap(at_scale(COLOUR_BLOCK_SIZE), at_scale(COLOUR_BLOCK_SIZE))
    pixmap.fill(QColor(colour))
    return QIcon(pixmap)


class ConnectionList(QDialog):
    connect_requested = Signal(object)  # a Connection
    deleted = Signal(str)  # a connection was deleted: its name
    saved = Signal(str, object)  # a connection was saved over an existing one: its name before, and the Connection as saved
    folder_connect_requested = Signal(object)  # Open Every Connection in This Folder: the Connections, in the order of the folder (FJ-04)
    address_requested = Signal(object, str)  # an address the person pasted: the Connection and the password that came with it (FJ-11)
    folders_kept = Signal(object)  # the folders that stand open now, for next time: a tuple of their names (FJ-03)
    new_from_kept = Signal(str)  # the connection a new one starts with; "" for empty settings (FJ-06)

    def __init__(self, parent: QWidget | None = None, open_folders: tuple[str, ...] = (), new_from: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(_(WINDOW_TITLE))
        self.resize(scaled_size(WINDOW_WIDTH, WINDOW_HEIGHT))
        self.colour: str = colours.FIRST_CONNECTION
        self.stored_password: bool = False
        self.connections: list[Connection] = []
        self.open_folders: tuple[str, ...] = open_folders  # the folders that stood open last time (FJ-03)
        self.rename_stores: Callable[[str, str], StoresFollowed] | None = None  # set by the window: what else follows a new name (FJ-02)
        self.new_from: str = new_from  # the connection a new one starts with (FJ-06)
        self.tree = ConnectionTree()
        self.typing = plain_label()  # what was typed to find a connection, so the person sees why the selection moved (FJ-07)
        self.name = QLineEdit()
        self.name.setToolTip(_(NAME_TIP))
        self.note = QPlainTextEdit()
        self.note.setToolTip(_(NOTE_TIP))
        self.note.setTabChangesFocus(True)  # Tab leaves the box, as it does in every other field here
        self.protocol = QComboBox()
        for protocol, label in PROTOCOL_LABELS.items():
            self.protocol.addItem(label, protocol)
        self.host = QLineEdit()
        self.port = QSpinBox()
        self.port.setRange(LOWEST_PORT, HIGHEST_PORT)
        self.port.setValue(DEFAULT_PORTS[SFTP])
        self.user = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_eye = PasswordEye(self.password)
        self.key_file = QLineEdit()
        self.browse_button = QPushButton(_("Browse"))
        self.start_folder = QLineEdit()
        self.start_folder.setToolTip(_(REMOTE_START_TIP))
        self.local_start_folder = QLineEdit()
        self.local_start_folder.setToolTip(_(LOCAL_START_TIP))
        self.local_browse_button = QPushButton(_("Browse"))
        self.remember_folders = QCheckBox(_(REMEMBER_TEXT))
        self.remember_folders.setToolTip(_(REMEMBER_TIP))
        self.colour_button = QPushButton(_("Choose colour"))
        self.use_colour = QCheckBox(_("Use a colour"))
        self.new_button = QPushButton(_("New"))
        self.save_button = QPushButton(_("Save"))
        self.connect_button = QPushButton(_("Connect"))
        self.import_button = QPushButton(_(IMPORT_TEXT))
        self.import_menu = QMenu(self.import_button)  # two ways in: a session list, or the SSH settings of this computer (FJ-08)
        self.session_import_action = QAction(_(sessionimport.IMPORT_BUTTON_TEXT), self)
        self.ssh_import_action = QAction(_(IMPORT_SSH_TEXT), self)
        for action in (self.session_import_action, self.ssh_import_action):
            self.import_menu.addAction(action)
        as_drop_down(self.import_menu)
        self.import_button.setMenu(self.import_menu)
        self.export_button = QPushButton(_(EXPORT_TEXT))
        self.export_button.setEnabled(False)  # greyed, never hidden (OR-20)
        self.address_button = QPushButton(_(OPEN_ADDRESS_TEXT))
        self.address_button.setToolTip(_(OPEN_ADDRESS_TIP))
        for button in (self.browse_button, self.local_browse_button, self.colour_button, self.new_button, self.save_button, self.import_button, self.export_button, self.address_button):
            button.setAutoDefault(False)  # Enter never goes to another button, also not to the one with the focus
        self.connect_button.setDefault(True)  # Enter connects the selected connection (D-050)
        self.export_button.setToolTip(_(EXPORT_NOT_TEXT))
        self.connect_action = QAction(_("Connect"), self)
        self.duplicate_action = QAction(_("Duplicate"), self)
        self.delete_action = QAction(_("Delete"), self)
        self.copy_address_action = QAction(_(COPY_ADDRESS_TEXT), self)
        self.use_for_new_action = QAction(_(USE_FOR_NEW_TEXT), self)
        self.empty_for_new_action = QAction(_(EMPTY_FOR_NEW_TEXT), self)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key_file)
        key_row.addWidget(self.browse_button)
        form = QFormLayout()
        form.addRow(_("Name"), self.name)
        form.addRow(_("Protocol"), self.protocol)
        form.addRow(_("Host"), self.host)
        form.addRow(_("Port"), self.port)
        form.addRow(_("User"), self.user)
        form.addRow(_("Password"), self.password)
        form.addRow(_("Key file"), key_row)
        form.addRow(_("Remote starting folder"), self.start_folder)
        local_row = QHBoxLayout()
        local_row.addWidget(self.local_start_folder)
        local_row.addWidget(self.local_browse_button)
        form.addRow(_("Local starting folder"), local_row)
        form.addRow("", self.remember_folders)
        form.addRow(_(NOTE_LABEL), self.note)
        colour_row = QHBoxLayout()
        colour_row.addWidget(self.use_colour)
        colour_row.addWidget(self.colour_button)
        colour_row.addStretch(1)
        form.addRow(_("Colour"), colour_row)
        buttons = QHBoxLayout()
        for button in (self.address_button, self.new_button, self.save_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.connect_button)
        own_page = QWidget()
        own_fields = QVBoxLayout(own_page)
        own_fields.addLayout(form)
        own_fields.addStretch(1)
        self.pages = QTabWidget()
        self.pages.addTab(scrolled_page(own_page), _(CONNECTION_PAGE))  # as the tabs beside it: the same background, and it scrolls on a small screen
        self.ssh_pages = SshOptionsPages(self.pages, self._options_changed, self._ask_for_a_file)
        self.server_pages = ServerOptionsPages(self.pages, self._options_changed, self._ask_for_a_file, self._encryption_chosen)  # FL
        right = QVBoxLayout()
        when_scaled(self, lambda: right.setContentsMargins(self.style().pixelMetric(QStyle.PixelMetric.PM_LayoutLeftMargin), 0, 0, 0))  # room from the splitter; no top or bottom, as the list side: both start and end at one height
        self.several = plain_label()  # how many are selected, while the fields of one can't be shown (D-110)
        self.several.setWordWrap(True)
        self.several.hide()
        right.addWidget(self.several)
        right.addWidget(self.pages)
        right.addLayout(buttons)
        fields = QWidget()
        fields.setLayout(right)
        self.parts = QSplitter(Qt.Orientation.Horizontal)
        self.parts.setChildrenCollapsible(False)
        list_buttons = QHBoxLayout()
        list_buttons.addWidget(self.import_button)
        list_buttons.addWidget(self.export_button)
        list_buttons.addStretch(1)
        list_side = QVBoxLayout()
        list_side.setContentsMargins(0, 0, 0, 0)
        list_side.addWidget(self.tree)
        list_side.addWidget(self.typing)
        list_side.addLayout(list_buttons)
        list_part = QWidget()
        list_part.setLayout(list_side)
        self.parts.addWidget(list_part)
        self.parts.addWidget(fields)
        self.parts.setStretchFactor(1, 1)  # a wider window widens the fields, the list keeps its width
        self.parts.setSizes([LIST_WIDTH, WINDOW_WIDTH - LIST_WIDTH])
        layout = QHBoxLayout(self)
        layout.addWidget(self.parts)
        self.tree.itemSelectionChanged.connect(self._row_changed)  # the selection, which Ctrl and Shift change without moving the current row
        self.tree.delete_pressed.connect(self.delete)  # the Delete key, in the list only (OR-21)
        self.tree.itemDoubleClicked.connect(self._double_clicked)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_menu)
        self.tree.moved.connect(self.move_into_folder)
        self.tree.folders_changed.connect(self._folders_changed)
        self.tree.typing_changed.connect(self._typing_changed)
        self.connect_action.triggered.connect(self._connect)
        self.duplicate_action.triggered.connect(self.duplicate)
        self.delete_action.triggered.connect(self.delete)
        self.copy_address_action.triggered.connect(self.copy_the_address)
        self.use_for_new_action.triggered.connect(self.use_for_a_new_one)
        self.empty_for_new_action.triggered.connect(self.use_empty_for_a_new_one)
        self.protocol.currentIndexChanged.connect(self._protocol_changed)
        self.name.textChanged.connect(self._update_buttons)
        self.host.textChanged.connect(self._update_buttons)
        self.browse_button.clicked.connect(self._browse)
        self.local_browse_button.clicked.connect(self._browse_local)
        self.colour_button.clicked.connect(self._choose_colour)
        self.use_colour.toggled.connect(self.colour_button.setEnabled)
        self.new_button.clicked.connect(self.clear_fields)
        self.save_button.clicked.connect(self.save)
        self.connect_button.clicked.connect(self._connect)
        self.session_import_action.triggered.connect(self.import_sessions)
        self.ssh_import_action.triggered.connect(self.import_ssh_settings)
        self.address_button.clicked.connect(self.open_an_address)
        self._load()
        self.clear_fields()

    def _load(self) -> None:
        loaded = saved.load()
        self.connections = list(loaded.connections)
        self._fill_list()
        if loaded.set_aside is not None:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text(f"{_(SET_ASIDE_TEXT)}\n{loaded.set_aside}"))

    def reload(self) -> None:
        """The list read again, as after Clean Up Stored Data removed it (FP-04)."""
        self._load()
        self.clear_fields()

    def user_accepted(self, name: str, user: str) -> None:
        """A login kept this user name; the fields follow, so Save can't put back the old one."""
        self.connections = [replace(connection, user=user) if connection.name == name else connection for connection in self.connections]
        if self.name.text().strip() == name:
            self.user.setText(user)

    def key_pinned(self, name: str, line: str) -> None:
        """A key was kept with this connection from the window that asks about a server; the list and the pages follow, so a Save here
        cannot put the old, empty key back and quietly give up the pin (FK-08, review round 14)."""
        self.connections = [replace(other, ssh=replace(other.ssh, pinned_host_key=line)) if other.name == name else other for other in self.connections]
        if self.name.text().strip() == name:
            self.ssh_pages.pin_shown(line)  # that one field, so edits and typed passwords standing in this window are not thrown away

    def connection_changed(self, kept: Connection) -> None:
        """The encryption of a connection was chosen in the window that asks about a server without TLS, and kept: the list and the
        fields follow, so a Save here cannot put the old choice back (FL-01)."""
        self.connections = [replace(other, port=kept.port, server=replace(other.server, encryption=kept.server.encryption)) if other.name == kept.name else other for other in self.connections]
        if self.name.text().strip() == kept.name:
            self.port.setValue(kept.port)
            self.server_pages.encryption_shown(kept.server.encryption)

    def _encryption_chosen(self, encryption: str) -> None:
        """Implicit TLS has its own port: FTP's usual one becomes 990, and back, as a change of protocol changes the port (FL-01)."""
        if encryption == serveroptions.IMPLICIT_TLS and self.port.value() == DEFAULT_PORTS[FTP]:
            self.port.setValue(serveroptions.IMPLICIT_PORT)
        elif encryption != serveroptions.IMPLICIT_TLS and self.port.value() == serveroptions.IMPLICIT_PORT:
            self.port.setValue(DEFAULT_PORTS[FTP])

    def _fill_list(self) -> None:
        """The tree afresh: every connection in the folder its name names, the folders that stood open open again (FJ-01, FJ-03)."""
        self.tree.fill(self.connections, self.open_folders, colour_block)

    def draw_the_colour_blocks(self) -> None:
        """The blocks beside the connections drawn again after a change of look, without rebuilding the tree (FQ-04)."""
        colours_by_name = {connection.name: connection.colour for connection in self.connections}
        self.tree.draw_the_colour_blocks(lambda name: colours_by_name.get(name, ""), colour_block)

    def _folders_changed(self) -> None:
        """A folder was opened or closed: which ones stand open is kept for next time (FJ-03)."""
        self.open_folders = self.tree.open_folders()
        self.folders_kept.emit(self.open_folders)

    def _typing_changed(self, typed: str) -> None:
        """What was typed to find a connection, under the tree, so the person sees why the selection moved (FJ-07)."""
        if not typed:
            self.typing.setText("")
            return
        self.typing.setText((_(TYPING_NEXT_TEXT) if self.tree.has_next_match() else _(TYPING_TEXT)).format(typed=typed))

    def chosen(self) -> list[Connection]:
        """The selected connections, in the order the list shows them (D-110)."""
        by_name = {connection.name: connection for connection in self.connections}
        return [by_name[name] for name in self.tree.selected_names() if name in by_name]

    def selected(self) -> Connection | None:
        """The selected connection when exactly one is selected."""
        chosen = self.chosen()
        return chosen[0] if len(chosen) == 1 else None

    def _show_several(self, count: int) -> None:
        """The fields of one connection can't show several: they are emptied and greyed, and say how many are selected (D-110)."""
        self.several.setVisible(count > 1)
        self.several.setText(SEVERAL_SELECTED.of(count).format(count=count) if count > 1 else "")
        self.pages.setEnabled(count <= 1)
        if count > 1:
            self._empty_fields()

    def _row_changed(self) -> None:
        count = len(self.chosen())
        self._show_several(count)
        connection = self.selected()
        if connection is None:
            self._update_buttons()  # a folder, or several: what can't act is greyed, never a button that can't act (OR-20)
            return
        self.name.setText(connection.name)
        self.note.setPlainText(connection.note)
        self.protocol.setCurrentIndex(self.protocol.findData(connection.protocol))
        self.host.setText(connection.host)
        self.port.setValue(connection.port)
        self.user.setText(connection.user)
        self.key_file.setText(connection.key_file)
        self.start_folder.setText(connection.start_folder)
        self.local_start_folder.setText(connection.local_start_folder)
        self.remember_folders.setChecked(connection.remember_folders)
        self.password.clear()
        self.password.setPlaceholderText("")
        try:
            if credentials.store.read(connection.name):
                self.password.setPlaceholderText(_("Stored"))
        except CredentialError:
            pass  # the field stays empty; nothing is lost
        self._set_colour(connection.colour)
        self.ssh_pages.show_options(connection.ssh, *self._stored_extras(connection.name))
        self.ssh_pages.set_usable(connection.protocol == SFTP)
        self.server_pages.show_options(connection.server, connection.protocol == FTP)
        self._update_buttons()

    def _stored_extras(self, name: str) -> tuple[bool, bool]:
        """Whether a password for the proxy and one for the jump host are stored, so each field can say so without ever showing one."""
        held: list[bool] = []
        for what in credentials.EXTRAS:
            try:
                held.append(bool(credentials.store.read(credentials.extra_key(name, what))))
            except CredentialError:
                held.append(False)  # the field stays empty and says nothing; nothing is lost
        return (held[0], held[1])

    def _options_changed(self) -> None:
        """An SSH option was changed: Save lights up as it does for every other field."""
        self._update_buttons()

    def _ask_for_a_file(self, what: str, standing: str) -> str:
        path, _filter = QFileDialog.getOpenFileName(self, what, standing)
        return path

    def _protocol_changed(self) -> None:
        protocol = str(self.protocol.currentData())
        if self.port.value() in (*DEFAULT_PORTS.values(), serveroptions.IMPLICIT_PORT):  # a usual port follows the protocol, 990 included
            implicit = protocol == FTP and self.server_pages.chosen().encryption == serveroptions.IMPLICIT_TLS
            self.port.setValue(serveroptions.IMPLICIT_PORT if implicit else DEFAULT_PORTS[protocol])
        self.ssh_pages.set_usable(protocol == SFTP)  # what an FTP connection can't use is greyed with its reason (OR-7, OR-20)
        self.server_pages.set_usable(protocol == FTP)

    def _set_colour(self, colour: str) -> None:
        """Empty: no colour. The button then shows the first colour, so ticking the box offers one straight away."""
        self.use_colour.setChecked(bool(colour))
        self.colour_button.setEnabled(bool(colour))
        self.colour = colour or colours.FIRST_CONNECTION
        self.colour_button.setIcon(colour_block(self.colour))

    def _update_buttons(self) -> None:
        count = len(self.chosen())
        self.save_button.setEnabled(count <= 1 and bool(self.name.text().strip() and self.host.text().strip()))
        chosen = count >= 1
        for action in (self.connect_action, self.duplicate_action, self.delete_action, self.copy_address_action):
            action.setEnabled(chosen)  # each acts on every selected connection (D-110)
        self.use_for_new_action.setEnabled(count == 1)
        self.use_for_new_action.setToolTip(_(USE_FOR_NEW_ONE_TIP) if count > 1 else "")  # greyed with its reason, never hidden (OR-20)
        self.empty_for_new_action.setEnabled(bool(self.new_from))
        self.empty_for_new_action.setToolTip("" if self.new_from else _(EMPTY_FOR_NEW_TIP))  # greyed with its reason, never hidden (OR-20)
        self.connect_button.setEnabled(chosen)

    def folder_menu_for(self, folder: str) -> QMenu:
        """The right-click menu of a folder: a tab for every connection in it, greyed with its reason where it holds none (FJ-04, OR-20)."""
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        names = self.tree.names_in(folder)
        action = QAction(_(FOLDER_OPEN_TEXT), menu)
        action.setEnabled(bool(names))
        action.setToolTip(FOLDER_OPEN_TIP.of(len(names)).format(count=len(names), folder=own_name(folder)) if names else _(FOLDER_EMPTY_TIP))
        action.triggered.connect(lambda: self.open_the_folder(folder))
        menu.addAction(action)
        return menu

    def menu_for(self, place: QPoint) -> QMenu | None:
        """The right-click menu of the connection or folder at this place in the tree; nothing outside both."""
        item = self.tree.itemAt(place)
        if item is None:
            return None
        if not (item.isSelected() and len(self.chosen()) > 1):
            self.tree.setCurrentItem(item)  # a row outside the selection is chosen alone; inside it, the menu acts on all of them (D-110)
        folder = self.tree.folder_at(place)
        if folder is not None:
            return self.folder_menu_for(folder)
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        menu.addAction(self.connect_action)
        menu.addSeparator()
        menu.addAction(self.duplicate_action)
        menu.addAction(self.delete_action)
        menu.addSeparator()
        menu.addAction(self.copy_address_action)
        menu.addAction(self.use_for_new_action)
        menu.addAction(self.empty_for_new_action)
        return menu

    def _show_menu(self, place: QPoint) -> None:
        menu = self.menu_for(place)
        if menu is not None:
            open_menu(menu, self.tree.viewport().mapToGlobal(place))
            menu.deleteLater()

    def _double_clicked(self, *_ignored: object) -> None:
        """A double-click connects a connection; on a folder it opens or closes it, which the tree does itself."""
        if self.selected() is not None:
            self._connect()

    def clear_fields(self) -> None:
        """New: empty fields, or the settings of the connection the person chose for a new one, its name left empty (FJ-06)."""
        self.tree.clear_choice()
        self.tree.stop_typing()
        self._show_several(0)
        self._empty_fields()
        start = next((connection for connection in self.connections if connection.name == self.new_from), None)
        if start is not None:
            self.protocol.setCurrentIndex(self.protocol.findData(start.protocol))
            self.host.setText(start.host)
            self.port.setValue(start.port)
            self.user.setText(start.user)
            self.key_file.setText(start.key_file)
            self.start_folder.setText(start.start_folder)
            self.local_start_folder.setText(start.local_start_folder)
            self.remember_folders.setChecked(start.remember_folders)
            self.note.setPlainText(start.note)
            self._set_colour(start.colour)
            # the SSH options are settings of that connection as much as its host and user are (FJ-06); its passwords are not copied
            self.ssh_pages.show_options(start.ssh)
            self.ssh_pages.set_usable(start.protocol == SFTP)
            self.server_pages.show_options(start.server, start.protocol == FTP)
        self._update_buttons()

    def _empty_fields(self) -> None:
        """Every field empty, as a new connection starts."""
        for field in (self.name, self.host, self.user, self.password, self.key_file, self.start_folder, self.local_start_folder):
            field.clear()
        self.note.clear()
        self.remember_folders.setChecked(False)  # off for a new connection
        self.password.setPlaceholderText("")
        self.protocol.setCurrentIndex(self.protocol.findData(SFTP))
        self.port.setValue(DEFAULT_PORTS[SFTP])
        self._set_colour("")
        self.ssh_pages.show_options(STANDARD)  # a new connection starts with no SSH options of its own, as every other field is empty
        self.ssh_pages.set_usable(True)
        self.server_pages.show_options(serveroptions.STANDARD, False)

    def _browse(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, _("Key file"))
        if path:
            self.key_file.setText(path)

    def _browse_local(self) -> None:
        path = QFileDialog.getExistingDirectory(self, _("Local starting folder"), self.local_start_folder.text().strip())
        if path:
            self.local_start_folder.setText(path)

    def _choose_colour(self) -> None:
        colour = QColorDialog.getColor(QColor(self.colour), self, _("Colour of this connection"))
        if colour.isValid():
            self._set_colour(colour.name())

    def from_fields(self) -> Connection:
        edited = self.selected()
        return Connection(
            tab_name=edited.tab_name if edited is not None else "",  # not a field of this window: the name its tab was given stays (FI-01)
            name=tidy_name(self.name.text()),  # the spaces around each part are trimmed, so no folder of the list is called " Work "
            host=self.host.text().strip(),
            user=self.user.text().strip(),
            port=self.port.value(),
            protocol=str(self.protocol.currentData()),
            key_file=self.key_file.text().strip(),
            colour=self.colour if self.use_colour.isChecked() else "",
            start_folder=self.start_folder.text().strip(),
            local_start_folder=local_start_folder(self.local_start_folder.text()),  # kept absolute: a relative one starts at the home folder
            remember_folders=self.remember_folders.isChecked(),
            note=self.note.toPlainText()[:LONGEST_NOTE],  # a note longer than a person writes is kept to its length (FJ-05)
            ssh=self.ssh_pages.chosen(),
            server=self.server_pages.chosen(),
        )

    def _keep(self, edited: Connection | None, connection: Connection, password: str = "", extras: tuple[str, str] | None = None) -> bool:
        """The one place a connection is written: a new name takes its password along first, then everything that is kept by that name
        follows it, and the connection list itself is written last of all (FJ-02). False when nothing was written: the connection then
        stays exactly as it was, password and all, and the person is told in one sentence what is true.

        password and extras are what the person typed in the password fields, and only a save from those fields passes them: a drag in
        the list is no save of the fields, so it must not store what stands in them (OR-24, review round 13)."""
        before = edited.name if edited is not None and edited.name != connection.name else ""  # the name it had, when it gets a new one
        if before:
            why = self._stores_why()  # everything that has to follow the new name is asked first: whole or not at all
            if why:
                told(self, _(WINDOW_TITLE), _(NOTHING_CHANGED).format(name=before, why=why))
                return False
            if not self._password_copied(before, connection.name):
                return False
        stood_there: dict[str, str | None] = {}  # what each password was before this save, so a save that stops puts it back exactly
        try:
            if password:
                self._write_password(connection.name, password, stood_there)
            for what, typed in zip(credentials.EXTRAS, extras or ("", ""), strict=True):
                if typed:  # an empty field leaves what is stored as it is, as the connection's own password field does (OR-24)
                    self._write_password(credentials.extra_key(connection.name, what), typed, stood_there)
        except CredentialError:
            name = before or connection.name  # a password the person typed that is not kept would be asked for again: nothing is saved
            self._passwords_put_back(stood_there)  # what this save had already written goes back to what it was: never lost (OR-24)
            told(self, _(WINDOW_TITLE), self._said_about_one(edited, name, StoreProblem(_(STORE_UNWRITTEN_WHY))))
            self._copy_dropped(before, connection.name)  # what happened first, the copy left behind after it
            return False
        followed = self.rename_stores(before, connection.name) if before and self.rename_stores is not None else StoresFollowed()
        if followed.problem.why:
            told(self, _(WINDOW_TITLE), self.said_about(before, connection.name, followed.problem))
            self._copy_dropped(before, connection.name)  # what happened first, the copy left behind after it
            return False
        kept = [other for other in self.connections if other is not edited] + [connection]
        try:
            saved.save(kept)  # the list last of all: a failure before this leaves the connection under the name it had
        except OSError as error:
            why = _(NOT_SAVED_WHY).format(path=saved.list_path(), reason=error.strerror or str(error))
            # the list is what did not go through, so every password this save wrote goes back to what it was: the sentence the person
            # reads says the connection is as it was, and that has to be true of its passwords too (OR-24, review round 19)
            self._passwords_put_back(stood_there)
            if not before:
                told(self, _(WINDOW_TITLE), self._said_about_one(edited, connection.name, StoreProblem(why)))
                return False
            problem = followed.put_back()  # exactly what stood there before, never a rename the other way
            whole = replace(problem, why=both_said(why, problem.why))  # why it stopped, and then what could not be put back
            told(self, _(WINDOW_TITLE), self.said_about(before, connection.name, whole))
            self._copy_dropped(before, connection.name)
            return False
        if before:
            self._copy_dropped(connection.name, before)
        self.connections = kept
        if before and self.new_from == before:
            self.new_from = connection.name  # New goes on starting with this one, under its new name (FJ-06)
            self.new_from_kept.emit(self.new_from)
        if edited is not None:
            self.saved.emit(edited.name, connection)  # its open tabs, bookmarks and location profiles follow
        self._fill_list()
        self._select(connection.name)
        return True

    def said_about(self, name: str, other: str, problem: StoreProblem) -> str:
        """The one sentence a person reads about a save or a move that did not go through, built from the facts: what the connection is
        called now, what is left under the other name, and what could not be saved (the owner, review round 6)."""
        if problem.left:
            return _(LEFT_BEHIND).format(name=name, what=and_joined(problem.left), other=other, why=problem.why)
        return _(NOTHING_CHANGED).format(name=name, why=problem.why)

    def _said_about_one(self, edited: Connection | None, name: str, problem: StoreProblem) -> str:
        """The same for a connection that is not being renamed: one that was there is as it was, and a new one was not saved at all,
        because there is nothing it could be as it was (the owner, review round 7)."""
        stem = _(NOTHING_CHANGED) if edited is not None else _(NEW_NOT_SAVED)
        return stem.format(name=name, why=problem.why)

    def _stores_why(self) -> str:
        """Empty when every file that has to follow a connection's new name can be written: the connection list, the settings, the
        workspaces and the bookmarks. Else what is wrong, as one short sentence of facts (FJ-02, G-2)."""
        for name in (saved.FILE_NAME, saved_settings.FILE_NAME, saved_workspaces.FILE_NAME, saved_places.FILE_NAME):
            path = saved.config_folder() / name
            reason = saved.can_write(path)
            if reason:
                return _(NOT_SAVED_WHY).format(path=path, reason=reason)
        return "" if saved_places.load().writable else _(PLACES_UNREADABLE_WHY)

    def _password_copied(self, old: str, new: str) -> bool:
        """Every stored password of the old name copied to the new one, before anything else is written: its own, the one of its proxy
        and the one of its jump host. False where one could not be: then nothing is written at all, because a connection without its
        passwords is not the connection the person had (OR-24, FK-03, FK-04)."""
        why = _(STORE_UNREAD_WHY)  # reading and writing are asked apart, so the sentence says the cause there is
        written: list[str] = []
        try:
            for was, becomes in zip(credentials.keys_of(old), credentials.keys_of(new), strict=True):  # its own, its proxy's and its jump host's
                why = _(STORE_UNREAD_WHY)
                stored = credentials.store.read(was)
                why = _(STORE_UNWRITTEN_WHY)
                if stored:
                    credentials.store.write(becomes, stored)
                    written.append(becomes)
        except CredentialError:
            left = self._copies_dropped(written)  # a copy already made under the new name would otherwise wait there for a later connection of that name
            said = _(NOTHING_CHANGED).format(name=old, why=why)
            told(self, _(WINDOW_TITLE), both_said(said, _(COPY_LEFT).format(name=old, other=new)) if left else said)
            return False
        return True

    def _write_password(self, key: str, password: str, stood_there: dict[str, str | None]) -> None:
        """One password stored, with what stood under that name noted first, so a save that stops partway can put it back. Reading is
        asked before writing, because a connection may never end up without a password it had (OR-24, review round 14)."""
        if key not in stood_there:
            stood_there[key] = credentials.store.read(key)
        credentials.store.write(key, password)

    def _passwords_put_back(self, stood_there: dict[str, str | None]) -> None:
        """Exactly what stood under each name before this save: the old password back, or nothing where there was nothing. Called where
        the save is not going through, so the person's connection is left as it was, passwords and all (OR-24)."""
        for key, was in stood_there.items():
            try:
                if was is None:
                    credentials.store.remove(key)
                else:
                    credentials.store.write(key, was)
            except CredentialError:
                pass  # the store is not answering at all; the sentence the person reads already says nothing was changed

    def _copies_dropped(self, names: Sequence[str]) -> bool:
        """The copies this one save already made, taken away again because the save is not going through. True where one could not be
        taken away, which the person is told in the same sentence, with both names in full (FJ-02, OR-24)."""
        left = False
        for name in names:
            try:
                credentials.store.remove(name)
            except CredentialError:
                left = True
        return left

    def _copy_dropped(self, kept_name: str, gone_name: str) -> None:
        """The copy of the password under the name that is not in use: after a save that went through, the copy under the old name;
        after one that did not, the copy made for the new name. The facts are the same either way, so a copy that can't be removed is
        said in the same sentence, with both names in full, so the person can find it in their password store (FJ-02, OR-24)."""
        if not kept_name or not gone_name or gone_name == kept_name:
            return  # nothing to say where there is no second name: a sentence with an empty name in it would be untrue (OR-23)
        try:
            credentials.removed(gone_name)  # its own password and those of its proxy and its jump host
        except CredentialError:
            told(self, _(WINDOW_TITLE), _(COPY_LEFT).format(name=kept_name, other=gone_name))

    def save(self) -> None:
        edited = self.selected()
        connection = self.from_fields()
        if any(not part for part in connection.name.split(FOLDER_SEPARATOR)):
            told(self, _(WINDOW_TITLE), _(EMPTY_PART_TEXT))  # "Work/", "A//B" and " / " leave a blank row or a blank folder in the list (FJ-01)
            return
        if any(other.name == connection.name and other is not edited for other in self.connections):
            told(self, _(WINDOW_TITLE), _(SAME_NAME_TEXT))
            return
        self._keep(edited, connection, self.password.text(), self.ssh_pages.passwords())

    def move_into_folder(self, name: str, folder: str) -> None:
        """A connection dragged onto a folder, or out of every folder: that is a new name, and the rename takes its password, bookmarks
        and location profiles along (FJ-02). A name already taken in that folder is told and nothing moves."""
        connection = next((other for other in self.connections if other.name == name), None)
        if connection is None:
            return
        wanted = moved_into(name, folder)
        if wanted == name:
            return
        if any(other.name == wanted for other in self.connections):
            said = _(MOVE_TAKEN_TEXT).format(folder=own_name(folder), name=own_name(wanted)) if folder else _(TOP_TAKEN_TEXT).format(name=own_name(wanted))
            told(self, _(WINDOW_TITLE), said)  # the person chose no name here, so Save's words about choosing another would make no sense
            return
        if not self._keep(connection, replace(connection, name=wanted)):
            return
        if folder and folder not in self.open_folders:
            self.open_folders = (*self.open_folders, folder)  # it lands in sight: the folder it went into stands open (FJ-03)
            self.folders_kept.emit(self.open_folders)
            self._fill_list()
            self._select(wanted)

    def tab_renamed(self, name: str, tab_name: str) -> None:
        """The person gave the tab of this connection a name: the list follows, so Save here does not put the old one back (FI-01)."""
        self.connections = [replace(other, tab_name=tab_name) if other.name == name else other for other in self.connections]

    def folders_remembered(self, connection: Connection) -> None:
        """The last folders of a closed tab became its starting folders; the list and the fields follow, so Save can't put back the old ones."""
        before = next((other for other in self.connections if other.name == connection.name), None)
        if before is None:
            return
        self.connections = [connection if other is before else other for other in self.connections]
        if self.selected() is connection:
            self.start_folder.setText(connection.start_folder)
            self.local_start_folder.setText(connection.local_start_folder)

    def select_connection(self, name: str) -> None:
        """Selects this connection, its fields shown and ready to change."""
        self._select(name)
        self.name.setFocus()

    def start_on(self, name: str) -> None:
        """Selects this connection and scrolls it into view; a name that is not in the list leaves the window as it was."""
        item = self.tree.item_of(name)
        if item is None:
            return
        self._select(name)
        self.tree.scrollToItem(item)

    def _select(self, name: str) -> None:
        """Selects this connection, with the folders above it open, so it is always in sight (FJ-01)."""
        self.tree.select_name(name)

    def delete(self) -> None:
        """Delete the selected connections, after one question that names them; all go in one write of the list, or none (D-110)."""
        gone = self.chosen()
        if not gone:
            return
        if len(gone) == 1:
            question = _(DELETE_TEXT).format(name=gone[0].name)
        else:
            names = [connection.name for connection in gone[:LONGEST_NAME_LIST]]
            if len(gone) > LONGEST_NAME_LIST:
                names.append(_(MORE_NAMES).format(count=len(gone) - LONGEST_NAME_LIST))
            question = DELETE_SEVERAL_TEXT.of(len(gone)).format(count=len(gone), names="\n".join(names))
        answer = QMessageBox.question(self, _(WINDOW_TITLE), box_text(question))
        if answer != QMessageBox.StandardButton.Yes:
            return
        kept = [other for other in self.connections if all(other is not connection for connection in gone)]
        try:
            saved.save(kept)  # the list first: where it can't be written, nothing is deleted at all (OR-15, G-2)
        except OSError as error:
            why = _(NOT_SAVED_WHY).format(path=saved.list_path(), reason=error.strerror or str(error))
            said = _(NOTHING_CHANGED).format(name=gone[0].name, why=why) if len(gone) == 1 else NOTHING_CHANGED_SEVERAL.of(len(gone)).format(count=len(gone), why=why)
            told(self, _(WINDOW_TITLE), said)
            return
        self.connections = kept
        left: list[str] = []
        for connection in gone:
            if self.new_from == connection.name:
                self.new_from = ""  # New starts empty again: a connection of this name later is no connection the person chose (FJ-06)
                self.new_from_kept.emit("")
            self.deleted.emit(connection.name)  # its own bookmarks, location profiles and place in the row of tabs go with it
            try:
                credentials.removed(connection.name)  # its own password and those of its proxy and its jump host
            except CredentialError:
                left.append(connection.name)
        if len(left) == 1:
            told(self, _(WINDOW_TITLE), _(PASSWORD_LEFT_AFTER_DELETE).format(name=left[0]))
        elif left:
            told(self, _(WINDOW_TITLE), _(PASSWORDS_LEFT_AFTER_DELETE).format(names=", ".join(left)))
        self._fill_list()
        self.clear_fields()

    def copy_name(self, name: str, taken: set[str] | None = None) -> str:
        """The first free name of a copy: "name (copy)", then "name (copy 2)" and so on."""
        taken = {connection.name for connection in self.connections} if taken is None else taken
        candidate = COPY_NAME.format(name=name)
        number = 2
        while candidate in taken:
            candidate = NEXT_COPY_NAME.format(name=name, number=number)
            number += 1
        return candidate

    def duplicate(self) -> None:
        """A saved copy of each selected connection, its password too (OR-24); one copy is selected with its name ready to be typed
        over, several copies are selected together (D-110)."""
        originals = self.chosen()
        if not originals:
            return
        taken = {connection.name for connection in self.connections}
        copies: list[Connection] = []
        problems: list[str] = []
        for original in originals:
            copy = replace(original, name=self.copy_name(original.name, taken))
            taken.add(copy.name)
            try:
                credentials.copied(original.name, copy.name)  # its own password and those of its proxy and its jump host
            except CredentialError as error:
                if str(error) not in problems:
                    problems.append(str(error))  # one box for them all: a store that does not answer says so once, not once per copy
            copies.append(copy)
        if problems:
            QMessageBox.information(self, _(WINDOW_TITLE), box_text("\n".join(problems)))
        kept = [*self.connections, *copies]
        try:
            saved.save(kept)  # the list first: where it can't be written, nothing is copied at all (OR-15, G-2)
        except OSError as error:
            why = _(NOT_SAVED_WHY).format(path=saved.list_path(), reason=error.strerror or str(error))
            for original, copy in zip(originals, copies, strict=True):
                self._copy_dropped(original.name, copy.name)  # the password copied for a connection that is not there
            said = _(NOTHING_CHANGED).format(name=originals[0].name, why=why) if len(originals) == 1 else NOTHING_CHANGED_SEVERAL.of(len(originals)).format(count=len(originals), why=why)
            told(self, _(WINDOW_TITLE), said)
            return
        self.connections = kept
        self._fill_list()
        if len(copies) == 1:
            self._select(copies[0].name)
            self.name.setFocus()
            self.name.selectAll()
        else:
            self.tree.select_names([copy.name for copy in copies])

    def import_sessions(self) -> None:
        """A session list the person picked. A file that can't be read, a file without a single connection and a file whose connections
        the list already holds are three different things, and each says its own (OR-23)."""
        path, _filter = QFileDialog.getOpenFileName(self, _(sessionimport.IMPORT_BUTTON_TEXT), "", sessionimport.FILE_FILTER)
        if not path:
            return
        try:
            Path(path).read_bytes()  # only to tell a file that can't be read from one that holds no connection
        except OSError as error:
            told(self, _(WINDOW_TITLE), _(FILE_NOT_READ_TEXT).format(reason=error.strerror or str(error)))
            return
        found = sessionimport.read_sessions(Path(path))
        if not found:
            told(self, _(WINDOW_TITLE), _(NONE_IN_FILE_TEXT))
            return
        taken = {connection.name for connection in self.connections}
        new = [connection for connection in found if connection.name not in taken]
        if not new:
            told(self, _(WINDOW_TITLE), _(ALL_THERE_TEXT))
            return
        self._add_imported(new)

    def _add_imported(self, new: list[Connection]) -> None:
        """Connections that came from somewhere else. The list in memory follows only once the file is written: where it can't be
        written, nothing is added and the person is told in plain words (G-2, OR-15)."""
        kept = self.connections + new
        try:
            saved.save(kept)
        except OSError as error:
            why = _(NOT_SAVED_WHY).format(path=saved.list_path(), reason=error.strerror or str(error))
            told(self, _(WINDOW_TITLE), _(NOTHING_CHANGED).format(name=_(LIST_ITSELF), why=why))
            return
        self.connections = kept
        self._fill_list()
        told(self, _(WINDOW_TITLE), ADDED_TEXT.of(len(new)).format(count=len(new)))

    def import_ssh_settings(self) -> None:
        """The servers of this computer's own SSH settings, each with a tick, and each that can't come over whole saying why. Nothing in
        ~/.ssh is ever written (FJ-08, FJ-09, FJ-10)."""
        found = sshsettings.read_settings()
        if found.state == sshsettings.NO_FILE:
            told(self, _(WINDOW_TITLE), _(NO_SSH_FILE_TEXT).format(path=found.path))
            return
        if found.state == sshsettings.UNREADABLE:
            told(self, _(WINDOW_TITLE), _(SSH_UNREADABLE_TEXT).format(path=found.path))
            return
        if not found.servers:
            told(self, _(WINDOW_TITLE), _(NO_SSH_SERVER_TEXT))
            return
        taken = {connection.name for connection in self.connections}
        dialog = SshImportDialog(found.servers, taken, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted.value
        chosen = dialog.chosen()
        dialog.deleteLater()
        if not accepted or not chosen:
            return
        new: list[Connection] = []
        for connection in chosen:
            name = free_name(connection.name, taken | {other.name for other in new})
            new.append(replace(connection, name=name))
        self._add_imported(new)

    def open_the_folder(self, folder: str) -> None:
        """Open Every Connection in This Folder: one tab per connection, in the order the folder shows them (FJ-04)."""
        names = self.tree.names_in(folder)
        by_name = {connection.name: connection for connection in self.connections}
        wanted = [by_name[name] for name in names if name in by_name]
        if not wanted:
            return
        self.folder_connect_requested.emit(wanted)
        self.hide()

    def copy_the_address(self) -> None:
        """Copy the Address of the selected connection: on the clipboard, and shown, so the person sees what they are about to paste.
        A password is never in it (OR-19, FJ-12)."""
        chosen = self.chosen()
        if not chosen:
            return
        address = "\n".join(address_text(connection, connection.start_folder) for connection in chosen)  # one per line (D-110)
        QGuiApplication.clipboard().setText(address)
        show_address(self, address)

    def use_for_a_new_one(self) -> None:
        """New starts with the settings of this connection from now on, its name left empty (FJ-06)."""
        connection = self.selected()
        if connection is None:
            return
        self.new_from = connection.name
        self.new_from_kept.emit(self.new_from)
        self._update_buttons()
        told(self, _(WINDOW_TITLE), _(USE_FOR_NEW_TOLD).format(name=connection.name))

    def use_empty_for_a_new_one(self) -> None:
        """New starts with empty fields again (FJ-06)."""
        self.new_from = ""
        self.new_from_kept.emit("")
        self._update_buttons()
        told(self, _(WINDOW_TITLE), _(EMPTY_FOR_NEW_TOLD))

    def open_an_address(self) -> None:
        """An address the person pastes opens as a tab and is never saved in this list; a password in it is used for that one login and
        written nowhere (FJ-11, OR-19)."""
        dialog = OpenAddressDialog(self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted.value
        address: Address | None = dialog.address
        dialog.deleteLater()
        if not accepted or address is None:
            return
        taken = {connection.name for connection in self.connections}
        connection = replace(address.connection, name=free_name(address.connection.name, taken), start_folder=address.folder, not_saved=True)
        self.address_requested.emit(connection, address.password)
        self.hide()

    def has_changes(self) -> bool:
        """The fields differ from the selected connection as saved, or a password was typed — its own, or the one of its proxy or its
        jump host, which are fields of this window as much as the others are (FK-03, FK-04)."""
        connection = self.selected()
        typed = bool(self.password.text()) or any(self.ssh_pages.passwords())
        return connection is not None and (self.from_fields() != connection or typed)

    def _connect(self, *_ignored: object) -> None:
        chosen = self.chosen()
        if len(chosen) > 1:
            self.folder_connect_requested.emit(chosen)  # a tab for each, in the order of the list; one with a tab keeps it (D-110, D-051)
            self.hide()
            return
        connection = self.selected()
        if connection is not None and self.has_changes():
            answer = QMessageBox.question(
                self,
                _(WINDOW_TITLE),
                box_text(_(SAVE_CHANGES_TEXT).format(name=connection.name)),
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if answer == QMessageBox.StandardButton.Save:
                self.save()
                if self.has_changes():
                    return  # not saved (a name already taken was told): the window stays, the edits too
                connection = self.selected()
            elif answer == QMessageBox.StandardButton.Discard:
                self._row_changed()  # the fields show the saved connection again
            else:
                return
        if connection is not None:
            self.connect_requested.emit(connection)
            self.hide()


