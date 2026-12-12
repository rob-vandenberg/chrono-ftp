from collections.abc import Callable
from dataclasses import fields, replace

from PySide6.QtCore import QLocale, Qt, QTimer
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QRadioButton, QSlider, QSpinBox, QStackedWidget, QVBoxLayout, QWidget

from chrono_ftp.config.settings import DAILY, MONTHLY, MOST_RECONNECT_LIMIT_SECONDS, MOST_RECONNECT_SECONDS, NEVER, WEEKLY
from chrono_ftp.config.settings import COMPACT, LARGEST_SCALE, NORMAL_ROWS, ROOMY, SCALE_STEP, SMALLEST_SCALE, STANDARD_SCALE
from chrono_ftp.config.settings import BYTES, CLASSIC_KEYS, FILE_MANAGER_KEYS, KILOBYTES, SHORT, TITLE_FULL, TITLE_NONE, TITLE_SHORT
from chrono_ftp.config.settings import DOUBLE_CLICKS, FEWEST_AT_ONCE, FEWEST_REFRESH_SECONDS, FEWEST_THUMBNAIL_MEGABYTES, MOST_AT_ONCE, MOST_KEEP_DONE_SECONDS, MOST_REFRESH_SECONDS, MOST_THUMBNAIL_MEGABYTES, OPEN, TRANSFER, TREE_ABOVE, TREE_HIDDEN, TREE_LEFT, Settings
from chrono_ftp.connections.base import shown_name
from chrono_ftp.connections.sessionlog import log_folder
from chrono_ftp.core.colours import DARK, FOLLOW_DESKTOP, LIGHT
from chrono_ftp.core.masks import LONGEST_MASK
from chrono_ftp.core.logrules import DEBUG, DETAILED, LEAST_SIZE_MEGABYTES, MOST_KEPT, MOST_SIZE_MEGABYTES, NORMAL, OFF
from chrono_ftp.ui.colourrules import ColourRulesEditor
from chrono_ftp.ui.commandsettings import CommandsEditor
from chrono_ftp.ui.editorsettings import EditorsEditor
from chrono_ftp.ui.queueview import AT_ONCE_TEXT, AT_ONCE_TIP
from chrono_ftp.ui.presetseditor import PresetsEditor
from chrono_ftp.ui.transferoptionsform import TransferOptionsForm
from chrono_ftp.core import language
from chrono_ftp.core.language import _, N_, translated
from chrono_ftp.ui.scaling import scaled, valid_scale, when_scaled

# --- Version ------------------------------------------------------------
__version__ = "settingsdialog.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: The page Commands, after Editors: the custom commands (FO-04)
# v1.0.74: Editors: the editors per file type, each a mask and a program (FN-03)
# v1.0.72: Connections: how a lost connection logs in again, during a transfer and when idle, and for how long (FL-04)
# v1.0.67: General: Check for updates, daily, weekly, monthly or never (D-117)
# v0.0.66: The pages need no mark for the language switch any more: they note their texts from _ themselves (D-115)
# v0.0.65: A language picked shows at once, this window included, and Cancel puts the one before back; the note about the next start is
#          gone (D-115)
# v0.0.63: Every setting takes effect the moment it is changed, and anything but OK puts the settings back as the window found them
# v0.0.61: General starts with Language, Theme, UI scaling and Row height; the theme, the scaling and the row height show at once and
#          Cancel puts them back; the list of pages keeps its width, a wider window gives the room to the page (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.50: OK keeps every setting this window does not show: it changes the settings it was given instead of building new ones, so the
#          checksum algorithm, the Synchronize choices, the counted folder pairs, the order of the tabs, the open folders of the
#          connection list and the connection New starts from are no longer lost, and neither is any setting added later
# v0.0.49: The Look choice on the General page: the same as the desktop, dark or light (FQ-04)
# v0.0.41: Masks (block FD): the Transfers page has the file mask, text and names tabs (FD-01 to FD-03); a Presets page with the named
#          sets of transfer settings and their rules (FD-04); the history of masks stays as it is
# v0.0.40: Selection and keys (block FG): the key set and the path in the title bar on the General page; the two-pane selection mode,
#          the size format, natural sort and moving by a right-button drag on the Panels page
# v0.0.39: Looks (block FQ): a Colours page with the rules of file colours (FQ-01); the largest file and the names that get a thumbnail
#          on the Panels page (FQ-02); the toolbar choices, made on the toolbars themselves, stay as they are (FQ-03)
# v0.0.38: Preferences (FP-01): pages on the left (General, Panels, Transfers, Queue, Confirmations, Log), each choice on its page with
#          the values it had; the confirmations, the double-click, the automatic refresh and the columns per tab; the session log's
#          level, size and kept logs (FP-02); Clean Up Stored Data on the General page (FP-04); the last connection stays as it was
# v0.0.13: Queue: how long a finished item stays, what an error does, and whether items start by themselves (FC-02, FC-03); how many
#          transfers run at once (FC-01), named and explained as in the queue's title bar
# v0.0.12: Transfers: the options every transfer starts with, and the switch that brings the transfer window back (FB-01, FB-09)
# v0.0.6: Hidden files shown or not
# v0.0.5: Initial: where the folder tree is (the owner)

