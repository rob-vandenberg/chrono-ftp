import asyncio
import base64
import socket
import struct
from dataclasses import replace
from ipaddress import IPv4Address, IPv6Address, ip_address

from chrono_ftp.core import sshoptions
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.language import _, N_

# --- Version ------------------------------------------------------------
__version__ = "proxy.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.53: Initial: a connection through a SOCKS4, SOCKS5 or HTTP proxy, made by Chrono FTP itself so no program has to be installed
#          for it; the proxy may look the server's name up (FK-03, D-106)

SOCKS4_VERSION: int = 4
SOCKS5_VERSION: int = 5
CONNECT_WISH: int = 1
SOCKS4_GRANTED: int = 0x5A
SOCKS4_NAME_ADDRESS: bytes = b"\x00\x00\x00\x01"  # what SOCKS4a sends in place of an address when the proxy looks the name up
NO_LOGIN: int = 0
NAME_AND_PASSWORD: int = 2
NO_METHOD: int = 0xFF
LOGIN_VERSION: int = 1
SOCKS5_GRANTED: int = 0
ADDRESS_IPV4: int = 1
ADDRESS_NAME: int = 3
ADDRESS_IPV6: int = 4
ADDRESS_LENGTHS: dict[int, int] = {ADDRESS_IPV4: 4, ADDRESS_IPV6: 16}
LONGEST_NAME_BYTES: int = 255  # SOCKS carries a name as one byte of length and that many bytes
HTTP_HEADER_END: bytes = b"\r\n\r\n"
OWN_SECONDS: float = 20.0  # as long as a login of Chrono FTP's own waits, where the connection names no time of its own
LONGEST_HTTP_ANSWER: int = 65536  # a proxy's answer to CONNECT holds a few lines; more than this is no answer of a proxy (OR-15)
HTTP_FINE: int = 200

NOT_REACHED: str = N_("Chrono FTP could not reach the proxy {where}, so it did not connect to the server.")
NO_ANSWER: str = N_("The proxy {where} did not answer as a proxy does, so Chrono FTP did not connect to the server.")
REFUSED: str = N_("The proxy {where} refused to carry this connection, so Chrono FTP did not connect to the server.")
LOGIN_REFUSED: str = N_("The proxy {where} refused the user name or the password stored for it, so Chrono FTP did not connect to the server.")
NO_LOGIN_WAY: str = N_("The proxy {where} wants a way of logging in that Chrono FTP does not have, so it did not connect to the server.")
NO_PROXY_LOGIN: str = N_("The proxy {where} wants a user name and password, and none is stored for it. Fill them in on the Proxy page of this connection.")
NAME_UNKNOWN: str = N_("Chrono FTP could not work out the address of {what}, so it did not connect to the server.")
ONLY_IPV6: str = N_("{what} has an IPv6 address only, and a SOCKS4 proxy can carry IPv4 alone. Choose SOCKS5 for this connection, or let the proxy look the name up.")
NAME_TOO_LONG: str = N_("The name {what} is longer than a proxy can carry, so Chrono FTP did not connect to the server.")
BIND_REFUSED: str = N_("Chrono FTP could not go out from the address {what} of this computer, so it did not connect to the server.")
NO_ANSWER_IN_TIME: str = N_("The proxy {where} took the connection and then did not answer in time, so Chrono FTP did not connect to the server.")
HTTP_REFUSED: str = N_("The proxy {where} answered {said} to the request to carry this connection, so Chrono FTP did not connect to the server.")


def where_of(options: SshOptions) -> str:
    """The proxy as the person would name it, for every sentence about it."""
    return f"{options.proxy_host}:{options.proxy_port}" if options.proxy_port else options.proxy_host


async def _read_exactly(sock: socket.socket, count: int) -> bytes:
    """Exactly that many bytes from the proxy. A proxy that stops talking in the middle is no answer of a proxy, never a crash."""
    held = b""
    loop = asyncio.get_running_loop()
    while len(held) < count:
        block = await loop.sock_recv(sock, count - len(held))
        if not block:
            raise EOFError(_("the proxy closed the connection"))
        held += block
    return held


async def _socks4(sock: socket.socket, options: SshOptions, host: str, port: int) -> None:
    """SOCKS4, and SOCKS4a where the proxy is to look the name up itself (FK-03)."""
    user = options.proxy_user.encode("utf-8", "surrogateescape")[:LONGEST_NAME_BYTES]
    if options.proxy_looks_up_names:
        name = host.encode("utf-8", "surrogateescape")
        if len(name) > LONGEST_NAME_BYTES:
            raise ConnectionFailed(_(NAME_TOO_LONG).format(what=host))
        address = SOCKS4_NAME_ADDRESS
    else:
        address, name = await _ipv4_of(options, host), b""
    request = struct.pack("!BBH", SOCKS4_VERSION, CONNECT_WISH, port) + address + user + b"\x00" + (name + b"\x00" if name else b"")
    loop = asyncio.get_running_loop()
    await loop.sock_sendall(sock, request)
    answer = await _read_exactly(sock, 8)
    if answer[1] != SOCKS4_GRANTED:
        raise ConnectionFailed(_(REFUSED).format(where=where_of(options)))


