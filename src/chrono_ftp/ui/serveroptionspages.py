"""The FTP and server options of one connection, on two pages of their own in the connection window: FTP (greyed on an SSH connection)
and Server (keepalive, time difference, names and links). What the options are is in core/serveroptions.py (FL-01 to FL-07, D-118)."""

from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QWidget

from chrono_ftp.core import serveroptions
from chrono_ftp.core.connection import HIGHEST_PORT
from chrono_ftp.core.language import _, N_
from chrono_ftp.core.serveroptions import ServerOptions
from chrono_ftp.ui.sshoptionspages import BROWSE_TEXT, scrolled_page

# --- Version ------------------------------------------------------------
__version__ = "serveroptionspages.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: The commands after login and the recycle folder on the page Server (FO-05)
# v1.0.72: Initial: the pages FTP and Server of the connection window (FL-01 to FL-07, D-118)

FTP_PAGE: str = N_("FTP")
SERVER_PAGE: str = N_("Server")
ONLY_FTP: str = N_("Only an FTP connection uses this.")
ENCRYPTION_LABEL: str = N_("Encryption")
ENCRYPTION_WORDS: dict[str, str] = {
    serveroptions.NOT_CHOSEN: N_("TLS where the server has it; ask when it has none"),
    serveroptions.NO_TLS: N_("None (not encrypted)"),
    serveroptions.IMPLICIT_TLS: N_("Implicit TLS"),
    serveroptions.EXPLICIT_TLS: N_("Explicit TLS"),
}
ENCRYPTION_TIP: str = N_("Implicit TLS is encrypted from the first byte, usually on port 990; Explicit TLS asks for it on the usual port and never goes on without it.")
PASSIVE_TEXT: str = N_("Passive mode")
PASSIVE_TIP: str = N_("The data connection is opened from this computer. Off: the server connects back to this computer (active mode).")
PASSIVE_ADDRESS_LABEL: str = N_("Passive address")
PASSIVE_ADDRESS_WORDS: dict[str, str] = {
    serveroptions.ON: N_("The server's own address"),
    serveroptions.OFF: N_("The address the server names"),
    serveroptions.AUTO: N_("Automatic"),
}
PASSIVE_ADDRESS_TIP: str = N_("Automatic uses the address the server names, unless only the server's own address can be reached from here.")
MLSD_LABEL: str = N_("Modern listing (MLSD)")
LIST_ALL_LABEL: str = N_("Hidden files in LIST (-a)")
THREE_WORDS: dict[str, str] = {serveroptions.AUTO: N_("Automatic"), serveroptions.ON: N_("On"), serveroptions.OFF: N_("Off")}
ACCOUNT_LABEL: str = N_("Account (ACCT)")
ACCOUNT_TIP: str = N_("Sent only where the server asks for an account after the password.")
REUSE_TEXT: str = N_("Reuse the TLS session for data")
REUSE_TIP: str = N_("Many servers want the data connection to continue the encrypted session of the login.")
LOWEST_TLS_LABEL: str = N_("Lowest TLS version")
HIGHEST_TLS_LABEL: str = N_("Highest TLS version")
CLIENT_CERTIFICATE_LABEL: str = N_("Client certificate")
CLIENT_CERTIFICATE_TIP: str = N_("A PEM file with the certificate and its key, for a server that asks this computer to show one.")
PORTS_LABEL: str = N_("Ports for active mode")
SYSTEM_PICKS: str = N_("Any")
PORTS_TIP: str = N_("The ports this computer listens on in active mode, from the first to the second. Any at either end: the system picks one.")
KEEPALIVE_LABEL: str = N_("Keepalive")
KEEPALIVE_WORDS: dict[str, str] = {
    serveroptions.KEEPALIVE_OFF: N_("Off"),
    serveroptions.KEEPALIVE_PACKET: N_("Keepalive messages"),
    serveroptions.KEEPALIVE_COMMAND: N_("A dummy command"),
    serveroptions.KEEPALIVE_LISTING: N_("A folder listing"),
}
KEEPALIVE_TIP: str = N_("How an idle connection keeps the server from closing it.")
EVERY_LABEL: str = N_("Every")
SECONDS_SUFFIX: str = N_(" seconds")
TIME_AUTOMATIC_TEXT: str = N_("Find the time difference by itself")
TIME_AUTOMATIC_TIP: str = N_("SFTP and the modern FTP listing give the time in UTC; an older FTP listing is compared once with the server's UTC.")
TIME_LABEL: str = N_("Time difference")
MINUTES_SUFFIX: str = N_(" minutes")
TIME_TIP: str = N_("Added to every time the server gives, for a server whose clock is off.")
UTF8_LABEL: str = N_("UTF-8 for names")
UTF8_WORDS: dict[str, str] = {serveroptions.AUTO: N_("Automatic"), serveroptions.ON: N_("On"), serveroptions.OFF: N_("Off (Latin-1)")}
UTF8_TIP: str = N_("Off: the server's names are read as Latin-1.")
RESOLVE_TEXT: str = N_("Resolve links")
RESOLVE_TIP: str = N_("Asks where each link leads, so a link to a folder opens as a folder.")
FOLLOW_TEXT: str = N_("Follow links to folders")
FOLLOW_TIP: str = N_("A download and a folder size go into a link to a folder. A delete or a change of rights never does.")
TIME_STEP_MINUTES: int = 15
LOGIN_COMMANDS_LABEL: str = N_("Commands after login")
LOGIN_COMMANDS_TIP: str = N_("One command a line, run in this order right after each login: shell commands on SSH, FTP commands on FTP (such as SITE UMASK 022). One that fails is written to the session log and stops nothing.")
RECYCLE_LABEL: str = N_("Recycle folder on the server")
RECYCLE_TIP: str = N_("Empty: Delete deletes. Otherwise what is deleted, or replaced by an upload, moves into this folder; a folder without a / first lies in the home folder. It is made when it is missing. Deleting inside it deletes for real.")
LOGIN_COMMAND_LINES: int = 4