WINDOW_TITLE: str = N_("Settings")
PAGES: tuple[str, ...] = (N_("General"), N_("Panels"), N_("Colours"), N_("Transfers"), N_("Presets"), N_("Queue"), N_("Connections"), N_("Editors"), N_("Commands"), N_("Confirmations"), N_("Log"))
NEVER_TEXT: str = N_("Never")
WITHOUT_END_TEXT: str = N_("Without end")
RECONNECT_TRANSFER_TEXT: str = N_("Reconnect during a transfer after")
RECONNECT_IDLE_TEXT: str = N_("Reconnect an idle connection after")
RECONNECT_LIMIT_TEXT: str = N_("Keep trying for")
RECONNECT_TRANSFER_TIP: str = N_("A connection lost during a transfer logs in again after this long, and the transfer goes on from what arrived.")
RECONNECT_IDLE_TIP: str = N_("A connection found lost while nothing runs on it logs in again by itself after this long.")
RECONNECT_LIMIT_TIP: str = N_("How long Chrono FTP keeps trying to log in again before it gives up.")
TREE_LABELS: dict[str, str] = {TREE_LEFT: N_("To the left of the file list"), TREE_ABOVE: N_("Above the file list"), TREE_HIDDEN: N_("Hidden")}
GO_ON_TEXT: str = N_("Go on with the next item")
PAUSE_TEXT: str = N_("Pause the queue")
START_TEXT: str = N_("Start items by themselves")
START_TIP: str = N_("When this is off, a new item waits in the queue, paused, until you start it with Resume")
KEEP_TIP: str = N_("A finished item stays in the queue this long, so you can see it went well. Stopped and failed items stay until you retry, delete or clear them.")
ERROR_TIP: str = N_("What the queue does when an item can't be transferred. Paused items go on with Resume All.")
DOUBLE_CLICK_LABELS: dict[str, str] = {OPEN: N_("Opens it (on the server through Edit)"), TRANSFER: N_("Copies it to the other side")}
REFRESH_OFF_TEXT: str = N_("Never by itself")
REFRESH_TIP: str = N_("The server's folder on the right is read again this often while the tab is shown. Each time asks the server a little work.")
COLUMNS_TIP: str = N_("On: each tab keeps its own sort order and column widths. The folders are kept per tab always.")
CLOSE_TAB_TEXT: str = N_("Ask before closing a tab whose transfers are not finished")
DELETE_TEXT: str = N_("Ask before deleting")
DELETE_TIP: str = N_("On this computer files go to the Trash; on a server they are gone for good, unless the connection has a recycle folder on its page Server.")
DROP_TEXT: str = N_("Ask before a dragged file is transferred")
DROP_TIP: str = N_("The transfer window shows first, or a short question where that window is switched off on the Transfers page.")
LOG_LEVEL_LABELS: dict[int, str] = {OFF: N_("Off"), NORMAL: N_("Normal: each request and answer"), DETAILED: N_("Detailed: also every line of each answer"), DEBUG: N_("Debug: also the connection itself")}
LOG_TIP: str = N_("A log per connection of what Chrono FTP asks the server and what it answers. Passwords and keys are never written.")
CLEAN_UP_TEXT: str = N_("Clean Up Stored Data…")
CLEAN_UP_TIP: str = N_("See what Chrono FTP keeps on this computer, and remove what you choose")
THUMBNAIL_SIZE_TIP: str = N_("A larger file gets no thumbnail, so a picture is never a long wait. Thumbnails are kept in memory only.")
KEY_SET_LABELS: dict[str, str] = {CLASSIC_KEYS: N_("Classic two-pane keys"), FILE_MANAGER_KEYS: N_("File manager keys")}
KEY_SET_TIP: str = N_("Classic two-pane keys: Alt+F7 finds files and Ctrl+F4 sorts by extension. File manager keys: Ctrl+F finds files. The other keys are the same in both.")
TITLE_LABELS: dict[str, str] = {TITLE_SHORT: N_("The last folder of the server"), TITLE_FULL: N_("The whole path on the server"), TITLE_NONE: N_("No path")}
TITLE_TIP: str = N_("What the title bar shows after the name and version of Chrono FTP")
SIZE_LABELS: dict[str, str] = {SHORT: N_("Short: 1.2 MB"), KILOBYTES: N_("Kilobytes: 1,206 KB"), BYTES: N_("Bytes: 1,234,567")}
TWO_PANE_TEXT: str = N_("Two-pane selection: a click or an arrow key moves without selecting")
TWO_PANE_TIP: str = N_("Insert or Space marks the file under the cursor, Ctrl+click marks too. An action works on the marked files, or on the file under the cursor when nothing is marked.")
NATURAL_TEXT: str = N_("Natural order of names: file2 before file10")
NATURAL_TIP: str = N_("Folders always come first, ordered by their names.")
DRAG_MOVE_TEXT: str = N_("Offer Move Here after dragging with the right mouse button")
DRAG_MOVE_TIP: str = N_("Dragging with the right mouse button ends with a small menu: Copy Here, Move Here or Cancel. Dragging with the left button is not changed.")
THUMBNAIL_MASK_TIP: str = N_("The names that get a thumbnail in the Thumbnails view; other files keep their normal icon. Empty: no thumbnails.")
LOOK_LABELS: dict[str, str] = {DARK: N_("Dark"), LIGHT: N_("Light"), FOLLOW_DESKTOP: N_("Follow the system")}
LOOK_TIP: str = N_("The colours of the window. Follow the system: Chrono FTP turns light or dark along with your desktop, while it is open; where your desktop says nothing about it, Chrono FTP stays dark. The colours you gave a connection, and the colours of your file rules, stay as you chose them.")
LANGUAGE_TIP: str = N_("The language of every text of Chrono FTP")
SCALE_TEXT: str = N_("{percent} %")
SCALE_TIP: str = N_("How large Chrono FTP draws everything: text, icons, buttons and the room around them. 100 % is the size your desktop uses.")
SCALE_MARKS_EVERY: int = 25
SCALE_PAGE_STEP: int = 25
ROW_HEIGHT_LABELS: dict[str, str] = {COMPACT: N_("Compact"), NORMAL_ROWS: N_("Normal"), ROOMY: N_("Roomy")}
UPDATE_CHECK_LABELS: dict[str, str] = {DAILY: N_("Daily"), WEEKLY: N_("Weekly"), MONTHLY: N_("Monthly"), NEVER: N_("Never")}
UPDATE_CHECK_TIP: str = N_("How often Chrono FTP looks on GitHub for a newer version by itself. Check for update in the About window always looks.")
ROW_HEIGHT_TIP: str = N_("The room of each row in every list and tree: the files, the folders, the connections and the queue.")
DEFAULT_LANGUAGE_NAME: str = "US English"  # a language is named as it calls itself, so this name is never translated
PAGE_LIST_ROOM: int = 16  # pixels at 100 % beside the longest page name in the list of pages


