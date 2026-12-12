import json
import os
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import cast

from chrono_ftp.core import platforms, serveroptions, sshoptions
from chrono_ftp.core.connection import DEFAULT_PORTS, HIGHEST_PORT, LONGEST_NOTE, LOWEST_PORT, PROTOCOLS, SFTP, Connection
from chrono_ftp.core.serveroptions import ServerOptions
from chrono_ftp.core.sshoptions import STANDARD, SshOptions

# --- Version ------------------------------------------------------------
__version__ = "connections.py 1.0.75"

# --- Version history ----------------------------------------------------
# v1.0.75: The commands after login and the recycle folder of a connection are read and written, every one checked (FO-05)
# v1.0.72: The FTP and server options of a connection are kept and read back as the SSH options are: an older file holds none and
#          loads as it did, and only an option a person changed is written (FL, OR-15)
# v0.0.54: The settings folder is the one this computer keeps settings in, asked of core/platforms (FW-02)
# v0.0.53: The SSH options of a connection are kept and read back; a file written before this version holds none and loads exactly as
#          it did, and only an option a person really changed is written down (FK, OR-15)
# v0.0.47: The mark of a connection that is in no list is never written to the file (FJ-11)
# v0.0.47: can_write: whether a settings file can be written, asked before a connection is renamed; it writes as many bytes as the
#          file holds and flushes them to the disk, so a disk with no room left is caught before anything is renamed (FJ-02)
# v0.0.47: The note a person writes with a connection; an older file without it still loads, and a note longer than LONGEST_NOTE is cut
#          (FJ-05)
# v0.0.45: The name a tab of this connection was given, kept with the connection; an older file without it still loads (FI-01)
# v0.0.34: A local starting folder and "Remember the last folders"; an older file without them still loads (FH-06); set_aside_copy is
#          shared with the bookmarks file; written escaped, so a folder whose name is not valid UTF-8 comes back exactly, and no
#          .tmp file is left behind on any failure (write_whole, shared by every settings file); a set-aside copy is private, and the
#          same damage is set aside once
# v0.0.9: An empty colour stays empty
# v0.0.8: A user name the server accepted is kept (D-040)
# v0.0.5: Initial: the connection list in one file, written atomically; a damaged file is kept aside (D-017, OR-15)

FILE_NAME: str = "connections.json"
SET_ASIDE_SUFFIX: str = ".damaged"
PROBE_BYTES: int = 4096  # what can_write writes at least: one block of the disk, so a disk with no room left says so


@dataclass(frozen=True)
class LoadedList:
    connections: tuple[Connection, ...]
    set_aside: Path | None  # the copy of a file that could not be read in full


def config_folder() -> Path:
    return platforms.config_folder()


def list_path() -> Path:
    return config_folder() / FILE_NAME


_SSH_TEXTS: dict[str, int] = {  # each option that is free text, with the longest the file may hold of it: a settings file is input (OR-15)
    "server_command": sshoptions.LONGEST_COMMAND,
    "bind_address": sshoptions.LONGEST_NAME,
    "proxy_host": sshoptions.LONGEST_NAME,
    "proxy_user": sshoptions.LONGEST_NAME,
    "proxy_command": sshoptions.LONGEST_COMMAND,
    "jump_host": sshoptions.LONGEST_NAME,
    "jump_user": sshoptions.LONGEST_NAME,
    "jump_key_file": sshoptions.LONGEST_PATH,
    "certificate_file": sshoptions.LONGEST_PATH,
    "key_exchange": sshoptions.LONGEST_LIST,
    "ciphers": sshoptions.LONGEST_LIST,
    "macs": sshoptions.LONGEST_LIST,
    "host_key_types": sshoptions.LONGEST_LIST,
    "pinned_host_key": sshoptions.LONGEST_KEY_LINE,
}
_SSH_CHOICES: dict[str, tuple[tuple[str, ...], str]] = {  # each option that is one of a few words, with those words and its standard
    "addresses": (sshoptions.ADDRESS_CHOICES, sshoptions.ANY_ADDRESS),
    "proxy_kind": (sshoptions.PROXY_CHOICES, sshoptions.NO_PROXY),
}
_SSH_NUMBERS: dict[str, tuple[int, int, int | None, int]] = {  # the lowest, the highest, the one value that means "left to the SSH library", and the standard
    "sftp_version": (sshoptions.LOWEST_SFTP_VERSION, sshoptions.HIGHEST_SFTP_VERSION, None, sshoptions.LOWEST_SFTP_VERSION),
    "packet_bytes": (sshoptions.SMALLEST_PACKET, sshoptions.LARGEST_PACKET, sshoptions.LIBRARY_CHOICE, sshoptions.LIBRARY_CHOICE),
    "queue_bytes": (sshoptions.SMALLEST_QUEUE, sshoptions.LARGEST_QUEUE, sshoptions.LIBRARY_CHOICE, sshoptions.LIBRARY_CHOICE),
    "timeout_seconds": (1, sshoptions.LONGEST_TIMEOUT, sshoptions.OWN_TIMEOUT, sshoptions.OWN_TIMEOUT),
    "proxy_port": (LOWEST_PORT, HIGHEST_PORT, 0, 0),
    "jump_port": (LOWEST_PORT, HIGHEST_PORT, None, DEFAULT_PORTS[SFTP]),
    "rekey_megabytes": (1, sshoptions.MOST_REKEY_MEGABYTES, sshoptions.NO_REKEY_SETTING, sshoptions.NO_REKEY_SETTING),
    "rekey_minutes": (1, sshoptions.MOST_REKEY_MINUTES, sshoptions.NO_REKEY_SETTING, sshoptions.NO_REKEY_SETTING),
}
_SSH_MARKS: dict[str, bool] = {  # each option that is on or off, with its standard
    "compression": False,
    "proxy_looks_up_names": False,
    "use_agent": True,
    "forward_agent": False,
    "keyboard_interactive": True,
    "change_expired_password": False,
}


