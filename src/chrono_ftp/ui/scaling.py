"""The UI scaling and the row height of Chrono FTP (D-113).

The UI scaling makes the whole program larger or smaller together, not only its text: the words, the icons, the tick boxes and round
buttons, the padding of buttons and dropdowns, the arrows, the scroll bars, the spacing and the margins. A layer over the style the
program draws with asks that style every size and every drawing as it would be at 100 % and gives it back enlarged, exactly; so what
fits at 100 % fits at every scale. 100 % is the size the desktop itself uses, so a desktop that already scales is not scaled twice.
At 100 % every question goes straight to the style underneath: the program looks as it always did.

The sizes the program sets itself (the icons of the toolbars, margins, the first size of a window) go through scaled(), and the parts
that set them once ask when_scaled() to set them again at every change.

The row height gives every list and tree of the program the same extra room per row: Compact is the height rows always had."""

from collections.abc import Callable
from types import TracebackType
from typing import cast, override

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetrics, QPainter, QPalette, QTransform
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QLayout, QProxyStyle, QSizePolicy, QStyle, QStyleOption, QStyleOptionButton, QStyleOptionComboBox,
    QStyleOptionComplex, QStyleOptionTab, QStyleOptionToolButton, QTableView, QToolBar, QToolButton, QWidget,
)

from chrono_ftp.config.settings import COMPACT, LARGEST_SCALE, NORMAL_ROWS, ROOMY, SCALE_STEP, SMALLEST_SCALE, STANDARD_SCALE
from chrono_ftp.ui.exactfont import exact_font, exact_pixel_size, forget_unused_exact_fonts, mono_font, plain_font, start_new_exact_fonts

# --- Version ------------------------------------------------------------
__version__ = "scaling.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Text grows exactly with every 5 % step: the program's own fonts at every size, as Chrono Rename's exact_font (D-114).
#          windows are met in theme.OwnTickBoxes.polish, which sorts them from dialog boxes (D-114)
# v0.0.63: Every window but the main window is scaled with the UI scaling, up and down, from the size it has at 100 %, as Chrono
#          Rename's WindowSize does; before, an open window only grew where its contents forced it, and never shrank back
# v0.0.61: Initial release: the UI scaling of the whole program, 50 % to 200 %, and the row height of every list and tree (D-113)

ROW_ROOM: dict[str, int] = {COMPACT: 0, NORMAL_ROWS: 7, ROOMY: 14}  # pixels at 100 % added to each row: as Chrono Mail's steps of 7
LEAST_LINE_HEIGHT: int = 14  # a text field or dropdown never gets less room for its line than this, at 100 %
ROUNDED_PARTS: int = 3  # a tab's rounded corners take this much more room once enlarged
COMBO_POPUP: str = "QComboBoxPrivateContainer"  # the window of a dropdown's list: its rows keep their own height

DIRECT_PRIMITIVES: frozenset[QStyle.PrimitiveElement] = frozenset({
    # Drawn at their scaled size straight away: drawn at 100 % and enlarged, their lines of one pixel would turn faint.
    QStyle.PrimitiveElement.PE_IndicatorCheckBox, QStyle.PrimitiveElement.PE_IndicatorRadioButton,
    QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck, QStyle.PrimitiveElement.PE_FrameFocusRect,
    QStyle.PrimitiveElement.PE_PanelItemViewItem, QStyle.PrimitiveElement.PE_PanelItemViewRow, QStyle.PrimitiveElement.PE_PanelMenu,
    QStyle.PrimitiveElement.PE_FrameMenu, QStyle.PrimitiveElement.PE_PanelMenuBar,
})
DIRECT_CONTROLS: frozenset[QStyle.ControlElement] = frozenset({
    QStyle.ControlElement.CE_CheckBox, QStyle.ControlElement.CE_CheckBoxLabel, QStyle.ControlElement.CE_RadioButton,
    QStyle.ControlElement.CE_RadioButtonLabel, QStyle.ControlElement.CE_ItemViewItem, QStyle.ControlElement.CE_MenuItem,
    QStyle.ControlElement.CE_MenuBarItem, QStyle.ControlElement.CE_MenuBarEmptyArea, QStyle.ControlElement.CE_MenuEmptyArea,
    QStyle.ControlElement.CE_MenuScroller, QStyle.ControlElement.CE_MenuTearoff,
})
DIRECT_CONTENTS: frozenset[QStyle.ContentsType] = frozenset({
    QStyle.ContentsType.CT_ItemViewItem, QStyle.ContentsType.CT_Menu, QStyle.ContentsType.CT_MenuItem, QStyle.ContentsType.CT_MenuBar,
    QStyle.ContentsType.CT_MenuBarItem,
})
DIRECT_ELEMENTS: frozenset[QStyle.SubElement] = frozenset({
    QStyle.SubElement.SE_ItemViewItemCheckIndicator, QStyle.SubElement.SE_ItemViewItemDecoration, QStyle.SubElement.SE_ItemViewItemText,
    QStyle.SubElement.SE_ItemViewItemFocusRect,
})


