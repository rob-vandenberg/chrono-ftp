"""The SSH options without a server: which option becomes which setting of the SSH library, what the connection file keeps of them,
and the one rule that the standards on both sides stay the same (FK-01 to FK-08)."""

import json
import socket
from dataclasses import fields, replace
from pathlib import Path

import asyncssh
import pytest

from chrono_ftp.config import connections as store
from chrono_ftp.connections import sshlogin
from chrono_ftp.core import sshoptions
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import STANDARD, SshOptions

# --- Version ------------------------------------------------------------
__version__ = "test_ssh_options.py 1.0.79"

# --- Version history ----------------------------------------------------
# v1.0.79: The old form of RSA is offered last, to a server and to a jump host (D-127)
# v0.0.53: Initial: every option as the SSH library is told it, the proxy command split and filled in, the host key setting, and the
#          standards of the file reader held to those of SshOptions itself (FK-01 to FK-08)

HOST_KEY_LINE: str = "[127.0.0.1]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGnothingatallgoeshereitisnotakey"


def told(options: SshOptions = STANDARD, password: str | None = None) -> dict[str, object]:
    connection = Connection(name="one", host="server.example.com", port=22, user="anna", ssh=options)
    return sshlogin.asyncssh_options(connection, password, b"", asyncssh.SSHClient, 20.0, 20.0, 3)


# --- what a connection with no options of its own is told ---------------


def test_a_connection_with_no_ssh_options_is_told_only_what_it_is_and_no_option_of_its_own() -> None:
    given = told()
    assert set(given) == {"host", "port", "config", "known_hosts", "connect_timeout", "keepalive_interval", "keepalive_count_max", "client_factory", "username", "server_host_key_algs", "pubkey_signature_algs"}
    assert given["server_host_key_algs"] == "+ssh-rsa" and given["pubkey_signature_algs"] == "+ssh-rsa"  # for an old server, after all that is newer (D-127)
    assert given["connect_timeout"] == 20.0  # Chrono FTP's own waiting time
    assert given["config"] is None  # no settings file of the person's own is read behind this connection's back (review round 10)


def test_every_standard_of_the_file_reader_is_the_standard_of_the_option_itself() -> None:
    """The reader of the connection file names every option and its standard of its own, so it never falls back on what the file says.
    This holds the two sides to each other: an option added to one and not the other fails here (config/connections.py)."""
    named = set(store._SSH_TEXTS) | set(store._SSH_CHOICES) | set(store._SSH_NUMBERS) | set(store._SSH_MARKS)
    assert named == {field.name for field in fields(SshOptions)}
    for name, (_choices, standard) in store._SSH_CHOICES.items():
        assert standard == getattr(STANDARD, name), name
    for name, (_lowest, _highest, _spare, standard) in store._SSH_NUMBERS.items():
        assert standard == getattr(STANDARD, name), name
    for name, standard in store._SSH_MARKS.items():
        assert standard == getattr(STANDARD, name), name
    for name in store._SSH_TEXTS:
        assert getattr(STANDARD, name) == "", name  # every option that is free text starts empty


# --- FK-01 --------------------------------------------------------------


def test_only_a_server_command_or_a_size_of_ones_own_asks_for_a_channel_chrono_ftp_opens_itself() -> None:
    assert not sshoptions.needs_its_own_channel(STANDARD)
    assert sshoptions.needs_its_own_channel(SshOptions(server_command="sudo /usr/lib/openssh/sftp-server"))
    assert sshoptions.needs_its_own_channel(SshOptions(packet_bytes=16384))
    assert sshoptions.needs_its_own_channel(SshOptions(queue_bytes=65536))
    assert not sshoptions.needs_its_own_channel(SshOptions(sftp_version=4))  # the version is asked for on the library's own channel too


# --- FK-02 --------------------------------------------------------------


def test_the_network_options_become_the_settings_of_the_library() -> None:
    given = told(SshOptions(timeout_seconds=45, addresses=sshoptions.IPV6, compression=True, bind_address="192.0.2.5"))
    assert given["connect_timeout"] == 45.0
    assert given["family"] == socket.AF_INET6
    assert given["compression_algs"] == sshlogin.COMPRESSED
    assert given["local_addr"] == ("192.0.2.5", 0)  # the port is the system's to pick


