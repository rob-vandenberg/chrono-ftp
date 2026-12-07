"""The About window, the same in every Chrono program (the application requirements, section 6; D-116): the icon, the name and version,
the copyright and the link to the repository; the licence in a field of its own with its scroll bar beside it; Check for update with its
answer, and Close. It is a window: it can be resized, and keeps its size and place (windowkinds). F1 opens it."""

from collections.abc import Callable
from typing import override

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QPainter, QPaintEvent, QPolygonF, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractSlider, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollBar, QSizePolicy, QSpacerItem, QVBoxLayout, QWidget,
)

from chrono_ftp.connections.releases import GitHubBusy, GitHubUnreachable
from chrono_ftp.core.appinfo import licence_file, program_version, unwrapped
from chrono_ftp.core.colours import AboutColours, about_colours
from chrono_ftp.core.language import _, N_
from chrono_ftp.engine import updates
from chrono_ftp.ui.exactfont import FAMILY
from chrono_ftp.ui.icons import application_icon
from chrono_ftp.ui.scaling import scaled, scaled_font, when_scaled

# --- Version ------------------------------------------------------------
__version__ = "aboutdialog.py 1.0.67"

# --- Version history ----------------------------------------------------
# v1.0.67: The About window of every Chrono program (the application requirements, section 6): icon, three lines, the installed licence
#          without its hard line breaks and its scroll bar beside it, Check for update with its answer, Close; its own colours on both
#          looks; Check for update finds, downloads and installs an update (D-116, D-117)
# v0.0.65: Its text is in Noto Sans Mono, following the UI scaling (D-114)
# v0.0.61: Its sizes follow the UI scaling (D-113)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.38: Licence shows the full AGPL-3.0 text shipped with the program (FP-05); Check for Updates asks GitHub, only when pressed and
#          on a thread of its own, and says calmly whether a newer version is there, with a link to its page (FP-06)
# v0.0.35: Initial: the About window, opened with F1 (D-059)

TITLE: str = N_("About Chrono FTP")
COPYRIGHT: str = "Copyright © 2026 Rob Vandenberg"  # the year of the first release; a name, never translated
REPOSITORY: str = "https://github.com/rob-vandenberg/chrono-ftp"
CHECK_TEXT: str = N_("Check for update")
CHECKING_TEXT: str = N_("Checking for updates…")
NEWEST_TEXT: str = N_("You have the newest version, {version}.")
COULD_NOT_REACH_TEXT: str = N_("Chrono FTP could not reach GitHub. Try again later.")
GITHUB_BUSY_TEXT: str = N_("GitHub could not answer just now. Try again later.")
NOT_READ_TEXT: str = N_("GitHub's answer could not be read. Try again later.")
NO_LICENCE_TEXT: str = N_("The licence file could not be read: {path}")
WIDTH: int = 689  # the window's first and smallest size at 100 %: the sum of its parts (the requirements, 6.1)
HEIGHT: int = 496
MARGIN: int = 18
ICON_SIZE: int = 80
ICON_GAP: int = 18  # the icon to the text lines, and to the licence field
LICENCE_WIDTH: int = 629  # the licence field with its border
LICENCE_HEIGHT: int = 302
LICENCE_PADDING: int = 12  # between its border and the text
BAR_GAP: int = 6  # the licence field to its scroll bar, which stands outside its border
BAR_WIDTH: int = 18
BUTTONS_GAP: int = 24
BUTTON_HEIGHT: int = 36
CHECK_WIDTH: int = 150
CLOSE_WIDTH: int = 100
NOTE_GAP: int = 16  # Check for update to its answer
NOTE_WIDTH: int = 360  # the answer's area: a longer answer wraps
FONT_POINTS: float = 11.0  # the whole window's font at 100 %
TITLE_SIZE: float = 1.4  # the first line, to the window's font
ARROW_WIDTH: float = 0.45  # a scroll bar arrow, to the width of the bar
ARROW_HEIGHT: float = 0.25
END_STEPS: int = 100  # End goes on to the true end at most this many times


