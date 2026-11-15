from collections.abc import Callable, Sequence

from chrono_ftp.connections.base import RemoteConnection
from chrono_ftp.connections.ftp import FtpConnection
from chrono_ftp.connections.ssh import SshConnection
from chrono_ftp.core.connection import FTP, Connection

# --- Version ------------------------------------------------------------
__version__ = "factory.py 0.0.53"

# --- Version history ----------------------------------------------------
# v0.0.53: What only an SSH login needs comes along: a host key trusted for this run, the passwords of the proxy and the jump host, and
#          the way to ask for a new password where the server says the old one has expired (FK-03, FK-04, FK-06, FK-08)
# v0.0.5: Initial: the one place that knows which implementation a connection uses (D-009)


def remote_connection(
    connection: Connection,
    password: str | None,
    trusted_now: Sequence[str] = (),
    proxy_password: str | None = None,
    jump_password: str | None = None,
    new_password: Callable[[str], str | None] | None = None,
) -> RemoteConnection:
    """The one place that knows which implementation a connection uses (D-009). What only an SSH login can use is left out of an FTP
    one, which has no proxy, no jump host and no host key."""
    if connection.protocol == FTP:
        return FtpConnection(connection, password)
    return SshConnection(connection, password, None, trusted_now, proxy_password, jump_password, new_password)