def test_addresses_left_at_whichever_the_server_answers_on_names_no_family() -> None:
    assert "family" not in told(SshOptions(addresses=sshoptions.ANY_ADDRESS))


def test_the_waiting_time_of_a_connection_is_its_own_where_it_has_one() -> None:
    assert sshlogin.wait_seconds(STANDARD, 20.0) == 20.0
    assert sshlogin.wait_seconds(SshOptions(timeout_seconds=90), 20.0) == 90.0


# --- FK-03 --------------------------------------------------------------


def test_a_proxy_command_is_split_into_words_with_the_server_and_its_port_filled_in() -> None:
    assert sshlogin.proxy_arguments("nc -X 5 -x 1.2.3.4:1080 %h %p", "shop.example.com", 2222) == ["nc", "-X", "5", "-x", "1.2.3.4:1080", "shop.example.com", "2222"]


def test_a_server_name_in_a_proxy_command_never_becomes_a_word_of_the_command_itself() -> None:
    """The words are split before the server is put in, so nothing a name could hold can add an argument of its own (OR-19)."""
    assert sshlogin.proxy_arguments("reach %h", "a b; rm -rf /", 22) == ["reach", "a b; rm -rf /"]


def test_a_proxy_command_that_cannot_be_read_stops_the_login_instead_of_going_out_beside_the_proxy() -> None:
    for said in ('nc -x "unclosed', "", "   "):
        with pytest.raises(ConnectionFailed) as raised:
            sshlogin.proxy_arguments(said, "a.example.com", 22)
        assert "did not connect" in str(raised.value), said


def test_a_connection_with_a_proxy_command_is_told_that_command_and_one_with_a_proxy_server_is_not() -> None:
    given = told(SshOptions(proxy_kind=sshoptions.PROXY_COMMAND, proxy_command="reach %h %p"))
    assert given["proxy_command"] == ["reach", "server.example.com", "22"]
    assert "proxy_command" not in told(SshOptions(proxy_kind=sshoptions.SOCKS5, proxy_host="p.example.com", proxy_port=1080))


def test_a_proxy_needs_an_address_before_it_is_one() -> None:
    assert not sshoptions.reaches_a_proxy(SshOptions(proxy_kind=sshoptions.SOCKS5))  # no proxy named: straight to the server
    assert sshoptions.reaches_a_proxy(SshOptions(proxy_kind=sshoptions.SOCKS5, proxy_host="p.example.com"))
    assert not sshoptions.runs_a_proxy_command(SshOptions(proxy_kind=sshoptions.PROXY_COMMAND))


# --- FK-04 --------------------------------------------------------------


def test_the_jump_host_is_a_login_of_its_own_under_its_own_name() -> None:
    options = SshOptions(jump_host="gate.example.com", jump_port=2222, jump_user="bob", jump_key_file="/keys/gate")
    given = sshlogin.jump_options(Connection(name="one", host="server.example.com", user="anna", ssh=options), "secret", b"", 20.0, 20.0, 3)
    assert given["host"] == "gate.example.com" and given["port"] == 2222
    assert given["username"] == "bob" and given["client_keys"] == ["/keys/gate"] and given["password"] == "secret"
    assert given["server_host_key_algs"] == "+ssh-rsa" and given["pubkey_signature_algs"] == "+ssh-rsa"  # a jump host can be old too (D-127)


def test_a_proxy_command_carries_the_jump_host_where_there_is_one() -> None:
    options = SshOptions(jump_host="gate.example.com", jump_port=2222, proxy_kind=sshoptions.PROXY_COMMAND, proxy_command="reach %h %p")
    given = sshlogin.jump_options(Connection(name="one", host="server.example.com", ssh=options), None, b"", 20.0, 20.0, 3)
    assert given["proxy_command"] == ["reach", "gate.example.com", "2222"]  # what leaves this computer is the jump host


# --- FK-05 --------------------------------------------------------------


def test_the_ways_of_logging_in_become_the_settings_of_the_library() -> None:
    given = told(SshOptions(use_agent=False, forward_agent=True, keyboard_interactive=False, certificate_file="/keys/id-cert.pub"))
    assert given["agent_path"] is None and given["agent_forwarding"] is True
    assert given["kbdint_auth"] is False and given["client_certs"] == ["/keys/id-cert.pub"]


