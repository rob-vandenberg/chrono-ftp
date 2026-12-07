"""The language changes while Chrono FTP runs (D-115): every text it shows comes in the new language at once, no restart.

Every text constant is looked up where it is used (core/language), so whatever the program shows from now on is in the new language.
What it already shows is put into it here: every text of every window, menu, toolbar and tab that is exactly a text of the program in
the old language, or a sentence of the program with its fields filled in, becomes that text in the new language; the fields keep what
the program put in them (a file name stays the file name). What the person typed, names of files and folders, server replies and
lines already in a log are never texts of the program and stay as they are. Qt's own words (Yes, No, Cancel) come from Qt's own
translation, which is swapped for the new language's.

A part that shows the person's own words where a text of the program could stand (the tabs, named after connections) is marked with
keep_words() and left alone; a list whose rows are words of the program is marked with program_words()."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import PySide6
import shiboken6
from PySide6.QtCore import QLibraryInfo, QObject, Qt, QTranslator, Signal
from PySide6.QtGui import QAction, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QGroupBox, QLabel, QLineEdit, QListWidget, QMenu,
    QPlainTextEdit, QTabBar, QTableView, QTableWidget, QTabWidget, QTextEdit, QToolBox, QTreeView, QTreeWidget, QWidget,
)

from chrono_ftp.core import language

# --- Version ------------------------------------------------------------
__version__ = "languageswitch.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Initial release: the language changes at once, in every window, without a restart; Qt's own words too (D-115)

QT_TRANSLATIONS: str = "qtbase_{code}.qm"  # Qt's own texts, as PySide6 ships them
KEEP_WORDS: str = "chronoKeepWords"  # a part that shows the person's own words: never put into another language
PROGRAM_WORDS: str = "chronoProgramWords"  # a list whose rows are words of the program: put into the new language with the rest
SAMPLE_COUNTS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 11, 21, 22, 101, 111)  # enough to meet every form of a sentence with a number
_FIELD: re.Pattern[str] = re.compile(r"\{\{|\}\}|\{([^{}!:]*)(?:![rsa])?(?::[^{}]*)?\}")


def keep_words(part: QWidget) -> None:
    part.setProperty(KEEP_WORDS, True)


def program_words(part: QWidget) -> None:
    part.setProperty(PROGRAM_WORDS, True)


class _Notifier(QObject):
    changed = Signal()  # after every window shows the new language: for a part that puts a text together itself


class _State:
    notifier: _Notifier | None = None
    qt_translator: QTranslator | None = None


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


@dataclass(frozen=True)
class _Sentence:
    """A text of the program with fields, as it read in the old language: what it matches, and how to write it in the new one."""

    pattern: re.Pattern[str]
    fields: tuple[str, ...]  # the names of its fields in the order of the pattern's groups ("0", "1" for {} without a name)
    literal: int  # how much of it is fixed words: the sentence that says the most wins
    msgid: str
    plural: tuple[str, str] | None


def _sentence(old: str, msgid: str, plural: tuple[str, str] | None) -> _Sentence | None:
    pattern, names, groups, position, literal, index = "", list[str](), dict[str, str](), 0, 0, 0
    for found in _FIELD.finditer(old):
        piece = old[position:found.start()]
        pattern += re.escape(piece)
        literal += len(piece)
        position = found.end()
        if found.group(0) in ("{{", "}}"):
            pattern += re.escape(found.group(0)[0])
            literal += 1
            continue
        name = found.group(1) or str(index)
        index += 0 if found.group(1) else 1
        if name in groups:
            pattern += f"(?P={groups[name]})"
            continue
        groups[name] = f"f{len(groups)}"
        names.append(name)
        pattern += f"(?P<{groups[name]}>.+?)"
    if not names:
        return None
    piece = old[position:]
    pattern += re.escape(piece)
    return _Sentence(re.compile(pattern, re.DOTALL), tuple(names), literal + len(piece), msgid, plural)


def _filled(template: str, values: dict[str, str]) -> str | None:
    """The sentence in the new language with the fields the program filled in; None when it asks for a field the old one did not have."""
    index = 0
    missing = False

    def field(found: re.Match[str]) -> str:
        nonlocal index, missing
        if found.group(0) in ("{{", "}}"):
            return found.group(0)[0]
        name = found.group(1) or str(index)
        index += 0 if found.group(1) else 1
        if name not in values:
            missing = True
            return ""
        return values[name]

    text = _FIELD.sub(field, template)
    return None if missing else text


class Translator:
    """Puts a text that was shown in the old language into the new one: the old one's translation must be asked before the change."""

    def __init__(self) -> None:
        old = language.catalogue()
        texts, plurals = language.asked()
        self.exact: dict[str, tuple[str, tuple[str, str] | None, int]] = {}
        sentences: list[_Sentence] = []
        for msgid in texts:
            shown = old.gettext(msgid)
            self.exact.setdefault(shown, (msgid, None, 0))
            sentence = _sentence(shown, msgid, None)
            if sentence is not None:
                sentences.append(sentence)
        for one, many in plurals:
            for count in SAMPLE_COUNTS:
                shown = old.ngettext(one, many, count)
                self.exact.setdefault(shown, (one, (one, many), count))
                sentence = _sentence(shown, one, (one, many))
                if sentence is not None:
                    sentences.append(sentence)
        self.sentences: list[_Sentence] = sorted(sentences, key=lambda sentence: -sentence.literal)

    def new_text(self, text: str) -> str | None:
        """The text in the new language, or None when it is not a text of the program."""
        if not text:
            return None
        exact = self.exact.get(text)
        catalogue = language.catalogue()
        if exact is not None:
            msgid, plural, count = exact
            return catalogue.gettext(msgid) if plural is None else catalogue.ngettext(plural[0], plural[1], count)
        for sentence in self.sentences:
            found = sentence.pattern.fullmatch(text)
            if found is None:
                continue
            values = {name: found.group(f"f{number}") for number, name in enumerate(sentence.fields)}
            if sentence.plural is None:
                template = catalogue.gettext(sentence.msgid)
            else:
                count = _count(values.get("count", ""))
                if count is None:
                    continue
                template = catalogue.ngettext(sentence.plural[0], sentence.plural[1], count)
            filled = _filled(template, values)
            if filled is not None:
                return filled
        return None


