from collections.abc import Callable
from typing import override

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent, QPaintEvent, QPen
from PySide6.QtWidgets import QStyle, QStyleOptionTab, QStylePainter, QTabBar, QWidget

from chrono_ftp.core import colours
from chrono_ftp.ui.filelist import DRAG_MARK, FROM_LOCAL, FROM_OUTSIDE, LOCAL_FILES
from chrono_ftp.ui.scaling import scaled

# --- Version ------------------------------------------------------------
__version__ = "tabbar.py 1.0.77"

# --- Version history ----------------------------------------------------
# v1.0.77: In a window too narrow for it, the name of the active tab is cut off too; its cross stays (D-125)
# v1.0.76: The active tab shows its whole name; the others are cut off with "…" when the room is short (D-125)
# v0.0.66: The mark that kept the tabs' names from the language switch is gone: the switch only sets texts from _ again (D-115)
# v0.0.65: A tab is named after its connection: those words never change language (D-115)
# v0.0.61: The room beside a tab's name and the border of a tab that takes files follow the UI scaling (D-113)
# v0.0.45: Review round 2: the tab a drag is over is told even when it can't take the files, so the window says why (OR-7)
# v0.0.45: A tab can be dragged to another place in the row; files dragged from the left side or from a file manager can be dropped on
#          a tab, which is drawn with a clear border while it is the one that would take them, and a tab that can't take them is never
#          marked; the middle mouse button closes a tab, which Qt does for closable tabs and a test now holds to (FI-01)
# v0.0.33: A dropped connection's tab has its own grey, NOT_CONNECTED_TAB, unchanged
# v0.0.22: Hidden while it holds no tab: an empty bar kept room for its scroll arrows in front of New Tab
# v0.0.9: A live connection without a colour has a neutral tab
# v0.0.5: Initial: each tab in its connection's colour, inactive tabs dimmed, a dropped connection grey (D-007, D-008)

TEXT_MARGIN: int = 8
SHORTEST_NAME: int = 8  # the letters a tab that is cut off still has room for
SCROLL_EDGE: int = 8  # what Qt keeps free at each end of a bar with scroll arrows, to show that there are more tabs
TAKES_FILES_WIDTH: int = 3  # the border round the tab that would take the files being dragged over it
NO_TAB: int = -1


