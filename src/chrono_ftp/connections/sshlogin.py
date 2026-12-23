import shlex
import socket
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import cast, override

import asyncssh
from asyncssh.encryption import get_encryption_algs
from asyncssh.kex import get_kex_algs
from asyncssh.known_hosts import KnownHostsArg, match_known_hosts
from asyncssh.mac import get_mac_algs
from asyncssh.public_key import get_public_key_algs

from chrono_ftp.core import sshoptions
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "sshlogin.py 1.0.79"

# --- Version history ----------------------------------------------------
# v1.0.79: Ready for asyncssh 2.25: a server held to a host key type that is not trusted yet is asked about again, and a server that
#          knows only the old form of RSA (SHA-1) still lets the person in; the newer form always goes first (D-127)
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: Initial: the SSH options of a connection become what the SSH library is told, in one place and without a server, so every
#          one of them can be tested offline (FK-01 to FK-08, D-106)

COMPRESSED: tuple[str, ...] = ("zlib@openssh.com", "zlib", "none")  # with compression on, in the order a server is offered them
FAMILIES: dict[str, int] = {sshoptions.IPV4: socket.AF_INET, sshoptions.IPV6: socket.AF_INET6}
SERVER_MARK: str = "%h"  # what a proxy command writes for the server it must reach, as every SSH program writes it
PORT_MARK: str = "%p"
UNREADABLE_COMMAND: str = N_("The proxy command of this connection can't be read: a quotation mark in it is not closed. Chrono FTP did not connect, because nothing may go out beside the proxy you asked for.")
ONE_MEGABYTE: int = 1_048_576
KEY_EXCHANGE: str = "key_exchange"  # the four kinds of algorithm a connection may name an order for (FK-07)
CIPHERS: str = "ciphers"
MACS: str = "macs"
HOST_KEY_TYPES: str = "host_key_types"
ALGORITHM_KINDS: tuple[str, ...] = (KEY_EXCHANGE, CIPHERS, MACS, HOST_KEY_TYPES)
OLD_RSA: str = "ssh-rsa"  # RSA signed with SHA-1, the only form a server from before 2016 knows
WITH_OLD_RSA: str = f"+{OLD_RSA}"  # everything the SSH library offers by itself and, after all of it, the old form (D-127)
NEWER_RSA: bytes = b"rsa-sha2-"  # how the names of the newer forms begin
HOST_KEY_CHOICE: str = "host key"  # what asyncssh calls the choice of the server's key
A_MINUTE: int = 60
DEFAULT_PORT: int = 22  # the port a known_hosts line leaves out of the name it writes
NO_CONFIG_FILE: None = None  # what the SSH library is told to read no settings file of its own: this connection's own pages are the
# whole truth about how it logs in. Left to the library it reads ~/.ssh/config and applies that file's ProxyJump, ProxyCommand,
# Hostname, BindAddress and AddressFamily behind Chrono FTP's back, so a connection told to go through a proxy would dial that file's
# jump host straight out, outside the proxy (FK-03, FK-04, OR-19, review round 10). The person's own settings come over through
# Import, where they see what was taken and what was not (FJ-04).


class LoginClient(asyncssh.SSHClient):
    """What the SSH library asks of Chrono FTP in every login, to the server and to a jump host alike (D-127).

    The host key: the library offers a server only the host key types it has a trusted key for, also where the connection names the
    types itself. A server held to a type that is not trusted yet would then end in "no shared algorithm", and the person would never
    be asked about its key (FK-07, FK-08). So for such a connection the library is told of no trusted key, which makes it offer every
    named type, and the key the server shows is checked here against the very keys the library would have checked it against.

    The login key: the library tries an RSA key in a newer form first, also on a server that says nothing of the forms it takes. An
    old server says nothing, so for one of those Chrono FTP tells the library."""

    def __init__(self) -> None:
        self._trusted_keys: list[asyncssh.SSHKey] = []
        self._trusted_authorities: list[asyncssh.SSHKey] = []

    def host_keys_for(self, known_hosts: object, named_types: Sequence[str]) -> object:
        """What the library is told to check the server's key against, given what this login checks it against."""
        self._trusted_keys = []
        self._trusted_authorities = []
        if not named_types:
            return known_hosts

        def all_but_the_trusted(host: str, address: str, port: int | None) -> object:
            found = match_known_hosts(cast(KnownHostsArg, known_hosts), host, address, port)
            self._trusted_keys = list(found[0])
            self._trusted_authorities = list(found[1])
            none: list[asyncssh.SSHKey] = []
            return (none, none, *found[2:])  # a key that was revoked stays with the library, which refuses it before it asks anything here

        return all_but_the_trusted

    @override
    def validate_host_public_key(self, host: str, addr: str, port: int, key: asyncssh.SSHKey) -> bool:
        return key in self._trusted_keys

    @override
    def validate_host_ca_key(self, host: str, addr: str, port: int, key: asyncssh.SSHKey) -> bool:
        return key in self._trusted_authorities

    @override
    def connection_made(self, conn: asyncssh.SSHClientConnection) -> None:
        """Every choice of an algorithm passes algorithm_chosen from here on. It is a part of asyncssh that is not public: a version
        without it leaves the library's own choices as they are."""
        found: object = getattr(conn, "_choose_alg", None)
        if not callable(found):
            return
        choose = cast(Callable[[str, Sequence[bytes], Sequence[bytes]], bytes], found)

        def noted(kind: str, local: Sequence[bytes], remote: Sequence[bytes]) -> bytes:
            chosen = choose(kind, local, remote)
            self.algorithm_chosen(conn, kind, chosen, remote)
            return chosen

        setattr(conn, "_choose_alg", noted)

    def algorithm_chosen(self, conn: asyncssh.SSHClientConnection, kind: str, chosen: bytes, offered: Sequence[bytes]) -> None:
        """The two sides settled one kind of algorithm, out of what the server offered. A server that offers no newer form of RSA for
        its own key is taken to know only the old one for a login key too, until it says itself which forms it takes: that message
        comes after this one and replaces what is set here. So every key is offered once, in the one form the server knows, and never
        uses up the few tries a server allows before the password is reached."""
        if kind == HOST_KEY_CHOICE and not any(NEWER_RSA in name for name in offered):
            setattr(conn, "_server_sig_algs", {OLD_RSA.encode("ascii")})


