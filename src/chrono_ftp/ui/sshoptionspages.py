"""The SSH options of one connection, on pages of their own in the connection window. Everything here is a page of fields: what the
options mean to a login is in connections/sshlogin.py, and what they are is in core/sshoptions.py (FK-01 to FK-08, D-106)."""

from collections.abc import Callable, Sequence

from typing import override

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QWidget,
)

from chrono_ftp.connections import sshlogin
from chrono_ftp.core import sshoptions
from chrono_ftp.core.connection import HIGHEST_PORT, LOWEST_PORT
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.ui.passwordeye import PasswordEye
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "sshoptionspages.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.62: scrolled_page is shared: the Connection tab scrolls the same way
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: Initial: the pages of the SSH options, every one greyed with its reason on a connection that is no SSH connection (FK-01 to
#          FK-08, OR-7, OR-20)

ONLY_SSH: str = N_("This is for SSH connections only, and this connection is an FTP connection.")  # why every field here is greyed (OR-20)
NO_PROXY_CHOSEN: str = N_("This connection goes straight to its server, so there is no proxy to fill in.")
FOR_A_PROXY_SERVER: str = N_("This is for a SOCKS or HTTP proxy, and this connection goes through a command on this computer.")
FOR_A_COMMAND: str = N_("This is for a command on this computer, and this connection goes through a proxy of its own.")
HTTP_LOOKS_IT_UP: str = N_("An HTTP proxy always looks the server's name up itself, so there is nothing to choose here.")

# FK-01
SERVER_COMMAND_LABEL: str = N_("Server command")
SERVER_COMMAND_TIP: str = (
    N_("Empty: the server's own file transfer service, which is what every connection uses. A command here is run on the server instead, and "
    "speaks file transfer itself: sudo /usr/lib/openssh/sftp-server lets you work as root on a server where you may sudo.")
)
PROTOCOL_LABEL: str = N_("File transfer version")
PROTOCOL_TIP: str = N_("Which version of the file transfer protocol to ask the server for. 3 is what every server speaks.")
PACKET_LABEL: str = N_("Largest packet")
QUEUE_LABEL: str = N_("What may be on its way at once")
SIZE_TIP: str = N_("0: whatever the SSH software picks, which is what every connection uses. Only change this where a server asks you to.")

# FK-02
TIMEOUT_LABEL: str = N_("Give up after")
TIMEOUT_TIP: str = N_("0: Chrono FTP's own waiting time, which is what every connection uses.")
ADDRESSES_LABEL: str = N_("Addresses")
ADDRESS_WORDS: dict[str, str] = {sshoptions.ANY_ADDRESS: N_("Whichever the server answers on"), sshoptions.IPV4: N_("IPv4 only"), sshoptions.IPV6: N_("IPv6 only")}
COMPRESSION_TEXT: str = N_("Compress what travels")
COMPRESSION_TIP: str = N_("Useful on a slow line, and a waste of this computer's work on a fast one.")
BIND_LABEL: str = N_("Go out from")
BIND_TIP: str = N_("An address of this computer the connection goes out from. Empty: whichever one the system picks.")

# FK-03
PROXY_LABEL: str = N_("Go through")
PROXY_WORDS: dict[str, str] = {
    sshoptions.NO_PROXY: N_("Nothing: straight to the server"),
    sshoptions.SOCKS4: N_("A SOCKS4 proxy"),
    sshoptions.SOCKS5: N_("A SOCKS5 proxy"),
    sshoptions.HTTP_PROXY: N_("An HTTP proxy"),
    sshoptions.PROXY_COMMAND: N_("A command on this computer"),
}
PROXY_HOST_LABEL: str = N_("Proxy")
PROXY_PORT_LABEL: str = N_("Its port")
USUAL_PORTS: dict[str, int] = {sshoptions.SOCKS4: 1080, sshoptions.SOCKS5: 1080, sshoptions.HTTP_PROXY: 3128}  # what such a proxy usually listens on
PROXY_PORT_TIP: str = N_("The port the proxy listens on. The usual one is 1080 for SOCKS and 3128 for HTTP; the people who run it know which.")
PROXY_USER_LABEL: str = N_("User at the proxy")
PROXY_PASSWORD_LABEL: str = N_("Password at the proxy")
PROXY_COMMAND_LABEL: str = N_("Command")
PROXY_COMMAND_TIP: str = N_("A program of this computer that makes the connection. %h is the server and %p its port.")
PROXY_NAMES_TEXT: str = N_("The proxy looks the server's name up")
PROXY_NAMES_TIP: str = N_("On: this computer never asks who the server is, which keeps the name off this network.")

# FK-04
JUMP_LABEL: str = N_("Jump host")
JUMP_TIP: str = N_("Empty: the connection goes straight to its server. A server here is logged in to first, and carries the connection on.")
JUMP_PORT_LABEL: str = N_("Its port")
JUMP_USER_LABEL: str = N_("User at the jump host")
JUMP_KEY_LABEL: str = N_("Key file for it")
JUMP_PASSWORD_LABEL: str = N_("Password at the jump host")

# FK-05 and FK-06
AGENT_TEXT: str = N_("Use the SSH agent of this desktop")
PINNED_SHORT: str = N_("This connection takes no other host key while one stands here.")
FORWARD_TEXT: str = N_("Let the server use the agent too")
FORWARD_TIP: str = N_("Only for a server you trust: anyone who is root there can use your keys while you are connected.")
QUESTIONS_TEXT: str = N_("Answer the server's own questions")
QUESTIONS_TIP: str = N_("A server may ask for the password itself instead of taking it at the login. On: the stored password answers it.")
CERTIFICATE_LABEL: str = N_("Certificate file")
CERTIFICATE_TIP: str = N_("A certificate that signs your key, where the server asks for one instead of the key alone.")
EXPIRED_TEXT: str = N_("Change an expired password at the login")
EXPIRED_TIP: str = N_("Where the server says the password has expired, Chrono FTP asks you for a new one and the server takes it at the login itself.")

# FK-07
ALGORITHM_LABELS: dict[str, str] = {
    sshlogin.KEY_EXCHANGE: N_("Key exchange"),
    sshlogin.CIPHERS: N_("Ciphers"),
    sshlogin.MACS: "MACs",
    sshlogin.HOST_KEY_TYPES: N_("Host key types"),
}
ALGORITHM_TIP: str = N_("Empty: the order the SSH software uses, which is what every connection uses. Several names are written one after another with commas.")
REKEY_SIZE_LABEL: str = N_("Make new keys after")
REKEY_TIME_LABEL: str = N_("and after")
REKEY_TIP: str = N_("0: whenever the SSH software decides, which is what every connection uses.")

# FK-08
PINNED_LABEL: str = N_("Host key of this connection only")
PINNED_NONE: str = N_("This connection trusts the host keys Chrono FTP remembers, as every connection does.")
PINNED_TIP: str = N_("Set from the window that asks you about a new server. While it stands, this connection takes no other key, whatever is remembered.")
FORGET_PINNED_TEXT: str = N_("Use the remembered keys again")
LIBRARY_PICKS: str = N_("0 (the SSH software decides)")
OWN_TIMEOUT_TEXT: str = N_("0 (Chrono FTP's own)")
STORED_TEXT: str = N_("Stored")  # what a password field says where one is in the credential store, as the connection's own field does
BROWSE_TEXT: str = N_("Browse")
KEY_FILES_TEXT: str = N_("Key files (*)")


def scrolled_page(page: QWidget) -> QScrollArea:
    """A page that scrolls where the window is made narrow, so these pages never hold the window open wider than its own fields do
    (the fields side of the connection window can be made narrow: tests/ui/test_ui_connectionlist.py)."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidget(page)
    return area


class SnappingSpinBox(QSpinBox):
    """A size that is either nothing at all or at least so much: 0 means the SSH software decides, and anything between 0 and the
    smallest real size becomes that smallest. Without this the window could hand the connection file a value it refuses, which would
    set the whole list aside at the next start (OR-15, G-2).

    The snap happens when the person is done typing, never while they type: a box that rewrote its own text on every keystroke turned
    16384 into 46384096 (review round 2). A step up from nothing goes straight to the smallest real size, and a step down from it to
    nothing, so the arrows never stop on a value the file refuses. What is saved goes through snapped(), so even a box left standing on
    such a value saves a good one."""

    def __init__(self, smallest: int, largest: int) -> None:
        super().__init__()
        self.smallest: int = smallest
        self.setRange(0, largest)
        self.setGroupSeparatorShown(True)
        self.editingFinished.connect(self._snap)

    def _snap(self) -> None:
        if 0 < self.value() < self.smallest:
            self.setValue(self.smallest)

    @override
    def stepBy(self, steps: int) -> None:
        if steps > 0 and self.value() < self.smallest:
            self.setValue(self.smallest)  # one step up from nothing, or from a value being typed, is the smallest real size
            return
        if steps < 0 and self.value() <= self.smallest:
            self.setValue(0)  # and one step down from the smallest is nothing at all
            return
        super().stepBy(steps)

    def snapped(self) -> int:
        """The value as the connection file will take it: nothing, or at least the smallest real size."""
        return 0 if self.value() == 0 else max(self.smallest, self.value())


def _spin(lowest: int, highest: int, suffix: str = "") -> QSpinBox:
    box = QSpinBox()
    box.setRange(lowest, highest)
    if suffix:
        box.setSuffix(suffix)
    box.setGroupSeparatorShown(True)
    return box


def _words(choices: Sequence[str], said: dict[str, str]) -> QComboBox:
    """A choice of a few words, each shown as the person reads it and kept as the settings file writes it."""
    box = QComboBox()
    for choice in choices:
        box.addItem(_(said[choice]), choice)
    return box


def _chosen_word(box: QComboBox, standard: str) -> str:
    found = box.currentData()
    return found if isinstance(found, str) else standard


def _show_word(box: QComboBox, word: str) -> None:
    found = box.findData(word)
    box.setCurrentIndex(found if found >= 0 else 0)


class SshOptionsPages:
    """Every page of SSH options of one connection. It is no widget of its own: it puts its pages into the window's own tabs, so the
    connection's own fields and these stand side by side on one row of tabs (OR-14)."""

    def __init__(self, tabs: QTabWidget, changed: Callable[[], None], ask_for_file: Callable[[str, str], str]) -> None:
        self.changed: Callable[[], None] = changed
        self.ask_for_file: Callable[[str, str], str] = ask_for_file
        self.fields: list[QWidget] = []  # everything that is greyed on an FTP connection (OR-7, OR-20)
        self.server_command = QLineEdit()
        self.server_command.setMaxLength(sshoptions.LONGEST_COMMAND)
        self.server_command.setToolTip(_(SERVER_COMMAND_TIP))
        self.sftp_version = _spin(sshoptions.LOWEST_SFTP_VERSION, sshoptions.HIGHEST_SFTP_VERSION)
        self.sftp_version.setToolTip(_(PROTOCOL_TIP))
        self.packet_bytes = SnappingSpinBox(sshoptions.SMALLEST_PACKET, sshoptions.LARGEST_PACKET)
        self.queue_bytes = SnappingSpinBox(sshoptions.SMALLEST_QUEUE, sshoptions.LARGEST_QUEUE)
        for box in (self.packet_bytes, self.queue_bytes):
            box.setSuffix(" bytes")
            box.setToolTip(_(SIZE_TIP))
            box.setSpecialValueText(_(LIBRARY_PICKS))
        self.timeout_seconds = _spin(0, sshoptions.LONGEST_TIMEOUT, " seconds")
        self.timeout_seconds.setToolTip(_(TIMEOUT_TIP))
        self.timeout_seconds.setSpecialValueText(_(OWN_TIMEOUT_TEXT))
        self.addresses = _words(sshoptions.ADDRESS_CHOICES, ADDRESS_WORDS)
        self.compression = QCheckBox(_(COMPRESSION_TEXT))
        self.compression.setToolTip(_(COMPRESSION_TIP))
        self.bind_address = QLineEdit()
        self.bind_address.setMaxLength(sshoptions.LONGEST_NAME)
        self.bind_address.setToolTip(_(BIND_TIP))
        self.proxy_kind = _words(sshoptions.PROXY_CHOICES, PROXY_WORDS)
        self.proxy_host = QLineEdit()
        self.proxy_host.setMaxLength(sshoptions.LONGEST_NAME)
        self.proxy_port = _spin(0, HIGHEST_PORT)
        self.proxy_port.setToolTip(_(PROXY_PORT_TIP))
        self.proxy_user = QLineEdit()
        self.proxy_user.setMaxLength(sshoptions.LONGEST_NAME)
        self.proxy_password = QLineEdit()
        self.proxy_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.proxy_eye = PasswordEye(self.proxy_password)
        self.proxy_command = QLineEdit()
        self.proxy_command.setMaxLength(sshoptions.LONGEST_COMMAND)
        self.proxy_command.setToolTip(_(PROXY_COMMAND_TIP))
        self.proxy_looks_up_names = QCheckBox(_(PROXY_NAMES_TEXT))
        self.proxy_looks_up_names.setToolTip(_(PROXY_NAMES_TIP))
        self.jump_host = QLineEdit()
        self.jump_host.setMaxLength(sshoptions.LONGEST_NAME)
        self.jump_host.setToolTip(_(JUMP_TIP))
        self.jump_port = _spin(LOWEST_PORT, HIGHEST_PORT)
        self.jump_user = QLineEdit()
        self.jump_user.setMaxLength(sshoptions.LONGEST_NAME)
        self.jump_key_file = QLineEdit()
        self.jump_key_file.setMaxLength(sshoptions.LONGEST_PATH)
        self.jump_browse = QPushButton(_(BROWSE_TEXT))
        self.jump_browse.setAutoDefault(False)
        self.jump_password = QLineEdit()
        self.jump_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.jump_eye = PasswordEye(self.jump_password)
        self.use_agent = QCheckBox(_(AGENT_TEXT))
        self.forward_agent = QCheckBox(_(FORWARD_TEXT))
        self.forward_agent.setToolTip(_(FORWARD_TIP))
        self.keyboard_interactive = QCheckBox(_(QUESTIONS_TEXT))
        self.keyboard_interactive.setToolTip(_(QUESTIONS_TIP))
        self.certificate_file = QLineEdit()
        self.certificate_file.setMaxLength(sshoptions.LONGEST_PATH)
        self.certificate_file.setToolTip(_(CERTIFICATE_TIP))
        self.certificate_browse = QPushButton(_(BROWSE_TEXT))
        self.certificate_browse.setAutoDefault(False)
        self.change_expired_password = QCheckBox(_(EXPIRED_TEXT))
        self.change_expired_password.setToolTip(_(EXPIRED_TIP))
        self.algorithms: dict[str, QLineEdit] = {}
        for kind in sshlogin.ALGORITHM_KINDS:
            field = QLineEdit()
            field.setMaxLength(sshoptions.LONGEST_LIST)
            field.setToolTip(_(ALGORITHM_TIP))
            names = sshlogin.known_names(kind)
            if names:
                completer = QCompleter(names, field)
                completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)  # an algorithm name is offered whatever case it is typed in
                field.setCompleter(completer)
            self.algorithms[kind] = field
        self.rekey_megabytes = _spin(0, sshoptions.MOST_REKEY_MEGABYTES, " MB")
        self.rekey_minutes = _spin(0, sshoptions.MOST_REKEY_MINUTES, " minutes")
        for box in (self.rekey_megabytes, self.rekey_minutes):
            box.setToolTip(_(REKEY_TIP))
            box.setSpecialValueText(_(LIBRARY_PICKS))
        self.pinned_host_key = QPlainTextEdit()
        self.pinned_host_key.setReadOnly(True)  # it comes from the window that asks about a new server, never typed here (FK-08)
        self.pinned_host_key.setToolTip(_(PINNED_TIP))
        self.pinned_host_key.setMaximumHeight(self.pinned_host_key.fontMetrics().height() * 4)
        self.forget_pinned = QPushButton(_(FORGET_PINNED_TEXT))
        self.forget_pinned.setAutoDefault(False)
        self._pinned: str = ""
        self.own_tips: dict[QWidget, str] = {}  # each field's own hover text, kept apart so greying never writes over it (OR-22)
        for page, label in (
            (self._transfer_page(), _("File transfer")),
            (self._network_page(), _("Network")),
            (self._proxy_page(), _("Proxy")),
            (self._jump_page(), _("Jump host")),
            (self._login_page(), _("Login")),
            (self._algorithms_page(), _("Algorithms")),
            (self._host_key_page(), _("Host key")),
        ):
            tabs.addTab(page, label)
        for field in self.fields:
            self.own_tips[field] = field.toolTip()
        self._listen()

    # --- the pages ------------------------------------------------------

    def _page(self, rows: Sequence[tuple[str, QWidget | QHBoxLayout]]) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        for label, field in rows:
            if isinstance(field, QHBoxLayout):
                form.addRow(label, field)
            else:
                form.addRow(label, field)
                self.fields.append(field)
        return scrolled_page(page)

    def _with_button(self, field: QWidget, button: QPushButton) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(field)
        row.addWidget(button)
        self.fields.extend((field, button))
        return row

    def _transfer_page(self) -> QWidget:
        return self._page(
            (
                (_(SERVER_COMMAND_LABEL), self.server_command),
                (_(PROTOCOL_LABEL), self.sftp_version),
                (_(PACKET_LABEL), self.packet_bytes),
                (_(QUEUE_LABEL), self.queue_bytes),
            )
        )

    def _network_page(self) -> QWidget:
        return self._page(((_(TIMEOUT_LABEL), self.timeout_seconds), (_(ADDRESSES_LABEL), self.addresses), ("", self.compression), (_(BIND_LABEL), self.bind_address)))

    def _proxy_page(self) -> QWidget:
        return self._page(
            (
                (_(PROXY_LABEL), self.proxy_kind),
                (_(PROXY_HOST_LABEL), self.proxy_host),
                (_(PROXY_PORT_LABEL), self.proxy_port),
                (_(PROXY_USER_LABEL), self.proxy_user),
                (_(PROXY_PASSWORD_LABEL), self.proxy_password),
                (_(PROXY_COMMAND_LABEL), self.proxy_command),
                ("", self.proxy_looks_up_names),
            )
        )

    def _jump_page(self) -> QWidget:
        return self._page(
            (
                (_(JUMP_LABEL), self.jump_host),
                (_(JUMP_PORT_LABEL), self.jump_port),
                (_(JUMP_USER_LABEL), self.jump_user),
                (_(JUMP_KEY_LABEL), self._with_button(self.jump_key_file, self.jump_browse)),
                (_(JUMP_PASSWORD_LABEL), self.jump_password),
            )
        )

    def _login_page(self) -> QWidget:
        return self._page(
            (
                ("", self.use_agent),
                ("", self.forward_agent),
                ("", self.keyboard_interactive),
                (_(CERTIFICATE_LABEL), self._with_button(self.certificate_file, self.certificate_browse)),
                ("", self.change_expired_password),
            )
        )

    def _algorithms_page(self) -> QWidget:
        rows: list[tuple[str, QWidget | QHBoxLayout]] = [(_(ALGORITHM_LABELS[kind]), self.algorithms[kind]) for kind in sshlogin.ALGORITHM_KINDS]
        rows.append((_(REKEY_SIZE_LABEL), self.rekey_megabytes))
        rows.append((_(REKEY_TIME_LABEL), self.rekey_minutes))
        return self._page(rows)

    def _host_key_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.addRow(_(PINNED_LABEL), self.pinned_host_key)
        form.addRow("", self.forget_pinned)
        note = QLabel(_(PINNED_SHORT))
        note.setWordWrap(True)
        form.addRow("", note)
        self.fields.extend((self.pinned_host_key, self.forget_pinned))
        return scrolled_page(page)

    # --- what the window asks of it -------------------------------------

    def _listen(self) -> None:
        for field in (
            self.server_command,
            self.bind_address,
            self.proxy_host,
            self.proxy_user,
            self.proxy_password,
            self.proxy_command,
            self.jump_host,
            self.jump_user,
            self.jump_key_file,
            self.jump_password,
            self.certificate_file,
            *self.algorithms.values(),
        ):
            field.textChanged.connect(self._told)
        for box in (self.sftp_version, self.packet_bytes, self.queue_bytes, self.timeout_seconds, self.proxy_port, self.jump_port, self.rekey_megabytes, self.rekey_minutes):
            box.valueChanged.connect(self._told)
        for mark in (self.compression, self.proxy_looks_up_names, self.use_agent, self.forward_agent, self.keyboard_interactive, self.change_expired_password):
            mark.toggled.connect(self._told)
        for words in (self.addresses, self.proxy_kind):
            words.currentIndexChanged.connect(self._told)
        self.proxy_kind.currentIndexChanged.connect(self._proxy_kind_changed)
        self.jump_browse.clicked.connect(self._browse_for_jump_key)
        self.certificate_browse.clicked.connect(self._browse_for_certificate)
        self.forget_pinned.clicked.connect(self._forget_the_pinned_key)

    def _told(self) -> None:
        self.changed()

    def _browse_for_jump_key(self) -> None:
        found = self.ask_for_file(_(JUMP_KEY_LABEL), self.jump_key_file.text())
        if found:
            self.jump_key_file.setText(found)

    def _browse_for_certificate(self) -> None:
        found = self.ask_for_file(_(CERTIFICATE_LABEL), self.certificate_file.text())
        if found:
            self.certificate_file.setText(found)

    def _forget_the_pinned_key(self) -> None:
        self._pinned = ""
        self._show_pinned()
        self.changed()

    def _show_pinned(self) -> None:
        self.pinned_host_key.setPlainText(self._pinned or _(PINNED_NONE))
        self.forget_pinned.setEnabled(bool(self._pinned))

    def _proxy_kind_changed(self) -> None:
        """Only the fields the chosen way really uses can be filled in; the others are greyed with their reason (OR-20). A proxy with
        no port yet is offered the usual port of the kind chosen, which the person sees and can type over: a port left at nothing would
        refuse the connection (review round 5)."""
        kind = _chosen_word(self.proxy_kind, sshoptions.NO_PROXY)
        if kind in USUAL_PORTS and not self.proxy_port.value():
            self.proxy_port.setValue(USUAL_PORTS[kind])
        self.set_usable(self._usable)

    def show_options(self, options: SshOptions, proxy_stored: bool = False, jump_stored: bool = False) -> None:
        """Every field filled in from one connection's options. A stored password is never put into a field, as the connection's own
        password never is: the field says it is stored, and an empty field leaves what is stored exactly as it is (OR-19, OR-24)."""
        self.server_command.setText(options.server_command)
        self.sftp_version.setValue(options.sftp_version)
        self.packet_bytes.setValue(options.packet_bytes)
        self.queue_bytes.setValue(options.queue_bytes)
        self.timeout_seconds.setValue(options.timeout_seconds)
        _show_word(self.addresses, options.addresses)
        self.compression.setChecked(options.compression)
        self.bind_address.setText(options.bind_address)
        _show_word(self.proxy_kind, options.proxy_kind)
        self.proxy_host.setText(options.proxy_host)
        self.proxy_port.setValue(options.proxy_port)
        self.proxy_user.setText(options.proxy_user)
        self.proxy_password.clear()
        self.proxy_password.setPlaceholderText(_(STORED_TEXT) if proxy_stored else "")
        self.proxy_command.setText(options.proxy_command)
        self.proxy_looks_up_names.setChecked(options.proxy_looks_up_names)
        self.jump_host.setText(options.jump_host)
        self.jump_port.setValue(options.jump_port)
        self.jump_user.setText(options.jump_user)
        self.jump_key_file.setText(options.jump_key_file)
        self.jump_password.clear()
        self.jump_password.setPlaceholderText(_(STORED_TEXT) if jump_stored else "")
        self.use_agent.setChecked(options.use_agent)
        self.forward_agent.setChecked(options.forward_agent)
        self.keyboard_interactive.setChecked(options.keyboard_interactive)
        self.certificate_file.setText(options.certificate_file)
        self.change_expired_password.setChecked(options.change_expired_password)
        for kind, field in self.algorithms.items():
            field.setText(getattr(options, kind))
        self.rekey_megabytes.setValue(options.rekey_megabytes)
        self.rekey_minutes.setValue(options.rekey_minutes)
        self._pinned = options.pinned_host_key
        self._show_pinned()

    def pin_shown(self, line: str) -> None:
        """The key kept with this connection, shown. Only that one field changes: the pages may hold edits the person has not saved,
        and a typed password for a proxy or a jump host, and none of that is this window's to throw away (FK-08, review round 16)."""
        self._pinned = line
        self._show_pinned()

    def chosen(self) -> SshOptions:
        """The options as the pages stand now. A pinned host key is kept as it was: it is set from the window that asks about a new
        server, and taken away by the button here (FK-08)."""
        return SshOptions(
            server_command=self.server_command.text().strip(),
            sftp_version=self.sftp_version.value(),
            packet_bytes=self.packet_bytes.snapped(),
            queue_bytes=self.queue_bytes.snapped(),
            timeout_seconds=self.timeout_seconds.value(),
            addresses=_chosen_word(self.addresses, sshoptions.ANY_ADDRESS),
            compression=self.compression.isChecked(),
            bind_address=self.bind_address.text().strip(),
            proxy_kind=_chosen_word(self.proxy_kind, sshoptions.NO_PROXY),
            proxy_host=self.proxy_host.text().strip(),
            proxy_port=self.proxy_port.value(),
            proxy_user=self.proxy_user.text().strip(),
            proxy_command=self.proxy_command.text().strip(),
            proxy_looks_up_names=self.proxy_looks_up_names.isChecked(),
            jump_host=self.jump_host.text().strip(),
            jump_port=self.jump_port.value(),
            jump_user=self.jump_user.text().strip(),
            jump_key_file=self.jump_key_file.text().strip(),
            use_agent=self.use_agent.isChecked(),
            forward_agent=self.forward_agent.isChecked(),
            keyboard_interactive=self.keyboard_interactive.isChecked(),
            certificate_file=self.certificate_file.text().strip(),
            change_expired_password=self.change_expired_password.isChecked(),
            key_exchange=self.algorithms[sshlogin.KEY_EXCHANGE].text().strip(),
            ciphers=self.algorithms[sshlogin.CIPHERS].text().strip(),
            macs=self.algorithms[sshlogin.MACS].text().strip(),
            host_key_types=self.algorithms[sshlogin.HOST_KEY_TYPES].text().strip(),
            rekey_megabytes=self.rekey_megabytes.value(),
            rekey_minutes=self.rekey_minutes.value(),
            pinned_host_key=self._pinned,
        )

    def passwords(self) -> tuple[str, str]:
        """The password typed for the proxy and the one typed for the jump host. Empty means the person typed none, which leaves what
        is stored as it is (OR-24)."""
        return (self.proxy_password.text(), self.jump_password.text())

    _usable: bool = True

    def _usable_now(self, field: QWidget, usable: bool, why: str) -> None:
        """One field greyed or not, and its hover text: its own while it can be used, and the reason it can't while it is greyed. The
        field's own text is kept apart, so greying never writes over it (OR-20, OR-22)."""
        field.setEnabled(usable)
        field.setToolTip(self.own_tips.get(field, "") if usable else why)

    def set_usable(self, is_ssh: bool) -> None:
        """Everything here is greyed with its reason on a connection that is no SSH connection (OR-7, OR-20), and within the pages only
        the fields the chosen way through really uses can be filled in, each with the reason it can't."""
        self._usable = is_ssh
        for field in self.fields:
            self._usable_now(field, is_ssh, _(ONLY_SSH))
        if not is_ssh:
            return
        kind = _chosen_word(self.proxy_kind, sshoptions.NO_PROXY)
        reaches = kind in sshoptions.PROXY_SERVERS
        commands = kind == sshoptions.PROXY_COMMAND
        why = _(NO_PROXY_CHOSEN) if kind == sshoptions.NO_PROXY else _(FOR_A_PROXY_SERVER)
        for field in (self.proxy_host, self.proxy_port, self.proxy_user, self.proxy_password):
            self._usable_now(field, reaches, why)
        # an HTTP proxy always looks the name up itself, so there is nothing to choose
        self._usable_now(self.proxy_looks_up_names, reaches and kind != sshoptions.HTTP_PROXY, _(HTTP_LOOKS_IT_UP) if kind == sshoptions.HTTP_PROXY else why)
        self._usable_now(self.proxy_command, commands, _(NO_PROXY_CHOSEN) if kind == sshoptions.NO_PROXY else _(FOR_A_COMMAND))
        self._show_pinned()
