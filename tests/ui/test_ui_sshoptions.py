"""The SSH options in the connection window, and the window that asks about a server Chrono FTP has not seen before (FK-01 to FK-08)."""

from collections.abc import Callable
from typing import cast

import asyncssh
import pytest
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton
from pytestqt.qtbot import QtBot

from chrono_ftp.config import connections
from chrono_ftp.connections.base import CERTIFICATE_KIND, CONNECTION_KIND, HOST_KEY_KIND, JUMP_HOST_KIND, RemoteConnection, UnknownServer
from chrono_ftp.connections import trust
from chrono_ftp.core import credentials
from chrono_ftp.core.connection import FTP, SFTP, Connection
from chrono_ftp.core.errors import CredentialError
from chrono_ftp.core.sshoptions import STANDARD, SshOptions
from chrono_ftp.core import sshoptions
from chrono_ftp.ui import hostkeydialog, mainwindow, sshoptionspages, windowtabs
from chrono_ftp.ui.connectionlist import ConnectionList
from chrono_ftp.ui.hostkeydialog import Answer, HostKeyDialog
from chrono_ftp.ui.sshoptionspages import SnappingSpinBox
from chrono_ftp.engine.jobs import Worker
from chrono_ftp.ui.session import Session
from chrono_ftp.ui.windowtabs import TabsPart, remembering
from tests.conftest import MemoryStore

# --- Version ------------------------------------------------------------
__version__ = "test_ui_sshoptions.py 0.0.53"

# --- Version history ----------------------------------------------------
# v0.0.53: Initial: the pages show and keep every SSH option, each field is greyed with its reason on an FTP connection, the proxy
#          fields follow the way chosen, the pinned key can be given up, the passwords of the proxy and the jump host follow their
#          connection, and the host key window shows all three fingerprints with its three ways of saying yes (FK-01 to FK-08)

FULL: SshOptions = SshOptions(
    server_command="sudo /usr/lib/openssh/sftp-server",
    sftp_version=4,
    packet_bytes=16384,
    queue_bytes=65536,
    timeout_seconds=45,
    addresses="ipv6",
    compression=True,
    bind_address="192.0.2.5",
    proxy_kind="socks5",
    proxy_host="p.example.com",
    proxy_port=1080,
    proxy_user="carrier",
    proxy_looks_up_names=True,
    jump_host="gate.example.com",
    jump_port=2222,
    jump_user="bob",
    jump_key_file="/keys/gate",
    use_agent=False,
    forward_agent=True,
    keyboard_interactive=False,
    certificate_file="/keys/id-cert.pub",
    change_expired_password=True,
    key_exchange="curve25519-sha256",
    ciphers="aes256-ctr",
    macs="hmac-sha2-256",
    host_key_types="ssh-ed25519",
    rekey_megabytes=512,
    rekey_minutes=30,
    pinned_host_key="[192.0.2.1]:22 ssh-ed25519 AAAAnothing",
)


def say_nothing(*args: object) -> None:
    """A stand-in for the one-sentence window: a test answers every window it causes (AGENTS.md 4.4.4)."""


def note_in(told: list[str]) -> Callable[..., None]:
    def note(*args: object) -> None:
        told.append(str(args[2]))

    return note


def answer_yes(*args: object) -> QMessageBox.StandardButton:
    return QMessageBox.StandardButton.Yes


def window_with(qtbot: QtBot, *saved: Connection) -> ConnectionList:
    connections.save(saved)
    window = ConnectionList()
    qtbot.addWidget(window)
    return window


