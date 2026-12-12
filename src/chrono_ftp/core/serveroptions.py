from dataclasses import dataclass

# --- Version ------------------------------------------------------------
__version__ = "serveroptions.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: Commands run right after login, and a recycle folder on the server for what is deleted or overwritten (FO-05)
# v1.0.72: Initial: the FTP and server options of one connection, each with the standard that keeps a connection working exactly as it
#          did before this version, apart from the encryption question (FL-01 to FL-07, D-118)

# FL-01: the encryption of an FTP connection
NOT_CHOSEN: str = ""  # TLS is tried first and used when the server has it; when it has none, the person is asked once (D-118)
NO_TLS: str = "none"
IMPLICIT_TLS: str = "implicit"  # TLS from the first byte, on its own port
EXPLICIT_TLS: str = "explicit"  # AUTH TLS, then AUTH SSL; never plain FTP
ENCRYPTIONS: tuple[str, ...] = (NOT_CHOSEN, NO_TLS, IMPLICIT_TLS, EXPLICIT_TLS)
CHOSEN_ENCRYPTIONS: tuple[str, ...] = (NO_TLS, IMPLICIT_TLS, EXPLICIT_TLS)  # what the person can be asked to choose from
IMPLICIT_PORT: int = 990

# FL-02 and FL-06: three-way choices, as the reference program has them
AUTO: str = "auto"
ON: str = "on"
OFF: str = "off"
THREE_WAY: tuple[str, ...] = (AUTO, ON, OFF)
TLS_VERSIONS: tuple[str, ...] = ("1.0", "1.1", "1.2", "1.3")
LOWEST_TLS_STANDARD: str = "1.2"
HIGHEST_TLS_STANDARD: str = "1.3"
ANY_PORT: int = 0  # the system picks the port of an active data connection

# FL-03: keepalives
PROTOCOL_STANDARD: str = ""  # what the protocol always did: SSH keepalive messages every 20 seconds, an FTP NOOP every 30 seconds
KEEPALIVE_OFF: str = "off"
KEEPALIVE_PACKET: str = "packet"  # SSH: a keepalive message of the protocol itself
KEEPALIVE_COMMAND: str = "command"  # a dummy command: NOOP on FTP, asking for the home folder on SFTP
KEEPALIVE_LISTING: str = "listing"  # FTP: the folder shown is listed again
KEEPALIVES: tuple[str, ...] = (PROTOCOL_STANDARD, KEEPALIVE_OFF, KEEPALIVE_PACKET, KEEPALIVE_COMMAND, KEEPALIVE_LISTING)
SSH_KEEPALIVES: tuple[str, ...] = (KEEPALIVE_OFF, KEEPALIVE_PACKET, KEEPALIVE_COMMAND)
FTP_KEEPALIVES: tuple[str, ...] = (KEEPALIVE_OFF, KEEPALIVE_COMMAND, KEEPALIVE_LISTING)
SSH_KEEPALIVE: tuple[str, int] = (KEEPALIVE_PACKET, 20)  # what an SSH connection always did
FTP_KEEPALIVE: tuple[str, int] = (KEEPALIVE_COMMAND, 30)  # what an FTP connection always did
STANDARD_SECONDS: int = 0  # the interval of the protocol's standard
FEWEST_SECONDS: int = 5
MOST_SECONDS: int = 3600

# FL-07: links
DEEPEST_FOLLOWED: int = 64  # where links to folders are followed and the server can't say where they lead, a walk goes no deeper than this

# FL-05: the time difference
MOST_MINUTES: int = 24 * 60

# What the file is allowed to hold, because every settings file is input (OR-15)
LONGEST_ACCOUNT: int = 255
LONGEST_PATH: int = 4096

# FO-05: commands after login, and the recycle folder
MOST_LOGIN_COMMANDS: int = 50
LONGEST_LOGIN_COMMAND: int = 1000


@dataclass(frozen=True)
class ServerOptions:
    """What one connection may be told about its server beyond host, port and login. Every standard is what Chrono FTP did before these
    options existed, so an older connection works exactly as it did; the one change is FL-01: a server without TLS is no longer used
    unencrypted without asking (FL-01 to FL-07, D-118)."""

    # FL-01: encryption (FTP)
    encryption: str = NOT_CHOSEN
    # FL-02: FTP options
    passive: bool = True
    passive_address: str = ON  # on: the data connection goes to the server's own address, never to the one a PASV reply names
    mlsd: str = AUTO  # auto: MLSD where the server offers it, else LIST
    list_all: str = AUTO  # LIST -a, where LIST is used; auto: tried once, left off when it gives nothing
    account: str = ""  # the ACCT a server may ask for after the password
    tls_reuse: bool = True  # the data connection continues the TLS session of the control connection
    tls_lowest: str = LOWEST_TLS_STANDARD
    tls_highest: str = HIGHEST_TLS_STANDARD
    client_certificate: str = ""  # a PEM file with the certificate and its key; empty: none
    active_port_lowest: int = ANY_PORT  # the ports an active data connection listens on; both ANY_PORT: the system picks
    active_port_highest: int = ANY_PORT
    # FL-03: keepalives (SSH and FTP)
    keepalive: str = PROTOCOL_STANDARD
    keepalive_seconds: int = STANDARD_SECONDS
    # FL-05: the server's time difference (SSH and FTP)
    time_automatic: bool = True  # SFTP and MLSD give UTC; LIST times are compared once with the UTC of MDTM
    time_minutes: int = 0  # added to every time the server gives, when time_automatic is off
    # FL-06: names on an FTP server
    utf8: str = AUTO  # auto: UTF-8, a name that is not valid UTF-8 keeps its bytes; on: also OPTS UTF8 ON; off: Latin-1
    # FL-07: links (SSH and FTP)
    resolve_links: bool = True  # what a link leads to is asked, so a link to a folder opens as a folder
    follow_folder_links: bool = False  # a download and a folder size go into a link to a folder; never a delete or a change of rights
    # FO-05: commands after login (shell commands on SSH, FTP commands on FTP), and the recycle folder on the server
    login_commands: tuple[str, ...] = ()
    recycle_folder: str = ""  # empty: a delete deletes; else what is deleted or overwritten moves into this folder


STANDARD: ServerOptions = ServerOptions()


def keepalive_of(options: ServerOptions, ftp: bool) -> tuple[str, int]:
    """The keepalive this connection really uses: its kind and its interval in seconds; a kind the protocol does not have is its standard."""
    standard_kind, standard_seconds = FTP_KEEPALIVE if ftp else SSH_KEEPALIVE
    kinds = FTP_KEEPALIVES if ftp else SSH_KEEPALIVES
    kind = options.keepalive if options.keepalive in kinds else standard_kind
    return kind, options.keepalive_seconds or standard_seconds
