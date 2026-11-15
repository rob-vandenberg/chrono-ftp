"""The connection through a proxy: SOCKS4, SOCKS4a, SOCKS5 with and without a login, and HTTP CONNECT (FK-03)."""

import asyncio
import socket
import struct
from collections.abc import Coroutine

import pytest

from chrono_ftp.connections import proxy
from chrono_ftp.core.errors import ConnectionFailed
from chrono_ftp.core.sshoptions import SshOptions

# --- Version ------------------------------------------------------------
__version__ = "test_proxy.py 0.0.53"

# --- Version history ----------------------------------------------------
# v0.0.53: Initial: every proxy Chrono FTP speaks, against a proxy of the test that answers as each one does (FK-03)

GREETING: bytes = b"SSH-2.0-nothing\r\n"  # what the server behind the proxy says, so the test knows the way through is open
Place = tuple[socket.AddressFamily, socket.SocketKind, int, str, tuple[int, bytes] | tuple[str, int] | tuple[str, int, int, int]]  # one answer of getaddrinfo


class FakeProxy:
    """A proxy of the test: it answers one connection as a real proxy of that kind would and then says the server's greeting, so a
    test can tell that the way through is open. Nothing of it outlives its test (AGENTS.md 4.4.4)."""

    def __init__(self, kind: str, *, grant: bool = True, wants_login: bool = False, http_said: bytes = b"HTTP/1.1 200 OK\r\n\r\n") -> None:
        self.kind = kind
        self.grant = grant
        self.wants_login = wants_login
        self.http_said = http_said
        self.asked: bytes = b""  # what the proxy was asked to reach, for the test to look at
        self.login: tuple[str, str] | None = None
        self.server: asyncio.Server | None = None
        self.port: int = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._talk, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            if self.kind == "socks4":
                await self._socks4(reader, writer)
            elif self.kind == "socks5":
                await self._socks5(reader, writer)
            else:
                await self._http(reader, writer)
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass

    async def _socks4(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readexactly(8)
        version, wish, port = struct.unpack("!BBH", head[:4])
        assert version == 4 and wish == 1
        user = await reader.readuntil(b"\x00")
        name = b""
        if head[4:8] == b"\x00\x00\x00\x01":  # SOCKS4a: the name follows the user
            name = (await reader.readuntil(b"\x00"))[:-1]
        self.asked = name or head[4:8]
        self.login = (user[:-1].decode(), "") if user[:-1] else None
        writer.write(struct.pack("!BBH", 0, 0x5A if self.grant else 0x5B, port) + b"\x00\x00\x00\x00")
        if self.grant:
            writer.write(GREETING)
        await writer.drain()

    async def _socks5(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        hello = await reader.readexactly(2)
        ways = await reader.readexactly(hello[1])
        if self.wants_login:
            if 2 not in ways:
                writer.write(bytes([5, 0xFF]))
                await writer.drain()
                return
            writer.write(bytes([5, 2]))
            await writer.drain()
            start = await reader.readexactly(2)
            name = await reader.readexactly(start[1])
            length = (await reader.readexactly(1))[0]
            secret = await reader.readexactly(length)
            self.login = (name.decode(), secret.decode())
            writer.write(bytes([1, 0 if self.grant else 1]))
            await writer.drain()
            if not self.grant:
                return
        else:
            writer.write(bytes([5, 0]))
            await writer.drain()
        request = await reader.readexactly(4)
        kind = request[3]
        if kind == 1:
            self.asked = await reader.readexactly(4)
        elif kind == 4:
            self.asked = await reader.readexactly(16)
        else:
            length = (await reader.readexactly(1))[0]
            self.asked = await reader.readexactly(length)
        await reader.readexactly(2)
        writer.write(bytes([5, 0 if self.grant else 5, 0, 1]) + b"\x00\x00\x00\x00" + b"\x00\x00")
        if self.grant:
            writer.write(GREETING)
        await writer.drain()

    async def _http(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        lines = head.decode().split("\r\n")
        self.asked = lines[0].split(" ")[1].encode()
        for line in lines:
            if line.lower().startswith("proxy-authorization: basic "):
                import base64

                name, _, secret = base64.b64decode(line.split(" ")[2]).decode().partition(":")
                self.login = (name, secret)
        writer.write(self.http_said)
        if self.http_said.startswith(b"HTTP/1.1 200"):
            writer.write(GREETING)
        await writer.drain()


async def _through(fake: FakeProxy, options: SshOptions, host: str = "server.example.com", port: int = 22, password: str | None = None) -> bytes:
    """The way through the proxy, opened and read from: what comes back is the greeting of the server behind it."""
    sock = await proxy.connected_socket(options, host, port, password)
    try:
        loop = asyncio.get_running_loop()
        held = b""
        while len(held) < len(GREETING):
            block = await loop.sock_recv(sock, len(GREETING) - len(held))
            if not block:
                break
            held += block
        return held
    finally:
        sock.close()


def run(work: Coroutine[object, object, None]) -> None:
    """One test's own event loop, closed with the test: nothing of a test outlives it (AGENTS.md 4.4.4)."""
    asyncio.run(work)


@pytest.mark.parametrize("kind", ["socks4", "socks5", "http"])
def test_a_connection_goes_through_every_proxy_chrono_ftp_speaks(kind: str) -> None:
    async def body() -> None:
        fake = FakeProxy(kind)
        await fake.start()
        try:
            options = SshOptions(proxy_kind=kind, proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=True)
            assert await _through(fake, options) == GREETING
            assert fake.asked in (b"server.example.com", b"server.example.com:22")
        finally:
            await fake.stop()

    run(body())


def test_the_proxy_looks_the_name_up_only_when_it_is_asked_to() -> None:
    async def body() -> None:
        fake = FakeProxy("socks5")
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=False)
            assert await _through(fake, options, host="192.0.2.3") == GREETING
            assert fake.asked == socket.inet_aton("192.0.2.3")  # the address itself went over, not a name
        finally:
            await fake.stop()

    run(body())


def test_this_computer_works_the_servers_name_out_where_the_proxy_is_not_asked_to() -> None:
    """A person types a name, not an address, and leaves "the proxy looks the name up" off: that must still reach the server (FK-03)."""

    async def body() -> None:
        fake = FakeProxy("socks5")
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=False)
            assert await _through(fake, options, host="localhost") == GREETING
            assert fake.asked in (socket.inet_aton("127.0.0.1"), socket.inet_pton(socket.AF_INET6, "::1"))  # an address went over, worked out here
        finally:
            await fake.stop()

    run(body())


def test_a_socks4_proxy_says_so_where_the_server_has_an_ipv6_address_only() -> None:
    async def body() -> None:
        fake = FakeProxy("socks4")
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks4", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=False)
            with pytest.raises(ConnectionFailed) as raised:
                await _through(fake, options, host="::1")
            assert "IPv6 address only" in str(raised.value) and "SOCKS5" in str(raised.value)
        finally:
            await fake.stop()

    run(body())


def test_a_name_this_computer_cannot_work_out_says_so_and_connects_to_nothing() -> None:
    async def body() -> None:
        fake = FakeProxy("socks5")
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=False)
            with pytest.raises(ConnectionFailed) as raised:
                await _through(fake, options, host="not.a.name.at.all.example")
            assert "could not work out the address" in str(raised.value)
        finally:
            await fake.stop()

    run(body())


