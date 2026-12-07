"""Windows and dialog boxes (D-114). A true dialog box asks one question or gives one piece of information and has no field to type in;
every other window of the program is a window. The one list that says which is which is DIALOG_BOXES.

A window can be resized by dragging and has only a close button on its title bar. It remembers its size (kept at 100 %, so it follows
the UI scaling) and its place, in window.json; a place on a screen that is no longer there gives way to the middle of the main window.

A dialog box has a fixed size, the size its contents ask for, so it follows the UI scaling; it opens in the middle of the main window, remembers nothing and has only a
close button on its title bar.

Every window is met once, before it first shows, where the program's style polishes it (theme.OwnTickBoxes.polish)."""

from typing import override

from PySide6.QtCore import QByteArray, QDataStream, QEvent, QObject, QPoint, QRect, QSizeF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QLayout, QMainWindow, QMessageBox, QWidget

from chrono_ftp.ui.scaling import WindowSize, factor, own_size, scale_window

# --- Version ------------------------------------------------------------
__version__ = "windowkinds.py 1.0.68"

# --- Version history ----------------------------------------------------
# v1.0.68: A window keeps its place with Qt's saveGeometry and restoreGeometry, as every other Chrono program, so it no longer climbs by
#          its title bar; its size stays at 100 %; a place of before is still read (D-114)
# v1.0.67: The three update windows are dialog boxes (D-117)
# v0.0.65: Initial release: windows and dialog boxes sorted; windows remember their size and place, dialog boxes are fixed and centred,
#          only a close button on every title bar (D-114)

DIALOG_BOXES: frozenset[str] = frozenset({
    # The class names of the true dialog boxes; every other window is a window. A message box is one too, whatever it is called.
    "QMessageBox",  # every message box of the program
    "OverwriteDialog",  # the question what to do with a file that is already there
    "HostKeyDialog",  # a server's new host key
    "Countdown",  # the countdown after the queue
    "UpdateAvailableWindow",  # a newer version, Download, Skip this update or Cancel (D-117)
    "UpdateDownloadedWindow",  # the update is downloaded: Install or Close
    "UpdateInstalledWindow",  # Linux, after the install: Restart or Close
})
PLACE_PREFIX: str = "place:"  # a window's size at 100 % and its place in window.json: "place:LogWindow" = "width,height;<geometry>"
PLACE_PARTS: int = 4  # the form of 1.0.67 and before: "x,y,width,height", the corner of the frame, still read
GEOMETRY_SEPARATOR: str = ";"  # the size at 100 %, then Qt's saveGeometry in base64: the frame and the inside apart, as every Chrono program keeps them
LONGEST_GEOMETRY: int = 400  # base64 characters: Qt's saved geometry is far shorter; a longer one is damaged (OR-15)
GEOMETRY_MAGIC: int = 0x1D9D0CB  # the first number of Qt's saved geometry
BASE64: frozenset[str] = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")
LARGEST_PLACE: int = 1_000_000  # a number in window.json beyond this is damaged, never a place (OR-15)
TITLE_BAR: Qt.WindowType = (Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint | Qt.WindowType.WindowTitleHint
                            | Qt.WindowType.WindowCloseButtonHint)  # only a close button: no minimize, no maximize, no help


class _Kept:
    places: dict[str, str] = {}  # what window.json holds, and what the windows of this run have written into it


def is_dialog_box(window: QWidget) -> bool:
    return isinstance(window, QMessageBox) or type(window).__name__ in DIALOG_BOXES


def load(state: dict[str, str]) -> None:
    """The places window.json holds, read once at start."""
    _Kept.places = {name: value for name, value in state.items() if name.startswith(PLACE_PREFIX)}


def saved() -> dict[str, str]:
    """The places to write into window.json."""
    return dict(_Kept.places)


def forget() -> None:
    """Clean Up Stored Data removed them: nothing of before comes back."""
    _Kept.places = {}


def _number(part: str) -> int | None:
    if not part.lstrip("-").isdecimal() or len(part) > len(str(LARGEST_PLACE)):
        return None
    return int(part)


def _place(text: str) -> tuple[QPoint | QByteArray, QSizeF] | None:
    """A saved place: Qt's saved geometry (or, from 1.0.67 and before, the corner of the frame) and the size at 100 %; None when damaged,
    and the window opens as a new one would."""
    size_text, separator, geometry = text.partition(GEOMETRY_SEPARATOR)
    parts = size_text.split(",")
    if separator:
        if len(parts) != 2 or not geometry or len(geometry) > LONGEST_GEOMETRY or not set(geometry) <= BASE64:
            return None
        where: QPoint | QByteArray = QByteArray.fromBase64(geometry.encode("ascii"))
        numbers = [_number(part) for part in parts]
    else:
        if len(parts) != PLACE_PARTS:
            return None
        numbers = [_number(part) for part in parts]
        if numbers[0] is None or numbers[1] is None:
            return None
        where = QPoint(numbers[0], numbers[1])
        numbers = numbers[2:]
    width, height = numbers
    if width is None or height is None or not 0 < width <= LARGEST_PLACE or not 0 < height <= LARGEST_PLACE:
        return None
    return where, QSizeF(width, height)


