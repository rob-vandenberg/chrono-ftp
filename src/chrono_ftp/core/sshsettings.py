"""The SSH settings this computer already has, in `~/.ssh`: the servers in `config` and the host keys in `known_hosts`. Both files are
only ever read, never written and never changed (FJ-10): they belong to the person's own SSH setup. Both are input: a line that can't be
read fails only itself, and a file that can't be read gives nothing (OR-15). Reading them needs no screen (AGENTS.md 4.3)."""

import getpass
import re
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from pathlib import Path

from chrono_ftp.core.addresses import BAD_CHARACTER, EMPTY_PART, LEADING_DASH, NO_HOST, NO_NUMBER, TOO_LONG_NAME, control_in, named_character, server_name, shortened, unprintable_in
from chrono_ftp.core import platforms, sshoptions
from chrono_ftp.core.connection import DEFAULT_PORTS, FOLDER_SEPARATOR, HIGHEST_PORT, LOWEST_PORT, SFTP, Connection
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.language import _, N_, Later

# --- Version ------------------------------------------------------------
__version__ = "sshsettings.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Every text is kept in US English and looked up where it is shown, so a change of language reaches it at once (D-115)
# v0.0.60: Every text the person sees is marked for translation and comes in the chosen language (D-112)
# v0.0.54: A setting that names a file comes out in the form this computer writes a path in (FW-02)
# v0.0.53: The settings Chrono FTP could not follow before come over now that a connection carries SSH options: the way in through
#          another server, a proxy command, a certificate, compression, the timeout, IPv4 or IPv6, the address to go out from, the
#          order of the algorithms, when keys are made again, the agent and the server's own questions. What is still refused says so:
#          a key on a smart card, a way in through more than one server in a row, and a list of algorithms that only changes the list
#          the person's own SSH program already has (FJ-04, FK)
# v0.0.47: Review round 8: a name that is no server name says it in the person's words, short, with no keyword of the file in it (FJ-08)
# v0.0.47: Review round 7: a name after Host that is no server name says that, and no refusal promises a version (FJ-08, FJ-09)
# v0.0.47: Review round 6: a network address with the name of a network card after it is no short-hand; square brackets here say to
#          write the address without them; two percent signs stand for one and ~ alone is the person's own home folder; the three
#          refusals Chrono FTP can't mend are short and send nobody to a terminal (FJ-09, OR-25)
# v0.0.47: Review round 5: a setting above the first Host line counts for every server, as OpenSSH reads it; a key file of another
#          person's home folder and a short-hand of OpenSSH's own are said apart, and every refusal says what it means in the person's
#          own words, naming the character or the short-hand it found (FJ-08, FJ-09)
# v0.0.47: Review round 4: the file is read once for every server in it; a value that is not quoted and holds more than one word, and
#          one with a space or a control character in it, refuse their server; a network address needs no brackets here; every refusal
#          says its cause, shortens what it echoes back, stands once, and says what the person can do today (FJ-08, FJ-09)
# v0.0.47: Review round 2: everything after an unquoted # is a comment, as OpenSSH reads it, so a comment after a setting no longer
#          reaches its value and a comment after a Host line no longer makes servers of its words; the port is read through tokens_of
#          as every other value is; IdentityFile none means no key file (FJ-07, FJ-08)
# v0.0.47: Review round 1: a name with a slash in it becomes a name with a space, so an imported server is never a folder of the list
#          (FJ-08); a setting that holds ~, $HOME, %d, %u or %h is worked out, and a server whose setting still holds something that
#          can't be worked out is refused with that reason, as is one whose port is no port; ProxyJump none and the like mean the
#          thing is off and refuse nothing; the answer says apart whether there is no settings file, no server in it, or a file that
#          could not be read (FJ-09, FJ-14)
# v0.0.47: Initial: the servers of ~/.ssh/config, what of them can't come over yet and why, and where this computer's own host keys are
#          (FJ-08, FJ-09, FJ-10)