async def _socks5(sock: socket.socket, options: SshOptions, host: str, port: int, password: str | None) -> None:
    """SOCKS5, with a user name and password where one is stored for the proxy, and the name sent as it is where the proxy is to look
    it up itself (FK-03)."""
    loop = asyncio.get_running_loop()
    ways = [NO_LOGIN, NAME_AND_PASSWORD] if options.proxy_user else [NO_LOGIN]
    await loop.sock_sendall(sock, bytes([SOCKS5_VERSION, len(ways), *ways]))
    hello = await _read_exactly(sock, 2)
    if hello[0] != SOCKS5_VERSION:
        raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))
    if hello[1] == NO_METHOD or hello[1] not in ways:
        # Chrono FTP does have a user name and password for a proxy: where none is stored, saying it has no way of logging in is
        # untrue and sends the person nowhere (OR-23, review round 18)
        said = _(NO_PROXY_LOGIN) if not options.proxy_user else _(NO_LOGIN_WAY)
        raise ConnectionFailed(said.format(where=where_of(options)))
    if hello[1] == NAME_AND_PASSWORD:
        name = options.proxy_user.encode("utf-8", "surrogateescape")[:LONGEST_NAME_BYTES]
        secret = (password or "").encode("utf-8", "surrogateescape")[:LONGEST_NAME_BYTES]
        await loop.sock_sendall(sock, bytes([LOGIN_VERSION, len(name)]) + name + bytes([len(secret)]) + secret)
        said = await _read_exactly(sock, 2)
        if said[1] != SOCKS5_GRANTED:
            raise ConnectionFailed(_(LOGIN_REFUSED).format(where=where_of(options)))
    wanted = await _socks5_address(options, host)
    await loop.sock_sendall(sock, bytes([SOCKS5_VERSION, CONNECT_WISH, 0]) + wanted + struct.pack("!H", port))
    answer = await _read_exactly(sock, 4)
    if answer[0] != SOCKS5_VERSION:
        raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))
    if answer[1] != SOCKS5_GRANTED:
        raise ConnectionFailed(_(REFUSED).format(where=where_of(options)))
    kind = answer[3]
    if kind in ADDRESS_LENGTHS:
        await _read_exactly(sock, ADDRESS_LENGTHS[kind] + 2)  # the address the proxy went out from, which Chrono FTP has no use for
    elif kind == ADDRESS_NAME:
        length = (await _read_exactly(sock, 1))[0]
        await _read_exactly(sock, length + 2)
    else:
        raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))


async def _socks5_address(options: SshOptions, host: str) -> bytes:
    """The server as SOCKS5 carries it: its name where the proxy is to look it up, and otherwise its address, which this computer works
    out itself. A name is what a person almost always types, so this has to work without the proxy looking it up (FK-03)."""
    if options.proxy_looks_up_names:
        name = host.encode("utf-8", "surrogateescape")
        if len(name) > LONGEST_NAME_BYTES:
            raise ConnectionFailed(_(NAME_TOO_LONG).format(what=host))
        return bytes([ADDRESS_NAME, len(name)]) + name
    found = await _address_of(options, host)
    if isinstance(found, IPv4Address):
        return bytes([ADDRESS_IPV4]) + found.packed
    return bytes([ADDRESS_IPV6]) + found.packed


async def _address_of(options: SshOptions, host: str) -> IPv4Address | IPv6Address:
    """The address of the server, worked out by this computer: the name itself where it is already an address, and otherwise what the
    system says. Which kinds are allowed follows the connection's own choice of IPv4 or IPv6 (FK-02)."""
    try:
        return ip_address(host)
    except ValueError:
        pass
    wanted = {sshoptions.IPV4: socket.AF_INET, sshoptions.IPV6: socket.AF_INET6}.get(options.addresses, socket.AF_UNSPEC)
    loop = asyncio.get_running_loop()
    try:
        places = await loop.getaddrinfo(host, None, family=wanted, type=socket.SOCK_STREAM)
    except OSError:
        raise ConnectionFailed(_(NAME_UNKNOWN).format(what=host)) from None
    for place in places:
        address = place[4][0]
        if isinstance(address, str):
            try:
                return ip_address(address)
            except ValueError:
                continue
    raise ConnectionFailed(_(NAME_UNKNOWN).format(what=host))