def test_the_pages_show_every_ssh_option_of_the_connection_that_is_chosen(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", ssh=FULL))
    window.select_connection("Shop")
    pages = window.ssh_pages
    assert pages.server_command.text() == FULL.server_command and pages.sftp_version.value() == 4
    assert pages.packet_bytes.value() == 16384 and pages.queue_bytes.value() == 65536
    assert pages.timeout_seconds.value() == 45 and pages.compression.isChecked()
    assert pages.bind_address.text() == "192.0.2.5"
    assert pages.proxy_host.text() == "p.example.com" and pages.proxy_port.value() == 1080
    assert pages.jump_host.text() == "gate.example.com" and pages.jump_user.text() == "bob"
    assert not pages.use_agent.isChecked() and pages.forward_agent.isChecked()
    assert pages.certificate_file.text() == "/keys/id-cert.pub" and pages.change_expired_password.isChecked()
    assert pages.rekey_megabytes.value() == 512 and pages.rekey_minutes.value() == 30
    assert FULL.pinned_host_key in pages.pinned_host_key.toPlainText()


def test_what_the_pages_read_back_is_exactly_what_was_shown(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", ssh=FULL))
    window.select_connection("Shop")
    assert window.ssh_pages.chosen() == FULL  # every option, round and round, with nothing lost or changed
    assert window.from_fields().ssh == FULL


def test_a_connection_with_no_ssh_options_shows_the_standards_and_keeps_them(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Plain", host="plain.example.com"))
    window.select_connection("Plain")
    assert window.ssh_pages.chosen() == STANDARD


def test_an_option_changed_on_a_page_is_saved_with_the_connection(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    window.ssh_pages.server_command.setText("sudo /usr/lib/openssh/sftp-server")
    window.ssh_pages.compression.setChecked(True)
    assert window.save_button.isEnabled()  # Save lights up for an SSH option as it does for every other field
    window.save()
    kept = connections.load().connections
    assert kept[0].ssh.server_command == "sudo /usr/lib/openssh/sftp-server" and kept[0].ssh.compression


def test_every_ssh_field_is_greyed_with_its_reason_on_an_ftp_connection(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Files", host="files.example.com", protocol=FTP, port=21))
    window.select_connection("Files")
    pages = window.ssh_pages
    assert pages.fields, "the pages hold fields"
    for field in pages.fields:
        assert not field.isEnabled(), field
        assert field.toolTip() == sshoptionspages.ONLY_SSH, field  # greyed, never hidden, and it says why (OR-7, OR-20)


def test_the_ssh_fields_come_back_when_the_protocol_is_set_to_sftp(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Files", host="files.example.com", protocol=FTP, port=21))
    window.select_connection("Files")
    window.protocol.setCurrentIndex(window.protocol.findData(SFTP))
    assert window.ssh_pages.server_command.isEnabled()


def test_only_the_proxy_fields_the_chosen_way_uses_can_be_filled_in(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    pages = window.ssh_pages
    assert not pages.proxy_host.isEnabled() and not pages.proxy_command.isEnabled()  # nothing chosen: neither is used
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("socks5"))
    assert pages.proxy_host.isEnabled() and pages.proxy_looks_up_names.isEnabled() and not pages.proxy_command.isEnabled()
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("http"))
    assert pages.proxy_host.isEnabled() and not pages.proxy_looks_up_names.isEnabled()  # an HTTP proxy always looks it up itself
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("command"))
    assert pages.proxy_command.isEnabled() and not pages.proxy_host.isEnabled()


def test_the_pinned_host_key_can_be_given_up_and_the_remembered_keys_count_again(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", ssh=FULL))
    window.select_connection("Shop")
    assert window.ssh_pages.forget_pinned.isEnabled()
    window.ssh_pages.forget_pinned.click()
    assert window.ssh_pages.chosen().pinned_host_key == ""
    assert not window.ssh_pages.forget_pinned.isEnabled()  # there is nothing left to give up
    window.save()
    assert connections.load().connections[0].ssh.pinned_host_key == ""


def test_a_stored_password_of_the_proxy_or_the_jump_host_is_never_put_into_a_field(qtbot: QtBot, memory_store: MemoryStore) -> None:
    memory_store.write(credentials.extra_key("Shop", credentials.PROXY), "proxy-secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    assert window.ssh_pages.proxy_password.text() == ""  # never shown (OR-19)
    assert window.ssh_pages.proxy_password.placeholderText() == sshoptionspages.STORED_TEXT
    assert window.ssh_pages.jump_password.placeholderText() == ""


def test_a_password_typed_for_the_proxy_or_the_jump_host_is_stored_under_its_own_name(qtbot: QtBot, memory_store: MemoryStore) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    window.ssh_pages.proxy_password.setText("proxy-secret")
    window.ssh_pages.jump_password.setText("gate-secret")
    window.save()
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) == "proxy-secret"
    assert memory_store.read(credentials.extra_key("Shop", credentials.JUMP)) == "gate-secret"
    assert memory_store.read("Shop") is None  # the connection's own password was not typed, so none was stored


def test_an_empty_password_field_leaves_what_is_stored_exactly_as_it_is(qtbot: QtBot, memory_store: MemoryStore) -> None:
    memory_store.write(credentials.extra_key("Shop", credentials.PROXY), "proxy-secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    window.save()
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) == "proxy-secret"


def test_a_renamed_connection_takes_the_passwords_of_its_proxy_and_its_jump_host_along(qtbot: QtBot, memory_store: MemoryStore) -> None:
    for what, secret in ((credentials.PROXY, "proxy-secret"), (credentials.JUMP, "gate-secret")):
        memory_store.write(credentials.extra_key("Shop", what), secret)
    memory_store.write("Shop", "its-own")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    window.name.setText("Market")
    window.save()
    assert memory_store.read("Market") == "its-own"
    assert memory_store.read(credentials.extra_key("Market", credentials.PROXY)) == "proxy-secret"
    assert memory_store.read(credentials.extra_key("Market", credentials.JUMP)) == "gate-secret"
    assert not [name for name in memory_store.passwords if name.startswith("Shop")]  # nothing is left under the old name


def test_a_deleted_connection_leaves_none_of_its_passwords_behind(qtbot: QtBot, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in credentials.keys_of("Shop"):
        memory_store.write(name, "secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    monkeypatch.setattr(QMessageBox, "question", answer_yes)  # the test answers the question it causes (AGENTS.md 4.4.4)
    window.delete()
    assert memory_store.passwords == {}


def test_a_copy_of_a_connection_carries_every_password_of_it(qtbot: QtBot, memory_store: MemoryStore) -> None:
    for name in credentials.keys_of("Shop"):
        memory_store.write(name, "secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    copy = window.copy_name("Shop")  # the name the copy will take, asked before it is there
    window.duplicate()
    for name in credentials.keys_of(copy):
        assert memory_store.read(name) == "secret", name


# --- the window that asks about a server (FK-08) ------------------------


def unknown_server() -> UnknownServer:
    key = asyncssh.generate_private_key("ssh-ed25519")
    line = f"[192.0.2.1]:2222 {key.export_public_key('openssh').decode('ascii').strip()}"
    forms = tuple((name.upper().replace("SHA", "SHA-"), key.get_fingerprint(name)) for name in ("sha256", "sha1", "md5"))
    return UnknownServer("host key", key.get_fingerprint(), line, fingerprints=forms)


def test_the_window_shows_all_three_fingerprints_and_each_one_can_be_copied(qtbot: QtBot) -> None:
    unknown = unknown_server()
    dialog = HostKeyDialog(unknown, "192.0.2.1 port 2222")
    qtbot.addWidget(dialog)
    assert list(dialog.fields) == ["SHA-256", "SHA-1", "MD5"]
    for name, value in unknown.fingerprints:
        assert dialog.fields[name].text() == value
        assert dialog.fields[name].isReadOnly()  # there to be read and copied, never typed over
    buttons = [button.text() for button in dialog.findChildren(QPushButton)]
    assert buttons.count(sshoptionspages.BROWSE_TEXT) == 0 and buttons.count("Copy") == 3


def test_the_window_offers_the_three_ways_of_saying_yes_and_one_of_saying_no(qtbot: QtBot) -> None:
    dialog = HostKeyDialog(unknown_server(), "192.0.2.1")
    qtbot.addWidget(dialog)
    said = [button.text() for button in dialog.buttons.buttons()]
    assert said == ["Remember It", "Only This Connection", "Just This Once", "Don't Connect"]
    assert dialog.answer == Answer.NO  # a window that is simply closed connects to nothing


@pytest.mark.parametrize(("text", "wanted"), [("Remember It", Answer.REMEMBER), ("Only This Connection", Answer.ONLY_THIS_CONNECTION), ("Just This Once", Answer.JUST_THIS_ONCE), ("Don't Connect", Answer.NO)])
def test_each_button_of_the_window_gives_its_own_answer(qtbot: QtBot, text: str, wanted: Answer) -> None:
    dialog = HostKeyDialog(unknown_server(), "192.0.2.1")
    qtbot.addWidget(dialog)
    for button in dialog.buttons.buttons():
        if button.text() == text:
            button.click()
    assert dialog.answer == wanted


# --- what the window may never hand the connection file (review round 1) ---


def test_the_window_can_never_give_the_connection_file_a_size_it_refuses(qtbot: QtBot) -> None:
    """A size between nothing and the smallest real one would refuse the connection at the next start, which sets the whole list
    aside: the window snaps it up to the smallest instead, where the person sees it (OR-15, G-2)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    for box, smallest in ((window.ssh_pages.packet_bytes, 1024), (window.ssh_pages.queue_bytes, 4096)):
        box.setValue(1)
        assert box.snapped() == smallest
        box.setValue(smallest - 1)
        assert box.snapped() == smallest
        box.setValue(0)
        assert box.snapped() == 0  # nothing at all stays nothing: the SSH software decides
    window.ssh_pages.packet_bytes.setValue(5)
    window.ssh_pages.queue_bytes.setValue(5)
    window.save()
    back = connections.load()
    assert back.set_aside is None  # the file is whole: nothing was refused
    assert back.connections and back.connections[0].ssh.packet_bytes == 1024 and back.connections[0].ssh.queue_bytes == 4096


def test_the_window_can_never_give_the_connection_file_a_text_it_refuses(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    pages = window.ssh_pages
    for field, longest in (
        (pages.proxy_host, 255),
        (pages.jump_host, 255),
        (pages.bind_address, 255),
        (pages.proxy_user, 255),
        (pages.jump_user, 255),
        (pages.server_command, 4096),
        (pages.proxy_command, 4096),
        (pages.certificate_file, 4096),
        (pages.jump_key_file, 4096),
        *((field, 1024) for field in pages.algorithms.values()),
    ):
        field.setText("x" * (longest + 50))
        assert len(field.text()) == longest, field
    window.save()
    back = connections.load()
    assert back.set_aside is None and back.connections  # every field was within what the file takes


def test_greying_a_field_never_loses_its_own_hover_text(qtbot: QtBot) -> None:
    """Greyed, a field says why; usable again, it says what it is for. Its own text is never written over (OR-20, OR-22)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    own = window.ssh_pages.server_command.toolTip()
    assert own and own != sshoptionspages.ONLY_SSH
    window.ssh_pages.set_usable(False)
    assert window.ssh_pages.server_command.toolTip() == sshoptionspages.ONLY_SSH
    window.ssh_pages.set_usable(True)
    assert window.ssh_pages.server_command.toolTip() == own


def test_a_proxy_field_that_cannot_be_used_says_why(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    pages = window.ssh_pages
    assert pages.proxy_host.toolTip() == sshoptionspages.NO_PROXY_CHOSEN  # nothing chosen: it says so
    assert pages.proxy_command.toolTip() == sshoptionspages.NO_PROXY_CHOSEN
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("socks5"))
    assert pages.proxy_command.toolTip() == sshoptionspages.FOR_A_COMMAND
    assert pages.proxy_host.toolTip() == pages.own_tips.get(pages.proxy_host, "")  # usable: its own text
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("http"))
    assert pages.proxy_looks_up_names.toolTip() == sshoptionspages.HTTP_LOOKS_IT_UP
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("command"))
    assert pages.proxy_host.toolTip() == sshoptionspages.FOR_A_PROXY_SERVER


def test_a_rename_that_cannot_keep_every_password_leaves_none_under_the_new_name(qtbot: QtBot, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """Otherwise a password would sit under a name no connection has, and a later connection of that name would inherit it (OR-24)."""
    memory_store.write("Shop", "its-own")
    memory_store.write(credentials.extra_key("Shop", credentials.PROXY), "proxy-secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    real_write = memory_store.write

    def refuse_the_proxy_password(name: str, password: str) -> None:
        if name.endswith(credentials.PROXY):
            raise CredentialError("the store is not available")
        real_write(name, password)

    monkeypatch.setattr(memory_store, "write", refuse_the_proxy_password)
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "information", note_in(told))
    window.name.setText("Market")
    window.save()
    assert memory_store.read("Shop") == "its-own"  # the connection it had keeps everything
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) == "proxy-secret"
    assert not [name for name in memory_store.passwords if name.startswith("Market")]  # and nothing waits under the new name
    assert connections.load().connections[0].name == "Shop"  # nothing was renamed


# --- review round 2 (FK-04, FK-06, FK-08) --------------------------------


def jump_host_key() -> UnknownServer:
    key = asyncssh.generate_private_key("ssh-ed25519")
    line = f"[192.0.2.9]:2222 {key.export_public_key('openssh').decode('ascii').strip()}"
    forms = tuple((name.upper().replace("SHA", "SHA-"), key.get_fingerprint(name)) for name in ("sha256", "sha1", "md5"))
    return UnknownServer(JUMP_HOST_KIND, key.get_fingerprint(), line, "The host key of the server this connection goes through is new to Chrono FTP.", forms, "192.0.2.9 port 2222")


def test_the_window_names_the_host_a_key_really_belongs_to(qtbot: QtBot) -> None:
    """A jump host's key must never be shown under the name of the server behind it (FK-04)."""
    dialog = HostKeyDialog(jump_host_key(), "192.0.2.9 port 2222")
    qtbot.addWidget(dialog)
    said = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert "192.0.2.9 port 2222" in said


def test_only_this_connection_is_greyed_with_its_reason_for_a_jump_hosts_key(qtbot: QtBot) -> None:
    """A connection keeps a key of its own server only, so there is nothing to keep a jump host's key with (OR-20)."""
    dialog = HostKeyDialog(jump_host_key(), "192.0.2.9")
    qtbot.addWidget(dialog)
    for button in dialog.buttons.buttons():
        if button.text() == "Only This Connection":
            assert not button.isEnabled()
            assert button.toolTip() == hostkeydialog.NOT_THIS_KIND
            break
    else:
        raise AssertionError("the button is not there at all; it is to be greyed, never hidden")
    for button in HostKeyDialog(unknown_server(), "192.0.2.1").buttons.buttons():
        if button.text() == "Only This Connection":
            assert button.isEnabled()  # for the connection's own server it can be kept


def test_a_jump_hosts_key_is_remembered_among_the_known_hosts_and_not_as_a_certificate(tmp_path: Path) -> None:
    """Written to the certificate file it would never be found again, and the jump host would be asked about at every login (FK-04)."""
    unknown = jump_host_key()
    remembering(unknown.kind)(unknown.to_remember)
    assert unknown.to_remember in trust.known_hosts_path().read_text(encoding="utf-8")
    assert not trust.certificates_path().exists()  # nothing of it went there


@pytest.mark.parametrize("kind", [CERTIFICATE_KIND, CONNECTION_KIND])
def test_what_an_ftp_connection_asks_about_is_remembered_where_ftp_reads_it_back(tmp_path: Path, kind: str) -> None:
    """connections/ftp.py looks these up with trust.lines_for, which reads the trusted certificates and nothing else: written among
    the known hosts they would never be found again and that server would be asked about at every login (review round 3)."""
    remembering(kind)("ftp.example.com:21 plain")
    assert "ftp.example.com" in trust.certificates_path().read_text(encoding="utf-8")
    assert not trust.known_hosts_path().exists()  # nothing of it went there
    assert trust.lines_for("ftp.example.com:21")  # and the code that checks it finds it


@pytest.mark.parametrize("kind", [CERTIFICATE_KIND, CONNECTION_KIND, JUMP_HOST_KIND])
def test_a_connection_is_offered_a_key_of_its_own_only_for_its_own_servers_host_key(qtbot: QtBot, kind: str) -> None:
    """A connection's pinned key is checked by the SSH login alone, so keeping anything else there would be a setting nothing reads."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    unknown = UnknownServer(kind, key.get_fingerprint(), "a.example.com something", "", ((("SHA-256"), key.get_fingerprint()),), "a.example.com")
    dialog = HostKeyDialog(unknown, "a.example.com")
    qtbot.addWidget(dialog)
    for button in dialog.buttons.buttons():
        if button.text() == "Only This Connection":
            assert not button.isEnabled(), kind
            assert button.toolTip() == hostkeydialog.NOT_THIS_KIND


class _OneTab:
    """Only what the method under test touches of a tab, so this needs no main window and no worker (AGENTS.md 4.4.4)."""

    def __init__(self) -> None:
        self.trusted_keys: tuple[str, ...] = ()
        self.new_password: str = ""


def test_a_tab_can_trust_the_jump_host_and_its_server_both_for_this_run() -> None:
    """A connection through a jump host meets two servers; the second answer must not take the place of the first (FK-04, FK-08)."""
    tab = cast(Session, _OneTab())
    trust_one = cast(Callable[[object, Session, str], None], TabsPart._trust_for_this_run)
    trust_one(None, tab, "gate ssh-ed25519 AAAA")
    trust_one(None, tab, "shop ssh-ed25519 BBBB")
    trust_one(None, tab, "gate ssh-ed25519 AAAA")  # the same key again changes nothing
    assert tab.trusted_keys == ("gate ssh-ed25519 AAAA", "shop ssh-ed25519 BBBB")


def test_typing_a_size_into_a_spin_box_gives_exactly_what_was_typed(qtbot: QtBot) -> None:
    """A box that snapped while the person typed turned 16384 into 46384096: a field may never quietly change what was typed (G-2)."""
    for smallest, typed in ((4096, 16384), (4096, 10000), (4096, 1048576), (1024, 1500), (1024, 65536)):
        box = SnappingSpinBox(smallest, 268435456)
        qtbot.addWidget(box)
        box.show()
        box.selectAll()
        QTest.keyClicks(box, str(typed))
        assert box.value() == typed, (smallest, typed)
        assert box.snapped() == typed
        box.close()


def test_a_spin_box_steps_from_nothing_to_the_smallest_real_size_and_back(qtbot: QtBot) -> None:
    box = SnappingSpinBox(4096, 268435456)
    qtbot.addWidget(box)
    box.setValue(0)
    box.stepBy(1)
    assert box.value() == 4096  # never a value between, which the connection file would refuse
    box.stepBy(-1)
    assert box.value() == 0


@pytest.mark.parametrize(("took_it", "wanted"), [(True, "the-new-one"), (False, "the-old-one")])
def test_a_new_password_is_kept_only_where_the_server_took_it(qtbot: QtBot, memory_store: MemoryStore, took_it: bool, wanted: str) -> None:
    """The old password in the store would be offered at the next login and refused, and the person asked again (FK-06, OR-24). A
    server that did not take the new one leaves the stored password exactly as it was."""
    memory_store.write("Shop", "the-old-one")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    session = Session(connection=window.connections[0], worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    session.password = "the-old-one"
    session.new_password = "the-new-one"
    keep = cast(Callable[[object, Session, RemoteConnection], None], TabsPart._keep_a_new_password)
    keep(_JustTheStatusBar(), session, cast(RemoteConnection, _ServerThat(took_it)))
    assert memory_store.read("Shop") == wanted
    assert session.password == (wanted if took_it else "the-old-one")
    assert session.new_password == ""  # it is for the one login it was typed for, however that login went


class _NoWorker:
    """A tab needs a worker to exist; this test never runs anything on it (AGENTS.md 4.4.4)."""


class _ServerThat:
    def __init__(self, took_it: bool) -> None:
        self.password_changed_at_login: bool = took_it


class _JustTheStatusBar:
    """Only what _keep_a_new_password reaches of the window: the one line it may show a problem in."""

    def _store_password(self, session: Session, password: str) -> None:
        credentials.store.write(session.connection.name, password)


# --- review round 5 -------------------------------------------------------


def test_the_proxy_port_is_offered_the_usual_one_of_the_kind_chosen(qtbot: QtBot) -> None:
    """A proxy with no port refuses the connection, so the window offers the usual one the moment a kind is chosen (G-2)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    pages = window.ssh_pages
    assert pages.proxy_port.value() == 0
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("socks5"))
    assert pages.proxy_port.value() == 1080
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("http"))
    assert pages.proxy_port.value() == 1080  # a port already there is never typed over
    window.ssh_pages.proxy_port.setValue(0)
    pages.proxy_kind.setCurrentIndex(pages.proxy_kind.findData("socks4"))
    assert pages.proxy_port.value() == 1080


def test_a_connection_whose_way_in_the_systems_ssh_cannot_be_told_greys_the_terminal_with_its_reason() -> None:
    """The terminal opens with the SSH program of this computer. For such a connection it would go straight to the server, outside the
    way the person chose, so it is greyed and says why (FK-03, FK-04, OR-7, OR-20, review round 5)."""
    assert not sshoptions.needs_its_own_login(STANDARD)
    for options in (
        SshOptions(proxy_kind="socks5", proxy_host="p.example.com"),
        SshOptions(jump_host="gate.example.com"),
        SshOptions(bind_address="192.0.2.5"),
        SshOptions(addresses="ipv4"),
        SshOptions(pinned_host_key="[h]:22 ssh-ed25519 AAAA"),
        SshOptions(certificate_file="/keys/id-cert.pub"),
        SshOptions(host_key_types="ssh-ed25519"),
    ):
        assert sshoptions.needs_its_own_login(options), options
    assert sshoptions.needs_its_own_login(SshOptions(server_command="sudo /usr/lib/openssh/sftp-server"))  # it says which user the work is done as
    for harmless in (SshOptions(compression=True), SshOptions(timeout_seconds=45), SshOptions(sftp_version=4), SshOptions(use_agent=False)):
        assert not sshoptions.needs_its_own_login(harmless), harmless
    assert "proxy" in mainwindow.TERMINAL_NOT_THIS_WAY and "SSH pages" in mainwindow.TERMINAL_NOT_THIS_WAY


# --- review round 13 ------------------------------------------------------


def test_new_empties_the_ssh_pages_too(qtbot: QtBot) -> None:
    """Left standing, the new connection would take only another server's host key — so it could never connect — and would quietly go
    through that one's jump host or proxy (review round 13)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", ssh=FULL))
    window.select_connection("Shop")
    assert window.ssh_pages.chosen() == FULL
    window.clear_fields()  # what New does
    assert window.ssh_pages.chosen() == STANDARD
    window.name.setText("Other")
    window.host.setText("other.example.com")
    window.save()
    kept = {entry.name: entry for entry in connections.load().connections}
    assert kept["Other"].ssh == STANDARD  # nothing of the other connection came along
    assert kept["Shop"].ssh == FULL  # and that one is untouched


def test_a_stored_password_of_another_connection_is_not_said_to_be_there_after_new(qtbot: QtBot, memory_store: MemoryStore) -> None:
    memory_store.write(credentials.extra_key("Shop", credentials.PROXY), "proxy-secret")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    assert window.ssh_pages.proxy_password.placeholderText() == sshoptionspages.STORED_TEXT
    window.clear_fields()
    assert window.ssh_pages.proxy_password.placeholderText() == ""  # a new connection has no stored password of anyone's


def test_new_from_a_connection_starts_with_its_ssh_options(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """"Use This Connection's Settings for a New One" means its settings, and these are as much its settings as its host is (FJ-06)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com", ssh=FULL))
    window.select_connection("Shop")
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "information", note_in(told))  # the test answers the window it causes (AGENTS.md 4.4.4)
    window.use_for_a_new_one()
    window.clear_fields()
    assert window.ssh_pages.chosen() == FULL
    assert window.name.text() == ""  # its name is left for the person to give


def test_a_typed_password_for_a_proxy_counts_as_an_unsaved_change(qtbot: QtBot) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    assert not window.has_changes()
    window.ssh_pages.proxy_password.setText("typed-but-not-saved")
    assert window.has_changes()  # else Connect would throw it away without asking


def test_a_drag_in_the_list_stores_no_password_standing_in_a_field(qtbot: QtBot, memory_store: MemoryStore) -> None:
    """A drag is no save of the fields. Storing what stands in them would keep a password the person never saved, under another
    connection's name (OR-24, review round 13)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"), Connection(name="Market", host="market.example.com"))
    window.select_connection("Shop")
    window.ssh_pages.proxy_password.setText("never-saved")
    window.move_into_folder("Market", "Work")
    assert memory_store.read(credentials.extra_key("Work/Market", credentials.PROXY)) is None
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) is None


# --- review round 14 ------------------------------------------------------


def test_a_save_that_stops_in_the_password_store_never_loses_the_password_the_connection_had(qtbot: QtBot, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """The connection's own password is written first. A typed proxy password that then fails must not take the old one with it, or the
    person is left with no password at all while the window says nothing was changed (OR-24, review round 14)."""
    memory_store.write("Shop", "the-old-one")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    real_write = memory_store.write

    def refuse_the_proxy_password(name: str, password: str) -> None:
        if name.endswith(credentials.PROXY):
            raise CredentialError("the store is not available")
        real_write(name, password)

    monkeypatch.setattr(memory_store, "write", refuse_the_proxy_password)
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "information", note_in(told))
    window.password.setText("the-new-one")
    window.ssh_pages.proxy_password.setText("proxy-secret")
    window.save()
    assert memory_store.read("Shop") == "the-old-one"  # exactly what it had, back again
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) is None
    assert told and "as it was" in told[0]  # and the sentence is true


def test_a_save_that_stops_leaves_no_password_where_there_was_none(qtbot: QtBot, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    real_write = memory_store.write

    def refuse_the_jump_password(name: str, password: str) -> None:
        if name.endswith(credentials.JUMP):
            raise CredentialError("the store is not available")
        real_write(name, password)

    monkeypatch.setattr(memory_store, "write", refuse_the_jump_password)
    monkeypatch.setattr(QMessageBox, "information", note_in([]))
    window.password.setText("typed")
    window.ssh_pages.jump_password.setText("gate-secret")
    window.save()
    assert memory_store.passwords == {}  # nothing stood there before, so nothing stands there now


class _JustTheList:
    """Only what _pin_the_key reaches of the main window: the connections window that may be open (AGENTS.md 4.4.4)."""

    def __init__(self, listing: ConnectionList) -> None:
        self.connection_list: ConnectionList = listing


def test_keeping_a_key_with_a_connection_shows_it_in_the_window_at_once(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Answered while the window is hidden, the pin is written to the file; left out of the pages, the next Save in that window writes
    the empty key back and quietly gives up the pin, and Connect asks about saving although nothing was edited (FK-08, round 14)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    assert not window.has_changes()
    session = Session(connection=window.connections[0], worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    monkeypatch.setattr(windowtabs, "told", say_nothing)  # nothing goes wrong here, and no window waits for a click
    line = "[192.0.2.1]:22 ssh-ed25519 AAAAnothing"
    pin = cast(Callable[[object, Session, str], bool], TabsPart._pin_the_key)
    assert pin(_JustTheList(window), session, line)
    assert window.ssh_pages.chosen().pinned_host_key == line  # the pages follow at once
    assert not window.has_changes()  # nothing was edited, so Connect must not ask about saving
    window.save()
    assert connections.load().connections[0].ssh.pinned_host_key == line  # and a Save keeps it


# --- review round 16 ------------------------------------------------------


@pytest.mark.parametrize("kind", [CERTIFICATE_KIND, CONNECTION_KIND])
def test_just_this_once_is_greyed_with_its_reason_for_what_only_ftp_asks_about(qtbot: QtBot, kind: str) -> None:
    """An FTP connection reads what is remembered and nothing else, so taking a certificate for one run would do nothing at all and the
    question would come back at every try. Greyed with its reason, never a button that promises what it cannot do (OR-20, round 16)."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    unknown = UnknownServer(kind, key.get_fingerprint(), "ftp.example.com:21 plain", "", ((("SHA-256"), key.get_fingerprint()),), "ftp.example.com")
    dialog = HostKeyDialog(unknown, "ftp.example.com")
    qtbot.addWidget(dialog)
    for button in dialog.buttons.buttons():
        if button.text() == "Just This Once":
            assert not button.isEnabled(), kind
            assert button.toolTip() == hostkeydialog.NOT_FOR_ONE_RUN
            break
    else:
        raise AssertionError("the button is not there at all; it is to be greyed, never hidden")


@pytest.mark.parametrize("kind", [JUMP_HOST_KIND, "host key"])
def test_just_this_once_can_be_chosen_for_a_host_key(qtbot: QtBot, kind: str) -> None:
    key = asyncssh.generate_private_key("ssh-ed25519")
    unknown = UnknownServer(kind, key.get_fingerprint(), "a.example.com ssh-ed25519 AAAA", "", ((("SHA-256"), key.get_fingerprint()),), "a.example.com")
    dialog = HostKeyDialog(unknown, "a.example.com")
    qtbot.addWidget(dialog)
    for button in dialog.buttons.buttons():
        if button.text() == "Just This Once":
            assert button.isEnabled(), kind


def test_a_key_kept_from_a_tab_leaves_the_windows_own_unsaved_edits_alone(qtbot: QtBot) -> None:
    """The connections window can stand open beside the tabs. What the person has typed there and not saved is not this window's to
    throw away when a key is kept from a tab (review round 16)."""
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")
    window.ssh_pages.server_command.setText("sudo /usr/lib/openssh/sftp-server")
    window.ssh_pages.proxy_password.setText("typed-not-saved")
    window.note.setPlainText("a note of mine")
    line = "[192.0.2.1]:22 ssh-ed25519 AAAAnothing"
    window.key_pinned("Shop", line)
    assert window.ssh_pages.chosen().pinned_host_key == line  # the key is shown
    assert window.ssh_pages.server_command.text() == "sudo /usr/lib/openssh/sftp-server"  # and nothing else was touched
    assert window.ssh_pages.proxy_password.text() == "typed-not-saved"
    assert window.note.toPlainText() == "a note of mine"


def test_a_save_the_list_refuses_puts_every_password_back(qtbot: QtBot, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """The window says the connection is as it was; that has to be true of its passwords too. A disk with no room left would otherwise
    leave the person with a password they never saved and the old one gone (OR-24, review round 19)."""
    memory_store.write("Shop", "the-old-one")
    memory_store.write(credentials.extra_key("Shop", credentials.PROXY), "old-proxy")
    window = window_with(qtbot, Connection(name="Shop", host="shop.example.com"))
    window.select_connection("Shop")

    def no_room(_connections: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(connections, "save", no_room)
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "information", note_in(told))
    window.password.setText("the-new-one")
    window.ssh_pages.proxy_password.setText("new-proxy")
    window.host.setText("moved.example.com")
    window.save()
    assert memory_store.read("Shop") == "the-old-one"  # exactly what it had
    assert memory_store.read(credentials.extra_key("Shop", credentials.PROXY)) == "old-proxy"
    assert told and "as it was" in told[0]  # and the sentence is true


# --- review round 20 ------------------------------------------------------


class _JustTheQuestion:
    """Only what _ask_about_the_server reaches of the main window: the sentence window, the reconnect, and the refresh of the buttons.
    It notes each of them, so a test can see what the person was told and what was tried (AGENTS.md 4.4.4)."""

    def __init__(self) -> None:
        self.reconnected: list[Session] = []
        self.refreshed: int = 0

    def _connect(self, session: Session) -> None:
        self.reconnected.append(session)

    def update_actions(self) -> None:
        self.refreshed += 1

    def _trust_for_this_run(self, session: Session, line: str) -> None:
        TabsPart._trust_for_this_run(cast(TabsPart, self), session, line)


class _SaysRemember:
    """The question window, answered at once: the person clicks Remember It (AGENTS.md 4.4.4)."""

    def __init__(self, unknown: UnknownServer, where: str, parent: object) -> None:
        self.answer: Answer = Answer.REMEMBER

    def exec(self) -> int:
        return 0


def _cannot_write(_line: str) -> None:
    raise OSError(28, "No space left on device")


def _writer_for(_kind: str) -> Callable[[str], None]:
    return _cannot_write


@pytest.mark.parametrize(
    ("kind", "falls_back_on_this_run"),
    [(HOST_KEY_KIND, True), (JUMP_HOST_KIND, True), (CERTIFICATE_KIND, False), (CONNECTION_KIND, False)],
)
def test_remembering_a_server_that_cannot_be_written_tells_the_truth_for_every_kind(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, kind: str, falls_back_on_this_run: bool
) -> None:
    """Only an SSH login can be given a key for this run alone. Where nothing reads that — what an FTP connection asks about — the
    person is told it did not connect, nothing is tried and nothing is kept; otherwise the same question comes back at every try, and
    the sentence they read is untrue (OR-23, review round 20)."""
    session = Session(connection=Connection(name="Shop", host="shop.example.com"), worker=cast(Worker, _NoWorker()), local_folder=str(Path.home()))
    told_texts: list[str] = []
    monkeypatch.setattr(windowtabs, "HostKeyDialog", _SaysRemember)
    monkeypatch.setattr(windowtabs, "remembering", _writer_for)
    monkeypatch.setattr(windowtabs, "told", note_in(told_texts))
    window = _JustTheQuestion()
    ask = cast(Callable[[object, Session, UnknownServer], None], TabsPart._ask_about_the_server)
    ask(window, session, UnknownServer(kind, "SHA256:nothing", "[192.0.2.1]:22 ssh-ed25519 AAAAnothing"))
    assert len(told_texts) == 1 and "No space left on device" in told_texts[0]
    if falls_back_on_this_run:
        assert "trusted for this run" in told_texts[0]
        assert window.reconnected == [session] and session.trusted_keys == ("[192.0.2.1]:22 ssh-ed25519 AAAAnothing",)
    else:
        assert "nothing it can fall back on" in told_texts[0] and "trusted for this run" not in told_texts[0]
        assert window.reconnected == [] and session.trusted_keys == ()  # nothing tried, and nothing kept that nothing reads
        assert window.refreshed == 1  # Reconnect is there again