FOLDER_NAME: str = ".ssh"
CONFIG_NAME: str = "config"
KNOWN_HOSTS_NAME: str = "known_hosts"
HOST: str = "host"  # every keyword is compared in small letters: OpenSSH reads them without regard to case
MATCH: str = "match"
INCLUDE: str = "include"
HOST_NAME: str = "hostname"
PORT: str = "port"
USER: str = "user"
KEY_FILE: str = "identityfile"
PROXY_JUMP: str = "proxyjump"
PROXY_COMMAND: str = "proxycommand"
CERTIFICATE_FILE: str = "certificatefile"
COMPRESSION: str = "compression"
ADDRESS_FAMILY: str = "addressfamily"
BIND_ADDRESS: str = "bindaddress"
CONNECT_TIMEOUT: str = "connecttimeout"
CIPHERS: str = "ciphers"
KEY_EXCHANGE: str = "kexalgorithms"
MACS: str = "macs"
HOST_KEY_TYPES: str = "hostkeyalgorithms"
REKEY_LIMIT: str = "rekeylimit"
FORWARD_AGENT: str = "forwardagent"
IDENTITY_AGENT: str = "identityagent"
QUESTIONS: str = "kbdinteractiveauthentication"
ALGORITHM_KEYWORDS: tuple[str, ...] = (CIPHERS, KEY_EXCHANGE, MACS, HOST_KEY_TYPES)  # the four lists of algorithm names a connection may carry (FK-07)
READ_KEYWORDS: frozenset[str] = frozenset(
    {PORT, HOST_NAME, USER, KEY_FILE, PROXY_JUMP, PROXY_COMMAND, CERTIFICATE_FILE, COMPRESSION, ADDRESS_FAMILY, BIND_ADDRESS, CONNECT_TIMEOUT, REKEY_LIMIT, FORWARD_AGENT, IDENTITY_AGENT, QUESTIONS, *ALGORITHM_KEYWORDS}
)  # every keyword Chrono FTP takes over; the others of the file are not its own and are left alone (FJ-04)
MANY_WORDS_ALLOWED: frozenset[str] = frozenset({PROXY_COMMAND, REKEY_LIMIT})  # the two settings that are really more than one word
KEYWORD_WORDS: dict[str, str] = {  # for a setting whose value is one of a few words, in the person's own words
    COMPRESSION: N_("Whether it compresses"),
    FORWARD_AGENT: N_("Whether it passes your agent on"),
    QUESTIONS: N_("Whether it answers the server's own questions"),
    ADDRESS_FAMILY: N_("Whether it uses IPv4 or IPv6"),
}
CHANGING_MARKS: str = "+-^"  # a list of algorithms that starts with one of these only changes the list the person's SSH program has
YES: str = "yes"
NO: str = "no"
FAMILIES: dict[str, str] = {"any": sshoptions.ANY_ADDRESS, "inet": sshoptions.IPV4, "inet6": sshoptions.IPV6}
SIZE_STEPS: dict[str, int] = {"": 1, "k": 1024, "m": 1024 * 1024, "g": 1024 * 1024 * 1024}  # a rekey size in bytes, as OpenSSH counts it
TIME_STEPS: dict[str, int] = {"": 1, "s": 1, "m": 60, "h": 3600}  # a rekey time in seconds
A_MINUTE_OF_SECONDS: int = 60
A_MEGABYTE: int = 1024 * 1024
HELD_BACK: tuple[str, str] = ("\x01", "\x02")  # what %h and %p are held back as while the rest of a proxy command is worked out
WILDCARDS: str = "*?"
MOST_SERVERS: int = 500  # a file is input (OR-15): more servers than a person could ever have are left out
LONGEST_VALUE: int = 4096
BY_HAND: str = N_("You can make this connection by hand, with Name, Host, Port, User and Key file.")  # what a person can do about a refusal
THROUGH_SEVERAL: str = N_("Your settings reach this server through more than one server in a row, and Chrono FTP goes through one.")
JUMP_BEHIND_MORE: str = N_("Your settings reach this server through a server that is itself reached another way, and Chrono FTP goes through one, straight out.")
NOT_YES_OR_NO: Later = Later(lambda: _("{what} is {said}, and that setting is either yes or no. ") + _(BY_HAND))
NOT_A_FAMILY: Later = Later(lambda: _("Whether it uses IPv4 or IPv6 is {said}, and that setting is any, IPv4 or IPv6. ") + _(BY_HAND))
NOT_A_TIMEOUT: Later = Later(lambda: _("The timeout is {said}, and a timeout is a number of seconds from 1 to {most}. ").format(said="{said}", most=sshoptions.LONGEST_TIMEOUT) + _(BY_HAND))
NOT_A_REKEY: Later = Later(lambda: _("When the keys are made again is {said}, which is no amount of data and no length of time. ") + _(BY_HAND))
ANOTHER_AGENT: str = N_("Your settings take this server's keys from an agent of their own, and Chrono FTP asks the agent of your desktop.")
CHANGING_LIST: str = N_("{what} only changes the list your SSH program already has (it starts with {said}), and Chrono FTP has no such list of its own to change.")
ON_A_CARD: str = N_("Your settings take this server's key from a smart card, which Chrono FTP can't read.")
A_MARK: Later = Later(lambda: _("{what} holds {said}, which your SSH program fills in itself and Chrono FTP doesn't know. ") + _(BY_HAND))
ANOTHER_HOME: Later = Later(lambda: _("{what} starts in another person's home folder ({said}), which Chrono FTP can't work out. ") + _(BY_HAND))
NO_NAME: Later = Later(lambda: _("{what} is no server name ({said}): {why}. ") + _(BY_HAND))
ALIAS_NO_NAME: str = N_("Your settings call this server {said}, which is no server name: {why}.")
BRACKETS_HERE: str = N_("{what} stands between square brackets ({said}), which belong in an address and not here. Write it as {plain}.")
MORE_WORDS: Later = Later(lambda: _("{what} holds more than one word ({said}), so which of them is meant can't be told. ") + _(BY_HAND))
BAD_CHARACTERS: Later = Later(lambda: _("{what} holds {which}, which can't be in it. ") + _(BY_HAND))
BAD_IN_PATH: Later = Later(lambda: _("{what} holds {which}, which can't be in the name of a file or a folder. ") + _(BY_HAND))
TOO_LONG: Later = Later(lambda: _("{what} is far longer than any setting a person writes, so Chrono FTP left it unread. ") + _(BY_HAND))
UNREADABLE_SERVER: Later = Later(lambda: _("Chrono FTP could not read the settings of this server. ") + _(BY_HAND))
BAD_PORT: Later = Later(lambda: _("Its port is {said}, and a port is a number from {lowest} to {highest}. ").format(said="{said}", lowest=LOWEST_PORT, highest=HIGHEST_PORT) + _(BY_HAND))
SHORT_HAND: re.Pattern[str] = re.compile(r"%.|\$\{?[A-Za-z_][A-Za-z_0-9]*\}?")  # what a settings file writes for what it fills in itself
PERCENT_KEPT: str = "\x00"  # what two percent signs stand for while the others are worked out; it goes back to one percent at the end
OFF: str = "none"  # the value that says a setting is not in use, as OpenSSH reads it
JUMP_ADDRESS_START: str = "ssh://"  # the address form of a jump host, which OpenSSH takes: ssh://user@server:port
STANDS_AT_DEFAULT: frozenset[str] = frozenset({"default", OFF})  # the two words that leave a rekey setting to the SSH software
NO_FILE: str = "no file"  # there is no settings file at all
UNREADABLE: str = "unreadable"  # there is one, and it could not be read
READ: str = "read"  # it was read
IN_A_CASE: str = N_("Your settings change in certain cases only, and Chrono FTP can't tell when, so nothing from this file is taken over.")
FROM_ANOTHER_FILE: str = N_("Your settings pull in another file, which Chrono FTP doesn't read, so nothing from this file is taken over.")
WHAT: dict[str, str] = {  # in the person's own words
    HOST_NAME: N_("The server it reaches"),
    USER: N_("The user name"),
    KEY_FILE: N_("The key file"),
    PORT: N_("Its port"),
    PROXY_JUMP: N_("The server it goes through"),
    PROXY_COMMAND: N_("The proxy command"),
    CERTIFICATE_FILE: N_("The certificate file"),
    BIND_ADDRESS: N_("The address it goes out from"),
    CONNECT_TIMEOUT: N_("The timeout"),
    CIPHERS: N_("The list of ciphers"),
    KEY_EXCHANGE: N_("The list of key exchanges"),
    MACS: N_("The list of MACs"),
    HOST_KEY_TYPES: N_("The list of host key types"),
    REKEY_LIMIT: N_("When keys are made again"),
}
WHY: dict[str, str] = {  # why a name is no server name, in the person's own words, as core/addresses.py tells the causes apart
    NO_HOST: N_("it is empty"),
    BAD_CHARACTER: N_("a name holds letters, digits, dots, hyphens and underscores, and this holds {which}"),
    LEADING_DASH: N_("no server name starts with a hyphen"),
    EMPTY_PART: N_("a name has something between every two dots, and never ends with one"),
    TOO_LONG_NAME: N_("it is longer than a name can be"),
    NO_NUMBER: N_("it is no network address either"),
}
REFUSING: dict[str, str] = {  # a keyword that changes what a login does, in a way Chrono FTP can't follow (FJ-09)
    "pkcs11provider": ON_A_CARD,
}