def test_no_login_reads_the_persons_own_ssh_settings_file() -> None:
    """Left to the SSH library, it reads ~/.ssh/config and applies that file's ProxyJump, ProxyCommand, Hostname, BindAddress and
    AddressFamily behind Chrono FTP's back — so a connection told to go through a proxy would dial that file's jump host straight out,
    outside the proxy. A connection's own pages are the whole truth about how it logs in (FK-03, FK-04, OR-19, review round 10)."""
    assert told()["config"] is None
    assert told(SshOptions(proxy_kind=sshoptions.SOCKS5, proxy_host="p.example.com", proxy_port=1080))["config"] is None
    jump = sshlogin.jump_options(Connection(name="one", host="server.example.com", ssh=SshOptions(jump_host="gate.example.com")), None, b"", 20.0, 20.0, 3)
    assert jump["config"] is None  # the login to the jump host too


def test_a_connection_that_leaves_the_ways_of_logging_in_alone_is_told_none_of_them() -> None:
    given = told()
    assert not {"agent_path", "agent_forwarding", "kbdint_auth", "client_certs"} & set(given)


# --- FK-07 --------------------------------------------------------------


def test_the_algorithm_orders_and_the_rekey_become_the_settings_of_the_library() -> None:
    options = SshOptions(key_exchange="curve25519-sha256, ecdh-sha2-nistp256", ciphers="aes256-ctr", macs="hmac-sha2-256", host_key_types="ssh-ed25519", rekey_megabytes=512, rekey_minutes=30)
    given = told(options)
    assert given["kex_algs"] == ["curve25519-sha256", "ecdh-sha2-nistp256"]  # the spaces a person types are not part of a name
    assert given["encryption_algs"] == ["aes256-ctr"] and given["mac_algs"] == ["hmac-sha2-256"]
    assert given["server_host_key_algs"] == ["ssh-ed25519"]
    assert given["rekey_bytes"] == 512 * 1024 * 1024 and given["rekey_seconds"] == 30 * 60


def test_an_empty_list_of_algorithms_names_nothing_to_the_library() -> None:
    assert not {"kex_algs", "encryption_algs", "mac_algs", "rekey_bytes", "rekey_seconds"} & set(told())
    assert told()["server_host_key_algs"] == "+ssh-rsa"  # what the library offers by itself, and the old form of RSA last (D-127)
    assert "kex_algs" not in told(SshOptions(key_exchange="  ,  "))  # nothing but commas and spaces is no list


def test_the_names_of_the_algorithms_the_ssh_software_really_has_are_offered() -> None:
    for kind in sshlogin.ALGORITHM_KINDS:
        assert sshlogin.known_names(kind), kind
    assert sshlogin.known_names("something else") == []  # nothing is offered and nothing is refused


# --- FK-08 --------------------------------------------------------------


def test_the_files_of_trusted_keys_are_what_a_connection_checks_against() -> None:
    assert sshlogin.host_key_setting(STANDARD, ["/a/known_hosts"]) == ["/a/known_hosts"]
    assert sshlogin.host_key_setting(STANDARD, []) == b""  # no file at all: the library refuses an unknown server


def test_a_pinned_key_is_the_only_key_a_connection_takes() -> None:
    found = sshlogin.host_key_setting(SshOptions(pinned_host_key=HOST_KEY_LINE), ["/a/known_hosts"])
    assert found == HOST_KEY_LINE.encode()  # the files are not asked at all


def test_a_key_trusted_for_this_run_is_added_to_whatever_the_connection_checks_against() -> None:
    found = sshlogin.host_key_setting(STANDARD, ["/a/known_hosts"], [HOST_KEY_LINE], lambda _name: "other.example.com ssh-rsa AAAA\n")
    assert isinstance(found, bytes)
    assert b"other.example.com" in found and HOST_KEY_LINE.encode() in found
    pinned = sshlogin.host_key_setting(SshOptions(pinned_host_key="a.example.com ssh-rsa AAAA"), [], [HOST_KEY_LINE])
    assert isinstance(pinned, bytes)
    assert b"a.example.com" in pinned and HOST_KEY_LINE.encode() in pinned
    two = sshlogin.host_key_setting(STANDARD, [], ["a.example.com ssh-rsa AAAA", "b.example.com ssh-rsa BBBB"])
    assert isinstance(two, bytes) and b"a.example.com" in two and b"b.example.com" in two  # a jump host and its server, both for this run