class _State:
    percent: int = STANDARD_SCALE
    row_height: str = COMPACT
    font_at_full_size: QFont | None = None  # the program's font at 100 %: the font the desktop gave it
    measuring: bool = False  # the style is being asked as at 100 %: nothing it asks itself is scaled again
    words: QFont | None = None  # while a part is drawn enlarged: the font it really has
    mapping: QTransform = QTransform()  # and how its 100 % place lies on its real place


_state = _State()


CHANGED: QEvent.Type = QEvent.Type(QEvent.registerEventType())  # posted to the notifier: it comes after the new font has reached every part


class Notifier(QObject):
    """Tells the parts that set a size of their own that the scale or the row height changed. It tells them through an event of its own,
    posted after the new font: on Windows a part has its new font only once the events before it are handled, so a part told at once
    measured itself with the old one."""

    changed = Signal()

    @override
    def event(self, event: QEvent) -> bool:
        if event.type() != CHANGED:
            return super().event(event)
        application = QApplication.instance()
        if isinstance(application, QApplication):
            for widget in application.allWidgets():
                if isinstance(widget, QAbstractItemView):
                    widget.doItemsLayout()  # a list with rows of one height asks it again only when it lays out its rows
        self.changed.emit()
        return True


_notifier: Notifier | None = None


def notifier() -> Notifier:
    global _notifier
    if _notifier is None:
        _notifier = Notifier()
    return _notifier


