from typing import cast, overload, override

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QStyle, QStyleFactory, QStyleHintReturn, QStyleOption, QWidget

from chrono_ftp.core import colours, platforms
from chrono_ftp.ui.icons import icon
from chrono_ftp.ui.windowkinds import dress
from chrono_ftp.ui.scaling import ScaledStyle, scaled

# --- Version ------------------------------------------------------------
__version__ = "theme.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: The arrow at the end of a toolbar that is too narrow is ours, in the colour of the text: Qt's own is black, also on the dark look (D-125)
# v0.0.65: On Linux the buttons of every button row and message box have the program's own Breeze icons in the colour of the text,
#          as in Chrono Mail; the marks of message boxes too. Windows shows no icons on buttons, as Windows does itself (D-114)
# v0.0.61: The program's style is drawn at the UI scaling, the menus' room too (D-113)
# v0.0.51: The line round a tick box and a radio button is drawn in a colour of ours, so an empty box can be seen on the dark look too
# v0.0.49: The look in use, dark or light, and the look the desktop asks for; the menu style is built each time a menu opens, so a
#          menu after a change of look is drawn in the new colours (FQ-04)
# v0.0.30: The menu style is given to each menu, never to the whole program: there it kept the right side grey; a visible border
# v0.0.29: Menus with a border, room around them and roomy items, as in Chrono Mail
# v0.0.3: Initial: the neutral look of the program; nothing comes from the platform (OR-9)


# The program's own icon for each standard icon of the buttons of dialog boxes and the marks of message boxes, as Chrono Mail has them
# (D-114): the names a desktop icon theme would be asked for. Fusion asks no icon for the six after Open; they get the nearest Breeze one.
STANDARD_ICONS: dict[QStyle.StandardPixmap, str] = {
    QStyle.StandardPixmap.SP_DialogOkButton: "dialog-ok-apply",
    QStyle.StandardPixmap.SP_DialogCancelButton: "dialog-cancel",
    QStyle.StandardPixmap.SP_DialogSaveButton: "document-save",
    QStyle.StandardPixmap.SP_DialogCloseButton: "window-close",
    QStyle.StandardPixmap.SP_DialogApplyButton: "dialog-ok-apply",
    QStyle.StandardPixmap.SP_DialogYesButton: "dialog-ok-apply",
    QStyle.StandardPixmap.SP_DialogNoButton: "dialog-cancel",
    QStyle.StandardPixmap.SP_DialogResetButton: "edit-clear",
    QStyle.StandardPixmap.SP_DialogDiscardButton: "edit-delete",
    QStyle.StandardPixmap.SP_DialogHelpButton: "help-contents",
    QStyle.StandardPixmap.SP_DialogOpenButton: "folder-open",
    QStyle.StandardPixmap.SP_DialogYesToAllButton: "dialog-ok-apply",
    QStyle.StandardPixmap.SP_DialogNoToAllButton: "dialog-cancel",
    QStyle.StandardPixmap.SP_DialogSaveAllButton: "document-save-all",
    QStyle.StandardPixmap.SP_DialogAbortButton: "process-stop",
    QStyle.StandardPixmap.SP_DialogRetryButton: "view-refresh",
    QStyle.StandardPixmap.SP_DialogIgnoreButton: "go-next",
    QStyle.StandardPixmap.SP_MessageBoxInformation: "dialog-information",
    QStyle.StandardPixmap.SP_MessageBoxWarning: "dialog-warning",
    QStyle.StandardPixmap.SP_MessageBoxCritical: "dialog-error",
    QStyle.StandardPixmap.SP_MessageBoxQuestion: "dialog-question",
}
TOOLBAR_ARROW: str = "arrow-right-double"
BUTTON_ICONS: bool = not platforms.WINDOWS  # Windows shows no icons on buttons (the owner, 7 December 2026)

DESKTOP_LOOKS: dict[Qt.ColorScheme, str] = {Qt.ColorScheme.Light: colours.LIGHT, Qt.ColorScheme.Dark: colours.DARK}


def menu_style() -> str:
    """For menus only (menus.open_menu): on the whole program it stops the connection colour from showing. Built each time a menu
    opens, so a menu opened after a change of look is drawn in the look in use (FQ-04)."""
    return (
        f"QMenu {{ background: {colours.MENU_BACKGROUND}; border: 1px solid {colours.MENU_BORDER}; padding: {scaled(4)}px; }}\n"
        f"QMenu::item {{ padding: {scaled(6)}px {scaled(28)}px {scaled(6)}px {scaled(22)}px; border-radius: {scaled(3)}px; }}\n"
        "QMenu::item:selected { background: palette(highlight); color: palette(highlighted-text); }\n"
        f"QMenu::item:disabled {{ color: {colours.DISABLED_TEXT}; }}\n"
        f"QMenu::separator {{ height: 1px; background: palette(mid); margin: {scaled(4)}px {scaled(8)}px; }}\n"
    )


def desktop_look(application: QApplication) -> str:
    """The look this desktop asks for. A desktop that says nothing means the dark look, the look Chrono FTP always had."""
    return DESKTOP_LOOKS.get(application.styleHints().colorScheme(), colours.DARK)


