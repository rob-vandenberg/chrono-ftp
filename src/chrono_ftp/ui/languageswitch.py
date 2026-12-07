"""The language changes while Chrono FTP runs (D-115): after a change every window sets its texts again from _, no restart.

A text from _ is a Text: it knows where it came from and can be made from _ once more (core/language). Wherever the program puts a
text into a part of a window (a label, a button, a title, a tooltip, a menu, a tab, a choice, a header, the status bar), the part
notes the Text it was given, with what it set; switch() sets every noted text again from _, in the new language. A text that did not
come from _ (a name, a path, a number, what the person typed, a server's reply, a line of a log) is never noted, so it never changes:
only the program's own texts are made again, never the text that stands in a window. A part that is later given another text forgets
the one before, and a noted text that no longer stands where it was put is left alone.

Parts that ask for their texts when they paint (the lists' own headers and rows) are told to paint again. Qt's own words (Yes, No,
Cancel) come from Qt's own translation, which is swapped for the new language's. A part that puts a text together itself listens to
notifier().changed."""

from collections.abc import Callable
from pathlib import Path

import PySide6
import shiboken6
from PySide6.QtCore import QByteArray, QLibraryInfo, QObject, Qt, QTranslator, Signal
from PySide6.QtGui import QAction, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QStatusBar, QTableView,
    QTableWidget, QTabBar, QTabWidget, QTextEdit, QToolBar, QToolBox, QTreeView, QTreeWidget, QTreeWidgetItem, QWidget,
)

from chrono_ftp.core import language
from chrono_ftp.core.language import Text

# --- Version ------------------------------------------------------------
__version__ = "languageswitch.py 0.0.66"

# --- Version history ----------------------------------------------------
# v0.0.66: Redone (the owner): after a change every window sets the texts it got from _ again from _; nothing that stands in a window
#          is looked up or translated any more, so a name, a path or what the person typed never changes (D-115)
# v0.0.65: Initial release: the language changes at once, in every window, without a restart; Qt's own words too (D-115)

QT_TRANSLATIONS: str = "qtbase_{code}.qm"  # Qt's own texts, as PySide6 ships them
NOTED: str = "chronoText:"  # the start of the name of a property in which a part keeps a Text it was given, per thing it set
SOURCE_ROLE: int = Qt.ItemDataRole.UserRole.value + 0x7A11  # where a row, a choice or a header keeps the Text of its words
TIP_SOURCE_ROLE: int = SOURCE_ROLE + 1  # and of its tooltip
GETTERS: dict[str, str] = {  # what a part shows for each thing that sets a text: a noted text is set again only where it still stands
    "setWindowTitle": "windowTitle", "setToolTip": "toolTip", "setStatusTip": "statusTip", "setWhatsThis": "whatsThis",
    "setAccessibleName": "accessibleName", "setAccessibleDescription": "accessibleDescription", "setText": "text", "setTitle": "title",
    "setPlaceholderText": "placeholderText", "setSuffix": "suffix", "setPrefix": "prefix", "setSpecialValueText": "specialValueText",
    "setIconText": "iconText", "setTabText": "tabText", "setTabToolTip": "tabToolTip", "setItemText": "itemText",
    "showMessage": "currentMessage",
}

type _Method = Callable[..., object]
type _After = Callable[[object, tuple[object, ...], object], None]


class _Noted:
    """A Text kept in a part (a Python object, so Qt does not turn it into a plain string)."""

    def __init__(self, text: Text) -> None:
        self.text: Text = text


class _Labels:
    """The Texts of the columns of a header, kept as one list (None where a column's words did not come from _)."""

    def __init__(self, texts: list[Text | None]) -> None:
        self.texts: list[Text | None] = texts


class _Notifier(QObject):
    changed = Signal()  # after every window set its texts again: for a part that puts a text together itself


class _State:
    notifier: _Notifier | None = None
    qt_translator: QTranslator | None = None
    installed: bool = False


def notifier() -> _Notifier:
    if _State.notifier is None:
        _State.notifier = _Notifier()
    return _State.notifier


def qt_translations_folders() -> list[Path]:
    """Where Qt's own translations may stand: where Qt says, and where PySide6 keeps them on Linux and on Windows."""
    package = Path(PySide6.__file__).resolve().parent
    return [Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)), package / "Qt" / "translations", package / "translations"]


def install_qt_translation(application: QApplication, code: str) -> QTranslator | None:
    """Qt's own words in the language of the program, in place of the ones before: nl_BE first, then nl. A language Qt has no file for
    keeps them in US English."""
    if _State.qt_translator is not None:
        application.removeTranslator(_State.qt_translator)
        _State.qt_translator = None
    if code == language.DEFAULT_LANGUAGE:
        return None
    for name in dict.fromkeys((code, code.split("_")[0])):
        for folder in qt_translations_folders():
            translator = QTranslator(application)
            if translator.load(str(folder / QT_TRANSLATIONS.format(code=name))):
                application.installTranslator(translator)
                _State.qt_translator = translator
                return translator
    return None