class ConnectionTabBar(QTabBar):
    files_dropped = Signal(int, object)  # the tab the files fell on, and the paths of a drag from outside ([] for the left side's selection)
    hovered_with_files = Signal(int)  # the tab a drag of files is over now, whether it can take them or not; NO_TAB over none

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDrawBase(False)
        self.setTabsClosable(True)  # with this, the middle mouse button closes a tab too, through the same signal as its cross (FI-01)
        self.setMovable(True)  # dragged to another place in the row (FI-01)
        self.setExpanding(False)
        self.setUsesScrollButtons(True)  # only when even the shortest tabs don't fit
        self.setElideMode(Qt.TextElideMode.ElideRight)  # lets Qt make a tab smaller than its name, down to minimumTabSizeHint
        self.setVisible(False)  # no tab yet
        self.setAcceptDrops(True)
        self.room_for_active: int | None = None  # None: room for its whole name
        self.takes_files: Callable[[int], str] = lambda _index: ""  # why this tab can't take dropped files; empty when it can
        self.taking: int = NO_TAB  # the tab that would take the files being dragged over the bar now
        self.hovered: int = NO_TAB  # the tab the drag is over, also one that can't take them: it says why (OR-7)

    # --- the width (D-125) --------------------------------------------------------------

    @override
    def minimumTabSizeHint(self, index: int) -> QSize:
        """The active tab keeps its whole name while there is room for it (room_for_active); another one keeps its first letters and
        its cross."""
        shortest = self._shortest(index)
        if index != self.currentIndex():
            return shortest
        whole = self.tabSizeHint(index)
        return whole if self.room_for_active is None else QSize(max(shortest.width(), min(whole.width(), self.room_for_active)), whole.height())

    def _shortest(self, index: int) -> QSize:
        whole = self.tabSizeHint(index)
        words = self.fontMetrics().horizontalAdvance(self.tabText(index))
        kept = self.fontMetrics().averageCharWidth() * SHORTEST_NAME
        return QSize(whole.width() - max(0, words - kept), whole.height())

    def natural_width(self) -> int:
        """Every tab with its whole name; beside one short name there is still a place to right-click for the workspaces."""
        whole = sum(self.tabSizeHint(index).width() for index in range(self.count()))
        return max(whole, self.minimumSizeHint().width()) if whole else 0

    def least_width(self) -> int:
        """The active tab with its whole name; when the others don't fit beside it at their shortest, there are arrows to scroll to them."""
        if self.count() == 0:
            return 0
        active = max(0, self.currentIndex())
        whole = self.tabSizeHint(active).width()
        others = sum(self._shortest(index).width() for index in range(self.count()) if index != active)
        return whole + min(others, self._scrolling())

    def _scrolling(self) -> int:
        """The room of the two scroll arrows, and what Qt keeps free beside them."""
        return 2 * self.style().pixelMetric(QStyle.PixelMetric.PM_TabBarScrollButtonWidth, None, self) + 2 * max(SCROLL_EDGE, scaled(SCROLL_EDGE))

    def smallest_width(self) -> int:
        """What the bar needs in the narrowest window: the first letters and the cross of the active tab, and the arrows. It never depends
        on how long a name is, so another name never makes the window wider."""
        if self.count() == 0:
            return 0
        active = max(0, self.currentIndex())
        words = self.fontMetrics().horizontalAdvance(self.tabText(active))
        beside_the_name = self.tabSizeHint(active).width() - words
        return beside_the_name + self.fontMetrics().averageCharWidth() * SHORTEST_NAME + self._scrolling()

    def fit(self, width: int) -> None:
        """Told before the bar gets this width: whether the active tab still has room for its whole name."""
        if width >= self.least_width():
            self.room_for_active = None
        else:
            self.room_for_active = width - (self._scrolling() if self.count() > 1 else 0)

    def measure_again(self) -> None:
        """Qt keeps the widths of the tabs until something it knows about changes; the active tab is not among those."""
        self.setElideMode(self.elideMode())

    @override
    def tabInserted(self, index: int) -> None:
        super().tabInserted(index)
        self.setVisible(True)

    @override
    def tabRemoved(self, index: int) -> None:
        super().tabRemoved(index)
        self.setVisible(self.count() > 0)  # an empty bar keeps room for its scroll arrows: a hole in front of New Tab

    def set_colour(self, index: int, colour: str | None) -> None:
        """colour None is a dropped connection: grey. An empty colour is a live connection without a colour of its own (D-007)."""
        self.setTabData(index, colour)
        self.update()

    def background_of(self, index: int) -> str:
        colour: object = self.tabData(index)
        base = (colour or colours.NO_COLOUR_TAB) if isinstance(colour, str) else colours.NOT_CONNECTED_TAB
        return base if index == self.currentIndex() else colours.dimmed(base)

    def shown_text(self, index: int) -> str:
        """The name as the tab shows it: whole while the tab has its full width, else cut off with "…" before its cross."""
        text = self.tabText(index)
        missing = self.tabSizeHint(index).width() - self.tabRect(index).width()
        if missing <= 0:
            return text
        return self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, self.fontMetrics().horizontalAdvance(text) - missing)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QStylePainter(self)
        for index in range(self.count()):
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            background = self.background_of(index)
            rectangle = self.tabRect(index)
            painter.fillRect(rectangle, QColor(background))
            painter.setPen(QColor(colours.readable_text(background)))
            margin = scaled(TEXT_MARGIN)
            painter.drawText(rectangle.adjusted(margin, 0, -margin, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.shown_text(index))
            if index == self.taking:  # it is the tab that would take what is being dragged: a border nobody can miss (FI-01)
                border = scaled(TAKES_FILES_WIDTH)
                painter.setPen(QPen(QColor(colours.TAB_TAKES_FILES), border))
                painter.drawRect(rectangle.adjusted(border // 2, border // 2, -border, -border))

    # --- files dropped on a tab (FI-01) --------------------------------------------------

    def _files_in(self, event: QDragEnterEvent | QDragMoveEvent | QDropEvent) -> str | None:
        """Where the files being dragged come from, or None when this bar can take nothing of it."""
        mime = event.mimeData()
        if mime is None:
            return None
        if mime.data(LOCAL_FILES).data() == DRAG_MARK:
            return FROM_LOCAL  # the selection of the left side of this Chrono FTP
        if mime.hasUrls() and all(url.isLocalFile() for url in mime.urls()):
            return FROM_OUTSIDE  # a file manager
        return None

    def _mark(self, over: int, taking: int) -> None:
        """over: the tab the drag is over; taking: the one that would really take the files. Both are told, so a tab that can't take
        them can say why (OR-7)."""
        if taking != self.taking:
            self.taking = taking
            self.update()
        if over != self.hovered:
            self.hovered = over
            self.hovered_with_files.emit(over)

    def _would_take(self, place: QPoint) -> int:
        """The tab at this place that can take the files, or NO_TAB: a tab that can't take them is never marked (G-2)."""
        index = self.tabAt(place)
        return index if 0 <= index < self.count() and not self.takes_files(index) else NO_TAB

    @override
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._files_in(event) is None:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        place = event.position().toPoint()
        self._mark(self.tabAt(place), self._would_take(place))

    @override
    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if self._files_in(event) is None:
            event.ignore()
            return
        place = event.position().toPoint()
        index = self._would_take(place)
        self._mark(self.tabAt(place), index)
        if index == NO_TAB:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    @override
    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._mark(NO_TAB, NO_TAB)
        super().dragLeaveEvent(event)

    @override
    def dropEvent(self, event: QDropEvent) -> None:
        source = self._files_in(event)
        place = event.position().toPoint()
        index = self._would_take(place)
        if source is None or index == NO_TAB:
            self._mark(NO_TAB, NO_TAB)
            over = self.tabAt(place) if source is not None else NO_TAB
            if over != NO_TAB:
                self.hovered_with_files.emit(over)  # let go on a tab that can't take them: it says why, never silently (OR-7)
            event.ignore()
            return
        self._mark(NO_TAB, NO_TAB)
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        mime = event.mimeData()
        paths = [url.toLocalFile() for url in mime.urls()] if source == FROM_OUTSIDE and mime is not None else []
        self.files_dropped.emit(index, paths)