def main_window() -> QWidget | None:
    application = QApplication.instance()
    if not isinstance(application, QApplication):
        return None
    for widget in application.topLevelWidgets():
        if isinstance(widget, QMainWindow) and widget.isVisible():
            return widget
    return None


def centred(window: QWidget) -> None:
    """In the middle of the main window; without one, in the middle of the screen."""
    main = main_window()
    middle = main.frameGeometry().center() if main is not None else None
    if middle is None:
        screen = window.screen()
        if screen is None:
            return
        middle = screen.availableGeometry().center()
    window.move(middle - QRect(QPoint(0, 0), window.frameGeometry().size()).center())


def _saved_frame(geometry: QByteArray) -> QRect | None:
    """The frame in Qt's saved geometry: after its magic number and its two version numbers (QWidget.saveGeometry); None when damaged."""
    stream = QDataStream(geometry)
    stream.setVersion(QDataStream.Version.Qt_4_0)
    if stream.readUInt32() != GEOMETRY_MAGIC:
        return None
    stream.readUInt16()
    stream.readUInt16()
    frame = QRect()
    stream >> frame  # type: ignore[operator]
    return frame if stream.status() == QDataStream.Status.Ok and frame.isValid() else None


def _on_a_screen(place: QPoint, size: QSizeF) -> bool:
    """The middle of the window is on a screen that is there now."""
    middle = place + QPoint(round(size.width() * factor()) // 2, round(size.height() * factor()) // 2)
    return QGuiApplication.screenAt(middle) is not None


class WindowPlace(QObject):
    """A window: its size at 100 % and its place come back when it opens, and are kept whenever it is moved, resized or closed."""

    def __init__(self, window: QWidget, size: WindowSize) -> None:
        super().__init__(window)
        self.window: QWidget = window
        self.size: WindowSize = size
        self.name: str = PLACE_PREFIX + type(window).__name__
        self.shown: bool = False
        window.installEventFilter(self)

    def _first_show(self) -> None:
        found = _place(_Kept.places.get(self.name, ""))
        if found is not None:
            where, at_full_size = found
            self.size.at_full_size = at_full_size
            if isinstance(where, QByteArray):
                frame = _saved_frame(where)
                if frame is not None and QGuiApplication.screenAt(frame.center()) is not None:  # Qt would pull it onto another screen itself
                    self.size.fitting = True  # the place restored is no size the person gave
                    restored = self.window.restoreGeometry(where)
                    self.size.fitting = False
                    if restored:
                        self.size.fit()  # its size at 100 % times the scale in use; its place stays
                        return
            elif _on_a_screen(where, at_full_size):
                self.size.fit()
                self.window.move(where)
                return
            self.size.fit()
        centred(self.window)

    def keep(self, window: QWidget) -> None:
        if not self.shown or window.isMaximized() or window.isMinimized():
            return
        at_full_size = QSizeF(window.size()) / factor()  # the window's own: this filter may hear of a resize before WindowSize does
        geometry = bytes(window.saveGeometry().toBase64().data()).decode("ascii")
        _Kept.places[self.name] = f"{round(at_full_size.width())},{round(at_full_size.height())}{GEOMETRY_SEPARATOR}{geometry}"

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind == QEvent.Type.Show and not self.shown:
            self._first_show()
            self.shown = True
        elif isinstance(watched, QWidget) and (kind == QEvent.Type.Hide or (kind in (QEvent.Type.Move, QEvent.Type.Resize) and watched.isVisible())):
            self.keep(watched)  # the window as the event names it: while the program closes, the one kept here may be gone already
        return super().eventFilter(watched, event)


class DialogBoxPlace(QObject):
    """A dialog box: in the middle of the main window each time it opens."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.window: QWidget = window
        window.installEventFilter(self)

    @override
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show:
            centred(self.window)
        return super().eventFilter(watched, event)


def _title_bar(window: QWidget) -> None:
    """Only a close button. Set on the window and on its native window, which may already have been made by now."""
    flags = TITLE_BAR | (window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    if window.windowFlags() == flags:
        return
    window.overrideWindowFlags(flags)
    handle = window.windowHandle()
    if handle is not None:
        handle.setFlags(flags)


def dress(window: QWidget) -> None:
    """A window or dialog box of the program, met before it first shows: its title bar, its size and its place. Once only."""
    if not isinstance(window, QDialog) or not window.isWindow():
        return
    if is_dialog_box(window):
        if window.findChild(DialogBoxPlace, "", Qt.FindChildOption.FindDirectChildrenOnly) is not None:
            return
        _title_bar(window)
        layout = window.layout()
        if layout is not None and not isinstance(window, QMessageBox):  # a message box keeps its size fixed itself
            layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)  # always the size its contents ask: at every UI scaling
        DialogBoxPlace(window)
        return
    if own_size(window) is not None:
        return
    scale_window(window)
    size = own_size(window)
    _title_bar(window)
    if size is not None:
        WindowPlace(window, size)