# --- noting the texts a part is given ------------------------------------------------------------------------------------------


def _held(value: object) -> _Noted | None:
    return _Noted(value) if isinstance(value, Text) else None


def _note(part: QObject, setter: str, value: object, index: int | None = None) -> None:
    """The part keeps the Text it was given for this setter (and index); any other text makes it forget the one before."""
    key = NOTED + setter + ("" if index is None else f":{index}")
    if isinstance(value, Text):
        part.setProperty(key, _Noted(value))
    elif part.property(key) is not None:
        part.setProperty(key, None)


def _note_item(item: QListWidgetItem | QTreeWidgetItem | QStandardItem, value: object, column: int = 0) -> None:
    if isinstance(item, QTreeWidgetItem):
        item.setData(column, SOURCE_ROLE, _held(value))
    elif isinstance(item, QStandardItem):
        item.setData(_held(value), SOURCE_ROLE)
    else:
        item.setData(SOURCE_ROLE, _held(value))


def _wrap(kind: type, name: str, after: _After) -> None:
    """kind.name does what it did, and then after(part, arguments, result)."""
    original: _Method = getattr(kind, name)

    def wrapped(part: object, *arguments: object) -> object:
        result = original(part, *arguments)
        after(part, arguments, result)
        return result

    setattr(kind, name, wrapped)


def _setter(kind: type, name: str, text_at: int = 0, index_at: int | None = None) -> None:
    def after(part: object, arguments: tuple[object, ...], _result: object) -> None:
        if isinstance(part, QObject) and len(arguments) > text_at:
            index = arguments[index_at] if index_at is not None and len(arguments) > index_at else None
            _note(part, name, arguments[text_at], index if isinstance(index, int) else None)

    _wrap(kind, name, after)


def _made_with_text(kind: type, setter: str) -> None:
    """A part made with a text (QLabel(text), QAction(icon, text, parent)): noted as if setter had set it."""
    def after(part: object, arguments: tuple[object, ...], _result: object) -> None:
        texts = [value for value in arguments if isinstance(value, Text)]
        if isinstance(part, QObject) and texts:
            _note(part, setter, texts[0])

    _wrap(kind, "__init__", after)


def _returns_part_with_text(kind: type, name: str, setter: str) -> None:
    """menu.addAction(text), box.addButton(text, role): the part it makes is noted with the text."""
    def after(_part: object, arguments: tuple[object, ...], result: object) -> None:
        texts = [value for value in arguments if isinstance(value, Text)]
        if isinstance(result, QObject) and texts:
            _note(result, setter, texts[0])

    _wrap(kind, name, after)


def _combo_item_added(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QComboBox):
        texts = [value for value in arguments if isinstance(value, str)]
        if texts:
            part.setItemData(part.count() - 1, _held(texts[0]), SOURCE_ROLE)


def _combo_item_inserted(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QComboBox) and arguments and isinstance(arguments[0], int):
        texts = [value for value in arguments[1:] if isinstance(value, str)]
        if texts:
            part.setItemData(arguments[0], _held(texts[0]), SOURCE_ROLE)


def _combo_items_added(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QComboBox) and arguments and isinstance(arguments[0], list):
        values: list[object] = list(arguments[0])
        first = part.count() - len(values)
        for offset, value in enumerate(values):
            part.setItemData(first + offset, _held(value), SOURCE_ROLE)


def _combo_text_set(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QComboBox) and len(arguments) >= 2 and isinstance(arguments[0], int):
        part.setItemData(arguments[0], _held(arguments[1]), SOURCE_ROLE)


def _combo_tip_set(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QComboBox) and len(arguments) >= 3 and arguments[2] == Qt.ItemDataRole.ToolTipRole and isinstance(arguments[0], int):
        part.setItemData(arguments[0], _held(arguments[1]), TIP_SOURCE_ROLE)


def _tab_added(part: object, arguments: tuple[object, ...], result: object) -> None:
    """addTab(page, text), addTab(page, icon, text), insertTab(index, page, text): noted by the index it got."""
    if isinstance(part, (QTabWidget, QTabBar)) and isinstance(result, int):
        texts = [value for value in arguments if isinstance(value, str)]
        if texts:
            _note(part, "setTabText", texts[-1], result)