def _count(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits and len(digits) <= len(str(2**63)) else None


def _put(read: str, write: Callable[[str], object], translator: Translator) -> None:
    """A text of a part read, put into the new language and written back when it is a text of the program."""
    new = translator.new_text(read)
    if new is not None and new != read:
        write(new)


def _action(action: QAction, translator: Translator) -> None:
    tip, icon_text = action.toolTip(), action.iconText()
    _put(action.text(), action.setText, translator)
    if action.toolTip() == tip:  # a tooltip given in code; one Qt makes of the text itself has followed the text already
        _put(tip, action.setToolTip, translator)
    if action.iconText() == icon_text:
        _put(icon_text, action.setIconText, translator)
    _put(action.statusTip(), action.setStatusTip, translator)


def _items(view: QAbstractItemView, translator: Translator) -> None:
    """The headers of a list, and its rows where they are words of the program; a list's own model asks its texts when it paints."""
    rows = view.property(PROGRAM_WORDS) is True
    if isinstance(view, QTreeWidget):
        header = view.headerItem()
        for column in range(header.columnCount()):
            _put(header.text(column), lambda text, column=column: header.setText(column, text), translator)
            _put(header.toolTip(column), lambda text, column=column: header.setToolTip(column, text), translator)
        if rows:
            for index in range(view.topLevelItemCount()):
                item = view.topLevelItem(index)
                if item is None:
                    continue
                for column in range(item.columnCount()):
                    _put(item.text(column), lambda text, item=item, column=column: item.setText(column, text), translator)
    elif isinstance(view, QListWidget) and rows:
        for row in range(view.count()):
            item = view.item(row)
            if item is None:
                continue
            _put(item.text(), item.setText, translator)
            _put(item.toolTip(), item.setToolTip, translator)
    elif isinstance(view, QTableWidget):
        for column in range(view.columnCount()):
            item = view.horizontalHeaderItem(column)
            if item is not None:
                _put(item.text(), item.setText, translator)
    model = view.model()
    if isinstance(model, QStandardItemModel):
        for column in range(model.columnCount()):
            item = model.horizontalHeaderItem(column)
            if item is not None:
                _put(item.text(), item.setText, translator)
    else:
        header = view.header() if isinstance(view, QTreeView) else view.horizontalHeader() if isinstance(view, QTableView) else None
        if model is not None and header is not None and header.count() > 0:
            model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, header.count() - 1)  # its own headers are asked again
    view.viewport().update()