def look_wanted(chosen: str, application: QApplication) -> str:
    """The look to use for a setting of dark, light or the desktop's own (FQ-04)."""
    return desktop_look(application) if chosen == colours.FOLLOW_DESKTOP else (chosen if chosen in colours.LOOKS else colours.DARK)


class OwnTickBoxes(ScaledStyle):
    """The line round a tick box and a radio button, in a colour of ours (OR-9). Fusion works that line out from the window colour
    alone — measured: no other colour of the palette changes it — and it darkens the window, so on a dark window the line is all but
    the window itself and an empty box cannot be seen (OR-22). The style draws the box as before; we draw its line over it."""

    @overload
    def polish(self, app: QApplication, /) -> None: ...
    @overload
    def polish(self, widget: QWidget, /) -> None: ...
    @overload
    def polish(self, arg__1: Qt.GlobalColor | QColor | QPalette, /) -> None: ...
    @override
    def polish(self, target: QApplication | QWidget | Qt.GlobalColor | QColor | QPalette, /) -> None:
        """Every window is met here once, before it first shows: sorted as a window or a dialog box, and scaled with the UI scaling
        from then on (D-113, D-114)."""
        super().polish(target)
        if isinstance(target, QWidget):
            dress(target)

    @override
    def styleHint(self, hint: QStyle.StyleHint, option: QStyleOption | None = None, widget: QWidget | None = None, returnData: QStyleHintReturn | None = None) -> int:  # noqa: N802, N803 - Qt's names
        if hint == QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons:
            return 1 if BUTTON_ICONS else 0  # decided here, never by the desktop: the same on every Linux desktop
        return super().styleHint(hint, option, widget, returnData)

    @override
    def standardIcon(self, standardIcon: QStyle.StandardPixmap, option: QStyleOption | None = None, widget: QWidget | None = None) -> QIcon:  # noqa: N802, N803 - Qt's names
        if standardIcon == QStyle.StandardPixmap.SP_ToolBarHorizontalExtensionButton:
            return icon(TOOLBAR_ARROW)
        name = STANDARD_ICONS.get(standardIcon) if BUTTON_ICONS else None
        return icon(name) if name is not None else super().standardIcon(standardIcon, option, widget)

    @override
    def drawPrimitive(self, element: QStyle.PrimitiveElement, option: QStyleOption, painter: QPainter, widget: QWidget | None = None) -> None:
        super().drawPrimitive(element, option, painter, widget)
        if element not in (QStyle.PrimitiveElement.PE_IndicatorCheckBox, QStyle.PrimitiveElement.PE_IndicatorRadioButton):
            return
        box = cast(QRect, option.rect)  # the stub of QStyleOption gives its fields no type
        line = QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5)  # a whole pixel wide, inside the box the style drew
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(colours.TICK_BOX_EDGE), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if element == QStyle.PrimitiveElement.PE_IndicatorRadioButton:
            painter.drawEllipse(line)
        else:
            painter.drawRoundedRect(line, 2, 2)
        painter.restore()


def neutral_palette() -> QPalette:
    roles: dict[QPalette.ColorRole, str] = {
        QPalette.ColorRole.Window: colours.WINDOW,
        QPalette.ColorRole.WindowText: colours.TEXT,
        QPalette.ColorRole.Base: colours.PANEL,
        QPalette.ColorRole.AlternateBase: colours.PANEL_ALTERNATIVE,
        QPalette.ColorRole.Text: colours.TEXT,
        QPalette.ColorRole.PlaceholderText: colours.MUTED_TEXT,
        QPalette.ColorRole.Button: colours.BUTTON,
        QPalette.ColorRole.ButtonText: colours.TEXT,
        QPalette.ColorRole.ToolTipBase: colours.BUTTON,
        QPalette.ColorRole.ToolTipText: colours.TEXT,
        QPalette.ColorRole.Highlight: colours.SELECTION,
        QPalette.ColorRole.HighlightedText: colours.ON_SELECTION,
        QPalette.ColorRole.Accent: colours.SELECTION,
        QPalette.ColorRole.BrightText: colours.ON_SELECTION,
        QPalette.ColorRole.Link: colours.LINK,
        QPalette.ColorRole.LinkVisited: colours.LINK_VISITED,
        QPalette.ColorRole.Light: colours.BEVEL_LIGHT,
        QPalette.ColorRole.Midlight: colours.BEVEL_MIDLIGHT,
        QPalette.ColorRole.Mid: colours.BEVEL_MID,
        QPalette.ColorRole.Dark: colours.BEVEL_DARK,
        QPalette.ColorRole.Shadow: colours.BEVEL_SHADOW,
    }
    palette = QPalette()
    for role, colour in roles.items():
        palette.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colours.DISABLED_TEXT))
    return palette


def apply(application: QApplication, look: str = colours.DARK) -> None:
    """Puts the look in use and gives the program its palette. Called again when the look changes: Qt repaints every window (FQ-04)."""
    colours.use(look)
    application.setStyle(OwnTickBoxes(QStyleFactory.create("Fusion")))
    application.setPalette(neutral_palette())
