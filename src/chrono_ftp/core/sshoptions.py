from dataclasses import dataclass

# --- Version ------------------------------------------------------------
__version__ = "sshoptions.py 0.0.53"

# --- Version history ----------------------------------------------------
# v0.0.53: Initial: the SSH options of one connection, each with the standard that keeps a connection logging in exactly as it did
#          before this version (FK-01 to FK-08, D-106)

# FK-01: the SFTP server command and the protocol details
SUBSYSTEM: str = ""  # the server command of a connection that uses the server's own SFTP subsystem, as every connection did before 0.0.53
LOWEST_SFTP_VERSION: int = 3  # what Chrono FTP always asked for, and what every SFTP server speaks
HIGHEST_SFTP_VERSION: int = 4  # the highest the SSH library really carries through; it says so itself
LIBRARY_CHOICE: int = 0  # a size or a count left to the SSH library, which is what Chrono FTP always did
SMALLEST_PACKET: int = 1024
LARGEST_PACKET: int = 1_048_576
SMALLEST_QUEUE: int = 4096
LARGEST_QUEUE: int = 268_435_456

# FK-02: the network
OWN_TIMEOUT: int = 0  # the timeout left to Chrono FTP's own, which is what it always used
LONGEST_TIMEOUT: int = 3600
ANY_ADDRESS: str = "any"  # whichever of IPv4 and IPv6 the server answers on, which is what it always did
IPV4: str = "ipv4"
IPV6: str = "ipv6"
ADDRESS_CHOICES: tuple[str, ...] = (ANY_ADDRESS, IPV4, IPV6)

# FK-03: the proxy
NO_PROXY: str = "none"
SOCKS4: str = "socks4"
SOCKS5: str = "socks5"
HTTP_PROXY: str = "http"
PROXY_COMMAND: str = "command"
PROXY_CHOICES: tuple[str, ...] = (NO_PROXY, SOCKS4, SOCKS5, HTTP_PROXY, PROXY_COMMAND)
PROXY_SERVERS: tuple[str, ...] = (SOCKS4, SOCKS5, HTTP_PROXY)  # the kinds that reach a proxy of their own, and so need its address

# FK-07: the algorithms
NO_REKEY_SETTING: int = 0  # left to the SSH library, which is what Chrono FTP always did
MOST_REKEY_MEGABYTES: int = 1_048_576  # a thousand gigabytes: more than any transfer this program makes
MOST_REKEY_MINUTES: int = 525_600  # a year

# What the file is allowed to hold, because every settings file is input (OR-15)
LONGEST_COMMAND: int = 4096
LONGEST_LIST: int = 1024  # a list of algorithm names
LONGEST_PATH: int = 4096
LONGEST_NAME: int = 255
LONGEST_KEY_LINE: int = 8192  # a pinned host key, written as one line of a known_hosts file


@dataclass(frozen=True)
class SshOptions:
    """What one SSH connection may be told to do beyond its host, port, user and key. Every standard here is what Chrono FTP did before
    these options existed, so a connection that was made before 0.0.53, or one a person never opened these pages for, logs in exactly as
    it did (FK-01 to FK-08, D-106)."""

    # FK-01: the SFTP server command and the protocol details
    server_command: str = SUBSYSTEM  # empty: the server's own SFTP subsystem. "sudo /usr/lib/openssh/sftp-server" works as root
    sftp_version: int = LOWEST_SFTP_VERSION
    packet_bytes: int = LIBRARY_CHOICE  # the largest packet of the SFTP channel
    queue_bytes: int = LIBRARY_CHOICE  # how much may be on its way at once
    # FK-02: the network
    timeout_seconds: int = OWN_TIMEOUT
    addresses: str = ANY_ADDRESS
    compression: bool = False
    bind_address: str = ""  # the address on this computer the connection goes out from; empty: whichever the system picks
    # FK-03: the proxy
    proxy_kind: str = NO_PROXY
    proxy_host: str = ""
    proxy_port: int = 0
    proxy_user: str = ""
    proxy_command: str = ""  # a program of this computer that makes the connection, with %h and %p for the server and its port
    proxy_looks_up_names: bool = False  # on: the proxy looks the server's name up, so this computer never asks about it
    # FK-04: the jump host
    jump_host: str = ""  # empty: the connection goes straight to its server
    jump_port: int = 22
    jump_user: str = ""
    jump_key_file: str = ""
    # FK-05: the ways of logging in
    use_agent: bool = True  # the SSH agent of this desktop, which asyncssh has always used when one is running
    forward_agent: bool = False
    keyboard_interactive: bool = True  # the server's own questions, answered with the stored password
    certificate_file: str = ""
    # FK-06: a password the server says has expired
    change_expired_password: bool = False
    # FK-07: the algorithms
    key_exchange: str = ""  # a comma-separated order; empty: the order of the SSH library
    ciphers: str = ""
    macs: str = ""
    host_key_types: str = ""
    rekey_megabytes: int = NO_REKEY_SETTING
    rekey_minutes: int = NO_REKEY_SETTING
    # FK-08: the host key
    pinned_host_key: str = ""  # one known_hosts line; set, it is the only key this connection accepts


STANDARD: SshOptions = SshOptions()


def reaches_a_proxy(options: SshOptions) -> bool:
    """Whether this connection goes through a proxy server of its own, which needs an address to reach."""
    return options.proxy_kind in PROXY_SERVERS and bool(options.proxy_host)


def runs_a_proxy_command(options: SshOptions) -> bool:
    """Whether a program of this computer makes the connection instead of Chrono FTP."""
    return options.proxy_kind == PROXY_COMMAND and bool(options.proxy_command)


def goes_through_a_jump_host(options: SshOptions) -> bool:
    return bool(options.jump_host)


def needs_its_own_channel(options: SshOptions) -> bool:
    """Whether the SFTP channel has to be opened by Chrono FTP itself instead of by the SSH library's own one call: only a server
    command or a size of the person's own asks for that, so an ordinary connection keeps the library's own way (FK-01)."""
    return bool(options.server_command) or options.packet_bytes != LIBRARY_CHOICE or options.queue_bytes != LIBRARY_CHOICE


def needs_its_own_login(options: SshOptions) -> bool:
    """Whether this connection can only be made by Chrono FTP itself, because an SSH command of the system would go somewhere else or
    trust something else: a proxy, a jump host, an address to go out from, one kind of address only, a key pinned to this connection, a
    certificate, or an order of algorithms. Anything that runs the system's own ssh — the bulk transfers of rsync and the terminal —
    asks this first, so no part of the program can quietly go out beside the way the person chose (FK-03, FK-04, FK-07, FK-08, OR-19).

    A server command is here too, although it is about the file transfer: "sudo /usr/lib/openssh/sftp-server" is what it is for, so the
    work on the server is done as another user, and an ssh command of the system would do it as the login user instead — the files would
    get the wrong owner, or the transfer would simply be refused (review round 8).

    The settings that change none of that are not here: compression, the waiting time, when new keys are made, the SSH agent, the
    server's own questions, the file transfer version and the packet and queue sizes."""
    return bool(
        options.proxy_kind != NO_PROXY
        or options.jump_host
        or options.bind_address
        or options.addresses != ANY_ADDRESS
        or options.pinned_host_key
        or options.certificate_file
        or options.host_key_types
        or options.key_exchange
        or options.ciphers
        or options.macs
        or options.server_command
    )


def names_in(value: str) -> list[str]:
    """The algorithm names of one setting, the empty ones left out: a person may type spaces around the commas (FK-07)."""
    return [name.strip() for name in value.split(",") if name.strip()]