@dataclass(frozen=True)
class FoundServer:
    """One server of the settings file: the connection it would become, and every reason it can't come over whole yet. With a reason it
    is never taken over half: it is offered unticked and says why (FJ-09)."""

    connection: Connection
    refusals: tuple[str, ...] = ()

    @property
    def can_come_over(self) -> bool:
        return not self.refusals


@dataclass(frozen=True)
class FoundSettings:
    """The answer of one reading: the servers found, and whether there was a settings file at all and whether it could be read, so the
    window can say each of the three in its own words (FJ-14)."""

    servers: tuple[FoundServer, ...] = ()
    state: str = READ
    path: Path | None = None


def ssh_folder() -> Path:
    """The person's own SSH folder. Nothing in it is ever written (FJ-10)."""
    return Path.home() / FOLDER_NAME


def config_path(folder: Path | None = None) -> Path:
    return (folder or ssh_folder()) / CONFIG_NAME


def known_hosts_path(folder: Path | None = None) -> Path:
    """The host keys this computer already trusts, read as they are: a server trusted from a terminal is not asked about again (FJ-10)."""
    return (folder or ssh_folder()) / KNOWN_HOSTS_NAME


def tokens_of(value: str) -> list[str]:
    """The words of one setting, as OpenSSH reads them: quotes hold a word together and a backslash keeps the next character."""
    found: list[str] = []
    word = ""
    started = False
    quote = ""
    position = 0
    while position < len(value):
        character = value[position]
        if character == "\\" and position + 1 < len(value):
            word += value[position + 1]
            started = True
            position += 2
            continue
        if not quote and character in " \t":
            if started:
                found.append(word)
            word, started = "", False
        elif not quote and character in "\"'":
            quote, started = character, True
        elif quote == character:
            quote = ""
        else:
            word += character
            started = True
        position += 1
    if started:
        found.append(word)
    return found