def test_a_file_of_trusted_keys_that_cannot_be_read_counts_as_holding_nothing() -> None:
    assert sshlogin.file_contents("/no/such/file/at/all") == ""


# --- what is kept in the connection file --------------------------------


def test_only_an_option_the_person_really_changed_is_written_down() -> None:
    """A connection with no SSH options of its own writes none at all, and one with options writes only those: otherwise every
    connection in the file would carry a block of 29 settings nobody chose (review round 13)."""
    plain = Connection(name="Plain", host="a.example.com")
    fancy = replace(plain, name="Fancy", ssh=SshOptions(compression=True, jump_host="gate.example.com"))
    store.save([plain, fancy])
    entries = {entry["name"]: entry for entry in json.loads(store.list_path().read_text(encoding="utf-8"))["connections"]}
    assert "ssh" not in entries["Plain"]  # nothing of its own: nothing written
    assert entries["Fancy"]["ssh"] == {"compression": True, "jump_host": "gate.example.com"}  # and only what was changed
    back = store.load()
    assert back.connections == (plain, fancy) and back.set_aside is None


# --- the connection file is input, option by option (review round 7) -----


def written(options: dict[str, object]) -> None:
    """One connection with these SSH options, written into the connection file exactly as a hand that edited it would."""
    entry: dict[str, object] = {"name": "Shop", "host": "shop.example.com", "port": 22, "protocol": "sftp", "ssh": options}
    store.list_path().parent.mkdir(parents=True, exist_ok=True)
    store.list_path().write_text(json.dumps({"connections": [entry]}), encoding="utf-8")


@pytest.mark.parametrize(
    "bad",
    [
        {"compression": "yes"},
        {"use_agent": 1},
        {"forward_agent": "true"},
        {"keyboard_interactive": None},
        {"change_expired_password": []},
        {"proxy_looks_up_names": "on"},
        {"proxy_kind": "carrier pigeon"},
        {"addresses": "ipv5"},
        {"packet_bytes": 3},
        {"packet_bytes": True},
        {"queue_bytes": -1},
        {"sftp_version": 9},
        {"timeout_seconds": 999999},
        {"proxy_port": 70000},
        {"jump_port": 0},
        {"rekey_megabytes": -5},
        {"rekey_minutes": 10_000_000},
        {"server_command": 7},
        {"jump_host": ["a"]},
        {"pinned_host_key": {}},
        {"ciphers": 3.5},
    ],
)
def test_anything_in_the_connection_file_that_is_no_such_option_refuses_its_connection(bad: dict[str, object]) -> None:
    """Every settings file is input: one value that is no such option refuses that connection and the file is kept aside whole, so
    nothing of it is ever read half (OR-15)."""
    written(bad)
    loaded = store.load()
    assert loaded.connections == (), bad
    assert loaded.set_aside is not None  # the file is kept, so nothing of it is lost


@pytest.mark.parametrize(
    ("field", "longest"),
    [
        ("server_command", 4096),
        ("proxy_command", 4096),
        ("certificate_file", 4096),
        ("jump_key_file", 4096),
        ("proxy_host", 255),
        ("jump_host", 255),
        ("bind_address", 255),
        ("ciphers", 1024),
        ("pinned_host_key", 8192),
    ],
)
def test_a_value_longer_than_the_file_may_hold_refuses_its_connection(field: str, longest: int) -> None:
    written({field: "x" * (longest + 1)})
    assert store.load().connections == (), field
    written({field: "x" * longest})  # exactly the longest is read, so the limit is the one the window keeps to
    assert len(store.load().connections) == 1, field


def test_a_value_the_file_may_hold_comes_back_exactly() -> None:
    written({"use_agent": False, "compression": True, "packet_bytes": 16384})
    loaded = store.load()
    assert len(loaded.connections) == 1 and loaded.set_aside is None
    assert not loaded.connections[0].ssh.use_agent and loaded.connections[0].ssh.compression
    assert loaded.connections[0].ssh.packet_bytes == 16384