def _words(choices: Sequence[str], said: dict[str, str]) -> QComboBox:
    box = QComboBox()
    for choice in choices:
        box.addItem(_(said[choice]), choice)
    return box


def _chosen(box: QComboBox, standard: str) -> str:
    found = box.currentData()
    return found if isinstance(found, str) else standard


def _show(box: QComboBox, word: str) -> None:
    found = box.findData(word)
    box.setCurrentIndex(found if found >= 0 else 0)


class ServerOptionsPages:
    """The pages FTP and Server, put into the window's own tabs beside the connection's own fields and the SSH pages (OR-14). What a
    connection can't use is greyed with its reason, never hidden (OR-7, OR-20)."""

    def __init__(self, tabs: QTabWidget, changed: Callable[[], None], ask_for_file: Callable[[str, str], str], encryption_chosen: Callable[[str], None]) -> None:
        self.changed: Callable[[], None] = changed
        self.ask_for_file: Callable[[str, str], str] = ask_for_file
        self.encryption_chosen: Callable[[str], None] = encryption_chosen
        self.is_ftp: bool = False
        self.encryption = _words(serveroptions.ENCRYPTIONS, ENCRYPTION_WORDS)
        self.passive = QCheckBox(_(PASSIVE_TEXT))
        self.passive_address = _words((serveroptions.ON, serveroptions.AUTO, serveroptions.OFF), PASSIVE_ADDRESS_WORDS)
        self.mlsd = _words(serveroptions.THREE_WAY, THREE_WORDS)
        self.list_all = _words(serveroptions.THREE_WAY, THREE_WORDS)
        self.account = QLineEdit()
        self.account.setMaxLength(serveroptions.LONGEST_ACCOUNT)
        self.tls_reuse = QCheckBox(_(REUSE_TEXT))
        self.tls_lowest = QComboBox()
        self.tls_highest = QComboBox()
        for box in (self.tls_lowest, self.tls_highest):
            for version in serveroptions.TLS_VERSIONS:
                box.addItem(f"TLS {version}", version)
        self.client_certificate = QLineEdit()
        self.client_certificate.setMaxLength(serveroptions.LONGEST_PATH)
        self.certificate_browse = QPushButton(_(BROWSE_TEXT))
        self.certificate_browse.setAutoDefault(False)
        self.port_lowest = self._port_box()
        self.port_highest = self._port_box()
        self.keepalive = QComboBox()
        self.keepalive_seconds = QSpinBox()
        self.keepalive_seconds.setRange(serveroptions.FEWEST_SECONDS, serveroptions.MOST_SECONDS)
        self.keepalive_seconds.setSuffix(_(SECONDS_SUFFIX))
        self.time_automatic = QCheckBox(_(TIME_AUTOMATIC_TEXT))
        self.time_minutes = QSpinBox()
        self.time_minutes.setRange(-serveroptions.MOST_MINUTES, serveroptions.MOST_MINUTES)
        self.time_minutes.setSingleStep(TIME_STEP_MINUTES)
        self.time_minutes.setSuffix(_(MINUTES_SUFFIX))
        self.utf8 = _words(serveroptions.THREE_WAY, UTF8_WORDS)
        self.resolve_links = QCheckBox(_(RESOLVE_TEXT))
        self.follow_folder_links = QCheckBox(_(FOLLOW_TEXT))
        self.login_commands = QPlainTextEdit()
        self.login_commands.setTabChangesFocus(True)
        self.login_commands.setFixedHeight(self.login_commands.fontMetrics().lineSpacing() * LOGIN_COMMAND_LINES + 2 * self.login_commands.frameWidth() + 8)
        self.recycle_folder = QLineEdit()
        self.recycle_folder.setMaxLength(serveroptions.LONGEST_PATH)
        self.own_tips: dict[QWidget, str] = {
            self.encryption: _(ENCRYPTION_TIP),
            self.passive: _(PASSIVE_TIP),
            self.passive_address: _(PASSIVE_ADDRESS_TIP),
            self.account: _(ACCOUNT_TIP),
            self.tls_reuse: _(REUSE_TIP),
            self.client_certificate: _(CLIENT_CERTIFICATE_TIP),
            self.port_lowest: _(PORTS_TIP),
            self.port_highest: _(PORTS_TIP),
            self.keepalive: _(KEEPALIVE_TIP),
            self.time_automatic: _(TIME_AUTOMATIC_TIP),
            self.time_minutes: _(TIME_TIP),
            self.utf8: _(UTF8_TIP),
            self.resolve_links: _(RESOLVE_TIP),
            self.follow_folder_links: _(FOLLOW_TIP),
            self.login_commands: _(LOGIN_COMMANDS_TIP),
            self.recycle_folder: _(RECYCLE_TIP),
        }
        for field, tip in self.own_tips.items():
            field.setToolTip(tip)
        self.ftp_fields: list[QWidget] = [
            self.encryption,
            self.passive,
            self.passive_address,
            self.mlsd,
            self.list_all,
            self.account,
            self.tls_reuse,
            self.tls_lowest,
            self.tls_highest,
            self.client_certificate,
            self.certificate_browse,
            self.port_lowest,
            self.port_highest,
            self.utf8,
        ]
        tabs.addTab(self._ftp_page(), _(FTP_PAGE))
        tabs.addTab(self._server_page(), _(SERVER_PAGE))
        self._fill_keepalives(serveroptions.SSH_KEEPALIVES)
        self._listen()

    @staticmethod
    def _port_box() -> QSpinBox:
        box = QSpinBox()
        box.setRange(serveroptions.ANY_PORT, HIGHEST_PORT)
        box.setSpecialValueText(_(SYSTEM_PICKS))
        return box

    # --- the pages ------------------------------------------------------

    def _ftp_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.addRow(_(ENCRYPTION_LABEL), self.encryption)
        form.addRow("", self.passive)
        form.addRow(_(PASSIVE_ADDRESS_LABEL), self.passive_address)
        ports = QHBoxLayout()
        ports.addWidget(self.port_lowest)
        ports.addWidget(self.port_highest)
        form.addRow(_(PORTS_LABEL), ports)
        form.addRow(_(MLSD_LABEL), self.mlsd)
        form.addRow(_(LIST_ALL_LABEL), self.list_all)
        form.addRow(_(UTF8_LABEL), self.utf8)
        form.addRow(_(ACCOUNT_LABEL), self.account)
        form.addRow("", self.tls_reuse)
        form.addRow(_(LOWEST_TLS_LABEL), self.tls_lowest)
        form.addRow(_(HIGHEST_TLS_LABEL), self.tls_highest)
        certificate = QHBoxLayout()
        certificate.addWidget(self.client_certificate)
        certificate.addWidget(self.certificate_browse)
        form.addRow(_(CLIENT_CERTIFICATE_LABEL), certificate)
        return scrolled_page(page)

    def _server_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.addRow(_(KEEPALIVE_LABEL), self.keepalive)
        form.addRow(_(EVERY_LABEL), self.keepalive_seconds)
        form.addRow("", self.time_automatic)
        form.addRow(_(TIME_LABEL), self.time_minutes)
        form.addRow("", self.resolve_links)
        form.addRow("", self.follow_folder_links)
        form.addRow(_(LOGIN_COMMANDS_LABEL), self.login_commands)
        form.addRow(_(RECYCLE_LABEL), self.recycle_folder)
        return scrolled_page(page)

    # --- what the window asks of it -------------------------------------

    def _listen(self) -> None:
        for box in (self.encryption, self.passive_address, self.mlsd, self.list_all, self.tls_lowest, self.tls_highest, self.keepalive, self.utf8):
            box.currentIndexChanged.connect(self._told)
        for mark in (self.passive, self.tls_reuse, self.time_automatic, self.resolve_links, self.follow_folder_links):
            mark.toggled.connect(self._told)
        for number in (self.port_lowest, self.port_highest, self.keepalive_seconds, self.time_minutes):
            number.valueChanged.connect(self._told)
        for field in (self.account, self.client_certificate, self.recycle_folder):
            field.textChanged.connect(self._told)
        self.login_commands.textChanged.connect(self._told)
        self.encryption.activated.connect(self._encryption_picked)
        self.time_automatic.toggled.connect(self._grey)
        self.keepalive.currentIndexChanged.connect(self._grey)
        self.passive.toggled.connect(self._grey)
        self.certificate_browse.clicked.connect(self._browse_for_certificate)

    def _told(self) -> None:
        self.changed()

    def _encryption_picked(self, _index: int) -> None:
        self.encryption_chosen(_chosen(self.encryption, serveroptions.NOT_CHOSEN))

    def _browse_for_certificate(self) -> None:
        found = self.ask_for_file(_(CLIENT_CERTIFICATE_LABEL), self.client_certificate.text())
        if found:
            self.client_certificate.setText(found)

    def _fill_keepalives(self, kinds: Sequence[str]) -> None:
        standing = _chosen(self.keepalive, "")
        self.keepalive.blockSignals(True)
        self.keepalive.clear()
        for kind in kinds:
            self.keepalive.addItem(_(KEEPALIVE_WORDS[kind]), kind)
        self.keepalive.blockSignals(False)
        _show(self.keepalive, standing)

    def show_options(self, options: ServerOptions, is_ftp: bool) -> None:
        """Every field filled in from one connection's options; the keepalive as the protocol really uses it."""
        self.is_ftp = is_ftp
        self._fill_keepalives(serveroptions.FTP_KEEPALIVES if is_ftp else serveroptions.SSH_KEEPALIVES)
        _show(self.encryption, options.encryption)
        self.passive.setChecked(options.passive)
        _show(self.passive_address, options.passive_address)
        _show(self.mlsd, options.mlsd)
        _show(self.list_all, options.list_all)
        self.account.setText(options.account)
        self.tls_reuse.setChecked(options.tls_reuse)
        _show(self.tls_lowest, options.tls_lowest)
        _show(self.tls_highest, options.tls_highest)
        self.client_certificate.setText(options.client_certificate)
        self.port_lowest.setValue(options.active_port_lowest)
        self.port_highest.setValue(options.active_port_highest)
        kind, seconds = serveroptions.keepalive_of(options, is_ftp)
        _show(self.keepalive, kind)
        self.keepalive_seconds.setValue(seconds)
        self.time_automatic.setChecked(options.time_automatic)
        self.time_minutes.setValue(options.time_minutes)
        _show(self.utf8, options.utf8)
        self.resolve_links.setChecked(options.resolve_links)
        self.follow_folder_links.setChecked(options.follow_folder_links)
        self.login_commands.setPlainText("\n".join(options.login_commands))
        self.recycle_folder.setText(options.recycle_folder)
        self._grey()

    def encryption_shown(self, encryption: str) -> None:
        """The encryption chosen in the window that asks about a server without TLS, shown; only that field changes (FL-01)."""
        self.encryption.blockSignals(True)
        _show(self.encryption, encryption)
        self.encryption.blockSignals(False)

    def chosen(self) -> ServerOptions:
        """The options as the pages stand now. A keepalive that is the protocol's own standard is kept as that standard, so a connection
        whose pages were only looked at writes nothing of it (FL-03)."""
        kind = _chosen(self.keepalive, serveroptions.PROTOCOL_STANDARD)
        seconds = self.keepalive_seconds.value()
        if (kind, seconds) == (serveroptions.FTP_KEEPALIVE if self.is_ftp else serveroptions.SSH_KEEPALIVE):
            kind, seconds = serveroptions.PROTOCOL_STANDARD, serveroptions.STANDARD_SECONDS
        lowest, highest = self.port_lowest.value(), self.port_highest.value()  # kept as typed: a range upside down is told at the connection
        return ServerOptions(
            encryption=_chosen(self.encryption, serveroptions.NOT_CHOSEN),
            passive=self.passive.isChecked(),
            passive_address=_chosen(self.passive_address, serveroptions.ON),
            mlsd=_chosen(self.mlsd, serveroptions.AUTO),
            list_all=_chosen(self.list_all, serveroptions.AUTO),
            account=self.account.text().strip(),
            tls_reuse=self.tls_reuse.isChecked(),
            tls_lowest=_chosen(self.tls_lowest, serveroptions.LOWEST_TLS_STANDARD),
            tls_highest=_chosen(self.tls_highest, serveroptions.HIGHEST_TLS_STANDARD),
            client_certificate=self.client_certificate.text().strip(),
            active_port_lowest=lowest,
            active_port_highest=highest,
            keepalive=kind,
            keepalive_seconds=seconds,
            time_automatic=self.time_automatic.isChecked(),
            time_minutes=self.time_minutes.value(),
            utf8=_chosen(self.utf8, serveroptions.AUTO),
            resolve_links=self.resolve_links.isChecked(),
            follow_folder_links=self.follow_folder_links.isChecked(),
            login_commands=self.typed_login_commands(),
            recycle_folder=self.recycle_folder.text().strip(),
        )

    def typed_login_commands(self) -> tuple[str, ...]:
        """One command a line, empty lines left out; at most as many, and as long, as the connection list keeps (OR-15)."""
        lines = [line.strip() for line in self.login_commands.toPlainText().splitlines() if line.strip()]
        return tuple(line[:serveroptions.LONGEST_LOGIN_COMMAND] for line in lines[:serveroptions.MOST_LOGIN_COMMANDS])

    def set_usable(self, is_ftp: bool) -> None:
        """The FTP fields are greyed with their reason on an SSH connection (OR-7, OR-20); the keepalive offers what the protocol has."""
        if is_ftp != self.is_ftp:
            standing = self.chosen()  # as the protocol before reads it: its standard stays a standard, of the new protocol
            self.is_ftp = is_ftp
            self._fill_keepalives(serveroptions.FTP_KEEPALIVES if is_ftp else serveroptions.SSH_KEEPALIVES)
            kind, seconds = serveroptions.keepalive_of(standing, is_ftp)
            _show(self.keepalive, kind)
            self.keepalive_seconds.setValue(seconds)
        self._grey()

    def _usable_now(self, field: QWidget, usable: bool, why: str) -> None:
        field.setEnabled(usable)
        field.setToolTip(self.own_tips.get(field, "") if usable else why)

    def _grey(self, *_ignored: object) -> None:
        for field in self.ftp_fields:
            self._usable_now(field, self.is_ftp, _(ONLY_FTP))
        if self.is_ftp:
            active = not self.passive.isChecked()
            self.passive_address.setEnabled(not active)
            self.port_lowest.setEnabled(active)
            self.port_highest.setEnabled(active)
        self.keepalive_seconds.setEnabled(_chosen(self.keepalive, "") != serveroptions.KEEPALIVE_OFF)
        self.time_minutes.setEnabled(not self.time_automatic.isChecked())