def language_name(code: str) -> str:
    """A language as it calls itself, with its country where the code names one: Nederlands, português (Brasil)."""
    if code == language.DEFAULT_LANGUAGE:
        return DEFAULT_LANGUAGE_NAME
    locale = QLocale(code)
    if locale.language() == QLocale.Language.C:
        return code
    name = locale.nativeLanguageName() or QLocale.languageToString(locale.language())
    name = name[:1].upper() + name[1:]
    if "_" in code:
        country = locale.nativeTerritoryName()
        if country:
            name = f"{name} ({country})"
    return name


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None, clean_up: Callable[[], bool] | None = None,
                 try_out: Callable[["SettingsDialog"], None] | None = None) -> None:
        """clean_up: opens the Clean Up window; True when it removed the settings, which closes this window without keeping anything.
        try_out: puts what this window shows in use at once, at every change, so every setting is seen while it is chosen; the caller
        puts the kept ones back (kept()) when this window is not closed with OK."""
        super().__init__(parent)
        self.try_out_callback: Callable[[SettingsDialog], None] | None = try_out
        self.settings_removed: bool = False  # Clean Up removed the settings: the standard ones are in use, nothing is put back
        self.setWindowTitle(_(WINDOW_TITLE))
        self.given: Settings = settings  # the settings as they were: chosen() changes only what this window shows, so nothing else is lost
        self.clean_up_callback: Callable[[], bool] | None = clean_up
        self.pages = QStackedWidget()
        self.page_list = QListWidget()
        self.page_list.addItems([_(page) for page in PAGES])
        when_scaled(self.page_list, self._fit_page_list)  # its width stays: a wider window gives the room to the page
        self.page_list.currentRowChanged.connect(self.pages.setCurrentIndex)

        # General
        self.language = QComboBox()
        for code in language.available():
            self.language.addItem(language_name(code), code)
        if self.language.findData(settings.language) < 0:
            self.language.addItem(language_name(settings.language), settings.language)  # chosen, though its file is gone: kept as it is
        self.language.setCurrentIndex(self.language.findData(settings.language))
        self.language.setToolTip(_(LANGUAGE_TIP))
        self.language.currentIndexChanged.connect(self._language_chosen)
        self.looks = QButtonGroup(self)
        look_column = QVBoxLayout()
        look_column.setContentsMargins(0, 0, 0, 0)
        self.look_buttons: dict[str, QRadioButton] = {}
        for look, label in translated(LOOK_LABELS).items():
            button = QRadioButton(label)
            button.setToolTip(_(LOOK_TIP))
            self.looks.addButton(button)
            self.look_buttons[look] = button
            look_column.addWidget(button)
        self.look_buttons.get(settings.look, self.look_buttons[FOLLOW_DESKTOP]).setChecked(True)
        self.scale = QSlider(Qt.Orientation.Horizontal)
        self.scale.setRange(SMALLEST_SCALE, LARGEST_SCALE)
        self.scale.setSingleStep(SCALE_STEP)
        self.scale.setPageStep(SCALE_PAGE_STEP)
        self.scale.setTickInterval(SCALE_MARKS_EVERY)
        self.scale.setTickPosition(QSlider.TickPosition.TicksAbove)
        self.scale.setToolTip(_(SCALE_TIP))
        self.scale.setValue(valid_scale(settings.ui_scale))
        self.scale_text = QLabel()
        self.scale_text.setMinimumWidth(self.scale_text.fontMetrics().horizontalAdvance(_(SCALE_TEXT).format(percent=LARGEST_SCALE)))
        self.scale.valueChanged.connect(self._scale_moved)
        self.scale.sliderReleased.connect(self._try_out)  # while it is dragged nothing grows: the slider would move from under the pointer
        scale_row = QHBoxLayout()
        scale_row.setContentsMargins(0, 0, 0, 0)
        scale_row.addWidget(self.scale, 1)
        scale_row.addWidget(self.scale_text)
        self.scale_text.setText(_(SCALE_TEXT).format(percent=self.scale.value()))
        self.row_height = QComboBox()
        for rows, label in translated(ROW_HEIGHT_LABELS).items():
            self.row_height.addItem(label, rows)
        self.row_height.setCurrentIndex(max(0, self.row_height.findData(settings.row_height)))
        self.row_height.setToolTip(_(ROW_HEIGHT_TIP))
        self.update_check = QComboBox()
        for how_often, label in translated(UPDATE_CHECK_LABELS).items():
            self.update_check.addItem(label, how_often)
        self.update_check.setCurrentIndex(max(0, self.update_check.findData(settings.update_check)))
        self.update_check.setToolTip(_(UPDATE_CHECK_TIP))
        self.tree_place = QComboBox()
        for place, label in translated(TREE_LABELS).items():
            self.tree_place.addItem(label, place)
        self.tree_place.setCurrentIndex(self.tree_place.findData(settings.tree_place))
        self.clean_up_button = QPushButton(_(CLEAN_UP_TEXT))
        self.clean_up_button.setToolTip(_(CLEAN_UP_TIP))
        self.clean_up_button.setEnabled(clean_up is not None)
        self.clean_up_button.clicked.connect(self._clean_up)
        self.key_set = QComboBox()
        for key_set, label in translated(KEY_SET_LABELS).items():
            self.key_set.addItem(label, key_set)
        self.key_set.setCurrentIndex(self.key_set.findData(settings.key_set))
        self.key_set.setToolTip(_(KEY_SET_TIP))
        self.title_path = QComboBox()
        for place, label in translated(TITLE_LABELS).items():
            self.title_path.addItem(label, place)
        self.title_path.setCurrentIndex(self.title_path.findData(settings.title_path))
        self.title_path.setToolTip(_(TITLE_TIP))
        general = QFormLayout()
        general.addRow(_("Language"), self.language)
        general.addRow(_("Theme"), look_column)
        general.addRow(_("UI scaling"), scale_row)
        general.addRow(_("Row height"), self.row_height)
        general.addRow(_("Check for updates"), self.update_check)
        general.addRow(_("Folder tree"), self.tree_place)
        general.addRow(_("Keys"), self.key_set)
        general.addRow(_("Title bar"), self.title_path)
        general.addRow(_("Stored data"), self.clean_up_button)

        # Panels
        self.show_hidden = QCheckBox(_("Show hidden files"))
        self.show_hidden.setChecked(settings.show_hidden)
        self.double_click = QComboBox()
        for choice in DOUBLE_CLICKS:
            self.double_click.addItem(_(DOUBLE_CLICK_LABELS[choice]), choice)
        self.double_click.setCurrentIndex(self.double_click.findData(settings.double_click))
        self.refresh = QSpinBox()
        self.refresh.setRange(FEWEST_REFRESH_SECONDS - 1, MOST_REFRESH_SECONDS)  # the lowest step is "never"
        self.refresh.setSpecialValueText(_(REFRESH_OFF_TEXT))
        self.refresh.setSuffix(" s")
        self.refresh.setValue(settings.refresh_seconds or FEWEST_REFRESH_SECONDS - 1)
        self.refresh.setToolTip(_(REFRESH_TIP))
        self.columns_per_tab = QCheckBox(_("Each tab keeps its own sort order and columns"))
        self.columns_per_tab.setChecked(settings.columns_per_tab)
        self.columns_per_tab.setToolTip(_(COLUMNS_TIP))
        self.thumbnail_size = QSpinBox()
        self.thumbnail_size.setRange(FEWEST_THUMBNAIL_MEGABYTES, MOST_THUMBNAIL_MEGABYTES)
        self.thumbnail_size.setSuffix(" MB")
        self.thumbnail_size.setValue(settings.thumbnail_megabytes)
        self.thumbnail_size.setToolTip(_(THUMBNAIL_SIZE_TIP))
        self.thumbnail_mask = QLineEdit(settings.thumbnail_mask)
        self.thumbnail_mask.setMaxLength(LONGEST_MASK)
        self.thumbnail_mask.setToolTip(_(THUMBNAIL_MASK_TIP))
        self.two_pane = QCheckBox(_(TWO_PANE_TEXT))
        self.two_pane.setChecked(settings.two_pane_selection)
        self.two_pane.setToolTip(_(TWO_PANE_TIP))
        self.size_format = QComboBox()
        for style, label in translated(SIZE_LABELS).items():
            self.size_format.addItem(label, style)
        self.size_format.setCurrentIndex(self.size_format.findData(settings.size_format))
        self.natural_sort = QCheckBox(_(NATURAL_TEXT))
        self.natural_sort.setChecked(settings.natural_sort)
        self.natural_sort.setToolTip(_(NATURAL_TIP))
        self.drag_move = QCheckBox(_(DRAG_MOVE_TEXT))
        self.drag_move.setChecked(settings.drag_move)
        self.drag_move.setToolTip(_(DRAG_MOVE_TIP))
        panels = QFormLayout()
        panels.addRow("", self.show_hidden)
        panels.addRow("", self.two_pane)
        panels.addRow(_("Sizes"), self.size_format)
        panels.addRow("", self.natural_sort)
        panels.addRow("", self.drag_move)
        panels.addRow(_("A double-click on a file"), self.double_click)
        panels.addRow(_("Refresh the server's folder"), self.refresh)
        panels.addRow("", self.columns_per_tab)
        panels.addRow(_("Thumbnails of files up to"), self.thumbnail_size)
        panels.addRow(_("Thumbnails of the names"), self.thumbnail_mask)

        # Colours
        self.file_colours = ColourRulesEditor(settings.file_colours)
        colour_page = QVBoxLayout()
        colour_page.addWidget(self.file_colours)

        # Editors
        self.editors = EditorsEditor(settings.editors)
        editors = QVBoxLayout()
        editors.addWidget(self.editors)

        # Commands (FO-04)
        self.commands = CommandsEditor(settings.commands)
        commands = QVBoxLayout()
        commands.addWidget(self.commands)

        # Transfers
        self.transfer_options = TransferOptionsForm(history=settings.mask_history)
        self.transfer_options.set_options(settings.transfer_options)  # the defaults hold for every connection: nothing is greyed here
        self.show_transfer_window = QCheckBox(_("Show the transfer window before each upload and download"))
        self.show_transfer_window.setToolTip(_("It shows the target folder and the settings of a transfer before it starts"))
        self.show_transfer_window.setChecked(settings.show_transfer_window)
        transfers = QVBoxLayout()
        transfers.addWidget(self.show_transfer_window)
        transfers.addWidget(self.transfer_options)

        # Presets
        self.presets = PresetsEditor(settings.presets, self.transfer_options.chosen, settings.mask_history)
        presets = QVBoxLayout()
        presets.addWidget(self.presets)

        # Queue
        self.keep_done = QSpinBox()
        self.keep_done.setRange(0, MOST_KEEP_DONE_SECONDS)
        self.keep_done.setSuffix(" s")
        self.keep_done.setValue(settings.keep_done_seconds)
        self.keep_done.setToolTip(_(KEEP_TIP))
        self.on_error = QComboBox()
        self.on_error.addItem(_(GO_ON_TEXT), False)
        self.on_error.addItem(_(PAUSE_TEXT), True)
        self.on_error.setCurrentIndex(1 if settings.pause_on_error else 0)
        self.on_error.setToolTip(_(ERROR_TIP))
        self.start_by_themselves = QCheckBox(_(START_TEXT))
        self.start_by_themselves.setChecked(settings.start_by_themselves)
        self.start_by_themselves.setToolTip(_(START_TIP))
        self.at_once = QSpinBox()
        self.at_once.setRange(FEWEST_AT_ONCE, MOST_AT_ONCE)
        self.at_once.setValue(settings.transfers_at_once)
        self.at_once.setToolTip(_(AT_ONCE_TIP))
        queue = QFormLayout()
        queue.addRow(_(AT_ONCE_TEXT), self.at_once)
        queue.addRow(_("Keep finished items for"), self.keep_done)
        queue.addRow(_("When an item fails"), self.on_error)
        queue.addRow("", self.start_by_themselves)

        # Connections (FL-04)
        self.reconnect_transfer = self._seconds(MOST_RECONNECT_SECONDS, settings.reconnect_transfer_seconds, _(NEVER_TEXT), _(RECONNECT_TRANSFER_TIP))
        self.reconnect_idle = self._seconds(MOST_RECONNECT_SECONDS, settings.reconnect_idle_seconds, _(NEVER_TEXT), _(RECONNECT_IDLE_TIP))
        self.reconnect_limit = self._seconds(MOST_RECONNECT_LIMIT_SECONDS, settings.reconnect_limit_seconds, _(WITHOUT_END_TEXT), _(RECONNECT_LIMIT_TIP))
        reconnecting = QFormLayout()
        reconnecting.addRow(_(RECONNECT_TRANSFER_TEXT), self.reconnect_transfer)
        reconnecting.addRow(_(RECONNECT_IDLE_TEXT), self.reconnect_idle)
        reconnecting.addRow(_(RECONNECT_LIMIT_TEXT), self.reconnect_limit)

        # Confirmations
        self.confirm_close_running = QCheckBox(_(CLOSE_TAB_TEXT))
        self.confirm_close_running.setChecked(settings.confirm_close_running)
        self.confirm_delete = QCheckBox(_(DELETE_TEXT))
        self.confirm_delete.setChecked(settings.confirm_delete)
        self.confirm_delete.setToolTip(_(DELETE_TIP))
        self.confirm_drop = QCheckBox(_(DROP_TEXT))
        self.confirm_drop.setChecked(settings.confirm_drop)
        self.confirm_drop.setToolTip(_(DROP_TIP))
        confirmations = QVBoxLayout()
        for box in (self.confirm_close_running, self.confirm_delete, self.confirm_drop):
            confirmations.addWidget(box)

        # Log
        self.log_level = QComboBox()
        for level, label in translated(LOG_LEVEL_LABELS).items():
            self.log_level.addItem(label, level)
        self.log_level.setCurrentIndex(self.log_level.findData(settings.log_level))
        self.log_level.setToolTip(_(LOG_TIP))
        self.log_size = QSpinBox()
        self.log_size.setRange(LEAST_SIZE_MEGABYTES, MOST_SIZE_MEGABYTES)
        self.log_size.setSuffix(" MB")
        self.log_size.setValue(settings.log_size_megabytes)
        self.log_size.setToolTip(_("A log that reaches this size starts afresh; the earlier one is kept as an older log"))
        self.logs_kept = QSpinBox()
        self.logs_kept.setRange(0, MOST_KEPT)
        self.logs_kept.setValue(settings.logs_kept)
        self.logs_kept.setToolTip(_("How many older logs of each connection stay; the oldest goes first"))
        self.log_place = QLabel(shown_name(str(log_folder())))
        self.log_place.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        log = QFormLayout()
        log.addRow(_("Session log"), self.log_level)
        log.addRow(_("Largest log"), self.log_size)
        log.addRow(_("Older logs kept"), self.logs_kept)
        log.addRow(_("Written to"), self.log_place)

        for layout in (general, panels, colour_page, transfers, presets, queue, reconnecting, editors, commands, confirmations, log):
            page = QWidget()
            holder = QVBoxLayout(page)
            box = QGroupBox(_(PAGES[self.pages.count()]))
            box.setLayout(layout)
            holder.addWidget(box)
            holder.addStretch(1)
            self.pages.addWidget(page)
        self.page_list.setCurrentRow(0)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.transfer_options.changed.connect(self._check)
        self.presets.form.changed.connect(self._check)
        body = QHBoxLayout()
        body.addWidget(self.page_list)
        body.addWidget(self.pages, 1)
        outer = QVBoxLayout(self)
        outer.addLayout(body)
        outer.addWidget(self.buttons)
        self._follow_every_change()

    @staticmethod
    def _seconds(most: int, value: int, nothing: str, tip: str) -> QSpinBox:
        box = QSpinBox()
        box.setRange(0, most)
        box.setSuffix(" s")
        box.setSpecialValueText(nothing)
        box.setValue(value)
        box.setToolTip(tip)
        return box

    def _follow_every_change(self) -> None:
        """Every setting takes effect the moment it changes: each field of every page tells the caller, after the editor it is part of
        has taken the change in. The slider tells when it is let go; Clean Up and OK and Cancel are no settings."""
        for button in self.findChildren(QAbstractButton):
            if button is not self.clean_up_button and not self.buttons.isAncestorOf(button):
                button.clicked.connect(self._changed)
        for combo in self.findChildren(QComboBox):
            combo.currentIndexChanged.connect(self._changed)
        for number in self.findChildren(QSpinBox):
            number.valueChanged.connect(self._changed)
        for field in self.findChildren(QLineEdit):
            if not isinstance(field.parentWidget(), (QComboBox, QSpinBox)):  # a dropdown's or a number's own text is told by its owner
                field.textEdited.connect(self._changed)

    def _changed(self, *_value: object) -> None:
        QTimer.singleShot(0, self, self._try_out)

    def _fit_page_list(self) -> None:
        """As wide as its longest page name, at every scale."""
        self.page_list.setFixedWidth(self.page_list.sizeHintForColumn(0) + 2 * self.page_list.frameWidth() + scaled(PAGE_LIST_ROOM))

    def chosen_look(self) -> str:
        return next((look for look, button in self.look_buttons.items() if button.isChecked()), FOLLOW_DESKTOP)

    def chosen_rows(self) -> str:
        rows = self.row_height.currentData()
        return rows if isinstance(rows, str) else COMPACT

    def _scale_moved(self) -> None:
        valid = valid_scale(self.scale.value())
        if valid != self.scale.value():
            self.scale.setValue(valid)  # a drag stops on a step of 5 %: this comes back here with that step
            return
        self.scale_text.setText(_(SCALE_TEXT).format(percent=valid))
        if not self.scale.isSliderDown():
            self._try_out()

    def _language_chosen(self, _index: int) -> None:
        """The language shows at once, in every window, this one too; Cancel puts the one before back (D-115)."""
        self._try_out()

    def _try_out(self) -> None:
        """What this window shows is put in use at once; a value that is not complete yet (a rights value half typed) waits."""
        if self.try_out_callback is not None and self.transfer_options.acceptable() and self.presets.acceptable():
            self.try_out_callback(self)

    def kept(self, now: Settings) -> Settings:
        """The settings this window was opened with, for every value it shows, put onto the settings of this moment: what Cancel puts
        back, without losing what changed elsewhere while it stood open (the connection last live)."""
        on_now, on_given = self.chosen(now), self.chosen(self.given)
        # a value that comes out the same on both is one this window shows (or one nobody changed): it goes back; any other is now's
        return replace(now, **{field.name: getattr(self.given if getattr(on_now, field.name) == getattr(on_given, field.name) else now, field.name)
                               for field in fields(Settings)})

    def show_page(self, name: str) -> None:
        self.page_list.setCurrentRow(PAGES.index(name))

    def _clean_up(self) -> None:
        if self.clean_up_callback is not None and self.clean_up_callback():
            self.settings_removed = True
            self.reject()  # the settings were removed: nothing of this window is kept over that

    def _check(self) -> None:
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            acceptable = self.transfer_options.acceptable() and self.presets.acceptable()  # a rights value that is not complete is never kept
            ok.setEnabled(acceptable)
            ok.setToolTip(self.transfer_options.problem_text() or self.presets.form.problem_text())

    def chosen(self, now: Settings | None = None) -> Settings:
        """Only the values this window shows, put onto the settings as they are now; everything the window does not show is kept. now:
        the settings of this moment, for the caller that has them, because one of them (the connection last live) can change while this
        window stands open; without it, the settings this window was given."""
        refresh = self.refresh.value()
        level = self.log_level.currentData()
        click = self.double_click.currentData()
        return replace(
            self.given if now is None else now,
            tree_place=str(self.tree_place.currentData()),
            show_hidden=self.show_hidden.isChecked(),
            transfer_options=self.transfer_options.chosen(),
            show_transfer_window=self.show_transfer_window.isChecked(),
            start_by_themselves=self.start_by_themselves.isChecked(),
            keep_done_seconds=self.keep_done.value(),
            pause_on_error=self.on_error.currentData() is True,
            transfers_at_once=self.at_once.value(),
            confirm_close_running=self.confirm_close_running.isChecked(),
            confirm_delete=self.confirm_delete.isChecked(),
            confirm_drop=self.confirm_drop.isChecked(),
            double_click=click if isinstance(click, str) else OPEN,
            refresh_seconds=refresh if refresh >= FEWEST_REFRESH_SECONDS else 0,
            columns_per_tab=self.columns_per_tab.isChecked(),
            log_level=level if isinstance(level, int) else OFF,
            log_size_megabytes=self.log_size.value(),
            logs_kept=self.logs_kept.value(),
            file_colours=self.file_colours.chosen(),
            editors=self.editors.chosen(),
            commands=self.commands.chosen(),
            thumbnail_megabytes=self.thumbnail_size.value(),
            thumbnail_mask=self.thumbnail_mask.text().strip(),
            two_pane_selection=self.two_pane.isChecked(),
            key_set=key_set if isinstance(key_set := self.key_set.currentData(), str) else CLASSIC_KEYS,
            size_format=size if isinstance(size := self.size_format.currentData(), str) else SHORT,
            natural_sort=self.natural_sort.isChecked(),
            title_path=place if isinstance(place := self.title_path.currentData(), str) else TITLE_SHORT,
            drag_move=self.drag_move.isChecked(),
            presets=self.presets.chosen(),
            look=self.chosen_look(),
            ui_scale=valid_scale(self.scale.value()),
            row_height=self.chosen_rows(),
            update_check=how_often if isinstance(how_often := self.update_check.currentData(), str) else DAILY,
            reconnect_transfer_seconds=self.reconnect_transfer.value(),
            reconnect_idle_seconds=self.reconnect_idle.value(),
            reconnect_limit_seconds=self.reconnect_limit.value(),
            language=code if isinstance(code := self.language.currentData(), str) else language.DEFAULT_LANGUAGE,
        )