def without_comment(line: str) -> str:
    """The line without what a # starts, as OpenSSH reads it: a # inside quotes or after a backslash is part of the value."""
    quote = ""
    place = 0
    while place < len(line):
        character = line[place]
        if character == "\\":
            place += 2  # the character after a backslash is part of the value, whatever it is
            continue
        if not quote and character in "\"'":
            quote = character
        elif quote == character:
            quote = ""
        elif not quote and character == "#":
            return line[:place]
        place += 1
    return line


def directive_of(line: str) -> tuple[str, str] | None:
    """The keyword of one line in small letters and what stands after it; None for a comment, an empty line or a line without a value."""
    text = without_comment(line).strip()
    if not text:
        return None
    cut = len(text)
    for separator in (" ", "\t", "="):
        found = text.find(separator)
        if 0 <= found < cut:
            cut = found
    if cut == len(text):
        return None
    keyword, rest = text[:cut], text[cut:].lstrip(" \t")
    if rest.startswith("="):
        rest = rest[1:].lstrip(" \t")
    return (keyword.casefold(), rest) if keyword and rest else None


def _matches(patterns: list[str], name: str) -> bool:
    """Whether a Host line's patterns cover this server. A pattern with ! before it rules the server out, whatever else matches, as
    OpenSSH reads it."""
    hit = False
    for pattern in patterns:
        if pattern.startswith("!"):
            if fnmatchcase(name, pattern[1:]):
                return False
            continue
        if fnmatchcase(name, pattern):
            hit = True
    return hit


def worked_out(value: str, home: Path, user: str, alias: str, a_path: bool = False) -> str | None:
    """One setting with everything in it worked out: ~ and $HOME and %d are the home folder, %u the person's own name and %h the server
    the settings call by this name, as OpenSSH reads them. None where something is left that can't be worked out, so nothing is ever
    taken over half (FJ-09). A setting that names a file comes out in the form this computer writes a path in: the file holds forward
    slashes wherever it was written, and the home folder before them is this computer's own (FW-02)."""
    text = value.strip()
    if PERCENT_KEPT in text:
        return None  # no setting a person writes holds this character, and it is the mark two percent signs are kept as
    if text == "~" or text.startswith("~/"):
        text = str(home) + text[1:]  # the person's own home folder, with or without anything after it
    text = text.replace("%%", PERCENT_KEPT)  # two of them stand for one percent sign, as OpenSSH reads it: no short-hand at all
    for token, stands_for in (("${HOME}", str(home)), ("$HOME", str(home)), ("%d", str(home)), ("%u", user), ("%h", alias)):
        text = text.replace(token, stands_for)
    if "%" in text or "$" in text or text.startswith("~"):
        return None  # a short-hand of OpenSSH's own that Chrono FTP does not know: the server comes over as a whole or not at all
    done = text.replace(PERCENT_KEPT, "%")
    return platforms.native_path(done) if a_path else done


def _port(value: str) -> int | None:
    """The port a setting names; None when it is no port. Only ASCII digits are a port: a digit of another language looks like one to
    isdigit and is no number int can read, which would be a crash on a file (OR-15)."""
    typed = value.strip()
    if not typed.isascii() or not typed.isdigit():
        return None
    number = int(typed)
    return number if LOWEST_PORT <= number <= HIGHEST_PORT else None


@dataclass(frozen=True)
class Directive:
    """One line of the settings as it was read once: its keyword in small letters, its value as written, and its value in words."""

    keyword: str
    value: str
    words: tuple[str, ...]


def directives_in(text: str) -> list[Directive]:
    """Every line of the settings read once, for every server there is: reading the file again for each server made a big file take
    seconds, and a settings file is read while a person waits (G-2)."""
    found: list[Directive] = []
    for line in text.splitlines():
        directive = directive_of(line)
        if directive is not None:
            keyword, value = directive
            found.append(Directive(keyword, value, tuple(tokens_of(value))))
    return found


def _mark(value: str) -> bool | None:
    """A setting that is on or off, as OpenSSH writes it; None where it is neither word."""
    said = value.strip().casefold()
    return True if said == YES else False if said == NO else None


def _number(value: str) -> int | None:
    """A plain count, in ASCII digits only: a digit of another language is no number int can read (OR-15)."""
    typed = value.strip()
    return int(typed) if typed.isascii() and typed.isdigit() else None