async def _ipv4_of(options: SshOptions, host: str) -> bytes:
    """The IPv4 address of the server, for SOCKS4, which carries no other kind. A server that has only an IPv6 address says so, because
    SOCKS4 cannot reach it at all."""
    found = await _address_of(replace(options, addresses=sshoptions.IPV4), host)
    if isinstance(found, IPv6Address):
        raise ConnectionFailed(_(ONLY_IPV6).format(what=host))
    return found.packed


async def _http_connect(sock: socket.socket, options: SshOptions, host: str, port: int, password: str | None) -> None:
    """HTTP CONNECT: the proxy is asked to carry the connection through, and always looks the name up itself (FK-03)."""
    loop = asyncio.get_running_loop()
    target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    lines = [f"CONNECT {target} HTTP/1.1", f"Host: {target}"]
    if options.proxy_user:
        signed = base64.b64encode(f"{options.proxy_user}:{password or ''}".encode("utf-8", "surrogateescape")).decode("ascii")
        lines.append(f"Proxy-Authorization: Basic {signed}")
    await loop.sock_sendall(sock, ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8", "surrogateescape"))
    held = b""
    while not held.endswith(HTTP_HEADER_END):
        if len(held) > LONGEST_HTTP_ANSWER:
            raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))
        block = await loop.sock_recv(sock, 1)  # one byte at a time: a proxy may send the server's first bytes right behind its own
        if not block:                          # answer, and the socket goes on to the SSH library, which must read those itself
            raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))
        held += block
    first = held.split(b"\r\n", 1)[0].decode("utf-8", "replace")
    parts = first.split(" ", 2)
    if len(parts) < 2 or not parts[1].isdigit():
        raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options)))
    if int(parts[1]) != HTTP_FINE:
        raise ConnectionFailed(_(HTTP_REFUSED).format(where=where_of(options), said=" ".join(parts[1:]).strip() or parts[1]))


async def connected_socket(options: SshOptions, host: str, port: int, password: str | None, seconds: float = OWN_SECONDS) -> socket.socket:
    """A socket that already reaches the server through the proxy, ready for the SSH library to speak over. Every failure is a plain
    sentence and the socket is closed, so nothing is ever left hanging and nothing goes out beside the proxy (FK-03, OR-15, OR-23). A
    proxy that takes the connection and then says nothing is given the same time as the login itself, and is then named as the one that
    did not answer: blaming the server would send the person to the wrong place (review round 2)."""
    try:
        async with asyncio.timeout(seconds):
            return await _reached(options, host, port, password)
    except TimeoutError:
        raise ConnectionFailed(_(NO_ANSWER_IN_TIME).format(where=where_of(options))) from None


async def _reached(options: SshOptions, host: str, port: int, password: str | None) -> socket.socket:
    loop = asyncio.get_running_loop()
    wanted = {sshoptions.IPV4: socket.AF_INET, sshoptions.IPV6: socket.AF_INET6}.get(options.addresses, socket.AF_UNSPEC)
    try:
        places = await loop.getaddrinfo(options.proxy_host, options.proxy_port, family=wanted, type=socket.SOCK_STREAM)
    except OSError:
        raise ConnectionFailed(_(NOT_REACHED).format(where=where_of(options))) from None
    last: OSError | None = None
    bind_refused = False
    for kind, socket_type, protocol, _name, place in places:
        sock = socket.socket(kind, socket_type, protocol)
        try:
            sock.setblocking(False)
            if options.bind_address:
                try:
                    sock.bind((options.bind_address, 0))
                except OSError:
                    # this address of the proxy is of another kind than the address we go out from: the next one may fit (review round 4)
                    bind_refused = True
                    sock.close()
                    continue
            await loop.sock_connect(sock, place)
            if options.proxy_kind == sshoptions.SOCKS4:
                await _socks4(sock, options, host, port)
            elif options.proxy_kind == sshoptions.SOCKS5:
                await _socks5(sock, options, host, port, password)
            else:
                await _http_connect(sock, options, host, port, password)
        except OSError as error:
            sock.close()
            last = error
            continue
        except (EOFError, struct.error) as error:
            sock.close()
            raise ConnectionFailed(_(NO_ANSWER).format(where=where_of(options))) from error
        except BaseException:
            sock.close()
            raise
        return sock
    if bind_refused and last is None:
        raise ConnectionFailed(_(BIND_REFUSED).format(what=options.bind_address))  # no address of the proxy could be reached from ours
    raise ConnectionFailed(_(NOT_REACHED).format(where=where_of(options))) from last
