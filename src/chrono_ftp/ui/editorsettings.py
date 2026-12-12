"""The Editors page of Settings (FN-03, D-121): the editors per file type, in their order, each a mask and a program."""

from dataclasses import replace

from PySide6.QtWidgets import QButtonGroup, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QRadioButton, QVBoxLayout, QWidget

from chrono_ftp.core import masks
from chrono_ftp.core.editors import LONGEST_COMMAND, MOST_EDITORS, SYSTEM_DEFAULT, Editor, arguments, program_name
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "editorsettings.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial: the editors per file type: New, Delete, Move Up and Down; a mask, and the system's default program or a command
#          line, with Choose to pick the program (FN-03)

HINT_TEXT: str = N_("The first editor whose mask fits a file opens it, for Edit. A file no mask fits opens in the system's default program.")
DEFAULT_TEXT: str = N_("The system's default program")
PROGRAM_TEXT: str = N_("This program:")
COMMAND_TIP: str = N_("The program and what it needs. %f stands for the file; without %f the file goes at the end.")
MASK_TIP: str = N_("The files this editor opens, such as *.txt; *.md. Masks with sizes and dates work as everywhere.")
NONE_SELECTED_TIP: str = N_("Select an editor in the list first")
FULL_TIP: str = N_("The list holds no more editors")
NEW_EDITOR_TEXT: str = N_("(new editor)")
NO_COMMAND_TEXT: str = N_("Type the program, or choose it")
BAD_COMMAND_TEXT: str = N_("A quote is not closed")


def shown(editor: Editor) -> str:
    """One line of the list: the mask, and the program for it."""
    program = _(DEFAULT_TEXT) if editor.command == SYSTEM_DEFAULT else program_name(editor.command)
    return f"{editor.mask or _(NEW_EDITOR_TEXT)}  →  {program}"