def test_a_socks5_proxy_that_wants_a_login_gets_the_stored_one() -> None:
    async def body() -> None:
        fake = FakeProxy("socks5", wants_login=True)
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_user="carrier", proxy_looks_up_names=True)
            assert await _through(fake, options, password="secret") == GREETING
            assert fake.login == ("carrier", "secret")
        finally:
            await fake.stop()

    run(body())


def test_a_socks5_proxy_that_refuses_the_login_says_so_in_plain_words() -> None:
    async def body() -> None:
        fake = FakeProxy("socks5", wants_login=True, grant=False)
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_user="carrier", proxy_looks_up_names=True)
            with pytest.raises(ConnectionFailed) as raised:
                await _through(fake, options, password="wrong")
            assert "refused the user name or the password" in str(raised.value)
        finally:
            await fake.stop()

    run(body())


def test_an_http_proxy_gets_the_stored_login_and_its_refusal_is_told_as_it_said_it() -> None:
    async def body() -> None:
        fine = FakeProxy("http")
        await fine.start()
        try:
            options = SshOptions(proxy_kind="http", proxy_host="127.0.0.1", proxy_port=fine.port, proxy_user="carrier")
            assert await _through(fine, options, password="secret") == GREETING
            assert fine.login == ("carrier", "secret")
        finally:
            await fine.stop()
        refusing = FakeProxy("http", http_said=b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n")
        await refusing.start()
        try:
            options = SshOptions(proxy_kind="http", proxy_host="127.0.0.1", proxy_port=refusing.port)
            with pytest.raises(ConnectionFailed) as raised:
                await _through(refusing, options)
            assert "407" in str(raised.value)
        finally:
            await refusing.stop()

    run(body())


@pytest.mark.parametrize("kind", ["socks4", "socks5"])
def test_a_proxy_that_refuses_to_carry_the_connection_says_so(kind: str) -> None:
    async def body() -> None:
        fake = FakeProxy(kind, grant=False)
        await fake.start()
        try:
            options = SshOptions(proxy_kind=kind, proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=True)
            with pytest.raises(ConnectionFailed) as raised:
                await _through(fake, options)
            assert "refused to carry this connection" in str(raised.value)
        finally:
            await fake.stop()

    run(body())


def test_a_proxy_that_is_not_there_says_so_and_nothing_hangs() -> None:
    async def body() -> None:
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()  # nothing listens there now
        options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=port, proxy_looks_up_names=True)
        with pytest.raises(ConnectionFailed) as raised:
            await proxy.connected_socket(options, "server.example.com", 22, None)
        assert "could not reach the proxy" in str(raised.value)

    run(body())


