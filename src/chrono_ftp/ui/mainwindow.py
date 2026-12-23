"""The main window of Chrono FTP, put together from its parts."""

from collections.abc import Callable
from typing import override

from PySide6.QtCore import QFileSystemWatcher, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import QLabel, QMessageBox, QSpinBox, QSplitter, QToolBar, QToolButton, QVBoxLayout, QWidget

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config.bookmarks import LOCAL
from chrono_ftp.connections.base import Capabilities
from chrono_ftp.core.appinfo import program_version
from chrono_ftp.core.connection import FTP, SFTP
from chrono_ftp.engine import commands, localfiles
from chrono_ftp.core import sshoptions
from chrono_ftp.engine.terminal import NO_TERMINAL_TEXT, terminal_available
from chrono_ftp.transfers.queue import LINE, State, TransferQueue
from chrono_ftp.ui import icons
from chrono_ftp.ui.updatewindows import Updates
from chrono_ftp.ui.afterqueue import Power
from chrono_ftp.ui.bridge import Bridge
from chrono_ftp.ui.localside import LocalSide
from chrono_ftp.ui.queueview import STOP_ALL_TEXT, QueuePanel, QueueView
from chrono_ftp.ui.queueview import HEIGHT as QUEUE_HEIGHT
from chrono_ftp.ui.remoteside import RemoteSide
from chrono_ftp.ui.session import MAY_NOT_KEEP_TEXT, may_keep
from chrono_ftp.ui.tabbar import ConnectionTabBar
from chrono_ftp.ui.toprow import TopRow
from chrono_ftp.ui.windowcommands import CommandsPart
from chrono_ftp.ui.windowkeeping import KeepingPart
from chrono_ftp.ui.windowbase import CENTRE_MARGIN, CHECK_MILLISECONDS, CLOCK_MILLISECONDS, EDIT_SETTLE_MILLISECONDS, EMPTY_TAB_BAR_LINES, GENERAL_ICON_SIZE, HIGHEST_LIMIT, LOCK_SIZE, QUEUE_LINGER_MILLISECONDS, SHELL_ACTIONS, START_HEIGHT, START_WIDTH, WINDOW_TITLE
from chrono_ftp.ui.windowedit import EditPart
from chrono_ftp.ui.windowfolders import FoldersPart
from chrono_ftp.ui.windowlayout import LayoutPart
from chrono_ftp.ui.windowlocal import LocalPart
from chrono_ftp.ui.windowlooks import LooksPart
from chrono_ftp.ui.windownavigation import NavigationPart
from chrono_ftp.ui.windowqueue import QueuePart, stoppable
from chrono_ftp.ui.windowproperties import NO_FILE_MANAGER_TEXT, PropertiesPart
from chrono_ftp.ui.windowprogram import ProgramPart
from chrono_ftp.ui.windowselection import SelectionPart
from chrono_ftp.ui.windowserver import ServerPart
from chrono_ftp.ui.windowsizes import SizesPart
from chrono_ftp.ui.windowsynchronize import SynchronizePart
from chrono_ftp.ui.windowpaste import PastePart
from chrono_ftp.ui.windowtabs import TabsPart
from chrono_ftp.ui.windowworkspaces import WorkspacesPart
from chrono_ftp.ui.windowtransfers import TransfersPart
from chrono_ftp.ui.plaintext import asked, box_text
from chrono_ftp.core.language import _, N_, Plural
from chrono_ftp.ui.scaling import scale_margins, scale_spacing, when_scaled

# --- Version ------------------------------------------------------------
__version__ = "mainwindow.py 1.0.77"

