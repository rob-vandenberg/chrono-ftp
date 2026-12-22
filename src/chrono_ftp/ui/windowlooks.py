"""The looks of the main window (block FQ): file colours by mask, the thumbnail view of each side, and the toolbars with their menu."""

from dataclasses import replace
from typing import override

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config.settings import ToolbarChoices
from chrono_ftp.core import colours
from chrono_ftp.engine.jobs import Worker
from chrono_ftp.engine.thumbnails import MEGABYTE, reader_for
from chrono_ftp.transfers.queue import State
from chrono_ftp.ui import icons, languageswitch, queueview, scaling, sidebar, theme
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.thumbnails import Source, ThumbnailSide
from chrono_ftp.ui.toolbars import Toolbars
from chrono_ftp.ui.windowbase import GENERAL_ICON_SIZE, LOCK_SIZE, SETTINGS_NOT_KEPT_TEXT, WindowBase
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "windowlooks.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: The top row decides whether the top toolbar has room for its texts (D-125)
# v0.0.65: A language picked shows at once in every window, and the reasons on greyed actions follow it (D-115)
# v0.0.63: The settings window tries every setting out through the settings in use, so the preview of the look needs no state of its own
# v0.0.61: The theme, the UI scaling and the row height are put in use together, also while the settings window shows them before OK (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.49: The look, dark, light or the desktop's: it is put in use at once, the desktop is listened to while the program runs, and the
#          tabs and the right side, which keep a colour of their own, are told again (FQ-04)
# v0.0.39: Review: a lost connection found by a thumbnail greys the tab whose fetch found it; pictures of the right side are decoded on
#          the thread of the thumbnails, not on the tab's own
# v0.0.39: Initial: block FQ: the file colours on both sides (FQ-01), the thumbnail view of each side, per tab, fetched in the
#          background and giving way to the person (FQ-02), the toolbars' right-click menu and its choices kept (FQ-03)

TOOLBAR_LABELS: dict[str, str] = {
    "top": N_("Top Bar"),
    "local_folders": N_("Left Side: Folder Buttons"),
    "local_files": N_("Left Side: File Buttons"),
    "remote_folders": N_("Right Side: Folder Buttons"),
    "remote_files": N_("Right Side: File Buttons"),
    "queue": N_("Queue Buttons"),
}
THUMBNAILS: str = "thumbnails"  # the button of each side's folder buttons


def place_of(session: Session) -> str:
    """The login a tab shows: two tabs of one login share their thumbnails."""
    connection = session.connection
    return f"{connection.protocol}:{connection.user}@{connection.host}:{connection.port}"