def _part(widget: QWidget, translator: Translator) -> None:
    if widget.property(KEEP_WORDS) is True:
        return
    if widget.isWindow():
        _put(widget.windowTitle(), widget.setWindowTitle, translator)
    _put(widget.toolTip(), widget.setToolTip, translator)
    _put(widget.statusTip(), widget.setStatusTip, translator)
    _put(widget.whatsThis(), widget.setWhatsThis, translator)
    _put(widget.accessibleName(), widget.setAccessibleName, translator)
    _put(widget.accessibleDescription(), widget.setAccessibleDescription, translator)
    if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
        _put(widget.placeholderText(), widget.setPlaceholderText, translator)  # what is in it is the person's, or a log's
    elif isinstance(widget, QAbstractSpinBox):
        _put(widget.specialValueText(), widget.setSpecialValueText, translator)
        if hasattr(widget, "suffix") and hasattr(widget, "setSuffix"):
            _put(getattr(widget, "suffix")(), getattr(widget, "setSuffix"), translator)
            _put(getattr(widget, "prefix")(), getattr(widget, "setPrefix"), translator)
    elif isinstance(widget, QLabel):
        _put(widget.text(), widget.setText, translator)
    elif isinstance(widget, QAbstractButton):
        _put(widget.text(), widget.setText, translator)
    elif isinstance(widget, QGroupBox):
        _put(widget.title(), widget.setTitle, translator)
    elif isinstance(widget, QMenu):
        _put(widget.title(), widget.setTitle, translator)
    elif isinstance(widget, QComboBox) and not widget.isEditable():  # an editable one holds what the person typed
        for index in range(widget.count()):
            _put(widget.itemText(index), lambda text, index=index: widget.setItemText(index, text), translator)
            tip = widget.itemData(index, Qt.ItemDataRole.ToolTipRole)
            if isinstance(tip, str):
                _put(tip, lambda text, index=index: widget.setItemData(index, text, Qt.ItemDataRole.ToolTipRole), translator)
    elif isinstance(widget, QTabWidget):
        for index in range(widget.count()):
            _put(widget.tabText(index), lambda text, index=index: widget.setTabText(index, text), translator)
            _put(widget.tabToolTip(index), lambda text, index=index: widget.setTabToolTip(index, text), translator)
    elif isinstance(widget, QTabBar) and not isinstance(widget.parentWidget(), QTabWidget):
        for index in range(widget.count()):
            _put(widget.tabText(index), lambda text, index=index: widget.setTabText(index, text), translator)
            _put(widget.tabToolTip(index), lambda text, index=index: widget.setTabToolTip(index, text), translator)
    elif isinstance(widget, QToolBox):
        for index in range(widget.count()):
            _put(widget.itemText(index), lambda text, index=index: widget.setItemText(index, text), translator)
    elif isinstance(widget, QAbstractItemView):
        _items(widget, translator)


def switch(application: QApplication, code: str) -> bool:
    """Puts this language in use at once, everywhere. True when the language changed."""
    was = language.in_use()
    if code == was:
        return False
    translator = Translator()  # from the old language, before it goes
    if language.start(code) == was:
        return False  # a language without a file gives US English, as at start (OR-15)
    install_qt_translation(application, language.in_use())  # Qt tells its own parts itself (LanguageChange)
    actions: set[QAction] = set()
    for widget in application.allWidgets():
        if shiboken6.isValid(widget):  # a part another part rebuilt meanwhile is gone: its new one has the new texts already
            _part(widget, translator)
            actions.update(widget.actions())
            actions.update(widget.findChildren(QAction, "", Qt.FindChildOption.FindDirectChildrenOnly))
    for action in actions:
        if shiboken6.isValid(action):
            _action(action, translator)
    notifier().changed.emit()
    return True