async def connected(options: dict[str, object]) -> asyncssh.SSHClientConnection:
    """The login itself, with everything the two functions below put together. The library describes each of its settings by a type of
    its own, which a dictionary of settings can't carry; tests/test_ssh_options.py holds the names and the values."""
    connect = cast(Callable[..., Awaitable[asyncssh.SSHClientConnection]], asyncssh.connect)
    return await connect(**options)


def known_names(kind: str) -> list[str]:
    """Every algorithm name of one kind that the SSH software on this computer really has, for the window to offer so no one has to
    type one (FK-07). An unknown kind gives nothing, which offers nothing and refuses nothing."""
    listing = {KEY_EXCHANGE: get_kex_algs, CIPHERS: get_encryption_algs, MACS: get_mac_algs, HOST_KEY_TYPES: get_public_key_algs}.get(kind)
    if listing is None:
        return []
    return sorted(name.decode("ascii", "replace") for name in listing())


def wait_seconds(options: SshOptions, own: float) -> float:
    """How long a login may take: the person's own timeout where they set one, and Chrono FTP's own where they did not (FK-02)."""
    return float(options.timeout_seconds) if options.timeout_seconds != sshoptions.OWN_TIMEOUT else own


def proxy_arguments(command: str, host: str, port: int) -> list[str]:
    """A proxy command of the person as the words it is run with, the server and its port filled in. The words are split first and the
    server put into them after, so nothing a server name could hold can ever become a word of the command of its own (OR-19)."""
    try:
        words = shlex.split(command)
    except ValueError as error:  # a quotation mark that is not closed: the person's own text is input (OR-15)
        raise ConnectionFailed(_(UNREADABLE_COMMAND)) from error
    if not words:
        raise ConnectionFailed(_(UNREADABLE_COMMAND))
    return [word.replace(SERVER_MARK, host).replace(PORT_MARK, str(port)) for word in words]


def file_contents(name: str) -> str:
    """One file of trusted host keys, empty where it can't be read: a file that went away is a server that is asked about again, never
    a crash (OR-15)."""
    try:
        return Path(name).read_text(encoding="utf-8", errors="surrogateescape")
    except OSError:
        return ""


def pinned_for(options: SshOptions) -> str:
    """The address the key pinned to this connection was pinned for, as the line itself names it; empty where there is no pin or the
    line names it in a way Chrono FTP cannot read back (a hashed name, or a marker of its own)."""
    words = options.pinned_host_key.split()
    first = words[0] if words else ""
    if not first or first.startswith(("@", "|")):
        return ""  # a marker or a hashed name: only the SSH library can judge it, so nothing is claimed here
    return first


def pin_fits(options: SshOptions, host: str, port: int) -> bool:
    """Whether the key pinned to this connection was pinned for this very server. A person who moves a server to another name or port
    would otherwise be told their server showed another key, which is what an eavesdropper looks like and is not what happened
    (FK-08, review round 8)."""
    named = pinned_for(options)
    if not named:
        return True
    plain = host if port == DEFAULT_PORT else f"[{host}]:{port}"  # a bare name means port 22, as a known_hosts line writes it
    return plain in named.split(",")


def host_key_setting(options: SshOptions, files: Sequence[str], trusted_now: Sequence[str] = (), contents: Callable[[str], str] = file_contents) -> object:
    """What the SSH library is told to check the server's key against (FK-08):
    the one key pinned to this connection where there is one, and otherwise the files of trusted keys; with no file at all, nothing,
    which makes the library refuse an unknown server and brings up the window that asks the person. Every key the person trusted for
    this one run of the program is added to whichever of the two it is, and none of them is written to any file. There can be more than
    one of them: a connection through a jump host meets two servers, and the person may trust both for this run (FK-04)."""
    kept = [line for line in trusted_now if line]
    if options.pinned_host_key and not kept:
        return options.pinned_host_key.encode("utf-8", "surrogateescape")
    if not kept:
        return list(files) or b""
    lines = [options.pinned_host_key] if options.pinned_host_key else [contents(name) for name in files]
    return "\n".join([*lines, *kept, ""]).encode("utf-8", "surrogateescape")