def _list_added(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if not isinstance(part, QListWidget) or not arguments:
        return
    values: list[object] = list(arguments[0]) if isinstance(arguments[0], list) else [arguments[0]]
    first = part.count() - len(values)
    for offset, value in enumerate(values):
        item = part.item(first + offset)
        if item is not None and isinstance(value, str):
            _note_item(item, value)


def _item_made(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, (QListWidgetItem, QStandardItem)):
        texts = [value for value in arguments if isinstance(value, str)]
        if texts:
            _note_item(part, texts[0])
    elif isinstance(part, QTreeWidgetItem):
        for value in arguments:
            if isinstance(value, list):
                for column, text in enumerate(list[object](value)):
                    _note_item(part, text, column)
                return


def _item_text_set(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QTreeWidgetItem) and len(arguments) >= 2 and isinstance(arguments[0], int):
        _note_item(part, arguments[1], arguments[0])
    elif isinstance(part, (QListWidgetItem, QStandardItem)) and arguments:
        _note_item(part, arguments[0])


def _header_labels(part: object, arguments: tuple[object, ...], _result: object) -> None:
    if isinstance(part, QObject) and arguments and isinstance(arguments[0], list):
        labels: list[object] = list(arguments[0])
        part.setProperty(NOTED + "headers", _Labels([label if isinstance(label, Text) else None for label in labels]))


def _form_row(part: object, arguments: tuple[object, ...], _result: object) -> None:
    """addRow(text, field) makes its own label: that label is noted with the text."""
    if isinstance(part, QFormLayout) and arguments and isinstance(arguments[0], Text):
        item = part.itemAt(part.rowCount() - 1, QFormLayout.ItemRole.LabelRole)
        label = item.widget() if item is not None else None
        if isinstance(label, QLabel):
            _note(label, "setText", arguments[0])


def install() -> None:
    """Every part of Qt the program gives texts to notes the Texts it gets; once, before the first window is made."""
    if _State.installed:
        return
    _State.installed = True
    for name in ("setWindowTitle", "setToolTip", "setStatusTip", "setWhatsThis", "setAccessibleName", "setAccessibleDescription"):
        _setter(QWidget, name)
    for kind, name in ((QLabel, "setText"), (QAbstractButton, "setText"), (QGroupBox, "setTitle"), (QMenu, "setTitle"),
                       (QLineEdit, "setPlaceholderText"), (QTextEdit, "setPlaceholderText"), (QPlainTextEdit, "setPlaceholderText"),
                       (QSpinBox, "setSuffix"), (QSpinBox, "setPrefix"), (QSpinBox, "setSpecialValueText"), (QDoubleSpinBox, "setSuffix"),
                       (QDoubleSpinBox, "setSpecialValueText"), (QAction, "setText"), (QAction, "setToolTip"), (QAction, "setStatusTip"),
                       (QAction, "setIconText"), (QStatusBar, "showMessage")):
        _setter(kind, name)
    for kind in (QTabWidget, QTabBar):
        _setter(kind, "setTabText", 1, 0)
        _setter(kind, "setTabToolTip", 1, 0)
        _wrap(kind, "addTab", _tab_added)
        _wrap(kind, "insertTab", _tab_added)
    _setter(QToolBox, "setItemText", 1, 0)
    for kind, setter in ((QLabel, "setText"), (QPushButton, "setText"), (QCheckBox, "setText"), (QRadioButton, "setText"),
                         (QGroupBox, "setTitle"), (QAction, "setText"), (QMenu, "setTitle")):
        _made_with_text(kind, setter)
    for kind, name, setter in ((QMenu, "addAction", "setText"), (QMenu, "addMenu", "setTitle"), (QToolBar, "addAction", "setText"),
                               (QDialogButtonBox, "addButton", "setText")):
        _returns_part_with_text(kind, name, setter)
    _wrap(QComboBox, "addItem", _combo_item_added)
    _wrap(QComboBox, "insertItem", _combo_item_inserted)
    _wrap(QComboBox, "addItems", _combo_items_added)
    _wrap(QComboBox, "setItemText", _combo_text_set)
    _wrap(QComboBox, "setItemData", _combo_tip_set)
    _wrap(QListWidget, "addItem", _list_added)
    _wrap(QListWidget, "addItems", _list_added)
    for kind in (QListWidgetItem, QTreeWidgetItem, QStandardItem):
        _wrap(kind, "__init__", _item_made)
        _wrap(kind, "setText", _item_text_set)
    _wrap(QTreeWidget, "setHeaderLabels", _header_labels)
    _wrap(QTableWidget, "setHorizontalHeaderLabels", _header_labels)
    _wrap(QStandardItemModel, "setHorizontalHeaderLabels", _header_labels)
    _wrap(QFormLayout, "addRow", _form_row)


# --- setting them again ----------------------------------------------------------------------------------------------------------


def _noted(value: object) -> Text | None:
    return value.text if isinstance(value, _Noted) else None


def _again_in(part: QObject) -> None:
    """Every text the part noted, set again from _, where the part still shows it."""
    for name in part.dynamicPropertyNames():
        key = bytes(name.data()).decode("utf-8", "replace") if isinstance(name, QByteArray) else str(name)
        if not key.startswith(NOTED):
            continue
        noted = part.property(key)
        if isinstance(noted, _Labels):
            _headers_again(part, noted)
            continue
        text = _noted(noted)
        if text is not None:
            setter, _colon, index = key[len(NOTED):].partition(":")
            _set_again(part, setter, int(index) if index.isdecimal() else None, text)


def _set_again(part: QObject, setter: str, index: int | None, text: Text) -> None:
    read: _Method | None = getattr(part, GETTERS.get(setter, ""), None)
    write: _Method | None = getattr(part, setter, None)
    if read is None or write is None:
        return
    if (read() if index is None else read(index)) != text:
        return  # it shows something else now, put there without _: left as it is
    if index is None:
        write(text.again())
    else:
        write(index, text.again())


def _headers_again(part: QObject, labels: _Labels) -> None:
    for column, text in enumerate(labels.texts):
        if text is None:
            continue
        if isinstance(part, QTreeWidget):
            header = part.headerItem()
            if header is not None and header.text(column) == text:
                header.setText(column, text.again())
        elif isinstance(part, (QTableWidget, QStandardItemModel)):
            item = part.horizontalHeaderItem(column)
            if item is not None and item.text() == text:
                item.setText(text.again())


def _item_again(item: QListWidgetItem | QTreeWidgetItem | QStandardItem, column: int = 0) -> None:
    if isinstance(item, QTreeWidgetItem):
        text = _noted(item.data(column, SOURCE_ROLE))
        if text is not None and item.text(column) == text:
            item.setText(column, text.again())
        return
    text = _noted(item.data(SOURCE_ROLE))
    if text is not None and item.text() == text:
        item.setText(text.again())


def _view_again(view: QAbstractItemView) -> None:
    """The rows and headers of a list that came from _; a list that asks its model for its texts paints again."""
    if isinstance(view, QListWidget):
        for row in range(view.count()):
            item = view.item(row)
            if item is not None:
                _item_again(item)
    elif isinstance(view, QTreeWidget):
        pending: list[QTreeWidgetItem | None] = [view.topLevelItem(index) for index in range(view.topLevelItemCount())]
        while pending:
            item = pending.pop()
            if item is None:
                continue
            for column in range(item.columnCount()):
                _item_again(item, column)
            pending.extend(item.child(index) for index in range(item.childCount()))
    model = view.model()
    if isinstance(model, QStandardItemModel):
        _again_in(model)
        for row in range(model.rowCount()):
            for column in range(model.columnCount()):
                item = model.item(row, column)
                if item is not None:
                    _item_again(item)
    else:
        header = view.header() if isinstance(view, QTreeView) else view.horizontalHeader() if isinstance(view, QTableView) else None
        if model is not None and header is not None and header.count() > 0:
            model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, header.count() - 1)  # its own headers are asked again
    view.viewport().update()