def _rekey(value: str) -> tuple[int, int] | None:
    """When the keys are made again, as megabytes and minutes: OpenSSH writes a size and then a time, each with its own letter, and
    "default" or "none" for either of them left to the SSH software. None where it can't be read, which refuses the server (FJ-09)."""
    words = value.split()
    if not words or len(words) > 2:
        return None
    megabytes = sshoptions.NO_REKEY_SETTING
    if words[0].casefold() not in STANDS_AT_DEFAULT:
        counted = _amount(words[0], SIZE_STEPS)
        if counted is None:
            return None
        megabytes = min(sshoptions.MOST_REKEY_MEGABYTES, max(1, counted // A_MEGABYTE)) if counted else sshoptions.NO_REKEY_SETTING
    if len(words) == 1 or words[1].casefold() in STANDS_AT_DEFAULT:
        return (megabytes, sshoptions.NO_REKEY_SETTING)
    seconds = _amount(words[1], TIME_STEPS)
    if seconds is None:
        return None
    minutes = min(sshoptions.MOST_REKEY_MINUTES, max(1, seconds // A_MINUTE_OF_SECONDS)) if seconds else sshoptions.NO_REKEY_SETTING
    return (megabytes, minutes)


def _amount(word: str, steps: dict[str, int]) -> int | None:
    """One amount of a rekey setting, in the smallest unit it counts in: bytes for a size, seconds for a time. A letter at the end
    names the step; without one the number is already in that smallest unit, as OpenSSH reads it."""
    letter = word[-1:].casefold()
    digits, step = (word[:-1], steps[letter]) if letter in steps else (word, steps[""])
    count = _number(digits)
    return None if count is None else count * step


def _jump(value: str, home: Path, user: str, alias: str, directives: list[Directive] | None = None) -> tuple[str, int, str, str] | str:
    """The one server a connection goes through, as [user@]server[:port], and its key file; the reason it can't come over where it
    can't. More than one server in a row is refused, because Chrono FTP goes through one (FK-04).

    The name may be a name of the settings file's own, standing for a Host section with its own server, port, user and key file — that
    is how most people write a jump host. It is looked up there first, or the connection would go out to whatever a name like "bastion"
    happens to stand for on the network (review round 5)."""
    if "," in value:
        return _(THROUGH_SEVERAL)
    named = value.strip()
    if named.casefold().startswith(JUMP_ADDRESS_START):
        named = named[len(JUMP_ADDRESS_START):]  # ssh://bob@gate:2200 is a form OpenSSH takes; what follows it is read as the rest is
    person, _at, place = named.rpartition("@")
    if directives is not None and ":" not in place and _names_a_section(place, directives):
        found = _settings_for(place, directives, home, user, follow_a_jump=False)  # its own Host section says what it really is
        if found.refusals:
            return found.refusals[0]
        if _reached_another_way(found.connection.ssh):
            return _(JUMP_BEHIND_MORE)  # the jump host is itself reached another way, and Chrono FTP goes through one
        return (found.connection.host, found.connection.port, person or found.connection.user, found.connection.key_file)
    worked = worked_out(named, home, user, alias)  # named, so an address form has already had its ssh:// taken off (review round 13)
    if worked is None:
        return _cant_work_out(_(WHAT[PROXY_JUMP]), named)
    person, _at, place = worked.rpartition("@")
    if place.startswith("[") and "]" in place:  # an IPv6 address stands between brackets, and holds colons of its own
        host, _bracket, after = place[1:].partition("]")
        port_said = after[1:] if after.startswith(":") else ""
        if after and not after.startswith(":"):
            return _(NO_NAME).format(what=_(WHAT[PROXY_JUMP]), said=shortened(place), why=_(WHY[BAD_CHARACTER]).format(which=named_character(after)))
    else:
        host, _colon, port_said = place.rpartition(":")
        if not host:  # no colon at all: the whole of it is the server
            host, port_said = place, ""
    port = DEFAULT_PORTS[SFTP]
    if port_said:
        found = _port(port_said)
        if found is None:
            return _(BAD_PORT).format(said=shortened(port_said))
        port = found
    name, cause = server_name(host, False, bare_number=True)
    if cause:
        why = _(WHY[cause]).format(which=named_character(host)) if cause == BAD_CHARACTER else _(WHY[cause])
        return _(NO_NAME).format(what=_(WHAT[PROXY_JUMP]), said=shortened(host), why=why)
    if control_in(person):
        return _(BAD_CHARACTERS).format(what=_(WHAT[PROXY_JUMP]), which=named_character(person))
    return (name, port, person, "")


def _reached_another_way(options: SshOptions) -> bool:
    """Whether this server of the file is itself reached through something other than a straight connection from this computer: another
    server, a proxy, an address to go out from, one kind of address only, or a certificate of its own. Chrono FTP goes through one jump
    host, reached straight out, so such a jump host is refused rather than dialled directly — nothing may leave this computer outside
    the way the person's own settings say (FK-04, OR-19, review round 6)."""
    return bool(
        options.jump_host
        or options.proxy_kind != sshoptions.NO_PROXY
        or options.bind_address
        or options.addresses != sshoptions.ANY_ADDRESS
        or options.certificate_file
    )


def _names_a_section(name: str, directives: list[Directive]) -> bool:
    """Whether the settings file has a Host section of exactly this name. A pattern with * or ? in it is no server of its own, as
    OpenSSH reads it, so it is no jump host either (FJ-08)."""
    if not name or any(character in name for character in WILDCARDS):
        return False
    return any(directive.keyword == HOST and name in directive.words for directive in directives)


def _proxy_command(value: str, home: Path, user: str, alias: str) -> str | None:
    """A proxy command of the person's own, kept as they wrote it apart from the home folder: %h and %p are exactly what Chrono FTP
    fills in itself, so they stay. None where something else in it can't be worked out (FK-03)."""
    text = value.strip()
    if text.casefold() == OFF:
        return ""
    if any(mark in text for mark in HELD_BACK):
        return None  # no command a person writes holds these, and they are the marks %h and %p are held back as
    kept = text.replace("%h", HELD_BACK[0]).replace("%p", HELD_BACK[1])  # held back, so worked_out does not call them short-hand
    worked = worked_out(kept, home, user, alias)
    if worked is None:
        return None
    return worked.replace(HELD_BACK[0], "%h").replace(HELD_BACK[1], "%p")


def _settings_for(alias: str, directives: list[Directive], home: Path, user: str, follow_a_jump: bool = True) -> FoundServer:
    """What the file says about this one server: the first value of each keyword wins, as OpenSSH reads it, and only the Host sections
    that cover this server are read. The name of the connection holds no slash, so an imported server is never a folder of the list
    (FJ-08). The server it reaches is worked out first, because %u and %d of the other settings may stand beside %h, which is that
    server, as OpenSSH reads it. Nothing is ever taken over half: a setting that can't be read refuses the whole server (FJ-09)."""
    said: dict[str, str] = {}  # the first value of each keyword that counts for this server, as the file writes it
    refusals: list[str] = []
    used: set[str] = set()
    inside = True  # what stands above the first Host line counts for every server, as OpenSSH reads it (FJ-08)
    for directive in directives:
        keyword, value, words = directive.keyword, directive.value, directive.words
        if keyword == HOST:
            inside = _matches(list(words), alias)
            continue
        if keyword == MATCH:
            inside = False
            continue
        if not inside or keyword in used:
            continue
        if keyword in REFUSING:
            used.add(keyword)
            if words and words[0].casefold() != OFF:
                refusals.append(REFUSING[keyword])  # "none" says this setting is not in use: then there is nothing in the way
            continue
        if keyword not in READ_KEYWORDS:
            continue
        used.add(keyword)
        if len(value) > LONGEST_VALUE:  # input (OR-15): too long to read, so this server comes over whole or not at all
            refusals.append(_(TOO_LONG).format(what=_(WHAT[keyword])))
        elif len(words) > 1 and keyword not in MANY_WORDS_ALLOWED:  # "HostName my server": which word is meant can't be told, so nothing of this server comes over
            refusals.append(_(MORE_WORDS).format(what=_(WHAT[keyword]), said=shortened(value.strip())))
        elif words:
            said[keyword] = value.strip() if keyword in MANY_WORDS_ALLOWED else words[0]
    host, host_refusal = _host_of(alias, said.get(HOST_NAME), home, user)
    connection = Connection(name=alias.replace(FOLDER_SEPARATOR, " "), host=host, port=DEFAULT_PORTS[SFTP], protocol=SFTP)
    refusals.extend(host_refusal)
    if PORT in said:
        port = _port(said[PORT])
        if port is None:
            refusals.append(_(BAD_PORT).format(said=shortened(said[PORT])))
        else:
            connection = replace(connection, port=port)
    for keyword in (USER, KEY_FILE):
        if keyword not in said or (keyword == KEY_FILE and said[keyword].casefold() == OFF):
            continue  # "none" says there is no key file, as OpenSSH reads it: never a key file of that name
        found = worked_out(said[keyword], home, user, host, a_path=keyword == KEY_FILE)  # %h is the server the connection really uses
        if found is None:
            refusals.append(_cant_work_out(_(WHAT[keyword]), said[keyword], keyword == KEY_FILE))
        elif control_in(found) if keyword == USER else unprintable_in(found):  # it would reach the login as it stands (OR-15, OR-19)
            sentence = _(BAD_CHARACTERS) if keyword == USER else _(BAD_IN_PATH)
            refusals.append(sentence.format(what=_(WHAT[keyword]), which=named_character(found, keyword != USER)))
        elif keyword == USER:
            connection = replace(connection, user=found)
        else:
            connection = replace(connection, key_file=found)
    options, more = _ssh_options_of(said, home, user, connection.host, directives if follow_a_jump else None)
    refusals.extend(more)
    connection = replace(connection, ssh=options)
    return FoundServer(connection, tuple(dict.fromkeys(refusals)))  # one line per cause, however often the file says it


def _ssh_options_of(said: dict[str, str], home: Path, user: str, host: str, directives: list[Directive] | None = None) -> tuple[SshOptions, list[str]]:
    """The SSH options of one server of the file, and every reason it can't come over whole. What the file does not say stays at the
    standard, which is how Chrono FTP logs in without these options at all (FJ-04, FK)."""
    options = SshOptions()
    refusals: list[str] = []
    if PROXY_JUMP in said and said[PROXY_JUMP].casefold() != OFF:
        found = _jump(said[PROXY_JUMP], home, user, host, directives)
        if isinstance(found, str):
            refusals.append(found)
        elif len(found[0]) > sshoptions.LONGEST_NAME or len(found[2]) > sshoptions.LONGEST_NAME or len(found[3]) > sshoptions.LONGEST_PATH:
            refusals.append(_(TOO_LONG).format(what=_(WHAT[PROXY_JUMP])))
        else:
            options = replace(options, jump_host=found[0], jump_port=found[1], jump_user=found[2], jump_key_file=found[3])
    if PROXY_COMMAND in said:
        command = _proxy_command(said[PROXY_COMMAND], home, user, host)
        if command is None:
            refusals.append(_cant_work_out(_(WHAT[PROXY_COMMAND]), said[PROXY_COMMAND], True))  # a command holds spaces, as a path may
        elif len(command) > sshoptions.LONGEST_COMMAND:
            refusals.append(_(TOO_LONG).format(what=_(WHAT[PROXY_COMMAND])))
        elif command and unprintable_in(command):
            refusals.append(_(BAD_IN_PATH).format(what=_(WHAT[PROXY_COMMAND]), which=named_character(command, True)))
        elif command:
            options = replace(options, proxy_kind=sshoptions.PROXY_COMMAND, proxy_command=command)
    if CERTIFICATE_FILE in said and said[CERTIFICATE_FILE].casefold() != OFF:
        path = worked_out(said[CERTIFICATE_FILE], home, user, host, a_path=True)
        if path is None:
            refusals.append(_cant_work_out(_(WHAT[CERTIFICATE_FILE]), said[CERTIFICATE_FILE], True))
        elif len(path) > sshoptions.LONGEST_PATH:
            refusals.append(_(TOO_LONG).format(what=_(WHAT[CERTIFICATE_FILE])))
        elif unprintable_in(path):
            refusals.append(_(BAD_IN_PATH).format(what=_(WHAT[CERTIFICATE_FILE]), which=named_character(path, True)))
        else:
            options = replace(options, certificate_file=path)
    marks: dict[str, bool] = {}
    for keyword in (COMPRESSION, FORWARD_AGENT, QUESTIONS):
        if keyword not in said:
            continue
        on = _mark(said[keyword])
        if on is None:
            refusals.append(_(NOT_YES_OR_NO).format(what=_(KEYWORD_WORDS[keyword]), said=shortened(said[keyword].strip())))
        else:
            marks[keyword] = on
    options = replace(
        options,
        compression=marks.get(COMPRESSION, options.compression),
        forward_agent=marks.get(FORWARD_AGENT, options.forward_agent),
        keyboard_interactive=marks.get(QUESTIONS, options.keyboard_interactive),
    )
    if IDENTITY_AGENT in said:
        if said[IDENTITY_AGENT].casefold() == OFF:
            options = replace(options, use_agent=False)  # "none" says this login uses no agent
        else:
            refusals.append(_(ANOTHER_AGENT))  # it names an agent of its own, and Chrono FTP asks the one of the desktop
    if ADDRESS_FAMILY in said:
        family = FAMILIES.get(said[ADDRESS_FAMILY].strip().casefold())
        if family is None:
            refusals.append(_(NOT_A_FAMILY).format(said=shortened(said[ADDRESS_FAMILY].strip())))
        else:
            options = replace(options, addresses=family)
    if BIND_ADDRESS in said:
        name, cause = server_name(said[BIND_ADDRESS].strip(), False, bare_number=True)
        if cause:
            why = _(WHY[cause]).format(which=named_character(said[BIND_ADDRESS].strip())) if cause == BAD_CHARACTER else _(WHY[cause])
            refusals.append(_(NO_NAME).format(what=_(WHAT[BIND_ADDRESS]), said=shortened(said[BIND_ADDRESS].strip()), why=why))
        elif len(name) > sshoptions.LONGEST_NAME:
            refusals.append(_(TOO_LONG).format(what=_(WHAT[BIND_ADDRESS])))
        else:
            options = replace(options, bind_address=name)
    if CONNECT_TIMEOUT in said:
        seconds = _number(said[CONNECT_TIMEOUT])
        if seconds is None or not 1 <= seconds <= sshoptions.LONGEST_TIMEOUT:
            refusals.append(_(NOT_A_TIMEOUT).format(said=shortened(said[CONNECT_TIMEOUT])))
        else:
            options = replace(options, timeout_seconds=seconds)
    if REKEY_LIMIT in said:
        when = _rekey(said[REKEY_LIMIT])
        if when is None:
            refusals.append(_(NOT_A_REKEY).format(said=shortened(said[REKEY_LIMIT])))
        else:
            options = replace(options, rekey_megabytes=when[0], rekey_minutes=when[1])
    lists: dict[str, str] = {}
    for keyword in ALGORITHM_KEYWORDS:
        if keyword not in said:
            continue
        listed = said[keyword].strip()
        if listed[:1] in CHANGING_MARKS:
            refusals.append(_(CHANGING_LIST).format(what=_(WHAT[keyword]), said=listed[:1]))
        elif len(listed) > sshoptions.LONGEST_LIST:
            refusals.append(_(TOO_LONG).format(what=_(WHAT[keyword])))
        elif control_in(listed):
            refusals.append(_(BAD_CHARACTERS).format(what=_(WHAT[keyword]), which=named_character(listed)))
        else:
            lists[keyword] = listed
    options = replace(
        options,
        ciphers=lists.get(CIPHERS, options.ciphers),
        key_exchange=lists.get(KEY_EXCHANGE, options.key_exchange),
        macs=lists.get(MACS, options.macs),
        host_key_types=lists.get(HOST_KEY_TYPES, options.host_key_types),
    )
    return options, refusals


def _cant_work_out(what: str, value: str, in_a_path: bool = False) -> str:
    """Why a setting can't be worked out, in the person's own words: a character that can be in no name or path, a path in another
    person's home folder, or a short-hand the person's SSH program fills in itself, named as the file writes it (FJ-09)."""
    if control_in(value) if not in_a_path else unprintable_in(value):
        sentence = _(BAD_IN_PATH) if in_a_path else _(BAD_CHARACTERS)
        return sentence.format(what=what, which=named_character(value, in_a_path))
    if value.startswith("~") and value != "~" and not value.startswith("~/"):
        return _(ANOTHER_HOME).format(what=what, said=shortened(value.partition("/")[0]))
    found = SHORT_HAND.search(value)
    return _(A_MARK).format(what=what, said=shortened(found.group() if found is not None else value))


def _host_of(alias: str, named: str | None, home: Path, user: str) -> tuple[str, tuple[str, ...]]:
    """The server this one reaches, and the reasons it can't come over: the name after Host unless HostName says another, every token
    worked out, and the name itself checked exactly as a pasted address is checked, so one rule says what a server name is (FJ-09)."""
    if named is not None and server_name(named.strip(), False, bare_number=True)[1] == "":
        return named.strip(), ()  # a network address, scope and all: nothing in it is a short-hand (FJ-09)
    if named is not None and named.strip().startswith("[") and named.strip().endswith("]"):
        return named.strip(), (_(BRACKETS_HERE).format(what=_(WHAT[HOST_NAME]), said=shortened(named.strip()), plain=shortened(named.strip()[1:-1])),)
    typed = alias if named is None else worked_out(named, home, user, alias)  # in HostName itself, %h is the name after Host
    if typed is None:
        return alias, (_cant_work_out(_(WHAT[HOST_NAME]), named or ""),)
    host, cause = server_name(typed, False, bare_number=True)  # as the settings write one: a network address needs no brackets there
    if not cause:
        return host, ()
    why = _(WHY[cause]).format(which=named_character(typed)) if cause == BAD_CHARACTER else _(WHY[cause])
    if named is None:  # the person wrote no server at all: the bad word is the name after Host (FJ-08)
        return typed, (_(ALIAS_NO_NAME).format(said=shortened(typed), why=why),)
    return typed, (_(NO_NAME).format(what=_(WHAT[HOST_NAME]), said=shortened(typed), why=why),)


def servers_in(text: str, home: Path | None = None, user: str = "") -> tuple[FoundServer, ...]:
    """Every server the settings say something about, in the order the file names them. A name with * or ? in it is no server of its
    own: it is a rule for the others, as OpenSSH reads it. A Match section or an Include line makes every server say that nothing is
    taken over, because what they change can't be judged yet (FJ-09)."""
    directives = directives_in(text)  # the file is read once, for every server in it (G-2)
    whole: list[str] = []
    found: list[str] = []
    for directive in directives:
        if directive.keyword == INCLUDE:
            whole.append(_(FROM_ANOTHER_FILE))
        elif directive.keyword == MATCH:
            whole.append(_(IN_A_CASE))
        elif directive.keyword == HOST:
            for pattern in directive.words:
                if pattern and not pattern.startswith("!") and not any(sign in pattern for sign in WILDCARDS) and pattern not in found:
                    found.append(pattern)
    everywhere = tuple(dict.fromkeys(whole))
    home = home or Path.home()
    whoever = user or getpass.getuser()
    servers = [_one_server(name, directives, home, whoever) for name in found[:MOST_SERVERS]]
    return tuple(replace(server, refusals=everywhere + server.refusals) for server in servers)


def _one_server(alias: str, directives: list[Directive], home: Path, user: str) -> FoundServer:
    """One server, and a server whose settings can't be read at all refuses only itself: a settings file is input, and one odd line in
    it may never cost the person every other server of the file (OR-15)."""
    try:
        return _settings_for(alias, directives, home, user)
    except Exception:  # noqa: BLE001 - whatever one server's settings do, the others are still read
        return FoundServer(Connection(name=alias.replace(FOLDER_SEPARATOR, " "), host=alias, port=DEFAULT_PORTS[SFTP], protocol=SFTP), (_(UNREADABLE_SERVER),))


def read_settings(folder: Path | None = None) -> FoundSettings:
    """The servers of the settings file, and which of the three it was: no settings file at all, one that could not be read, or one that
    was read (FJ-14). The file is only ever read, never written (FJ-10)."""
    path = config_path(folder)
    try:
        text = path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return FoundSettings((), NO_FILE if not path.exists() else UNREADABLE, path)
    return FoundSettings(servers_in(text, (folder or ssh_folder()).parent), READ, path)