def asyncssh_options(
    connection: Connection,
    password: str | None,
    known_hosts: object,
    client_factory: Callable[[], asyncssh.SSHClient],
    own_timeout: float,
    keepalive_seconds: float,
    keepalive_tries: int,
) -> dict[str, object]:
    """Everything the SSH library is told for this login, apart from what has to be opened first: the socket of a proxy and the
    connection to a jump host, which connections/ssh.py makes and hands in itself. Every option left at its standard is left out, so a
    connection with no SSH options of its own is told exactly what Chrono FTP always told the library (FK, D-106). The old form of RSA is
    added after all that the library offers by itself, unless the connection names its own host key types (D-127)."""
    ssh = connection.ssh
    options: dict[str, object] = {
        "host": connection.host,
        "port": connection.port,
        "config": NO_CONFIG_FILE,
        "known_hosts": known_hosts,
        "connect_timeout": wait_seconds(ssh, own_timeout),
        "keepalive_interval": keepalive_seconds,
        "keepalive_count_max": keepalive_tries,
        "client_factory": client_factory,
        "server_host_key_algs": WITH_OLD_RSA,
        "pubkey_signature_algs": WITH_OLD_RSA,
    }
    if connection.user:
        options["username"] = connection.user
    if connection.key_file:
        options["client_keys"] = [connection.key_file]
    if password:
        options["password"] = password
    # FK-02: the network
    if ssh.addresses in FAMILIES:
        options["family"] = FAMILIES[ssh.addresses]
    if ssh.compression:
        options["compression_algs"] = COMPRESSED
    if ssh.bind_address:
        options["local_addr"] = (ssh.bind_address, 0)  # the port is the system's to pick: only the address is the person's choice
    # FK-03: a proxy command of the person's own; a proxy server of its own is a socket this module never opens
    if sshoptions.runs_a_proxy_command(ssh):
        options["proxy_command"] = proxy_arguments(ssh.proxy_command, connection.host, connection.port)
    # FK-05: the ways of logging in
    if not ssh.use_agent:
        options["agent_path"] = None
    if ssh.forward_agent:
        options["agent_forwarding"] = True
    if not ssh.keyboard_interactive:
        options["kbdint_auth"] = False
    if ssh.certificate_file:
        options["client_certs"] = [ssh.certificate_file]
    # FK-07: the algorithms
    for name, chosen in (("kex_algs", ssh.key_exchange), ("encryption_algs", ssh.ciphers), ("mac_algs", ssh.macs), ("server_host_key_algs", ssh.host_key_types)):
        wanted = sshoptions.names_in(chosen)
        if wanted:
            options[name] = wanted
    if ssh.rekey_megabytes != sshoptions.NO_REKEY_SETTING:
        options["rekey_bytes"] = ssh.rekey_megabytes * ONE_MEGABYTE
    if ssh.rekey_minutes != sshoptions.NO_REKEY_SETTING:
        options["rekey_seconds"] = ssh.rekey_minutes * A_MINUTE
    return options


def jump_options(
    connection: Connection,
    password: str | None,
    known_hosts: object,
    own_timeout: float,
    keepalive_seconds: float,
    keepalive_tries: int,
) -> dict[str, object]:
    """Everything the SSH library is told for the login to the jump host. Its key is checked against the same trusted files as any
    other server, under its own name, and the server behind it is checked under its own (FK-04)."""
    ssh = connection.ssh
    options: dict[str, object] = {
        "host": ssh.jump_host,
        "port": ssh.jump_port,
        "config": NO_CONFIG_FILE,
        "known_hosts": known_hosts,
        "connect_timeout": wait_seconds(ssh, own_timeout),
        "keepalive_interval": keepalive_seconds,
        "keepalive_count_max": keepalive_tries,
        "client_factory": LoginClient,
        "server_host_key_algs": WITH_OLD_RSA,  # the types a connection names are its own server's, never the jump host's
        "pubkey_signature_algs": WITH_OLD_RSA,
    }
    if ssh.jump_user:
        options["username"] = ssh.jump_user
    if ssh.jump_key_file:
        options["client_keys"] = [ssh.jump_key_file]
    if password:
        options["password"] = password
    if ssh.addresses in FAMILIES:
        options["family"] = FAMILIES[ssh.addresses]
    if ssh.bind_address:
        options["local_addr"] = (ssh.bind_address, 0)
    if sshoptions.runs_a_proxy_command(ssh):  # the proxy carries whatever leaves this computer, and with a jump host that is the jump host
        options["proxy_command"] = proxy_arguments(ssh.proxy_command, ssh.jump_host, ssh.jump_port)
    if not ssh.use_agent:
        options["agent_path"] = None
    if not ssh.keyboard_interactive:
        options["kbdint_auth"] = False
    return options