def _ssh_from(entry: object) -> SshOptions | None:
    """The SSH options of one connection of the file. None when the file holds something that is no such option, which refuses that
    connection as a bad port does: the file is then kept aside whole, so nothing of it is lost (OR-15). A file written before 0.0.53
    holds nothing of this, and every option then stands at the standard that logs in as Chrono FTP always did.

    The standards stand here as well as in SshOptions itself, because this reader may never fall back on something the file decides;
    tests/test_ssh_options.py holds the two sides to each other, so an option added to one and not the other is caught."""
    if entry is None:
        return STANDARD  # a connection from before these options existed
    if not isinstance(entry, dict):
        return None
    values = cast(dict[str, object], entry)
    texts: dict[str, str] = {}
    for field, longest in _SSH_TEXTS.items():
        text = values.get(field, "")
        if not isinstance(text, str) or len(text) > longest:
            return None
        texts[field] = text
    for field, (choices, standard_word) in _SSH_CHOICES.items():
        word = values.get(field, standard_word)
        if not isinstance(word, str) or word not in choices:
            return None
        texts[field] = word
    numbers: dict[str, int] = {}
    for field, (lowest, highest, spare, standard_number) in _SSH_NUMBERS.items():
        number = values.get(field, standard_number)
        if not isinstance(number, int) or isinstance(number, bool):
            return None
        if not (lowest <= number <= highest or (spare is not None and number == spare)):
            return None
        numbers[field] = number
    marks: dict[str, bool] = {}
    for field, standard_mark in _SSH_MARKS.items():
        mark = values.get(field, standard_mark)
        if not isinstance(mark, bool):
            return None
        marks[field] = mark
    return SshOptions(
        server_command=texts["server_command"],
        sftp_version=numbers["sftp_version"],
        packet_bytes=numbers["packet_bytes"],
        queue_bytes=numbers["queue_bytes"],
        timeout_seconds=numbers["timeout_seconds"],
        addresses=texts["addresses"],
        compression=marks["compression"],
        bind_address=texts["bind_address"],
        proxy_kind=texts["proxy_kind"],
        proxy_host=texts["proxy_host"],
        proxy_port=numbers["proxy_port"],
        proxy_user=texts["proxy_user"],
        proxy_command=texts["proxy_command"],
        proxy_looks_up_names=marks["proxy_looks_up_names"],
        jump_host=texts["jump_host"],
        jump_port=numbers["jump_port"],
        jump_user=texts["jump_user"],
        jump_key_file=texts["jump_key_file"],
        use_agent=marks["use_agent"],
        forward_agent=marks["forward_agent"],
        keyboard_interactive=marks["keyboard_interactive"],
        certificate_file=texts["certificate_file"],
        change_expired_password=marks["change_expired_password"],
        key_exchange=texts["key_exchange"],
        ciphers=texts["ciphers"],
        macs=texts["macs"],
        host_key_types=texts["host_key_types"],
        rekey_megabytes=numbers["rekey_megabytes"],
        rekey_minutes=numbers["rekey_minutes"],
        pinned_host_key=texts["pinned_host_key"],
    )