def licence_text() -> str:
    """The text the licence field shows: the installed licence file without its hard line breaks; where it was sought, when it can't be read."""
    path = licence_file()
    try:
        return unwrapped(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return _(NO_LICENCE_TEXT).format(path=str(path))


class LicenceText(QPlainTextEdit):
    """The licence, read only; its keys scroll it: Up and Down a line, Page Up and Page Down a page, Home and End to the start and the end."""

    KEYS: dict[Qt.Key, QAbstractSlider.SliderAction] = {
        Qt.Key.Key_Up: QAbstractSlider.SliderAction.SliderSingleStepSub,
        Qt.Key.Key_Down: QAbstractSlider.SliderAction.SliderSingleStepAdd,
        Qt.Key.Key_PageUp: QAbstractSlider.SliderAction.SliderPageStepSub,
        Qt.Key.Key_PageDown: QAbstractSlider.SliderAction.SliderPageStepAdd,
        Qt.Key.Key_Home: QAbstractSlider.SliderAction.SliderToMinimum,
        Qt.Key.Key_End: QAbstractSlider.SliderAction.SliderToMaximum,
    }

    resized = Signal()  # its page, and so the page of the bar beside it, follows its height

    @override
    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        self.resized.emit()

    @override
    def keyPressEvent(self, e: QKeyEvent) -> None:
        action = self.KEYS.get(Qt.Key(e.key())) if e.modifiers() == Qt.KeyboardModifier.NoModifier else None
        if action is None:
            super().keyPressEvent(e)
            return
        bar = self.verticalScrollBar()
        bar.triggerAction(action)
        steps = 0
        while action == QAbstractSlider.SliderAction.SliderToMaximum and bar.value() < bar.maximum() and steps < END_STEPS:
            bar.triggerAction(action)  # the text is laid out as it comes into view, so its end lies further on than first known
            steps += 1


class LicenceBar(QScrollBar):
    """The licence field's scroll bar, beside the field: its two arrows are drawn here, in the handle's colour (a style sheet cannot)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Vertical, parent)
        self.arrow_colour: QColor = QColor()

    @override
    def paintEvent(self, arg__1: QPaintEvent) -> None:
        super().paintEvent(arg__1)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.arrow_colour)
        side = self.width()  # the arrow buttons are squares at the two ends
        half, high = side * ARROW_WIDTH / 2, side * ARROW_HEIGHT
        middle = side / 2
        top_tip = (side - high) / 2
        painter.drawPolygon(QPolygonF([QPointF(middle, top_tip), QPointF(middle + half, top_tip + high), QPointF(middle - half, top_tip + high)]))
        bottom_tip = self.height() - top_tip
        painter.drawPolygon(QPolygonF([QPointF(middle, bottom_tip), QPointF(middle + half, bottom_tip - high), QPointF(middle - half, bottom_tip - high)]))
        painter.end()


def _font_at_full_size(points: float, bold: bool = False) -> QFont:
    font = QFont(FAMILY)  # Noto Sans, shipped with the program (D-114)
    font.setPointSizeF(points)
    font.setBold(bold)
    return font


def about_style(colours: AboutColours) -> str:
    """The About window in the colours every Chrono program gives it, its sizes at the scale in use."""
    bar = scaled(BAR_WIDTH)
    return f"""
QDialog#About {{ background: {colours.window}; }}
QDialog#About QLabel {{ color: {colours.text}; background: transparent; }}
QPlainTextEdit#licence {{ background: {colours.field}; color: {colours.text}; border: 1px solid {colours.border}; padding: 0;
    selection-background-color: {colours.selection}; selection-color: {colours.on_selection}; }}
QScrollBar#licenceBar:vertical {{ background: {colours.field}; border: 1px solid {colours.border}; width: {bar}px; margin: {bar}px 0 {bar}px 0; }}
QScrollBar#licenceBar::handle:vertical {{ background: {colours.handle}; min-height: {scaled(24)}px; margin: {scaled(2)}px; border-radius: {scaled(3)}px; }}
QScrollBar#licenceBar::add-page:vertical, QScrollBar#licenceBar::sub-page:vertical {{ background: none; }}
QScrollBar#licenceBar::sub-line:vertical {{ background: {colours.field}; border: 1px solid {colours.border}; height: {bar}px;
    subcontrol-position: top; subcontrol-origin: margin; }}