def test_a_proxy_that_stops_talking_in_the_middle_is_no_crash() -> None:
    async def body() -> None:
        async def rude(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await reader.readexactly(2)
            writer.close()  # one byte of an answer never comes

        server = await asyncio.start_server(rude, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=port, proxy_looks_up_names=True)
            with pytest.raises(ConnectionFailed) as raised:
                await proxy.connected_socket(options, "server.example.com", 22, None)
            assert "did not answer as a proxy does" in str(raised.value)
        finally:
            server.close()
            await server.wait_closed()

    run(body())


# --- review round 4: the address this computer goes out from -------------


def test_an_address_of_the_wrong_kind_is_passed_over_for_the_next_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """A proxy name that stands for an IPv6 and an IPv4 address, with an IPv4 address to go out from: the IPv6 one cannot be reached
    from it, and the next one must be tried instead of the whole connection failing (FK-02, review round 4)."""

    async def body() -> None:
        fake = FakeProxy("socks5")
        await fake.start()  # on 127.0.0.1 only
        real = socket.getaddrinfo

        def both_kinds(host: str, port: int, family: int = 0, kind: int = 0, protocol: int = 0, flags: int = 0) -> list[Place]:
            if host == "two-kinds.example":  # the IPv6 one first, which is the order that used to stop everything
                return [
                    (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", fake.port, 0, 0)),
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", fake.port)),
                ]
            return list(real(host, port, family, kind, protocol, flags))

        monkeypatch.setattr(socket, "getaddrinfo", both_kinds)
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="two-kinds.example", proxy_port=fake.port, proxy_looks_up_names=True, bind_address="127.0.0.1")
            assert await _through(fake, options) == GREETING
        finally:
            await fake.stop()

    run(body())


def test_a_proxy_no_address_of_ours_can_reach_says_that_and_not_something_else() -> None:
    """Where no address of the proxy can be reached from the address this computer is told to go out from, the sentence names that
    address, because that is what the person can change (FK-02)."""

    async def body() -> None:
        fake = FakeProxy("socks5")
        await fake.start()  # on 127.0.0.1, which 192.0.2.254 cannot go out to
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=True, bind_address="192.0.2.254")
            with pytest.raises(ConnectionFailed) as raised:
                await proxy.connected_socket(options, "server.example.com", 22, None)
            assert "192.0.2.254" in str(raised.value)
        finally:
            await fake.stop()

    run(body())


def test_a_proxy_that_wants_a_login_where_none_is_stored_says_to_fill_it_in() -> None:
    """Saying Chrono FTP has no way of logging in to a proxy is untrue — it has one — and leaves the person nowhere to go. Where a user
    name is stored and the proxy still refuses, the other sentence is right (OR-23, review round 18)."""

    async def body() -> None:
        fake = FakeProxy("socks5", wants_login=True)
        await fake.start()
        try:
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_looks_up_names=True)
            with pytest.raises(ConnectionFailed) as raised:
                await proxy.connected_socket(options, "server.example.com", 22, None)
            said = str(raised.value)
            assert "wants a user name and password" in said and "Proxy page" in said
            assert "Chrono FTP does not have" not in said
        finally:
            await fake.stop()

    run(body())


def test_a_proxy_that_refuses_the_login_way_it_was_offered_says_that_instead() -> None:
    async def body() -> None:
        fake = FakeProxy("socks5", wants_login=True, grant=False)
        await fake.start()
        try:
            # a user name is stored, so a login was offered: a refusal here is about the login, not about having no way to give one
            options = SshOptions(proxy_kind="socks5", proxy_host="127.0.0.1", proxy_port=fake.port, proxy_user="carrier", proxy_looks_up_names=True)
            with pytest.raises(ConnectionFailed) as raised:
                await proxy.connected_socket(options, "server.example.com", 22, "wrong")
            assert "refused the user name or the password" in str(raised.value)
        finally:
            await fake.stop()

    run(body())