# --- Version history ----------------------------------------------------
# v1.0.77: All Tabs has a down-pointing triangle: it opens a list (D-125)
# v1.0.76: The window can be made narrower: the top row gives way instead of holding it wide (D-125)
# v1.0.75: Console, Keep Up to Date and Commands beside Terminal on the toolbar, and the command line under the sides (FO-02 to FO-06)
# v1.0.74: Find Files is there on every connection (FN-01)
# v1.0.67: F1 opens the About window of every Chrono program; the updates are looked for by themselves and from About, and a download stops
#          when Chrono FTP closes (D-116, D-117)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.61: Its sizes follow the UI scaling (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.54: A computer without the terminal, or without symbolic links, greys the action with a reason that says what will
#          really happen (FW-04, OR-22)
# v0.0.53: The terminal is greyed with its reason for a connection whose way in the SSH program of this computer cannot be told
#          (FK-03, FK-04, OR-7, OR-20)
# v0.0.52: The settings are loaded through load_at_start, which writes down the look a brand new installation starts with (D-105)
# v0.0.49: The lock in the status bar is drawn by name, and again after a change of look (FQ-04)
# v0.0.47: Add Bookmark on the server side is greyed with its reason on a tab opened from an address, which keeps nothing on this
#          computer (FJ-11, OR-20)
# v0.0.45: Block FI, tabs and workspaces: the workspaces part (windowworkspaces.py) and the paste part (windowpaste.py); the All Tabs
#          button next to New Tab; Ctrl+Tab, Ctrl+Shift+Tab and Alt+1 to Alt+9; a tab dragged to another place, the middle mouse
#          button closing a tab, and files dropped on a tab; closing lets go of the copies on their way between two servers
# v0.0.43: Block FF, synchronize (windowsynchronize.py): the Synchronize window with its choices and its checklist, Mark Differences
#          in both lists and Synchronize with another folder on this computer on the left (FF-12, FF-14)
# v0.0.42: Block FE, hashes and sizes (windowsizes.py): Shift+Space counts the folder sizes, greyed with its reason; closing stops the
#          counting and the calculations of Properties and Compare
# v0.0.41: Block FD, masks: the button next to the path of each side clears its filter
# v0.0.40: Block FG, selection and keys (windowselection.py); Shift+F6 moves on the server
# v0.0.39: Block FQ, looks: the file colours, the thumbnail view of each side and the toolbar menu (windowlooks.py); closing stops the
#          reading of thumbnails on this computer
# v0.0.38: Block FP: the program-wide part (windowprogram.py): a double-click on a file opens or transfers it as Settings say, the
#          automatic refresh, the Session Log, Server Information and Clean Up windows (FP-01 to FP-04)
# v0.0.37: Block FM: Properties (F9), New File (Shift+F4), Link (Alt+F6) on both sides, Open in File Manager (Ctrl+Alt+E) on the left,
#          Duplicate and Copy to (Shift+F5) on the right; what can't act is greyed with its reason as hover text (OR-20); whether
#          Properties of either side is being prepared
# v0.0.36: The title bar shows the version: Chrono FTP 0.0.36 (D-059)
# v0.0.35: F1 opens the About window (D-059)
# v0.0.34: Navigation (block FH): Sync Browsing and Location Profiles on the top bar; Ctrl+O, Ctrl+B, Ctrl+. and Ctrl+L on each side,
#          greyed where they can't act; closing keeps the last folders of the connections that remember them
# v0.0.27: A right-click on a tab opens its menu
# v0.0.24: The tab bar has its own height and stands centred in its row, so the tabs and New Tab share one centre line
# v0.0.22: The row of the tabs keeps the height of a tab while the tab bar is hidden
# v0.0.15: The connections window keeps its size and place (saved_sizes)
# v0.0.13: The queue's buttons, its choice when done, and the power of the computer (FC-02 to FC-04); a paused transfer is not finished;
#          the toolbar's Stop is Stop All, as the queue has its own Stop for the selected items; closing chosen as the step after the
#          queue asks nothing when nothing is left unsent; "1 transfer is not finished"; the mark of a step chosen for when the queue
#          is done; the speed limit of the status bar says it is shared by the running items (FC-01)
# v0.0.12: The queue asks the overwrite question through the bridge (FB-03); the question on closing shows names as written; what the
#          queue tells in passing (a broken-off append set back) shows in the status bar; no job's end is shown twice; the paths of unsent
#          copies are in the closing question's details
# v0.0.11: Split: each group of actions moved, unchanged, into a part module of its own; this file puts them together (D-041, OR-8); closing closes the bridge, so a late answer goes nowhere
# v0.0.8: One login window with user and password; no login goes out without a user name (D-040)
# v0.0.7: One top row; the queue under a separator, hidden when idle unless pinned, open after a failure
# v0.0.6: Drag and drop, right-click menus, keys, actions on the side with the focus, also on this computer; sizes remembered; leftovers tidied
# v0.0.5: Tabs, actions and transfers: a tab is a connection with its own local and remote folder (D-008, D-027)
# v0.0.3: Initial: the tab bar above both sides, local on the left, remote on the right (OR-1, D-008)

