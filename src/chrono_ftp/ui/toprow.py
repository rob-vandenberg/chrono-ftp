"""The top row of the main window: the tabs, New Tab, All Tabs and the top toolbar, and who gives way when the room is short (D-125).
First the buttons of the toolbar lose their texts, then the tabs behind the active one are cut off, and only when the icons still don't
fit beside the active tab do the last buttons move behind the arrow at the end of the toolbar."""

from collections.abc import Callable
from typing import override

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize
from PySide6.QtGui import QAction, QHelpEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QSizePolicy, QStyle, QToolBar, QToolButton, QToolTip, QWidget

from chrono_ftp.ui.scaling import factor, scaled
from chrono_ftp.ui.tabbar import ConnectionTabBar

# --- Version ------------------------------------------------------------
__version__ = "toprow.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: Initial: the top toolbar gives way to the tabs and to a narrow window (D-125)

SPACING: int = 6  # between the parts of the row, at 100 %


class TopRow(QWidget):
    """Places its parts itself: what fits decides whether the toolbar shows its texts, and no part's own minimum holds the window wide."""

    def __init__(self, tabs: ConnectionTabBar, buttons: tuple[QToolButton, ...], bar: QToolBar) -> None:
        super().__init__()
        self.tabs: ConnectionTabBar = tabs
        self.buttons: tuple[QToolButton, ...] = buttons
        self.bar: QToolBar = bar
        self.show_texts: Callable[[bool], None] = lambda _on: None  # gives the toolbar's buttons their texts, or only their icons
        self.styles: Callable[[], object] = lambda: None  # what the person chose for the texts of the buttons, as the toolbars keep it
        self.icons_only: bool = False
        self._measured_for: object = None
        self._scrolled_for: object = None
        self._with_texts: QSize = QSize()
        self._with_icons: QSize = QSize()
        for part in (tabs, *buttons, bar):
            part.setParent(self)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        tabs.currentChanged.connect(self._other_tab)

    # --- what each part needs ---------------------------------------------------------

    def _measure(self) -> None:
        """The width of the toolbar with and without its texts; measured again only when something it depends on changed."""
        actions = self.bar.actions()
        state = (self.bar.iconSize().toTuple(), self.bar.font().key(), factor(), [(str(action.text()), action.isVisible()) for action in actions], self.styles())
        if state == self._measured_for:
            return
        self._with_icons = self._size_with(False)
        self._with_texts = self._size_with(True)
        self.show_texts(not self.icons_only)
        self._measured_for = state
        for action in actions:
            button = self.bar.widgetForAction(action)
            if button is not None:
                button.installEventFilter(self)  # its hover text (eventFilter); a second time changes nothing

    def _size_with(self, texts: bool) -> QSize:
        self.show_texts(texts)
        layout = self.bar.layout()
        if layout is not None:
            layout.invalidate()
        return self.bar.sizeHint()

    def _arrow_width(self) -> int:
        return self.bar.minimumSizeHint().width()  # the toolbar with nothing but the arrow behind which its buttons are

    def _spacing(self) -> int:
        return scaled(SPACING)

    def _beside(self) -> int:
        """The room of New Tab and All Tabs, with the space after each."""
        return sum(button.sizeHint().width() + self._spacing() for button in self.buttons)

    # --- the places -------------------------------------------------------------------

    def arrange(self) -> None:
        self._measure()
        shown = not self.bar.isHidden()
        spacing = self._spacing()
        tabs = self.tabs.natural_width()
        room = self.width() - self._beside() - (spacing if tabs else 0)
        texts, icons = (self._with_texts.width(), self._with_icons.width()) if shown else (0, 0)
        icons_only = tabs + texts > room
        if icons_only != self.icons_only:
            self.icons_only = icons_only
            self.show_texts(not icons_only)
        if icons_only:
            tabs = min(tabs, max(self.tabs.least_width(), room - icons))
            tabs = max(0, min(tabs, room - (self._arrow_width() if shown else 0)))
        bar = min(icons if icons_only else texts, max(0, room - tabs))
        left = 0
        if tabs:
            self._put(self.tabs, left, tabs)
            left += tabs + spacing
        for button in self.buttons:
            width = button.sizeHint().width()
            self._put(button, left, width)
            left += width + spacing
        if shown:
            self._put(self.bar, self.width() - bar, bar)
        state = (tabs, self.tabs.currentIndex(), [self.tabs.tabRect(index).width() for index in range(self.tabs.count())])
        if state != self._scrolled_for:
            self._scrolled_for = state
            self.tabs.measure_again()  # Qt scrolls to the active tab before the widths and the arrows have their last place

    def _put(self, part: QWidget, left: int, width: int) -> None:
        height = min(self.height(), part.sizeHint().height())
        place = QRect(left, (self.height() - height) // 2, width, height)
        part.setGeometry(QStyle.visualRect(self.layoutDirection(), self.rect(), place))

    def _other_tab(self, _index: int) -> None:
        self.tabs.measure_again()  # another tab is the one that shows its whole name
        self.updateGeometry()
        self.arrange()

    def menu_place(self, action: QAction) -> QPoint:
        """Where a menu of this button opens, on the screen: under the button, or under the arrow while the button is behind it."""
        button = self.bar.widgetForAction(action)
        if button is not None and button.isVisible():
            return button.mapToGlobal(button.rect().bottomLeft())
        return self.bar.mapToGlobal(QPoint(max(0, self.bar.width() - self._arrow_width()), self.bar.height()))

    # --- Qt ---------------------------------------------------------------------------

    @override
    def sizeHint(self) -> QSize:
        self._measure()
        tabs = self.tabs.natural_width()
        parts = (self.tabs, *self.buttons)
        height = max(self.minimumHeight(), self._with_texts.height() if not self.bar.isHidden() else 0, *(part.sizeHint().height() for part in parts))
        width = (tabs + self._spacing() if tabs else 0) + self._beside() + (self._with_texts.width() if not self.bar.isHidden() else 0)
        return QSize(width, height)  # as high as with the texts: nothing below jumps when they go

    @override
    def minimumSizeHint(self) -> QSize:
        tabs = self.tabs.least_width()  # the active tab shows its whole name also in the narrowest window
        return QSize((tabs + self._spacing() if tabs else 0) + self._beside() + self._arrow_width(), self.sizeHint().height())

    @override
    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:  # a part wants another size: a tab came or went, a text changed
            self.updateGeometry()
            self.arrange()
        return super().event(event)

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange()

    @override
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.arrange()

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Without its text, a button says its name when the mouse is on it, also where its hover text is something else: what it does, or
        why it is greyed (OR-20)."""
        if self.icons_only and isinstance(event, QHelpEvent) and event.type() == QEvent.Type.ToolTip and isinstance(watched, QToolButton):
            action = watched.defaultAction()
            name = str(action.text()).replace("&", "").removesuffix("…") if action is not None else ""
            tip = watched.toolTip()
            if name and name not in tip.splitlines():
                QToolTip.showText(event.globalPos(), f"{name}\n{tip}" if tip else name, watched)
                return True
        return super().eventFilter(watched, event)