class LooksPart(WindowBase):
    """The looks of the main window (block FQ)."""

    def _build_looks(self) -> None:
        self._build_look()
        self.thumbnail_worker = None
        self.local_thumbnails = ThumbnailSide(self.local_side.file_list, self)
        self.remote_thumbnails = ThumbnailSide(self.remote_side.file_list, self)
        self.local_thumbnails.source_of = self._local_source
        self.remote_thumbnails.source_of = self._remote_source
        self.local_side.navigation.buttons[THUMBNAILS].toggled.connect(self._local_thumbnails_switched)
        self.remote_side.navigation.buttons[THUMBNAILS].toggled.connect(self._remote_thumbnails_switched)
        self.toolbars = Toolbars(self)
        own = self.actions_by_name
        for name, bar, size, buttons in (
            ("top", self.general_bar, GENERAL_ICON_SIZE, own),
            ("local_folders", self.local_side.navigation, sidebar.ICON_SIZE, self.local_side.navigation.buttons),
            ("local_files", self.local_side.actions_bar, sidebar.ICON_SIZE, own),
            ("remote_folders", self.remote_side.navigation, sidebar.ICON_SIZE, self.remote_side.navigation.buttons),
            ("remote_files", self.remote_side.actions_bar, sidebar.ICON_SIZE, own),
            ("queue", self.queue_panel.bar, queueview.ICON_SIZE, self.queue_panel.actions_by_name),
        ):
            on_bar = bar.actions()
            self.toolbars.add(name, _(TOOLBAR_LABELS[name]), bar, size, {button: action for button, action in buttons.items() if action in on_bar})
        self.top_row.styles = lambda: self.toolbars.choices.text_under
        self.top_row.show_texts = lambda on: self.toolbars.show_texts("top", on)
        self.toolbars.applied.connect(self.top_row.arrange)
        self.toolbars.changed.connect(self._toolbars_chosen)
        scaling.when_scaled(self, self._scaled, now=False)
        languageswitch.notifier().changed.connect(self.update_actions)  # the texts it puts together itself: the reasons on greyed actions (D-115)
        self.top_row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)  # with every toolbar hidden, the menu is still here
        self.top_row.customContextMenuRequested.connect(self._top_row_menu_wanted)

    # --- the look: dark, light or the desktop's (FQ-04) ---------------------------

    def _build_look(self) -> None:
        """The desktop is listened to from the start, so Follow the desktop means follow it while the program runs, not only at start."""
        application = QApplication.instance()
        if isinstance(application, QApplication):
            application.styleHints().colorSchemeChanged.connect(self._desktop_look_changed)

    def _desktop_look_changed(self) -> None:
        if self.settings.look == colours.FOLLOW_DESKTOP:  # the settings in use, also those the settings window tries out
            self._apply_look(self.settings.look)

    @override
    def show_appearance(self, look: str, scale: int, rows: str) -> None:
        """Puts the theme, the UI scaling and the row height in use at once, on every window: for the settings window while they are
        chosen (Cancel puts back the kept ones by calling this again with them), and for the kept ones (D-113)."""
        application = QApplication.instance()
        if not isinstance(application, QApplication):
            return
        scaling.set_scale(application, scale)
        scaling.set_row_height(application, rows)
        self._apply_look(look)

    def _scaled(self) -> None:
        """The sizes the program sets itself, at a new UI scaling: the toolbars' icons, the lock and the colour blocks (D-113)."""
        self.toolbars.apply(self.toolbars.choices)
        self.draw_the_lock()
        if self.connection_list is not None:
            self.connection_list.draw_the_colour_blocks()

    def _apply_look(self, chosen: str) -> None:
        """Puts the chosen look in use and shows it at once: the palette, the menus, the icons, the tabs and the right side (FQ-04)."""
        application = QApplication.instance()
        if not isinstance(application, QApplication):
            return
        look = theme.look_wanted(chosen, application)
        if look == colours.in_use():
            return
        theme.apply(application, look)
        self._colour_the_right_side()
        self.tab_bar.update()  # the tab bar works out its greys from the look while it paints, so it only has to paint again
        self.draw_the_lock()
        if self.connection_list is not None:
            self.connection_list.draw_the_colour_blocks()  # its window may stand open while the look changes
        self.update()

    def draw_the_lock(self) -> None:
        """The lock in the status bar is a picture in a label, not a button with an icon, so it is drawn again by name (FQ-04)."""
        self.lock_label.setPixmap(icons.icon("object-locked").pixmap(scaling.at_scale(LOCK_SIZE), scaling.at_scale(LOCK_SIZE)))

    def _colour_the_right_side(self) -> None:
        """The right side keeps a palette of its own for the connection's colour, so it is told again after a change of look; a live
        connection keeps the person's own colour, a dropped one is grey (OR-2, OR-3)."""
        shown = self.current()
        self.remote_side.set_colour(shown.connection.colour if shown is not None and shown.alive else None)

    @override
    def _apply_looks(self) -> None:
        settings = self.settings
        self.show_appearance(settings.look, settings.ui_scale, settings.row_height)
        application = QApplication.instance()
        if isinstance(application, QApplication):
            languageswitch.switch(application, settings.language)  # at once, while the settings window tries it out too (D-115)
        for side in (self.local_side, self.remote_side):
            side.file_list.set_file_colours(settings.file_colours, side.file_list.files.colours_shown)  # the right side shows them only while live
        for thumbnails in (self.local_thumbnails, self.remote_thumbnails):
            thumbnails.set_rules(settings.thumbnail_megabytes, settings.thumbnail_mask)
        self.toolbars.apply(settings.toolbars)

    # --- the thumbnail view (FQ-02) ----------------------------------------------

    @override
    def _enter_looks(self, session: Session | None) -> None:
        """Each tab shows each side as it left it: with or without thumbnails."""
        if session is not None:
            self.remote_thumbnails.place = place_of(session)
            local, remote = session.local_thumbnails, session.remote_thumbnails
        else:
            local, remote = self.local_thumbnails.on, False
        for button, on in ((self.local_side.navigation.buttons[THUMBNAILS], local), (self.remote_side.navigation.buttons[THUMBNAILS], remote)):
            button.blockSignals(True)
            button.setChecked(on)
            button.blockSignals(False)
        self.local_thumbnails.switch(local)
        self.remote_thumbnails.switch(remote)

    def _top_row_menu_wanted(self, place: QPoint) -> None:
        self.toolbars.menu_wanted("", place, self.top_row)

    def _local_thumbnails_switched(self, on: bool) -> None:
        self._thumbnails_switched(True, on)

    def _remote_thumbnails_switched(self, on: bool) -> None:
        self._thumbnails_switched(False, on)

    def _thumbnails_switched(self, local: bool, on: bool) -> None:
        session = self.current()
        if session is not None:
            if local:
                session.local_thumbnails = on
            else:
                session.remote_thumbnails = on
                self.remote_thumbnails.place = place_of(session)
        (self.local_thumbnails if local else self.remote_thumbnails).switch(on)

    def _in_drag(self) -> bool:
        return self.local_side.file_list.in_drag or self.remote_side.file_list.in_drag

    def _thumbnail_thread(self) -> Worker:
        if self.thumbnail_worker is None:
            self.thumbnail_worker = Worker(self.bridge.deliver)  # a thread of its own: pictures here are read, and all are decoded, on it
        return self.thumbnail_worker

    def _local_source(self) -> Source | None:
        worker = self._thumbnail_thread()
        folder = self.local_side.file_list.folder

        def may_run() -> bool:
            return worker.idle() and not self._in_drag() and not any(job.state == State.RUNNING for job in self.queue.jobs)

        return Source(reader_for(None, folder, self.settings.thumbnail_megabytes * MEGABYTE), worker, may_run, worker)

    def _remote_source(self) -> Source | None:
        """Through the tab's own thread, only while it has nothing else to do and no transfer to its server runs (FQ-02)."""
        session = self.current()
        if session is None or not session.alive or session.remote is None or not self.remote_side.folder:
            return None
        shown: Session = session
        place = (session.connection.host, session.connection.port)

        def may_run() -> bool:
            if not shown.alive or shown.connecting or shown.auto_refreshing or not shown.worker.idle() or self._in_drag():
                return False
            return not any(job.state == State.RUNNING and (job.connection.host, job.connection.port) == place for job in self.queue.jobs)

        reader = reader_for(session.remote, self.remote_side.file_list.folder, self.settings.thumbnail_megabytes * MEGABYTE)
        return Source(reader, session.worker, may_run, self._thumbnail_thread(), lambda error: self._thumbnail_connection_lost(shown, error))

    def _thumbnail_connection_lost(self, session: Session, error: Exception) -> None:
        """The tab whose fetch found its connection gone, whichever tab is shown now."""
        if session in self.sessions and session.alive:
            self.status.showMessage(f"{session.connection.name}: {error}")
            self._mark_lost(session)  # grey, as after any request that found the connection gone (OR-3)

    # --- the toolbars (FQ-03) -------------------------------------------------------

    def _toolbars_chosen(self, choices: object) -> None:
        if not isinstance(choices, ToolbarChoices):
            return
        self.settings = replace(self.settings, toolbars=choices)
        try:
            saved_settings.save(self.settings)
        except OSError:
            self.status.showMessage(_(SETTINGS_NOT_KEPT_TEXT))