_SERVER_TEXTS: dict[str, int] = {  # each free-text option, with the longest the file may hold of it (OR-15)
    "account": serveroptions.LONGEST_ACCOUNT,
    "client_certificate": serveroptions.LONGEST_PATH,
    "recycle_folder": serveroptions.LONGEST_PATH,
}
_SERVER_CHOICES: dict[str, tuple[tuple[str, ...], str]] = {  # each option that is one of a few words, with those words and its standard
    "encryption": (serveroptions.ENCRYPTIONS, serveroptions.NOT_CHOSEN),
    "passive_address": (serveroptions.THREE_WAY, serveroptions.ON),
    "mlsd": (serveroptions.THREE_WAY, serveroptions.AUTO),
    "list_all": (serveroptions.THREE_WAY, serveroptions.AUTO),
    "tls_lowest": (serveroptions.TLS_VERSIONS, serveroptions.LOWEST_TLS_STANDARD),
    "tls_highest": (serveroptions.TLS_VERSIONS, serveroptions.HIGHEST_TLS_STANDARD),
    "keepalive": (serveroptions.KEEPALIVES, serveroptions.PROTOCOL_STANDARD),
    "utf8": (serveroptions.THREE_WAY, serveroptions.AUTO),
}
_SERVER_NUMBERS: dict[str, tuple[int, int, int | None, int]] = {  # the lowest, the highest, the one spare value, and the standard
    "active_port_lowest": (LOWEST_PORT, HIGHEST_PORT, serveroptions.ANY_PORT, serveroptions.ANY_PORT),
    "active_port_highest": (LOWEST_PORT, HIGHEST_PORT, serveroptions.ANY_PORT, serveroptions.ANY_PORT),
    "keepalive_seconds": (serveroptions.FEWEST_SECONDS, serveroptions.MOST_SECONDS, serveroptions.STANDARD_SECONDS, serveroptions.STANDARD_SECONDS),
    "time_minutes": (-serveroptions.MOST_MINUTES, serveroptions.MOST_MINUTES, None, 0),
}
_SERVER_MARKS: dict[str, bool] = {  # each option that is on or off, with its standard
    "passive": True,
    "tls_reuse": True,
    "time_automatic": True,
    "resolve_links": True,
    "follow_folder_links": False,
}


def _server_from(entry: object) -> ServerOptions | None:
    """The FTP and server options of one connection of the file, read as _ssh_from reads the SSH options: None refuses the connection and
    keeps the file aside whole (OR-15); a file written before 1.0.72 holds none, and every option stands at its standard.
    tests/test_server_options.py holds these standards to those of ServerOptions itself."""
    if entry is None:
        return serveroptions.STANDARD
    if not isinstance(entry, dict):
        return None
    values = cast(dict[str, object], entry)
    found: dict[str, object] = {}
    for field, longest in _SERVER_TEXTS.items():
        text = values.get(field, "")
        if not isinstance(text, str) or len(text) > longest:
            return None
        found[field] = text
    for field, (choices, standard_word) in _SERVER_CHOICES.items():
        word = values.get(field, standard_word)
        if not isinstance(word, str) or word not in choices:
            return None
        found[field] = word
    for field, (lowest, highest, spare, standard_number) in _SERVER_NUMBERS.items():
        number = values.get(field, standard_number)
        if not isinstance(number, int) or isinstance(number, bool):
            return None
        if not (lowest <= number <= highest or (spare is not None and number == spare)):
            return None
        found[field] = number
    for field, standard_mark in _SERVER_MARKS.items():
        mark = values.get(field, standard_mark)
        if not isinstance(mark, bool):
            return None
        found[field] = mark
    commands = values.get("login_commands", [])
    if not isinstance(commands, list) or len(cast(list[object], commands)) > serveroptions.MOST_LOGIN_COMMANDS:
        return None
    for command in cast(list[object], commands):
        if not isinstance(command, str) or not command or len(command) > serveroptions.LONGEST_LOGIN_COMMAND or "\n" in command or "\r" in command:
            return None
    return ServerOptions(
        encryption=cast(str, found["encryption"]),
        passive=cast(bool, found["passive"]),
        passive_address=cast(str, found["passive_address"]),
        mlsd=cast(str, found["mlsd"]),
        list_all=cast(str, found["list_all"]),
        account=cast(str, found["account"]),
        tls_reuse=cast(bool, found["tls_reuse"]),
        tls_lowest=cast(str, found["tls_lowest"]),
        tls_highest=cast(str, found["tls_highest"]),
        client_certificate=cast(str, found["client_certificate"]),
        active_port_lowest=cast(int, found["active_port_lowest"]),
        active_port_highest=cast(int, found["active_port_highest"]),
        keepalive=cast(str, found["keepalive"]),
        keepalive_seconds=cast(int, found["keepalive_seconds"]),
        time_automatic=cast(bool, found["time_automatic"]),
        time_minutes=cast(int, found["time_minutes"]),
        utf8=cast(str, found["utf8"]),
        resolve_links=cast(bool, found["resolve_links"]),
        follow_folder_links=cast(bool, found["follow_folder_links"]),
        login_commands=tuple(cast(list[str], commands)),
        recycle_folder=cast(str, found["recycle_folder"]),
    )