def _combo_again(box: QComboBox) -> None:
    for index in range(box.count()):
        text = _noted(box.itemData(index, SOURCE_ROLE))
        if text is not None and box.itemText(index) == text:
            box.setItemText(index, text.again())
        tip = _noted(box.itemData(index, TIP_SOURCE_ROLE))
        if tip is not None and box.itemData(index, Qt.ItemDataRole.ToolTipRole) == tip:
            box.setItemData(index, tip.again(), Qt.ItemDataRole.ToolTipRole)


def set_texts_again(application: QApplication) -> None:
    """Every window sets the texts it got from _ again from _: its parts, its actions, its lists, its choices."""
    actions: set[QAction] = set()
    for widget in application.allWidgets():
        if not shiboken6.isValid(widget):
            continue  # a part another part let go of meanwhile
        _again_in(widget)
        if isinstance(widget, QComboBox):
            _combo_again(widget)
        elif isinstance(widget, QAbstractItemView):
            _view_again(widget)
        actions.update(widget.actions())
        actions.update(widget.findChildren(QAction, "", Qt.FindChildOption.FindDirectChildrenOnly))
    for action in actions:
        if shiboken6.isValid(action):
            _again_in(action)


def switch(application: QApplication, code: str) -> bool:
    """Puts this language in use at once, everywhere. True when the language changed."""
    was = language.in_use()
    if code == was or language.start(code) == was:
        return False  # the same, or a language without a file: US English, as at start (OR-15)
    install_qt_translation(application, language.in_use())  # Qt tells its own parts itself (LanguageChange)
    set_texts_again(application)
    notifier().changed.emit()
    return True