QScrollBar#licenceBar::add-line:vertical {{ background: {colours.field}; border: 1px solid {colours.border}; height: {bar}px;
    subcontrol-position: bottom; subcontrol-origin: margin; }}
QScrollBar#licenceBar::up-arrow:vertical, QScrollBar#licenceBar::down-arrow:vertical {{ image: none; width: 0; height: 0; }}
QDialog#About QPushButton {{ color: {colours.button_text}; border: 1px solid {colours.button_outline}; border-radius: {scaled(4)}px; padding: 0 {scaled(4)}px;
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {colours.button_top}, stop: 1 {colours.button_bottom}); }}
"""


class AboutWindow(QDialog):
    """The About window. check is what Check for update does: the Updates of the main window, which says what to show next to the button
    (an empty answer: it opened a window of its own)."""

    def __init__(self, parent: QWidget | None = None, check: Callable[["AboutWindow"], None] | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("About")
        self.setWindowTitle(_(TITLE))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._check: Callable[[AboutWindow], None] | None = check
        self.icon = QLabel()
        self.title = QLabel(f"Chrono FTP {program_version()}")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.copyright = QLabel(COPYRIGHT)
        self.copyright.setTextFormat(Qt.TextFormat.PlainText)
        self.link = QLabel()
        self.link.setTextFormat(Qt.TextFormat.RichText)
        self.link.setOpenExternalLinks(True)
        self.licence = LicenceText()
        self.licence.setObjectName("licence")
        self.licence.setReadOnly(True)
        self.licence.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)  # no caret: its keys scroll it
        self.licence.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # its own bar stands beside it, outside its border
        self.licence.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.licence.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.licence.setPlainText(licence_text())
        self.bar = LicenceBar()
        self.bar.setObjectName("licenceBar")
        inner = self.licence.verticalScrollBar()
        inner.rangeChanged.connect(self._range)
        inner.valueChanged.connect(self.bar.setValue)
        self.bar.valueChanged.connect(inner.setValue)
        self.licence.resized.connect(self._steps)
        self.check_button = QPushButton(_(CHECK_TEXT))
        self.check_button.clicked.connect(self.check_now)
        self.update_note = QLabel()
        self.update_note.setTextFormat(Qt.TextFormat.PlainText)  # text from GitHub or an error: never markup
        self.update_note.setWordWrap(True)
        self.update_note.hide()
        self.close_button = QPushButton(_("Close"))
        self.close_button.setDefault(True)
        self.close_button.clicked.connect(self.accept)
        self.lines = QWidget()
        lines = QVBoxLayout(self.lines)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(0)
        lines.addWidget(self.title)
        lines.addStretch(1)
        lines.addWidget(self.copyright)
        lines.addStretch(1)
        lines.addWidget(self.link)  # line 1 at the icon's top, line 3 at its bottom, line 2 halfway (the requirements, 6.1)
        self.top = QHBoxLayout()
        self.top.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self.top.addWidget(self.lines, 0, Qt.AlignmentFlag.AlignTop)
        self.top.addStretch(1)
        self.licence_row = QHBoxLayout()
        self.licence_row.addWidget(self.licence, 1)
        self.licence_row.addWidget(self.bar)
        self.buttons = QHBoxLayout()
        self.buttons.addWidget(self.check_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.buttons.addWidget(self.update_note, 0, Qt.AlignmentFlag.AlignVCenter)
        self.buttons.addStretch(1)
        self.buttons.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.layout_of_window = QVBoxLayout(self)
        self.layout_of_window.setSpacing(0)
        self.layout_of_window.addLayout(self.top)
        fixed, least = QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum
        self.icon_gap = QSpacerItem(0, scaled(ICON_GAP), least, fixed)
        self.buttons_gap = QSpacerItem(0, scaled(BUTTONS_GAP), least, fixed)
        self.layout_of_window.addItem(self.icon_gap)
        self.layout_of_window.addLayout(self.licence_row, 1)  # the licence field takes all the extra room
        self.layout_of_window.addItem(self.buttons_gap)
        self.layout_of_window.addLayout(self.buttons)
        when_scaled(self, self._measure)
        self.resize(scaled(WIDTH), scaled(HEIGHT))
        self.licence.setFocus()

    def _measure(self) -> None:
        """Every size and the font at the scale in use, and the colours of the look in use."""
        colours = about_colours()
        font = scaled_font(_font_at_full_size(FONT_POINTS))
        self.setFont(font)
        for part in (self.copyright, self.link, self.licence, self.update_note, self.check_button, self.close_button):
            part.setFont(font)  # a text field has a font of its own in Qt: every part gets the window's 11 pt itself
        self.title.setFont(scaled_font(_font_at_full_size(FONT_POINTS * TITLE_SIZE, bold=True)))
        self.link.setText(f'<a href="{REPOSITORY}" style="color: {colours.link};">{REPOSITORY}</a>')
        self.bar.arrow_colour = QColor(colours.handle)
        margin = scaled(MARGIN)
        self.layout_of_window.setContentsMargins(margin, margin, margin, margin)
        self.icon_gap.changeSize(0, scaled(ICON_GAP), QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.buttons_gap.changeSize(0, scaled(BUTTONS_GAP), QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.layout_of_window.invalidate()
        self.top.setSpacing(scaled(ICON_GAP))
        self.licence_row.setSpacing(scaled(BAR_GAP))
        self.buttons.setSpacing(scaled(NOTE_GAP))
        icon = scaled(ICON_SIZE)
        self.icon.setFixedSize(icon, icon)
        self.icon.setPixmap(application_icon().pixmap(icon, icon))
        self.lines.setFixedHeight(icon)
        self.licence.document().setDocumentMargin(scaled(LICENCE_PADDING) - 1)  # the text 12 from the border, which is 1 itself
        self.licence.setMinimumSize(scaled(LICENCE_WIDTH), scaled(LICENCE_HEIGHT))
        self.bar.setFixedWidth(scaled(BAR_WIDTH))
        self.check_button.setFixedSize(scaled(CHECK_WIDTH), scaled(BUTTON_HEIGHT))
        self.close_button.setFixedSize(scaled(CLOSE_WIDTH), scaled(BUTTON_HEIGHT))
        self.update_note.setFixedWidth(scaled(NOTE_WIDTH))
        self.setStyleSheet(about_style(colours))
        self.setMinimumSize(scaled(WIDTH), scaled(HEIGHT))

    def _range(self, low: int, high: int) -> None:
        self.bar.setRange(low, high)
        self._steps()

    def _steps(self) -> None:
        inner = self.licence.verticalScrollBar()
        self.bar.setPageStep(inner.pageStep())
        self.bar.setSingleStep(inner.singleStep())

    def note(self, text: str) -> None:
        """The answer next to Check for update; an empty one hides it."""
        self.update_note.setText(text)
        self.update_note.setVisible(bool(text))

    def check_now(self) -> None:
        """Check for update always checks, also when the setting is Never (the requirements, section 7.2)."""
        if self._check is None:
            return
        self.check_button.setEnabled(False)
        self.note(_(CHECKING_TEXT))
        self._check(self)

    def checked(self, result: updates.UpdateCheck) -> None:
        """The answer of a check: a newer version is offered in a window of its own; otherwise said here."""
        self.check_button.setEnabled(True)
        if result.outcome == updates.AVAILABLE:
            self.note("")
        elif result.outcome == updates.NOT_INSTALLED:
            self.note(_(updates.NOT_INSTALLED_TEXT))
        else:
            self.note(_(NEWEST_TEXT).format(version=result.running))

    def failed(self, error: Exception) -> None:
        self.check_button.setEnabled(True)
        self.note(why_not_checked(error))


def why_not_checked(error: Exception) -> str:
    """What went wrong with a check, in calm words (OR-23)."""
    if isinstance(error, GitHubUnreachable):
        return _(COULD_NOT_REACH_TEXT)
    if isinstance(error, GitHubBusy):
        return _(GITHUB_BUSY_TEXT)
    if isinstance(error, updates.UpdateProblem):
        return str(error)
    return _(NOT_READ_TEXT)
