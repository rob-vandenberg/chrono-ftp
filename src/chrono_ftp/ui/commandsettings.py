"""The Commands page of Settings (FO-04): the custom commands, in their order, each with a name, a command line, where it runs and what
happens to what it prints."""

from dataclasses import replace

from PySide6.QtWidgets import QButtonGroup, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QRadioButton, QVBoxLayout, QWidget

from chrono_ftp.core.customcommands import COPY, IGNORE, LONGEST_LINE, LONGEST_NAME, MOST_COMMANDS, SHOW, CustomCommand, command_valid, problem
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "commandsettings.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Initial: the custom commands, made, changed, removed and put in order (FO-04)

HINT_TEXT: str = N_("Commands run on the selected files, from Commands on the toolbar or in the right-click menu of a list. In the command, ! is each selected name (the command runs once for each), !& all of them, !/ the folder, !@ the server, !u the user, !?question?answer! asks first, and !! is a ! of its own. Names are quoted for you.")
NEW_COMMAND_TEXT: str = N_("(new command)")
ON_SERVER_TEXT: str = N_("On the server")
HERE_TEXT: str = N_("On this computer")
OUTPUT_WORDS: dict[str, str] = {SHOW: N_("Shown in a window"), COPY: N_("Copied to the clipboard"), IGNORE: N_("Ignored")}
NONE_SELECTED_TIP: str = N_("Select a command in the list first")
FULL_TIP: str = N_("The list holds no more commands")
NO_NAME_TEXT: str = N_("Give the command a name")
NO_LINE_TEXT: str = N_("Type the command")
OPEN_QUESTION_TEXT: str = N_("A !? question is not closed: it ends with a !")
LINE_BREAK_TEXT: str = N_("A command is one line")


def shown(command: CustomCommand) -> str:
    where = _(ON_SERVER_TEXT) if command.on_server else _(HERE_TEXT)
    return f"{command.name or _(NEW_COMMAND_TEXT)}  ({where})"


