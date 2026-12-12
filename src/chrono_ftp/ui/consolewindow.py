"""The console of a tab (FO-02) and the window that shows what a custom command printed (FO-04). The console runs each typed command on
a channel of its own of the tab's SSH connection, so browsing and transfers go on meanwhile; its folder follows a cd."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from chrono_ftp.connections.base import shown_name
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "consolewindow.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the console of a tab with its history, Run and Stop, and the window with a command's output (FO-02, FO-03, FO-04)

CONSOLE_TITLE: str = N_("Console: {name}")
RUN_TEXT: str = N_("Run")
STOP_TEXT: str = N_("Stop")
COPY_TEXT: str = N_("Copy All")
FOLDER_TEXT: str = N_("Folder: {folder}")
ENTRY_TIP: str = N_("A command for the server's shell. It runs in the folder above; Up and Down bring back earlier commands.")
STOPPED_TEXT: str = N_("(stopped)")
OUTPUT_TITLE: str = N_("Output of {name}")
MOST_LINES: int = 20000  # the console keeps this many lines of output; older ones scroll away
MOST_HISTORY: int = 100
WIDTH_CHARACTERS: int = 100
HEIGHT_LINES: int = 30


def _output_field(parent: QWidget) -> QPlainTextEdit:
    field = QPlainTextEdit(parent)
    field.setReadOnly(True)
    field.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    field.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    field.setMaximumBlockCount(MOST_LINES)
    metrics = field.fontMetrics()
    field.setMinimumSize(metrics.averageCharWidth() * WIDTH_CHARACTERS // 2, metrics.height() * HEIGHT_LINES // 2)
    return field


class ConsoleWindow(QDialog):
    """Type a command, Run (or Enter), and its output comes as the server sends it; Stop ends it. One command runs at a time."""

    run_requested = Signal(str, str)  # the folder, the command
    stop_requested = Signal()

    def __init__(self, name: str, folder: str, history: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_(CONSOLE_TITLE).format(name=name))
        self.folder: str = folder
        self.running: bool = False
        self.output = _output_field(self)
        self.folder_label = QLabel()
        self.folder_label.setTextFormat(Qt.TextFormat.PlainText)
        self.entry = QComboBox()
        self.entry.setEditable(True)
        self.entry.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.entry.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.entry.setToolTip(_(ENTRY_TIP))
        self.entry.addItems(history[:MOST_HISTORY])
        self.entry.setCurrentText("")
        self.run_button = QPushButton(_(RUN_TEXT))
        self.run_button.setDefault(True)
        self.stop_button = QPushButton(_(STOP_TEXT))
        self.stop_button.setAutoDefault(False)
        row = QHBoxLayout()
        row.addWidget(self.entry, 1)
        row.addWidget(self.run_button)
        row.addWidget(self.stop_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.output, 1)
        layout.addWidget(self.folder_label)
        layout.addLayout(row)
        self.run_button.clicked.connect(self._run_typed)
        self.stop_button.clicked.connect(self.stop_requested)
        self._show_folder()
        self._busy(False)

    def _show_folder(self) -> None:
        self.folder_label.setText(_(FOLDER_TEXT).format(folder=shown_name(self.folder)))

    def _busy(self, running: bool) -> None:
        self.running = running
        self.run_button.setEnabled(not running)
        self.entry.setEnabled(not running)
        self.stop_button.setEnabled(running)
        if not running:
            self.entry.setFocus()

    def _run_typed(self) -> None:
        typed = self.entry.currentText().strip()
        if typed:
            self.run(typed)

    def run(self, typed: str) -> None:
        """A command typed here or on the command line under the sides (FO-03); while one runs, nothing else starts."""
        if self.running:
            return
        found = self.entry.findText(typed)
        if found >= 0:
            self.entry.removeItem(found)
        self.entry.insertItem(0, typed)
        while self.entry.count() > MOST_HISTORY:
            self.entry.removeItem(self.entry.count() - 1)
        self.entry.setCurrentText("")
        self.output.appendPlainText(f"$ {typed}")
        self._busy(True)
        self.run_requested.emit(self.folder, typed)

    def history(self) -> list[str]:
        return [self.entry.itemText(index) for index in range(self.entry.count())]

    def add_lines(self, lines: list[str]) -> None:
        for line in lines:
            self.output.appendPlainText(line)

    def ended(self, folder: str, complete: bool, problem: str) -> None:
        if folder:
            self.folder = folder
            self._show_folder()
        if not complete:
            self.output.appendPlainText(_(STOPPED_TEXT))
        if problem:
            self.output.appendPlainText(problem)
        self._busy(False)


class OutputWindow(QDialog):
    """What a custom command printed, to read and copy (FO-04)."""

    def __init__(self, name: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_(OUTPUT_TITLE).format(name=name))
        self.output = _output_field(self)
        self.output.setPlainText(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy = buttons.addButton(_(COPY_TEXT), QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.output.toPlainText()))
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.output, 1)
        layout.addWidget(buttons)