def valid_scale(percent: int) -> int:
    """Within 50 % and 200 %, on a step of 5 %."""
    limited = min(LARGEST_SCALE, max(SMALLEST_SCALE, percent))
    return (limited + SCALE_STEP // 2) // SCALE_STEP * SCALE_STEP


def scale() -> int:
    return _state.percent


def factor() -> float:
    return _state.percent / 100


def scaled(size: float) -> int:
    """A size at 100 %, as large as the scale in use draws it: rounded once, and never less than one pixel where it was something."""
    value = size if _state.measuring else size * _state.percent / 100
    return round(value) if size <= 0 else max(1, round(value))


def at_scale(size: int) -> int:
    """A size at 100 % times the scale in use, for code that is not the style's: also safe on another thread."""
    return max(1, round(size * _state.percent / 100)) if size > 0 else size


def row_room() -> int:
    """The room each row of a list gets above its height at Compact, in pixels at the scale in use."""
    room = ROW_ROOM.get(_state.row_height, 0)
    return scaled(room) if room > 0 else 0


def row_height() -> str:
    return _state.row_height


def _font_at_full_size(application: QApplication) -> QFont:
    if _state.font_at_full_size is None:
        _state.font_at_full_size = QFont(application.font())
    return _state.font_at_full_size


def font_at(font: QFont, by: float) -> QFont:
    """The font so many times as large, exactly: the program's own fonts at every size, others in whole pixels (D-114)."""
    return exact_font(font, exact_pixel_size(font) * by)


def scaled_font(at_full_size: QFont) -> QFont:
    """A font at 100 %, as large as the scale in use draws it, exactly (Chrono Rename's scaledFont, D-114)."""
    if _state.percent == STANDARD_SCALE:
        return plain_font(at_full_size)
    return exact_font(at_full_size, QFontInfo(plain_font(at_full_size)).pixelSize() * factor())


CLEANING_MILLISECONDS: int = 3000  # once the person is done with the slider, the copies of the font no size uses any more are let go


class _Cleaning:
    timer: QTimer | None = None


def _clean_later(application: QApplication) -> None:
    if _Cleaning.timer is None:
        timer = QTimer(application)
        timer.setSingleShot(True)
        timer.setInterval(CLEANING_MILLISECONDS)
        timer.timeout.connect(forget_unused_exact_fonts)
        _Cleaning.timer = timer
    _Cleaning.timer.start()


def _tell_every_part(application: QApplication) -> None:
    """Every part measures itself again: the sizes of the style changed with the scale, and only this makes them ask again. Posted, so
    each part measures after the new font has reached it."""
    for widget in application.allWidgets():
        QCoreApplication.postEvent(widget, QEvent(QEvent.Type.StyleChange))
    QCoreApplication.postEvent(notifier(), QEvent(CHANGED))  # after them: every part has its new font and its new sizes by then


def set_scale(application: QApplication, percent: int) -> None:
    """Puts the scale in use at once, on every window."""
    full_size = _font_at_full_size(application)
    valid = valid_scale(percent)
    if valid == _state.percent:
        return
    _state.percent = valid
    start_new_exact_fonts()
    application.setFont(scaled_font(full_size))
    _tell_every_part(application)
    _clean_later(application)


def set_row_height(application: QApplication, name: str) -> None:
    """Puts the row height in use at once, in every list and tree."""
    wanted = name if name in ROW_ROOM else COMPACT
    if wanted == _state.row_height:
        return
    _state.row_height = wanted
    _tell_every_part(application)


class _Follower(QObject):
    """Runs apply at every change for as long as the part it belongs to lives: it is that part's child, so it goes with it."""

    def __init__(self, owner: QObject, apply: Callable[[], None]) -> None:
        super().__init__(owner)
        self.apply: Callable[[], None] = apply
        notifier().changed.connect(self.run)

    @Slot()
    def run(self) -> None:
        self.apply()  # a slot of its own: Qt lets go of it when the part it belongs to is gone


def when_scaled(owner: QObject, apply: Callable[[], None], now: bool = True) -> None:
    """Runs apply now (unless now is False), and again at every change of the scale or the row height for as long as owner lives."""
    if now:
        apply()
    _Follower(owner, apply)


def scale_margins(part: QLayout | QWidget, left: int, top: int, right: int, bottom: int) -> None:
    """Margins at 100 % of a layout or a part, following the scale."""
    when_scaled(part, lambda: part.setContentsMargins(*(scaled(margin) if margin else 0 for margin in (left, top, right, bottom))))


def scale_spacing(layout: QLayout, spacing: int) -> None:
    """The room between the parts of a layout at 100 %, following the scale."""
    when_scaled(layout, lambda: layout.setSpacing(scaled(spacing) if spacing else 0))


def scale_mono_font(part: QWidget) -> None:
    """Noto Sans Mono at the size of the program's text, following the scale (D-114): the log, the licence."""
    def apply() -> None:
        application = QApplication.instance()
        if isinstance(application, QApplication):
            part.setFont(scaled_font(mono_font(_font_at_full_size(application))))

    when_scaled(part, apply)


def scale_icon_size(bar: QToolBar | QAbstractItemView | QToolButton, pixels: int) -> None:
    when_scaled(bar, lambda: bar.setIconSize(QSize(scaled(pixels), scaled(pixels))))


LARGEST_PART_OF_SCREEN: float = 0.9  # a scaled window never takes more of its screen than this


class WindowSize(QObject):
    """A window's size at 100 %, and the window kept at that size times the scale: at every change of the scale, up and down. A size
    the person gives the window becomes its size at 100 % (divided by the scale), so it is theirs at every scale."""

    def __init__(self, window: QWidget, at_full_size: QSizeF) -> None:
        super().__init__(window)
        self.window: QWidget = window
        self.at_full_size: QSizeF = at_full_size
        self.given: QSize = QSize()
        self.fitting: bool = False
        window.installEventFilter(self)
        when_scaled(self, self._scaled)

    def _scaled(self) -> None:
        if self.window.isVisible():
            self.fitting = True
            QTimer.singleShot(0, self, self.fit)  # after the window's layout has measured itself at the new scale
        else:
            self.fit()

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (event.type() == QEvent.Type.Resize and self.window.isVisible() and not self.fitting and not self.window.isMaximized()
                and self.window.size() != self.given):  # PySide hands a filter a plain QEvent; the window has its new size by now
            self.at_full_size = QSizeF(self.window.size()) / factor()
        return super().eventFilter(watched, event)

    def fit(self) -> None:
        self.fitting = True
        size = (self.at_full_size * factor()).toSize()
        screen = self.window.screen()
        if screen is not None:
            size = size.boundedTo((QSizeF(screen.availableGeometry().size()) * LARGEST_PART_OF_SCREEN).toSize())
        self.given = size
        if not self.window.isMaximized():
            self.window.resize(size)
        self.given = self.window.size()
        self.fitting = False


def own_size(window: QWidget) -> WindowSize | None:
    """The window's own WindowSize, never one of a window inside it."""
    return window.findChild(WindowSize, "", Qt.FindChildOption.FindDirectChildrenOnly)


def scale_window(window: QWidget) -> None:
    """Every window but the main window scales with the UI scaling (Chrono Vault's D-070): once, before it first shows. A size the window
    was given in code is its size at the scale in use; a window given none starts at the size its contents ask for."""
    if own_size(window) is not None:
        return
    size = window.size() if window.testAttribute(Qt.WidgetAttribute.WA_Resized) else window.sizeHint()
    WindowSize(window, QSizeF(size) / factor())


def scaled_size(width: int, height: int) -> QSize:
    """The first size of a window at 100 %, times the scale (D-070 of the other Chrono programs: every window but the main window
    scales along)."""
    return QSize(scaled(width), scaled(height))


def follow_row_height(table: QTableView) -> None:
    """A table takes its rows' height from its row header, not from its rows: that height gets the same room as every other list."""
    header = table.verticalHeader()

    def apply() -> None:
        header.resetDefaultSectionSize()
        header.setDefaultSectionSize(header.defaultSectionSize() + row_room())

    when_scaled(table, apply)


def _scaled_rect(rect: QRect, by: float) -> QRect:
    return QRectF(rect.x() * by, rect.y() * by, rect.width() * by, rect.height() * by).toAlignedRect()


def _full_size_rect(rect: QRect, by: float) -> QRect:
    return QRectF(rect.x() / by, rect.y() / by, rect.width() / by, rect.height() / by).toAlignedRect()


def _in_combo_popup(widget: QWidget | None) -> bool:
    window = widget.window() if widget is not None else None
    return window is not None and window.metaObject().className() == COMBO_POPUP


def _field[T](option: QStyleOption, name: str, kind: type[T]) -> T:
    """A field of a style option: the stub of QStyleOption gives its fields no type."""
    del kind
    return cast(T, getattr(option, name))


def _set_field(option: QStyleOption, name: str, value: object) -> None:
    setattr(option, name, value)


def _part(widget: QWidget | None) -> QWidget:
    """The part a style is asked about, which may be none: the stub says it is always one."""
    return cast(QWidget, widget)


class AsAtFullSize:
    """While the style is asked: the option says what it would at 100 %, its place, its font and its icon; put back afterwards."""

    def __init__(self, option: QStyleOption | None, by: float, widget: QWidget | None) -> None:
        self.option: QStyleOption | None = option
        self.by: float = by
        self.widget: QWidget | None = widget
        self.real: QRect = QRect()
        self.full_size: QRect = QRect()
        self.metrics_were: QFontMetrics | None = None
        self.icon_was: QSize | None = None
        self.tab_buttons_were: tuple[QSize, QSize] | None = None
        self.measuring_was: bool = False

    def __enter__(self) -> "AsAtFullSize":
        self.measuring_was = _state.measuring
        _state.measuring = True
        option = self.option
        if option is None:
            return self
        self.real = QRect(_field(option, "rect", QRect))
        self.metrics_were = QFontMetrics(_field(option, "fontMetrics", QFontMetrics))
        _set_field(option, "rect", _full_size_rect(self.real, self.by))
        font = self.widget.font() if self.widget is not None else QApplication.font()
        _set_field(option, "fontMetrics", QFontMetrics(font_at(font, 1 / self.by)))
        self.full_size = QRect(_field(option, "rect", QRect))
        if isinstance(option, (QStyleOptionButton, QStyleOptionComboBox, QStyleOptionToolButton, QStyleOptionTab)):
            self.icon_was = QSize(_field(option, "iconSize", QSize))
            _set_field(option, "iconSize", (QSizeF(self.icon_was) / self.by).toSize())
        if isinstance(option, QStyleOptionTab):
            left, right = QSize(_field(option, "leftButtonSize", QSize)), QSize(_field(option, "rightButtonSize", QSize))
            self.tab_buttons_were = (left, right)
            _set_field(option, "leftButtonSize", (QSizeF(left) / self.by).toSize())
            _set_field(option, "rightButtonSize", (QSizeF(right) / self.by).toSize())
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        _state.measuring = self.measuring_was
        option = self.option
        if option is None:
            return
        _set_field(option, "rect", self.real)
        if self.metrics_were is not None:
            _set_field(option, "fontMetrics", self.metrics_were)
        if self.icon_was is not None:
            _set_field(option, "iconSize", self.icon_was)
        if self.tab_buttons_were is not None:
            _set_field(option, "leftButtonSize", self.tab_buttons_were[0])
            _set_field(option, "rightButtonSize", self.tab_buttons_were[1])

class DrawnScaled:
    """While a part is drawn: the style draws it at 100 % into a painter that lays that place exactly onto its real place."""

    def __init__(self, option: QStyleOption | None, painter: QPainter | None, by: float, widget: QWidget | None) -> None:
        self.asked: AsAtFullSize = AsAtFullSize(option, by, widget)
        self.painter: QPainter | None = painter
        self.by: float = by
        self.words_were: QFont | None = None
        self.mapping_was: QTransform = QTransform()

    def __enter__(self) -> "DrawnScaled":
        self.asked.__enter__()
        painter = self.painter
        if painter is None:
            return self
        self.words_were = _state.words
        self.mapping_was = _state.mapping
        # Across and down each by its own measure: by the bare percentage, the rounding of the 100 % place drew a part a pixel or
        # more larger than its place, and its right and bottom edge were cut off.
        mapping = QTransform.fromScale(self.by, self.by)
        real, full = self.asked.real, self.asked.full_size
        if full.width() > 0 and full.height() > 0:
            across = real.width() / full.width()
            down = real.height() / full.height()
            mapping = QTransform(across, 0, 0, down, real.x() - full.x() * across, real.y() - full.y() * down)
        words = QFont(painter.font())
        _state.words = words
        _state.mapping = mapping
        painter.save()
        painter.setTransform(mapping, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setFont(font_at(words, 1 / self.by))
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        if self.painter is not None:
            self.painter.restore()
            _state.words = self.words_were
            _state.mapping = self.mapping_was
        self.asked.__exit__(kind, error, trace)


def _toolbar_button(widget: QWidget | None) -> bool:
    return isinstance(widget, QToolButton) and isinstance(widget.parentWidget(), QToolBar) and widget.objectName() != "qt_toolbar_ext_button"


class ScaledStyle(QProxyStyle):
    """The style underneath, asked as at 100 % and enlarged to the scale in use (D-113). It asks the scale each time, so a change shows
    at once. The row height is added to every row of a list here too, so every list and tree of the program gets it."""

    @override
    def pixelMetric(self, metric: QStyle.PixelMetric, option: QStyleOption | None = None, widget: QWidget | None = None) -> int:
        if _state.measuring:
            return super().pixelMetric(metric, option, _part(widget))
        _state.measuring = True
        try:
            full_size = super().pixelMetric(metric, option, _part(widget))
        finally:
            _state.measuring = False
        return scaled(full_size)

    @override
    def layoutSpacing(self, control1: QSizePolicy.ControlType, control2: QSizePolicy.ControlType, orientation: Qt.Orientation, option: QStyleOption | None = None, widget: QWidget | None = None) -> int:  # noqa: N802 - Qt's names
        return scaled(super().layoutSpacing(control1, control2, orientation, cast(QStyleOption, option), _part(widget)))

    @override
    def sizeFromContents(self, type: QStyle.ContentsType, option: QStyleOption, size: QSize, widget: QWidget | None = None) -> QSize:  # noqa: A002 - Qt's names
        found = self._scaled_size_from_contents(type, option, size, widget)
        if type == QStyle.ContentsType.CT_ItemViewItem and not _state.measuring and not _in_combo_popup(widget):
            room = row_room()
            if room > 0:
                found = QSize(found.width(), found.height() + room)
        if type != QStyle.ContentsType.CT_ToolButton or not isinstance(option, QStyleOptionToolButton) or not _toolbar_button(widget):
            return found
        with_arrow = bool(_field(option, "features", QStyleOptionToolButton.ToolButtonFeature) & QStyleOptionToolButton.ToolButtonFeature.MenuButtonPopup)
        arrow = self.pixelMetric(QStyle.PixelMetric.PM_MenuButtonIndicator, option, widget) if with_arrow else 0
        return QSize(max(found.width(), found.height() + arrow), found.height())

    def _scaled_size_from_contents(self, type: QStyle.ContentsType, option: QStyleOption, size: QSize, widget: QWidget | None) -> QSize:  # noqa: A002
        if _state.percent == STANDARD_SCALE or _state.measuring or type in DIRECT_CONTENTS:
            return super().sizeFromContents(type, option, size, _part(widget))
        inside = QSize(size)
        if widget is not None and type in (QStyle.ContentsType.CT_ComboBox, QStyle.ContentsType.CT_LineEdit):
            words = widget.fontMetrics().height()
            if words < LEAST_LINE_HEIGHT:
                inside.setHeight(inside.height() - (LEAST_LINE_HEIGHT - max(words, scaled(LEAST_LINE_HEIGHT))))
        with AsAtFullSize(option, factor(), widget):
            full_size = super().sizeFromContents(type, option, inside, _part(widget))
        if not full_size.isValid():
            return full_size
        around_width = full_size.width() - inside.width()
        around_height = full_size.height() - inside.height()
        if type == QStyle.ContentsType.CT_TabBarTab:
            around_width += scaled(ROUNDED_PARTS)
        return QSize(inside.width() + scaled(around_width) if around_width > 0 else full_size.width(),
                     inside.height() + scaled(around_height) if around_height > 0 else full_size.height())

    @override
    def subControlRect(self, cc: QStyle.ComplexControl, opt: QStyleOptionComplex, sc: QStyle.SubControl, widget: QWidget | None = None) -> QRect:  # noqa: N802
        by = factor()
        if by == 1 or _state.measuring:
            return super().subControlRect(cc, opt, sc, _part(widget))
        with AsAtFullSize(opt, by, widget):
            full_size = super().subControlRect(cc, opt, sc, _part(widget))
        return _scaled_rect(full_size, by)

    @override
    def subElementRect(self, subElement: QStyle.SubElement, option: QStyleOption, widget: QWidget | None = None) -> QRect:  # noqa: N802, N803
        by = factor()
        if by == 1 or _state.measuring or subElement in DIRECT_ELEMENTS:
            return super().subElementRect(subElement, option, _part(widget))
        with AsAtFullSize(option, by, widget):
            full_size = super().subElementRect(subElement, option, _part(widget))
        return _scaled_rect(full_size, by)

    @override
    def hitTestComplexControl(self, control: QStyle.ComplexControl, option: QStyleOptionComplex, pos: QPoint, widget: QWidget | None = None) -> QStyle.SubControl:  # noqa: N802
        by = factor()
        if by == 1 or _state.measuring:
            return super().hitTestComplexControl(control, option, pos, _part(widget))
        with AsAtFullSize(option, by, widget):
            return super().hitTestComplexControl(control, option, (QPointF(pos) / by).toPoint(), _part(widget))

    @override
    def drawPrimitive(self, element: QStyle.PrimitiveElement, option: QStyleOption, painter: QPainter, widget: QWidget | None = None) -> None:
        by = factor()
        if by == 1 or _state.measuring or element in DIRECT_PRIMITIVES:
            super().drawPrimitive(element, option, painter, _part(widget))
            return
        with DrawnScaled(option, painter, by, widget):
            super().drawPrimitive(element, option, painter, _part(widget))

    @override
    def drawControl(self, element: QStyle.ControlElement, option: QStyleOption, painter: QPainter, widget: QWidget | None = None) -> None:
        words = _state.words
        if element == QStyle.ControlElement.CE_ToolButtonLabel and words is not None and factor() != 1 and isinstance(option, QStyleOptionToolButton):
            self._draw_tool_button_label(option, painter, widget, words)
            return
        by = factor()
        if by == 1 or _state.measuring or element in DIRECT_CONTROLS:
            super().drawControl(element, option, painter, _part(widget))
            return
        with DrawnScaled(option, painter, by, widget):
            super().drawControl(element, option, painter, _part(widget))

    def _draw_tool_button_label(self, option: QStyleOptionToolButton, painter: QPainter, widget: QWidget | None, words: QFont) -> None:
        """The icon and text of a tool button are drawn at their real size in their real place, never enlarged: an enlarged icon is
        blurred."""
        mapping = _state.mapping
        measuring_was = _state.measuring
        _state.words = None
        _state.measuring = False  # first: the button's own icon size is asked of the style, and must come at the scale in use
        real = QStyleOptionToolButton(option)
        _set_field(real, "rect", mapping.mapRect(_field(option, "rect", QRect)))
        icon = _field(option, "iconSize", QSize)
        _set_field(real, "iconSize", widget.iconSize() if isinstance(widget, QToolButton) else QSize(round(icon.width() * factor()), round(icon.height() * factor())))
        _set_field(real, "fontMetrics", QFontMetrics(words))
        painter.save()
        try:
            painter.setTransform(mapping.inverted()[0] * painter.transform())
            painter.setFont(words)
            super().drawControl(QStyle.ControlElement.CE_ToolButtonLabel, real, painter, _part(widget))
        finally:
            painter.restore()
            _state.measuring = measuring_was
            _state.words = words

    @override
    def drawComplexControl(self, control: QStyle.ComplexControl, option: QStyleOptionComplex, painter: QPainter, widget: QWidget | None = None) -> None:
        by = factor()
        if by == 1 or _state.measuring or control == QStyle.ComplexControl.CC_GroupBox:
            super().drawComplexControl(control, option, painter, _part(widget))
            return
        with DrawnScaled(option, painter, by, widget):
            super().drawComplexControl(control, option, painter, _part(widget))

    @override
    def drawItemText(self, painter: QPainter, rect: QRect, flags: int, pal: Qt.GlobalColor | QColor | QPalette, enabled: bool, text: str, /, textRole: QPalette.ColorRole = QPalette.ColorRole.NoRole) -> None:  # noqa: N803
        """A text inside an enlarged part is drawn in its real font in its real place: sharp, and as wide as it was measured."""
        words = _state.words
        if words is None or factor() == 1:
            super().drawItemText(painter, rect, flags, pal, enabled, text, textRole)
            return
        mapping = _state.mapping
        _state.words = None
        painter.save()
        try:
            painter.setTransform(mapping.inverted()[0] * painter.transform())
            painter.setFont(words)
            super().drawItemText(painter, mapping.mapRect(rect), flags, pal, enabled, text, textRole)
        finally:
            painter.restore()
            _state.words = words

