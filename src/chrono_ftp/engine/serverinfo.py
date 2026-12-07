"""The server information of one tab (FP-03): what the connection tells about itself, what it can do as plain yes and no, and the free
space in the folder shown. Read on the tab's own thread, so the window never waits (D-019)."""

from dataclasses import dataclass

from chrono_ftp.connections.base import Capabilities, FreeSpace, RemoteConnection
from chrono_ftp.core.errors import ConnectionLost, RemoteActionFailed
from chrono_ftp.engine import checksums, commands
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "serverinfo.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.42: The checksums the server computes, by its shell or its protocol, named by algorithm, also over FTP (FE-01)
# v0.0.38: Initial: protocol, software, encryption, the host key or certificate, the detected abilities as yes or no, and the free
#          space, "unknown" where it can't be known (FP-03, D-066)

UNKNOWN: str = "unknown"
YES: str = "yes"
NO: str = "no"
NOT_ENCRYPTED_TEXT: str = N_("not encrypted: names, files and the password travel readable")
NO_SPACE_TEXT: str = N_("unknown: this server does not tell")
UNITS: tuple[str, ...] = ("bytes", "KB", "MB", "GB", "TB", "PB")
Lines = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Report:
    """The sections of the window, each a title and its lines of label and value."""

    sections: tuple[tuple[str, Lines], ...]


def size_text(size: int | None) -> str:
    if size is None:
        return UNKNOWN
    value = float(size)
    for unit in UNITS:
        if value < 1024 or unit == UNITS[-1]:
            return f"{size} bytes" if unit == "bytes" else f"{value:.1f} {unit}"
        value /= 1024
    return UNKNOWN


def space_text(space: FreeSpace | None) -> str:
    if space is None or space.available is None:
        return _(NO_SPACE_TEXT)
    if space.total:
        return _("{free} free of {total} (by {how})").format(free=size_text(space.available), total=size_text(space.total), how=space.how)
    return _("{free} free (by {how})").format(free=size_text(space.available), how=space.how)


def ability_lines(capabilities: Capabilities, ftp: bool) -> Lines:
    """What this connection can do (D-016), in the words of the window. The abilities that need a shell are left out on FTP, as their
    actions are not shown there (D-027)."""

    def word(on: bool) -> str:
        return YES if on else NO

    shell = capabilities.shell
    lines: list[tuple[str, str]] = []
    if not ftp:
        lines.append((_("A shell for commands"), word(shell)))
        lines.append((_("System"), capabilities.system or UNKNOWN if shell else UNKNOWN))
        lines.append((_("Logged in as root"), word(capabilities.is_root) if shell else UNKNOWN))
    lines += [
        (_("Continue a transfer that broke off"), word(capabilities.resume)),
        (_("Keep the dates of files"), word(capabilities.timestamps)),
        (_("Set permissions"), word(capabilities.rights)),
        (_("Copy a file on the server"), word(capabilities.server_copy or capabilities.has("cp"))),
        (_("Symbolic links"), word(capabilities.symlinks or capabilities.has("ln"))),
        (_("Hard links"), word(capabilities.hardlinks or capabilities.has("ln"))),
        (_("Replace a name in one step"), word(capabilities.atomic_rename)),
        (_("Confirm a file is on the server's disk"), word(capabilities.durable)),
        (_("Cut a file back"), word(capabilities.cut)),
        (_("Checksums on the server"), ", ".join(checksums.algorithms_of(capabilities)) or word(False)),
    ]
    if not ftp:
        lines += [
            (_("Change owner and group"), word(capabilities.has("chown"))),
            (_("Change everything inside a folder in one command"), word(capabilities.has("chmod") and capabilities.has("find"))),
            (_("Find files on the server"), word(commands.can_search(capabilities))),
            (_("Fast transfers with rsync"), word(capabilities.has("rsync"))),
            (_("Change the password"), word(capabilities.has("passwd"))),
        ]
    return tuple(lines)


def report(remote: RemoteConnection, folder: str, ftp: bool, address: str) -> Report:
    """Everything the window shows; only a lost connection is raised. A refusal to tell leaves its value unknown."""
    try:
        info = remote.server_info()
    except ConnectionLost:
        raise
    except RemoteActionFailed:
        info = None
    try:
        space = remote.free_space(folder) if folder else None
    except ConnectionLost:
        raise
    except RemoteActionFailed:
        space = None
    connection: Lines = (
        (_("Server"), address),
        (_("Protocol"), info.protocol if info is not None and info.protocol else UNKNOWN),
        (_("Server software"), info.software if info is not None and info.software else UNKNOWN),
    )
    if not remote.encrypted:
        encryption: Lines = ((_("Encryption"), _(NOT_ENCRYPTED_TEXT)),)
    else:
        encryption = info.encryption if info is not None and info.encryption else ((_("Encryption"), UNKNOWN),)
    identity = info.identity if info is not None and info.identity else ((_("Identity"), UNKNOWN),)
    sections: list[tuple[str, Lines]] = [
        (_("Connection"), connection),
        (_("Encryption"), encryption),
        (_("Certificate") if ftp else _("Host key"), identity),
        (_("What this connection can do"), ability_lines(remote.capabilities, ftp)),
        ("Space", ((_("Folder"), folder or UNKNOWN), (_("Free space"), space_text(space)))),
    ]
    if info is not None and info.offers:
        sections.append((_("What the server offers"), tuple((name, "") for name in info.offers)))
    return Report(tuple(sections))