ALL_TABS_TEXT: str = N_("All Tabs")
ALL_TABS_TIP: str = N_("Every open tab; click one to go to it")
NO_TAB_OPEN_TEXT: str = N_("No tab is open.")
NEXT_TAB_KEY: str = "Ctrl+Tab"
PREVIOUS_TAB_KEY: str = "Ctrl+Shift+Tab"
TAB_KEYS: int = 9  # Alt+1 to Alt+9 go to the tab at that place in the row (FI-01)
LIMIT_TIP: str = N_("The highest speed of all transfers together: the running items share it. An item with a speed limit of its own keeps that one.")
UNFINISHED_TEXTS: Plural = Plural("{count} transfer is not finished.", "{count} transfers are not finished.")


NO_CONSOLE_TEXT: str = N_("The console needs a shell on the server, which this login has not.")
NOT_CONNECTED_TEXT: str = N_("Connect first.")
ALREADY_KEEPING_TEXT: str = N_("This tab already keeps its remote folder up to date: Stop is in the status bar.")
TERMINAL_NOT_THIS_WAY: str = N_("The terminal opens with the SSH program of this computer, which can't be told the way in this connection uses (its proxy, its jump host, the address it goes out from, or the host key it trusts). Open a terminal yourself, or clear those on the SSH pages of this connection.")