class CommandsEditor(QWidget):
    def __init__(self, commands: tuple[CustomCommand, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.commands: list[CustomCommand] = list(commands)
        self._showing = False
        self.list = QListWidget()
        self.new_button = QPushButton(_("New"))
        self.delete_button = QPushButton(_("Delete"))
        self.up_button = QPushButton(_("Move Up"))
        self.down_button = QPushButton(_("Move Down"))
        self.name_field = QLineEdit()
        self.name_field.setMaxLength(LONGEST_NAME)
        self.line_field = QLineEdit()
        self.line_field.setMaxLength(LONGEST_LINE)
        self.server_button = QRadioButton(_(ON_SERVER_TEXT))
        self.here_button = QRadioButton(_(HERE_TEXT))
        places = QButtonGroup(self)
        places.addButton(self.server_button)
        places.addButton(self.here_button)
        self.output = QComboBox()
        for word in (SHOW, COPY, IGNORE):
            self.output.addItem(_(OUTPUT_WORDS[word]), word)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        hint = QLabel(_(HINT_TEXT))
        hint.setWordWrap(True)
        buttons = QHBoxLayout()
        for button in (self.new_button, self.delete_button, self.up_button, self.down_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        where = QHBoxLayout()
        where.setContentsMargins(0, 0, 0, 0)
        where.addWidget(self.server_button)
        where.addWidget(self.here_button)
        where.addStretch(1)
        holder = QWidget()
        holder.setLayout(where)
        fields = QFormLayout()
        fields.addRow(_("Name"), self.name_field)
        fields.addRow(_("Command"), self.line_field)
        fields.addRow(_("Runs"), holder)
        fields.addRow(_("Output"), self.output)
        fields.addRow("", self.problem)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        layout.addLayout(fields)
        self.list.addItems([shown(command) for command in self.commands])
        self.list.currentRowChanged.connect(self._selected)
        self.new_button.clicked.connect(self.add_command)
        self.delete_button.clicked.connect(self.delete_command)
        self.up_button.clicked.connect(lambda: self.move_command(-1))
        self.down_button.clicked.connect(lambda: self.move_command(1))
        self.name_field.textEdited.connect(self._name_typed)
        self.line_field.textEdited.connect(self._line_typed)
        self.server_button.toggled.connect(self._place_switched)
        self.output.currentIndexChanged.connect(self._output_chosen)
        if self.commands:
            self.list.setCurrentRow(0)
        self._selected(self.list.currentRow())

    def _current(self) -> int:
        row = self.list.currentRow()
        return row if 0 <= row < len(self.commands) else -1

    def _set(self, row: int, command: CustomCommand) -> None:
        self.commands[row] = command
        item = self.list.item(row)
        if item is not None:
            item.setText(shown(command))
        self._show_buttons()

    def _selected(self, _row: int) -> None:
        row = self._current()
        command = self.commands[row] if row >= 0 else CustomCommand("", "")
        self._showing = True
        try:
            self.name_field.setText(command.name)
            self.line_field.setText(command.line)
            (self.server_button if command.on_server else self.here_button).setChecked(True)
            self.output.setCurrentIndex(max(self.output.findData(command.output), 0))
        finally:
            self._showing = False
        self._show_buttons()

    def _show_buttons(self) -> None:
        """What can't act is greyed with its reason as hover text (OR-20); what is wrong with the command shows below it."""
        row = self._current()
        chosen = row >= 0
        for widget in (self.name_field, self.line_field, self.server_button, self.here_button, self.output, self.delete_button):
            widget.setEnabled(chosen)
            widget.setToolTip("" if chosen else _(NONE_SELECTED_TIP))
        self.up_button.setEnabled(row > 0)
        self.down_button.setEnabled(0 <= row < len(self.commands) - 1)
        self.new_button.setEnabled(len(self.commands) < MOST_COMMANDS)
        self.new_button.setToolTip(_("Make a new command at the end of the list") if len(self.commands) < MOST_COMMANDS else _(FULL_TIP))
        self.problem.setText(self._problem(self.commands[row]) if chosen else "")
        self.problem.setVisible(bool(self.problem.text()))

    @staticmethod
    def _problem(command: CustomCommand) -> str:
        if not command.name.strip():
            return _(NO_NAME_TEXT)
        fault = problem(command.line)
        return {"empty": _(NO_LINE_TEXT), "open question": _(OPEN_QUESTION_TEXT), "line break": _(LINE_BREAK_TEXT)}.get(fault, "")

    def add_command(self) -> None:
        if len(self.commands) >= MOST_COMMANDS:
            return
        self.commands.append(CustomCommand("", ""))
        self.list.addItem(shown(self.commands[-1]))
        self.list.setCurrentRow(len(self.commands) - 1)
        self.name_field.setFocus()

    def delete_command(self) -> None:
        row = self._current()
        if row < 0:
            return
        self.commands.pop(row)
        self.list.takeItem(row)
        self._selected(self.list.currentRow())

    def move_command(self, step: int) -> None:
        row = self._current()
        target = row + step
        if row < 0 or not 0 <= target < len(self.commands):
            return
        self.commands[row], self.commands[target] = self.commands[target], self.commands[row]
        for place in (row, target):
            item = self.list.item(place)
            if item is not None:
                item.setText(shown(self.commands[place]))
        self.list.setCurrentRow(target)

    def _name_typed(self, text: str) -> None:
        row = self._current()
        if row >= 0 and not self._showing:
            self._set(row, replace(self.commands[row], name=text))

    def _line_typed(self, text: str) -> None:
        row = self._current()
        if row >= 0 and not self._showing:
            self._set(row, replace(self.commands[row], line=text))

    def _place_switched(self, on_server: bool) -> None:
        row = self._current()
        if row >= 0 and not self._showing:
            self._set(row, replace(self.commands[row], on_server=on_server))

    def _output_chosen(self, _index: int) -> None:
        row = self._current()
        word = self.output.currentData()
        if row >= 0 and not self._showing and isinstance(word, str):
            self._set(row, replace(self.commands[row], output=word))

    def chosen(self) -> tuple[CustomCommand, ...]:
        """The commands that can be used, in their order; one left unfinished is not kept."""
        return tuple(replace(command, name=command.name.strip()) for command in self.commands if command_valid(command.name, command.line, command.on_server, command.output))
