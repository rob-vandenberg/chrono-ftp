"""The window that asks about a server Chrono FTP has not seen before: every form of its fingerprint, each one copyable, and the three
ways of saying yes (FK-08, OR-19). Nothing is trusted without the person saying so."""

from enum import Enum

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from chrono_ftp.connections.base import HOST_KEY_KIND, HOST_KEY_KINDS, UnknownServer
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "hostkeydialog.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: Initial: the fingerprints in all three forms with a button that copies each, and Remember, Only This Connection and Just
#          This Once beside Don't Connect (FK-08)

TITLE: str = N_("A server Chrono FTP has not seen before")
HELP: str = (
    N_("{what} of {where} is new to Chrono FTP. Check it against what the people who run the server told you: an eavesdropper on this "
    "network could be showing you theirs instead.")
)
REMEMBER_TEXT: str = N_("Remember It")
REMEMBER_TIP: str = N_("Chrono FTP trusts this key for this server from now on, in every connection to it.")
ONLY_THIS_TEXT: str = N_("Only This Connection")
ONLY_THIS_TIP: str = N_("Kept with this connection alone, as the only key it takes. Nothing else of Chrono FTP trusts it.")
ONCE_TEXT: str = N_("Just This Once")
ONCE_TIP: str = N_("Used for this run of Chrono FTP and written nowhere; the next start asks you again.")
NOT_THIS_KIND: str = N_("A connection keeps the host key of its own server only, and this is not one.")
NOT_FOR_ONE_RUN: str = N_("This can be remembered or refused, and not taken for one run only: an FTP connection reads what is remembered and nothing else.")
NO_TEXT: str = N_("Don't Connect")
COPY_TEXT: str = N_("Copy")
COPIED_TEXT: str = N_("Copied")


class Answer(Enum):
    """What the person said about a server that is new (FK-08)."""

    NO = 0
    REMEMBER = 1
    ONLY_THIS_CONNECTION = 2
    JUST_THIS_ONCE = 3


class HostKeyDialog(QDialog):
    """Asks about a server that is new. The answer says what is to be done with the key, and nothing is written here: the caller does
    that, so one place decides what is remembered (OR-19)."""

    def __init__(self, unknown: UnknownServer, where: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_(TITLE))
        self.answer: Answer = Answer.NO  # closing the window, with the cross or Escape, connects to nothing
        help_text = QLabel(_(HELP).format(what=unknown.kind.capitalize(), where=where))
        help_text.setWordWrap(True)
        self.said: QLabel = QLabel()
        form = QFormLayout()
        self.fields: dict[str, QLineEdit] = {}
        for name, value in unknown.fingerprints:
            field = QLineEdit(value)
            field.setReadOnly(True)  # it is there to be read and copied, never typed over
            field.setCursorPosition(0)
            button = QPushButton(_(COPY_TEXT))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, text=value: self._copy(text))
            row = QHBoxLayout()
            row.addWidget(field)
            row.addWidget(button)
            form.addRow(name, row)
            self.fields[name] = field
        self.buttons: QDialogButtonBox = QDialogButtonBox()
        pinnable = unknown.kind == HOST_KEY_KIND  # only the host key of the server this connection is for can be kept with it
        for_one_run = unknown.kind in HOST_KEY_KINDS  # only an SSH login can be told a key for this run alone (review round 16)
        for text, tip, answer, role in (
            (_(REMEMBER_TEXT), _(REMEMBER_TIP), Answer.REMEMBER, QDialogButtonBox.ButtonRole.AcceptRole),
            (_(ONLY_THIS_TEXT), _(ONLY_THIS_TIP), Answer.ONLY_THIS_CONNECTION, QDialogButtonBox.ButtonRole.AcceptRole),
            (_(ONCE_TEXT), _(ONCE_TIP), Answer.JUST_THIS_ONCE, QDialogButtonBox.ButtonRole.AcceptRole),
            (_(NO_TEXT), "", Answer.NO, QDialogButtonBox.ButtonRole.RejectRole),
        ):
            button = self.buttons.addButton(text, role)
            button.setAutoDefault(False)
            if answer == Answer.ONLY_THIS_CONNECTION and not pinnable:
                button.setEnabled(False)  # greyed with its reason, never hidden (OR-20)
                tip = _(NOT_THIS_KIND)
            if answer == Answer.JUST_THIS_ONCE and not for_one_run:
                button.setEnabled(False)
                tip = _(NOT_FOR_ONE_RUN)
            if tip:
                button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, said=answer: self._answered(said))
        layout = QVBoxLayout(self)
        layout.addWidget(help_text)
        layout.addLayout(form)
        layout.addWidget(self.said)
        layout.addWidget(self.buttons)
        self.said.setVisible(False)

    def _copy(self, text: str) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.said.setText(_(COPIED_TEXT))
        self.said.setVisible(True)

    def _answered(self, said: Answer) -> None:
        self.answer = said
        if said == Answer.NO:
            self.reject()
        else:
            self.accept()