def _connection_from(entry: object) -> Connection | None:
    """A connection from one entry of the file; None when it can't be used. The file is input, so nothing in it is trusted (OR-15)."""
    if not isinstance(entry, dict):
        return None
    values = cast(dict[str, object], entry)
    name, host, protocol, port = values.get("name"), values.get("host"), values.get("protocol", SFTP), values.get("port")
    if not isinstance(name, str) or not name or not isinstance(host, str) or not host or not isinstance(protocol, str) or protocol not in PROTOCOLS:
        return None
    if port is None:
        port = DEFAULT_PORTS[protocol]
    if not isinstance(port, int) or isinstance(port, bool) or not LOWEST_PORT <= port <= HIGHEST_PORT:
        return None
    texts: dict[str, str] = {}
    for field in ("user", "key_file", "colour", "start_folder", "local_start_folder", "tab_name", "note"):
        value = values.get(field, "")
        if not isinstance(value, str):
            return None
        texts[field] = value
    remember = values.get("remember_folders", False)  # not in a file of before 0.0.34: off
    if not isinstance(remember, bool):
        return None
    ssh = _ssh_from(values.get("ssh"))  # not in a file of before 0.0.53: every option at its standard
    if ssh is None:
        return None
    server = _server_from(values.get("server"))  # not in a file of before 1.0.72: every option at its standard
    if server is None:
        return None
    return Connection(
        name=name,
        host=host,
        user=texts["user"],
        port=port,
        protocol=protocol,
        key_file=texts["key_file"],
        colour=texts["colour"],
        start_folder=texts["start_folder"],
        local_start_folder=texts["local_start_folder"],
        remember_folders=remember,
        tab_name=texts["tab_name"],
        note=texts["note"][:LONGEST_NOTE],  # the file is input (OR-15): a note longer than a person writes is kept to its length
        ssh=ssh,
        server=server,
    )


def set_aside_copy(path: Path) -> Path | None:
    """A copy of a file that could not be read in full, readable by its owner only, as the file. A copy with the same content that is
    there already is the copy: the same damage is set aside once, however often it is read."""
    try:
        content = path.read_bytes()
    except OSError:
        return None  # it can't even be read: the file itself stays as it is
    copy = path.with_name(path.name + SET_ASIDE_SUFFIX)
    number = 1
    while copy.exists():
        try:
            if copy.read_bytes() == content:
                return copy
        except OSError:
            pass
        number += 1
        copy = path.with_name(f"{path.name}{SET_ASIDE_SUFFIX}{number}")
    try:
        descriptor = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        return None
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
    except OSError:
        copy.unlink(missing_ok=True)  # half a copy is no copy
        return None
    return copy


def load() -> LoadedList:
    path = list_path()
    if not path.exists():
        return LoadedList((), None)
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return LoadedList((), set_aside_copy(path))
    entries: object = cast(dict[str, object], data).get("connections") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return LoadedList((), set_aside_copy(path))
    found = [_connection_from(entry) for entry in cast(list[object], entries)]
    usable = tuple(connection for connection in found if connection is not None)
    return LoadedList(usable, set_aside_copy(path) if len(usable) != len(found) else None)