class MainWindow(CommandsPart, KeepingPart, LayoutPart, TabsPart, WorkspacesPart, FoldersPart, EditPart, QueuePart, LocalPart, ServerPart, SynchronizePart, PropertiesPart, TransfersPart, NavigationPart, ProgramPart, LooksPart, SelectionPart, SizesPart, PastePart):
    """The window: this computer on the left, the server on the right (OR-1), built from one part per group of actions (D-041)."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{_(WINDOW_TITLE)} {program_version()}")  # the version in the title bar (D-059)
        self.resize(START_WIDTH, START_HEIGHT)
        self.bridge = Bridge(self)
        self.sessions = []
        self.shown = None
        self.queue = TransferQueue(
            lambda job: self.bridge.deliver(lambda: self._job_changed(job)),
            ask=lambda job, conflict, reply: self.bridge.deliver(lambda: self._overwrite_question(job, conflict, reply)),  # a closed window answers nothing: close() stops the job
            told=lambda job, text: self.bridge.deliver(lambda: self.status.showMessage(f"{job.connection.name}: {text}")),
            removed=lambda job: self.bridge.deliver(lambda: self._job_removed(job)),
            finished=lambda used, failed, by_itself: self.bridge.deliver(lambda: self._queue_finished(used, failed, by_itself)),
        )
        self.power = Power()
        self.countdown = None
        self.closing_when_done = False
        self.connection_list = None
        self.saved_sizes = {}
        self.focused_side = LOCAL
        self.quiet_local = False
        self.bookmark_keys = []
        self.local_worker = None
        self.properties_waiting = False
        self.opening_workspace = False
        self.local_properties_waiting = False
        self.tab_bar = ConnectionTabBar()
        self.new_tab_button = QToolButton()
        self.new_tab_button.setIcon(icons.icon("tab-new"))
        self.new_tab_button.setText(_("New Tab"))
        self.new_tab_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.new_tab_button.setToolTip(_("Open a connection in a new tab"))
        self.all_tabs_button = QToolButton()
        self.all_tabs_button.setIcon(icons.icon_with_triangle("view-list-details"))
        when_scaled(self.all_tabs_button, lambda: self.all_tabs_button.setIconSize(icons.size_with_triangle(self.new_tab_button.iconSize())))
        self.all_tabs_button.setText(_(ALL_TABS_TEXT))
        self.all_tabs_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.all_tabs_button.setToolTip(_(ALL_TABS_TIP))
        self.general_bar = QToolBar()
        self.top_row = TopRow(self.tab_bar, (self.new_tab_button, self.all_tabs_button), self.general_bar)
        when_scaled(self.top_row, lambda: self.top_row.setMinimumHeight(self.fontMetrics().height() * EMPTY_TAB_BAR_LINES))  # the same height with or without tabs: nothing below jumps
        self.local_side = LocalSide()
        self.remote_side = RemoteSide()
        self.sides = QSplitter(Qt.Orientation.Horizontal)
        self.sides.setChildrenCollapsible(False)
        self.sides.addWidget(self.local_side)  # always left, never swapped (OR-1)
        self.sides.addWidget(self.remote_side)
        self.sides.setStretchFactor(0, 1)
        self.sides.setStretchFactor(1, 1)
        self.queue_view = QueueView()
        self.queue_panel = QueuePanel(self.queue_view)
        self.queue_height = QUEUE_HEIGHT
        self.failure_unseen = False  # a failed transfer keeps the queue open until the person closes it
        self.ends_shown = set()
        self.queue_closed = False  # closed by hand during these transfers: it stays closed until they end, unless one fails
        self.body = QSplitter(Qt.Orientation.Vertical)  # the separator above the queue
        self.body.setChildrenCollapsible(False)
        self.consoles = {}
        self.keepers = {}
        above_queue = QWidget()  # the two sides, and the command line under them (FO-03)
        above = QVBoxLayout(above_queue)
        above.setContentsMargins(0, 0, 0, 0)
        above.addWidget(self.sides, 1)
        above.addWidget(self._build_command_line())
        self.body.addWidget(above_queue)
        self.body.addWidget(self.queue_panel)
        self.body.setStretchFactor(0, 1)
        self.body.setStretchFactor(1, 0)
        self.queue_panel.hide()
        self.queue_linger = QTimer(self)
        self.queue_linger.setSingleShot(True)
        self.queue_linger.setInterval(QUEUE_LINGER_MILLISECONDS)
        self.queue_linger.timeout.connect(self._hide_idle_queue)
        self.queue_panel.pin.toggled.connect(self._pin_toggled)
        self._connect_queue_panel()
        centre = QWidget()
        layout = QVBoxLayout(centre)
        scale_margins(layout, CENTRE_MARGIN, CENTRE_MARGIN, CENTRE_MARGIN, 0)
        scale_spacing(layout, CENTRE_MARGIN)
        layout.addWidget(self.top_row)
        layout.addWidget(self.body, 1)
        self.setCentralWidget(centre)
        self.status = self.statusBar()
        self.actions_by_name = {}
        self.limit = QSpinBox()
        self._build_toolbar()
        self._build_keeping()
        self._build_navigation()
        self.new_tab_button.clicked.connect(self.show_connection_list)
        self.all_tabs_button.clicked.connect(self.show_tabs_menu)
        self.tab_bar.currentChanged.connect(self._tab_changed)
        self.tab_bar.tabCloseRequested.connect(self.close_tab)
        self.tab_bar.tabMoved.connect(self._tab_moved)  # dragged to another place in the row (FI-01)
        self.tab_bar.takes_files = self.tab_takes_files
        self.tab_bar.files_dropped.connect(self.files_dropped_on_tab)
        self.tab_bar.hovered_with_files.connect(self._hovered_with_files)
        self._build_tab_keys()
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.customContextMenuRequested.connect(self._show_tab_menu)
        self.local_side.folder_changed.connect(self._local_folder_changed)
        self.local_side.selection_changed.connect(self.update_actions)
        self.remote_side.folder_requested.connect(self.open_remote_folder)
        self.remote_side.children_requested.connect(self._load_tree_children)
        self.remote_side.selection_changed.connect(self.update_actions)
        self.local_side.file_list.dropped.connect(self._dropped_on_local)
        self.remote_side.file_list.dropped.connect(self._dropped_on_remote)
        self.local_side.file_list.customContextMenuRequested.connect(self._local_menu_wanted)
        self.remote_side.file_list.customContextMenuRequested.connect(self._remote_menu_wanted)
        self.local_side.filter_wanted.connect(lambda: self._ask_mask(self.local_side.file_list))
        self.remote_side.filter_wanted.connect(lambda: self._ask_mask(self.remote_side.file_list))
        self.local_side.filter_cleared.connect(lambda: self._set_filter(self.local_side.file_list, ""))
        self.remote_side.filter_cleared.connect(lambda: self._set_filter(self.remote_side.file_list, ""))
        self.remote_side.refresh_wanted.connect(self.refresh)
        self.edited = {}  # the files open in a program, by their copy on this computer
        self.fetching = set()  # the edits still on their way here: a second press opens no second copy
        self.edit_watcher = QFileSystemWatcher(self)
        self.edit_watcher.fileChanged.connect(self._edited_file_changed)
        self.edit_settle = QTimer(self)
        self.edit_settle.setSingleShot(True)
        self.edit_settle.setInterval(EDIT_SETTLE_MILLISECONDS)
        self.edit_settle.timeout.connect(self._send_edited_files)
        self.clock = QTimer(self)
        self.clock.setInterval(CLOCK_MILLISECONDS)
        self.clock.timeout.connect(self._show_connection_state)
        self.clock.timeout.connect(self._editors_ended)  # a program Chrono FTP started for an edit has ended (FN-02)
        self.clock.start()
        self.check_timer = QTimer(self)
        self.check_timer.setInterval(CHECK_MILLISECONDS)
        self.check_timer.timeout.connect(self.check_connections)
        self.check_timer.start()
        self._build_program()  # a double-click on a file, the automatic refresh and the windows of block FP
        self._build_looks()  # file colours, thumbnails and the toolbar menu (block FQ)
        self._build_selection()  # the selection, the keys and the menus of block FG
        self._build_sizes()  # the folder sizes and the calculations of Properties (block FE)
        self._build_synchronize()  # Mark Differences in both lists and the second folder on this computer (block FF)
        self._build_paste()  # Ctrl+C and Ctrl+V between tabs (block FI)
        self.settings = saved_settings.load_at_start()  # a brand new installation has the look it starts with written down, as far as the disk allows (D-105)
        self._apply_settings()
        self.resize(max(START_WIDTH, self.top_row.sizeHint().width() + 2 * CENTRE_MARGIN), START_HEIGHT)  # the first time, wide enough for the texts of the toolbar
        self._restore_sizes()
        self.update_actions()
        self.updates: Updates = Updates(self, lambda: self.settings)  # About, Check for update and the automatic check (D-117)
        self.updates.start()

    def _build_tab_keys(self) -> None:
        """Ctrl+Tab, Ctrl+Shift+Tab and Alt+1 to Alt+9: they act on the window, so they work wherever the keyboard is (FI-01)."""
        for key, handler in ((NEXT_TAB_KEY, lambda: self.go_to_next_tab(1)), (PREVIOUS_TAB_KEY, lambda: self.go_to_next_tab(-1))):
            action = QAction(self)
            action.setShortcut(QKeySequence(key))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.triggered.connect(handler)
            self.addAction(action)
        for number in range(1, TAB_KEYS + 1):
            action = QAction(self)
            action.setShortcut(QKeySequence(f"Alt+{number}"))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.triggered.connect(lambda _checked=False, number=number: self.go_to_tab_number(number))
            self.addAction(action)

    def show_about(self) -> None:
        self.updates.about()

    def _button(self, bar: QToolBar, name: str, text: str, icon_name: str, key: str, handler: Callable[[], None], view: QWidget | None) -> None:
        action = QAction(icons.icon(icon_name), text, self)
        if key and view is not None:
            action.setShortcut(QKeySequence(key))
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)  # a key acts on the list that has the focus
            view.addAction(action)
        action.triggered.connect(handler)
        bar.addAction(action)
        self.actions_by_name[name] = action

    def _build_toolbar(self) -> None:
        local, remote = self.local_side, self.remote_side
        for name, text, icon_name, key, handler in (
            ("upload", _("Upload"), "cloud-upload", "Ctrl+U", self.upload),
            ("local_edit", _("Edit"), "document-edit", "F4", self._edit_local),
            ("local_delete", _("Delete"), "edit-delete", "Del", self._delete_local),
            ("local_rename", _("Rename"), "edit-rename", "F2", self._rename_local),
            ("local_new", _("New Folder"), "folder-new", "F7", self.new_local_folder),
            ("local_new_file", _("New File"), "document-new", "Shift+F4", self.new_local_file),
            ("local_link", _("Link…"), "edit-link", "Alt+F6", self.local_link),
            ("local_properties", _("Properties"), "document-properties", "F9", self.local_properties),
            ("local_explore", _("Open in File Manager"), "folder-open", "Ctrl+Alt+E", self.open_in_file_manager),
        ):
            self._button(local.actions_bar, name, text, icon_name, key, handler, local.file_list)
        for name, text, icon_name, key, handler in (
            ("download", _("Download"), "cloud-download", "Ctrl+D", self.download),
            ("edit", _("Edit"), "document-edit", "F4", self.edit),
            ("delete", _("Delete"), "edit-delete", "Del", self.delete),
            ("rename", _("Rename"), "edit-rename", "F2", self.rename),
            ("move", _("Move"), "edit-cut", "Shift+F6", self.move_on_server),
            ("duplicate", _("Duplicate…"), "edit-copy", "", self.duplicate),
            ("copy_to", _("Copy To…"), "edit-copy", "Shift+F5", self.copy_to),
            ("properties", _("Properties"), "document-properties", "F9", self.remote_properties),
            ("new_folder", _("New Folder"), "folder-new", "F7", self.new_remote_folder),
            ("new_file", _("New File"), "document-new", "Shift+F4", self.new_remote_file),
            ("link", _("Link…"), "edit-link", "Alt+F6", self.remote_link),
        ):
            self._button(remote.actions_bar, name, text, icon_name, key, handler, remote.file_list)
        bar = self.general_bar
        bar.setMovable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setIconSize(QSize(GENERAL_ICON_SIZE, GENERAL_ICON_SIZE))
        for name, text, icon_name, key, handler in (
            ("sync_browsing", _("Sync Browsing"), "edit-link", "", self.toggle_sync_browsing),
            ("profiles", _("Location Profiles"), "view-split-left-right", "", self.show_profiles),
            ("compare", _("Synchronize"), "folder-sync", "", self.compare),
            ("search", _("Find Files"), "edit-find", "", self.search),
            ("terminal", _("Terminal"), "utilities-terminal", "", self.open_terminal),
            ("console", _("Console"), "view-list-text", "", self.open_console),
            ("keep", _("Keep Up to Date"), "view-refresh", "", self.keep_up_to_date),
            ("commands", _("Commands"), "dialog-scripts", "", self.show_commands_menu),
            ("reconnect", _("Reconnect"), "network-connect", "", self.reconnect),
            ("queue", _("Queue"), "view-task", "", self.toggle_queue),
            ("stop_all", _("Stop All"), "process-stop", "", self.stop_transfers),
            ("settings", _("Settings"), "configure", "", self.open_settings),
        ):
            self._button(bar, name, text, icon_name, key, handler, None)
        self.actions_by_name["stop_all"].setToolTip(_(STOP_ALL_TEXT))
        about = QAction(_("About Chrono FTP"), self)
        about.setShortcut(QKeySequence("F1"))
        about.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self.addAction(about)
        about.triggered.connect(self.show_about)
        self.about_action: QAction = about  # always usable, so not among the actions that are greyed by the connection
        refresh = QAction(icons.icon("view-refresh"), _("Refresh"), self)
        refresh.setShortcut(QKeySequence("F5"))
        refresh.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        remote.addAction(refresh)
        refresh.triggered.connect(self.refresh)
        self.actions_by_name["refresh"] = refresh
        local_refresh = QAction(_("Refresh"), self)
        local_refresh.setShortcut(QKeySequence("F5"))
        local_refresh.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        local.addAction(local_refresh)
        local_refresh.triggered.connect(local.refresh)
        speed = QLabel(_("Speed limit"))
        self.limit.setRange(0, HIGHEST_LIMIT)
        self.limit.setSpecialValueText(_("None"))
        self.limit.setSuffix(" KB/s")
        self.limit.setToolTip(_(LIMIT_TIP))
        speed.setToolTip(_(LIMIT_TIP))
        self.limit.valueChanged.connect(self._limit_changed)
        self.protocol_label = QLabel()
        self.lock_label = QLabel()
        self.draw_the_lock()  # and again whenever the look changes (FQ-04)
        self.lock_label.setToolTip(_("This connection is encrypted"))
        self.lock_label.hide()
        self.time_label = QLabel()
        self.when_done_label = QLabel()  # while a step is chosen for when the queue is done, also when the queue is hidden
        self.when_done_label.hide()
        for widget in (self.when_done_label, speed, self.limit, self.protocol_label, self.lock_label, self.time_label):
            self.status.addPermanentWidget(widget)

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        running = [job for job in self.queue.jobs if job.state in (*LINE, State.RUNNING)]
        lines = (UNFINISHED_TEXTS.of(len(running)).format(count=len(running))) + "\n\n" if running else ""
        if self.edited:
            lines += self._edits_text(list(self.edited))
        if lines and self.closing_when_done and not running and not any(edited.pending for edited in self.edited.values()):
            lines = ""  # chosen as the step when the queue is done, and nothing is left unsent: no question
        if lines and not asked(self, _(WINDOW_TITLE), lines + _("Close Chrono FTP?"), self._unsent_paths(list(self.edited))):
            event.ignore()
            return
        self.bridge.close()  # from here on nothing happens in this window: what its threads still answer goes nowhere
        self.updates.close()  # a download under way stops at once
        if self.local_worker is not None:
            self.local_worker.stop()
        if self.thumbnail_worker is not None:
            self.thumbnail_worker.stop()
        self._end_size_threads()
        self._save_sizes()
        if self.countdown is not None:
            self.countdown.reject()
        self.queue.close()
        self._forget_edits(list(self.edited))
        self._forget_relays()  # the copies on their way from one server to another (FI-03)
        for session in self.sessions:
            self._remember_folders(session)
            self._let_go_of(session)
        super().closeEvent(event)

    @override
    def update_actions(self) -> None:
        session = self.current()
        alive = session is not None and session.alive
        capabilities = session.capabilities if session is not None else Capabilities()
        selected = bool(self.remote_side.selected_entries())
        one = len(self.remote_side.selected_entries()) == 1
        local_chosen = len(self.local_side.selected_entries())
        chosen = self.remote_side.selected_entries()
        on_ftp = session is not None and session.connection.protocol == FTP
        why_no_copy = commands.why_no_copy(capabilities, chosen, on_ftp) if alive else ""
        why_no_link = commands.why_no_link(capabilities, on_ftp) if alive else ""
        file_manager = localfiles.file_manager_available()
        # A link that is selected on this computer is led elsewhere by making a new symbolic link beside it, so a computer that makes
        # none cannot change one either: the action is greyed with its reason, never failed after the click (OR-7, OR-20).
        local_link_chosen = self.local_side.selected_entries()
        local_link_edited = len(local_link_chosen) == 1 and local_link_chosen[0].is_link
        no_local_link = localfiles.no_link_change_text() if local_link_edited and not localfiles.symbolic_links_available() else ""
        may_be_kept = may_keep(session)  # a tab opened from an address keeps nothing on this computer, so a bookmark of it is refused (FJ-11)
        own_login = session is not None and session.connection.protocol == SFTP and sshoptions.needs_its_own_login(session.connection.ssh)
        reasons = {
            "terminal": _(TERMINAL_NOT_THIS_WAY) if own_login and alive and capabilities.shell and terminal_available() else "" if terminal_available() else _(NO_TERMINAL_TEXT),
            "console": "" if alive and capabilities.shell else _(NO_CONSOLE_TEXT) if alive else _(NOT_CONNECTED_TEXT),
            "keep": _(ALREADY_KEEPING_TEXT) if session is not None and session in self.keepers else "" if alive else _(NOT_CONNECTED_TEXT),
            "duplicate": why_no_copy,
            "copy_to": why_no_copy,
            "link": why_no_link,
            "local_explore": "" if file_manager else _(NO_FILE_MANAGER_TEXT),
            "local_link": no_local_link,
            "remote_bookmark": "" if may_be_kept else _(MAY_NOT_KEEP_TEXT),
        }
        enabled = {
            "upload": alive and bool(self.local_side.selected_paths()) and session is not None and bool(session.remote_folder),
            "download": alive and selected,
            "new_folder": alive,
            "new_file": alive,
            "link": alive and not why_no_link and len(chosen) <= 1,
            "properties": alive and selected,
            "duplicate": alive and one and not why_no_copy,
            "copy_to": alive and selected and not why_no_copy,
            "local_new_file": True,
            "local_link": local_chosen <= 1 and not no_local_link,
            "local_properties": local_chosen > 0,
            "local_explore": file_manager,
            "rename": alive and one,
            "edit": alive and one and not self.remote_side.selected_entries()[0].is_folder,
            "local_new": True,
            "local_rename": local_chosen == 1,
            "local_delete": local_chosen > 0,
            "local_edit": local_chosen == 1 and not self.local_side.selected_entries()[0].is_folder,
            "queue": True,
            "compare": alive and session is not None and bool(session.remote_folder),
            "move": alive and selected,
            "delete": alive and selected,
            "search": alive,  # with find on the server, or by walking the listings (FN-01)
            "terminal": alive and capabilities.shell and terminal_available() and not own_login,
            "console": alive and capabilities.shell,  # FO-02
            "keep": alive and session is not None and session not in self.keepers and bool(self.local_side.folder) and bool(self.remote_side.folder),  # FO-06
            "commands": True,  # each command is greyed in its menu with its own reason (FO-04)
            "refresh": alive,
            "reconnect": session is not None and not session.alive and not session.connecting,
            "settings": True,
            "stop_all": any(stoppable(job) for job in self.queue.jobs),
            "sync_browsing": alive,
            "profiles": alive,
            "local_open": True,
            "local_bookmark": True,
            "local_other_side": alive,
            "local_type": True,
            "remote_open": alive and bool(self.remote_side.folder),
            "remote_bookmark": alive and bool(self.remote_side.folder) and may_be_kept,
            "remote_other_side": alive and bool(self.remote_side.folder),
            "remote_type": alive and bool(self.remote_side.folder),
        }
        for name, action in self.actions_by_name.items():
            action.setEnabled(enabled[name])
            action.setVisible(not (on_ftp and name in SHELL_ACTIONS))  # D-027
            if name in reasons:
                action.setToolTip(reasons[name] if reasons[name] and not enabled[name] else action.text().removesuffix("…"))  # greyed with its reason (OR-20)
        self.all_tabs_button.setEnabled(bool(self.sessions))  # greyed with its reason, never hidden (OR-20)
        self.all_tabs_button.setToolTip(_(ALL_TABS_TIP) if self.sessions else _(NO_TAB_OPEN_TEXT))
        self._update_command_line()
        self._update_keeping()
        self.update_queue_actions()
        self._update_selection_actions()
        self._update_paste_actions()
        self._update_size_actions()
        self._update_synchronize_actions()
