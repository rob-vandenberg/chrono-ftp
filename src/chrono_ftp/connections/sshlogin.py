import shlex
import socket
from collections.abc import Callable, Sequence
from pathlib import Path

import asyncssh
from asyncssh.encryption import get_encryption_algs
from asyncssh.kex import get_kex_algs
from asyncssh.mac import get_mac_algs
from asyncssh.public_key import get_public_key_algs

from chrono_ftp.core import sshoptions
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "sshlogin.py 0.0.65"

# --- Version history ----------------------------------------------------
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
A_MINUTE: int = 60
DEFAULT_PORT: int = 22  # the port a known_hosts line leaves out of the name it writes
NO_CONFIG_FILE: None = None  # what the SSH library is told to read no settings file of its own: this connection's own pages are the
# whole truth about how it logs in. Left to the library it reads ~/.ssh/config and applies that file's ProxyJump, ProxyCommand,
# Hostname, BindAddress and AddressFamily behind Chrono FTP's back, so a connection told to go through a proxy would dial that file's
# jump host straight out, outside the proxy (FK-03, FK-04, OR-19, review round 10). The person's own settings come over through
# Import, where they see what was taken and what was not (FJ-04).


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
    connection with no SSH options of its own is told exactly what Chrono FTP always told the library (FK, D-106)."""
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