def _whole_list() -> list[Connection] | None:
    """The list as it is in the file now; None when the file can't be read in full: the rest of the list may only be in there."""
    try:
        data: object = json.loads(list_path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    entries: object = cast(dict[str, object], data).get("connections") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return None
    found = [_connection_from(entry) for entry in cast(list[object], entries)]
    usable = [connection for connection in found if connection is not None]
    return usable if len(usable) == len(found) else None


def remember_user(name: str, user: str) -> None:
    """The user name a server accepted, for the connection of this name. A connection removed in the meantime stays removed. A file that
    can't be read in full is left exactly as it is."""
    usable = _whole_list()
    if usable is not None and any(connection.name == name for connection in usable):
        save([replace(connection, user=user) if connection.name == name else connection for connection in usable])


def remember_encryption(name: str, encryption: str, port: int) -> Connection | None:
    """The encryption the person chose when the server of this connection had no TLS, with the port that goes with it (FL-01, D-118).
    The connection as saved; None when nothing was written: the connection is gone, or the file can't be read in full, and is then
    left exactly as it is."""
    usable = _whole_list()
    kept = next((connection for connection in usable or [] if connection.name == name), None)
    if usable is None or kept is None:
        return None
    changed = replace(kept, port=port, server=replace(kept.server, encryption=encryption))
    save([changed if connection is kept else connection for connection in usable])
    return changed


def remember_tab_name(name: str, tab_name: str) -> bool:
    """The name the person gave the tab of this connection, kept with the connection (FI-01). False when nothing was written: the
    connection is gone, or the file can't be read in full, and is then left exactly as it is."""
    usable = _whole_list()
    kept = next((connection for connection in usable or [] if connection.name == name), None)
    if usable is None or kept is None:
        return False
    save([replace(connection, tab_name=tab_name) if connection is kept else connection for connection in usable])
    return True


def remember_folders(name: str, local: str, remote: str) -> Connection | None:
    """The last folders of a tab become the starting folders of its connection, when that connection, as the file has it now, remembers
    its last folders. An empty folder keeps the one there was. Returns the connection as saved; None when nothing was written."""
    usable = _whole_list()
    kept = next((connection for connection in usable or [] if connection.name == name), None)
    if usable is None or kept is None or not kept.remember_folders:
        return None
    changed = replace(kept, local_start_folder=local or kept.local_start_folder, start_folder=remote or kept.start_folder)
    if changed != kept:
        save([changed if connection is kept else connection for connection in usable])
    return changed


def write_whole(path: Path, data: object, private: bool = True) -> None:
    """A settings file written to a new file and moved into place in one step, so a crash leaves the old one whole. Text is written
    escaped (ensure_ascii), so a name that is not valid UTF-8 comes back exactly as it was. Whatever fails, no new file is left behind."""
    text = json.dumps(data, indent=2, ensure_ascii=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def can_write(path: Path) -> str:
    """Empty when a settings file of this name can be written now; else the reason it can't, as the system gives it. It makes the same
    kind of temporary file write_whole makes and writes as many bytes as the file itself holds, flushed to the disk, so a disk with no
    room left is caught here and not halfway through a rename; then it removes it again. Used before a connection is renamed, when
    several files have to follow that name (FJ-02)."""
    temporary = path.with_name(path.name + ".probe")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        room = max(path.stat().st_size if path.exists() else 0, PROBE_BYTES)
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as file:
                file.write(b"\0" * room)
                file.flush()
                os.fsync(file.fileno())  # the bytes really on the disk: a disk with no room left says so here
        finally:
            temporary.unlink(missing_ok=True)
    except OSError as error:
        return error.strerror or str(error)
    return ""


def save(connections: Sequence[Connection]) -> None:
    """The whole list, written as write_whole writes: a crash leaves the old list whole."""
    kept: list[object] = []
    for connection in connections:
        values: dict[str, object] = dict(asdict(connection))
        values.pop("not_saved", None)  # everything in this file is saved, so the mark of a connection that is in no list has no place here
        options = cast(dict[str, object], values.pop("ssh", {}))
        changed = {field: value for field, value in options.items() if value != getattr(STANDARD, field)}
        if changed:
            values["ssh"] = changed  # only what the person really changed, so a connection with no SSH options of its own writes none
        server = cast(dict[str, object], values.pop("server", {}))
        changed = {field: list(value) if isinstance(value, tuple) else value for field, value in server.items() if value != getattr(serveroptions.STANDARD, field)}
        if changed:
            values["server"] = changed  # the same for the FTP and server options (FL)
        kept.append(values)
    write_whole(list_path(), {"connections": kept})