class EditorsEditor(QWidget):
    def __init__(self, editors: tuple[Editor, ...], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.editors: list[Editor] = list(editors)
        self.commands: list[str] = [editor.command for editor in editors]  # what was typed, kept while the default is chosen
        self.programs: list[bool] = [editor.command != SYSTEM_DEFAULT for editor in editors]  # "This program" chosen
        self._showing = False
        self.list = QListWidget()
        self.new_button = QPushButton(_("New"))
        self.delete_button = QPushButton(_("Delete"))
        self.up_button = QPushButton(_("Move Up"))
        self.down_button = QPushButton(_("Move Down"))
        self.mask_field = QLineEdit()
        self.mask_field.setMaxLength(masks.LONGEST_MASK)
        self.mask_field.setToolTip(_(MASK_TIP))
        self.default_button = QRadioButton(_(DEFAULT_TEXT))
        self.program_button = QRadioButton(_(PROGRAM_TEXT))
        kinds = QButtonGroup(self)
        kinds.addButton(self.default_button)
        kinds.addButton(self.program_button)
        self.command_field = QLineEdit()
        self.command_field.setMaxLength(LONGEST_COMMAND)
        self.command_field.setToolTip(_(COMMAND_TIP))
        self.choose_button = QPushButton(_("Choose…"))
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        hint = QLabel(_(HINT_TEXT))
        hint.setWordWrap(True)
        buttons = QHBoxLayout()
        for button in (self.new_button, self.delete_button, self.up_button, self.down_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        program_row = QHBoxLayout()
        program_row.setContentsMargins(0, 0, 0, 0)
        program_row.addWidget(self.program_button)
        program_row.addWidget(self.command_field, 1)
        program_row.addWidget(self.choose_button)
        holder = QWidget()
        holder.setLayout(program_row)
        fields = QFormLayout()
        fields.addRow(_("Mask"), self.mask_field)
        fields.addRow(_("Program"), self.default_button)
        fields.addRow("", holder)
        fields.addRow("", self.problem)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        layout.addLayout(fields)
        self.list.addItems([shown(editor) for editor in self.editors])
        self.list.currentRowChanged.connect(self._selected)
        self.new_button.clicked.connect(self.add_editor)
        self.delete_button.clicked.connect(self.delete_editor)
        self.up_button.clicked.connect(lambda: self.move_editor(-1))
        self.down_button.clicked.connect(lambda: self.move_editor(1))
        self.mask_field.textEdited.connect(self._mask_typed)
        self.command_field.textEdited.connect(self._command_typed)
        self.default_button.toggled.connect(self._kind_switched)
        self.choose_button.clicked.connect(self.choose_program)
        if self.editors:
            self.list.setCurrentRow(0)
        self._selected(self.list.currentRow())

    def _current(self) -> int:
        row = self.list.currentRow()
        return row if 0 <= row < len(self.editors) else -1

    def _set(self, row: int, editor: Editor) -> None:
        self.editors[row] = editor
        item = self.list.item(row)
        if item is not None:
            item.setText(shown(editor))
        self._show_buttons()

    def _selected(self, _row: int) -> None:
        row = self._current()
        editor = self.editors[row] if row >= 0 else Editor("")
        self._showing = True
        try:
            self.mask_field.setText(editor.mask)
            self.command_field.setText(self.commands[row] if row >= 0 else "")
            (self.program_button if row >= 0 and self.programs[row] else self.default_button).setChecked(True)
        finally:
            self._showing = False
        self._show_buttons()

    def _show_buttons(self) -> None:
        """What can't act is greyed with its reason as hover text (OR-20); what is wrong with the program shows below it."""
        row = self._current()
        chosen = row >= 0
        for widget in (self.mask_field, self.default_button, self.program_button, self.delete_button):
            widget.setEnabled(chosen)
        program = chosen and self.program_button.isChecked()
        self.command_field.setEnabled(program)
        self.choose_button.setEnabled(program)
        for widget in (self.mask_field, self.command_field, self.choose_button):
            widget.setToolTip((_(MASK_TIP) if widget is self.mask_field else _(COMMAND_TIP)) if chosen else _(NONE_SELECTED_TIP))
        self.up_button.setEnabled(row > 0)
        self.down_button.setEnabled(0 <= row < len(self.editors) - 1)
        self.new_button.setEnabled(len(self.editors) < MOST_EDITORS)
        self.new_button.setToolTip(_("Make a new editor at the end of the list") if len(self.editors) < MOST_EDITORS else _(FULL_TIP))
        self.problem.setText(self._problem(row) if chosen else "")
        self.problem.setVisible(bool(self.problem.text()))

    def _problem(self, row: int) -> str:
        editor = self.editors[row]
        fault = masks.problem(editor.mask) if editor.mask.strip() else ""
        if fault:
            return fault
        if not self.program_button.isChecked():
            return ""
        typed = self.commands[row].strip()
        if not typed:
            return _(NO_COMMAND_TEXT)
        return "" if arguments(typed, "file") is not None else _(BAD_COMMAND_TEXT)

    def add_editor(self) -> None:
        if len(self.editors) >= MOST_EDITORS:
            return
        self.editors.append(Editor(""))
        self.commands.append("")
        self.programs.append(False)
        self.list.addItem(shown(self.editors[-1]))
        self.list.setCurrentRow(len(self.editors) - 1)
        self.mask_field.setFocus()

    def delete_editor(self) -> None:
        row = self._current()
        if row < 0:
            return
        self.editors.pop(row)
        self.commands.pop(row)
        self.programs.pop(row)
        self.list.takeItem(row)
        self._selected(self.list.currentRow())

    def move_editor(self, step: int) -> None:
        row = self._current()
        target = row + step
        if row < 0 or not 0 <= target < len(self.editors):
            return
        self.editors[row], self.editors[target] = self.editors[target], self.editors[row]
        self.commands[row], self.commands[target] = self.commands[target], self.commands[row]
        self.programs[row], self.programs[target] = self.programs[target], self.programs[row]
        for place in (row, target):
            item = self.list.item(place)
            if item is not None:
                item.setText(shown(self.editors[place]))
        self.list.setCurrentRow(target)

    def _mask_typed(self, text: str) -> None:
        row = self._current()
        if row >= 0 and not self._showing:
            self._set(row, replace(self.editors[row], mask=text))

    def _command_typed(self, text: str) -> None:
        row = self._current()
        if row >= 0 and not self._showing:
            self.commands[row] = text
            self._set(row, replace(self.editors[row], command=text.strip()))

    def _kind_switched(self, default: bool) -> None:
        row = self._current()
        if row < 0 or self._showing:
            return
        self.programs[row] = not default
        self._set(row, replace(self.editors[row], command=SYSTEM_DEFAULT if default else self.commands[row].strip()))

    def choose_program(self) -> None:
        row = self._current()
        if row < 0:
            return
        path, _filter = QFileDialog.getOpenFileName(self, _("Choose the program"))
        if not path:
            return  # cancelled: the program stays
        command = f'"{path}"' if " " in path else path
        self.commands[row] = command
        self.command_field.setText(command)
        self._set(row, replace(self.editors[row], command=command))

    def chosen(self) -> tuple[Editor, ...]:
        """The editors in their order; one without a mask, or with a program that is missing or can't be run, is left out, as its line
        below it says."""
        return tuple(replace(editor, mask=editor.mask.strip()) for editor, program in zip(self.editors, self.programs, strict=True) if editor.mask.strip() and not masks.problem(editor.mask) and (arguments(editor.command, "file") is not None if program else editor.command == SYSTEM_DEFAULT))
