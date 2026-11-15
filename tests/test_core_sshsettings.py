"""The SSH settings of this computer, read from a folder of the test and never from the person's own ~/.ssh (FJ-08 to FJ-10). The files
are input: a line that can't be read fails only itself (OR-15). Nothing is ever written into them."""

import time
from pathlib import Path

import pytest

from chrono_ftp.core import sshsettings
from chrono_ftp.core import platforms
from chrono_ftp.core.sshoptions import SshOptions
from chrono_ftp.core.sshsettings import FoundServer
from chrono_ftp.core.sshsettings import FROM_ANOTHER_FILE, IN_A_CASE, NO_FILE, READ, UNREADABLE, config_path, directive_of, known_hosts_path, read_settings, servers_in, ssh_folder, tokens_of, without_comment, worked_out

# --- Version ------------------------------------------------------------
__version__ = "test_core_sshsettings.py 0.0.54"

# --- Version history ----------------------------------------------------
# v0.0.54: Only the settings that name a file come out in this computer's path form (FW-02)
# v0.0.53: The settings the import now takes over, and the three it still refuses; a named agent and anything longer than the
#          connection file takes refuse their server (FJ-04, FK)
# v0.0.47: Initial: the servers found, what they take over, what they refuse, and that the settings are only read (FJ-08 to FJ-10)

SERVERS_MEASURED: int = 500  # a settings file far bigger than a person's own, read while they wait
COMMENTS_MEASURED: int = 20000
SECONDS_ALLOWED: float = 1.0  # it took 2.1 s before the file was read once; it takes about 0.14 s now
SETTINGS: str = """
# the servers of this computer
Host shop
    HostName shop.example.com
    User anna
    Port 2222
    IdentityFile ~/.ssh/id_shop

Host mail backup
    HostName mail.example.com

Host *
    User fallback
    ServerAliveInterval 30
"""


def servers_of(folder: Path) -> tuple[FoundServer, ...]:
    """The servers of the settings in this folder, with a user name of the test's own, so no test depends on who runs it."""
    return read_settings(folder).servers


def folder_with(tmp_path: Path, text: str, name: str = "config") -> Path:
    folder = tmp_path / ".ssh"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return folder


def test_every_server_of_the_settings_is_found_in_the_order_of_the_file(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, SETTINGS))
    assert [server.connection.name for server in found] == ["shop", "mail", "backup"]


def test_the_name_host_port_user_and_key_file_come_over(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, SETTINGS))
    shop = found[0].connection
    assert (shop.name, shop.host, shop.port, shop.user) == ("shop", "shop.example.com", 2222, "anna")
    assert shop.key_file == str(tmp_path / ".ssh" / "id_shop")  # ~ is the home folder, as it is in a terminal
    assert found[0].can_come_over


def test_a_server_without_settings_of_its_own_reaches_the_name_it_is_called_by(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host plain\n"))
    assert (found[0].connection.host, found[0].connection.port) == ("plain", 22)


def test_a_rule_for_every_server_fills_in_what_a_server_does_not_say_itself(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, SETTINGS))
    names = {server.connection.name: server.connection for server in found}
    assert names["mail"].user == "fallback"  # Host * says so, and mail says nothing itself
    assert names["shop"].user == "anna"  # what the server says itself wins, as OpenSSH reads it


def test_a_name_with_a_star_or_a_question_mark_is_no_server_of_its_own(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host *\n  User anna\nHost web?\n  User bob\nHost real\n"))
    assert [server.connection.name for server in found] == ["real"]


def test_a_server_that_a_rule_rules_out_keeps_its_own_settings(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\nHost * !shop\n  User anna\n"))
    assert found[0].connection.user == ""


def test_a_server_reached_through_another_one_comes_over_with_that_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host inside\n  HostName inside.example.com\n  ProxyJump anna@jump.example.com:2222\n"))
    assert found[0].can_come_over
    assert found[0].connection.ssh.jump_host == "jump.example.com" and found[0].connection.ssh.jump_port == 2222
    assert found[0].connection.ssh.jump_user == "anna"


def test_a_server_reached_through_more_than_one_server_in_a_row_is_not_ticked_and_says_why(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host inside\n  HostName inside.example.com\n  ProxyJump one.example.com,two.example.com\n"))
    assert not found[0].can_come_over
    assert found[0].refusals[0] == "Your settings reach this server through more than one server in a row, and Chrono FTP goes through one."


def test_a_certificate_comes_over_and_a_key_on_a_card_is_still_not_ticked(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host one\n  CertificateFile ~/.ssh/id-cert.pub\nHost two\n  PKCS11Provider /usr/lib/x.so\n"))
    assert [server.can_come_over for server in found] == [True, False]
    assert found[0].connection.ssh.certificate_file == str(tmp_path / ".ssh" / "id-cert.pub")
    assert "card" in found[1].refusals[0]


def test_settings_that_change_in_a_certain_case_take_over_nothing(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  HostName shop.example.com\nMatch host shop\n  User anna\n"))
    assert not found[0].can_come_over and found[0].refusals[0] == IN_A_CASE
    assert found[0].connection.user == ""  # what stands in the Match section is never taken over half


def test_settings_that_read_another_file_take_over_nothing(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Include config.d/*\nHost shop\n  HostName shop.example.com\n"))
    assert not found[0].can_come_over and found[0].refusals[0] == FROM_ANOTHER_FILE


def test_a_bad_line_that_is_no_setting_of_ours_fails_only_itself(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  Thisisnothing\n  = \n  User anna\n"))
    assert found[0].can_come_over and found[0].connection.user == "anna"  # the bad line fails only itself (OR-15)


def test_no_settings_file_a_file_that_cannot_be_read_and_one_that_was_read_are_said_apart(tmp_path: Path) -> None:
    missing = read_settings(tmp_path / "nothing")
    assert missing.servers == () and missing.state == NO_FILE and missing.path is not None
    folder = folder_with(tmp_path, "Host shop\n")
    assert read_settings(folder).state == READ
    config_path(folder).unlink()
    config_path(folder).mkdir()  # a folder where the file should be: it is there and can't be read
    unreadable = read_settings(folder)
    assert unreadable.servers == () and unreadable.state == UNREADABLE and unreadable.path == config_path(folder)


def test_settings_that_are_no_text_at_all_fail_only_themselves(tmp_path: Path) -> None:
    folder = tmp_path / ".ssh"
    folder.mkdir()
    (folder / "config").write_bytes(b"Host shop\n  HostName \xff\xfe.example.com\n")
    found = servers_of(folder)
    assert [server.connection.name for server in found] == ["shop"]


def test_a_setting_written_with_an_equals_sign_or_in_quotes_is_read(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, 'Host shop\n  Port=2222\n  IdentityFile "my key"\n'))
    assert found[0].connection.port == 2222 and found[0].connection.key_file == "my key"


def test_the_words_of_one_setting_are_read_as_openssh_reads_them() -> None:
    assert tokens_of('one "two three" four') == ["one", "two three", "four"]
    assert tokens_of("a\\ b c") == ["a b", "c"]
    assert tokens_of("   ") == []


def test_a_comment_or_an_empty_line_says_nothing() -> None:
    assert directive_of("# Host shop") is None
    assert directive_of("") is None
    assert directive_of("   ") is None
    assert directive_of("Host") is None  # a keyword without a value
    assert directive_of("  Host   shop  ") == ("host", "shop")


def test_nothing_is_ever_written_into_the_ssh_settings(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, SETTINGS)
    (folder / "known_hosts").write_text("shop.example.com ssh-ed25519 AAAA\n", encoding="utf-8")
    before = {path.name: path.read_bytes() for path in sorted(folder.iterdir())}
    servers_of(folder)
    known_hosts_path(folder)
    after = {path.name: path.read_bytes() for path in sorted(folder.iterdir())}
    assert after == before


def test_the_settings_of_this_computer_sit_in_the_home_folder() -> None:
    assert ssh_folder() == Path.home() / ".ssh"
    assert config_path() == Path.home() / ".ssh" / "config"
    assert known_hosts_path() == Path.home() / ".ssh" / "known_hosts"


def test_servers_are_read_from_text_without_any_file() -> None:
    found = servers_in("Host shop\n  HostName shop.example.com\n", Path("/home/someone"))
    assert [server.connection.host for server in found] == ["shop.example.com"]


# --- review round 1 (FJ-08, FJ-09, FJ-14) -----------------------------------------------


def test_a_name_with_a_slash_becomes_a_name_with_a_space(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host work/mail\n  HostName mail.example.com\n"))
    assert [server.connection.name for server in found] == ["work mail"]  # never a folder of the list (FJ-01, FJ-08)
    assert found[0].can_come_over


def test_what_a_setting_writes_as_a_token_is_worked_out(tmp_path: Path) -> None:
    folder = folder_with(tmp_path, "Host shop\n  HostName %h.example.com\n  IdentityFile %d/.ssh/id_shop\n")
    found = servers_of(folder)
    assert found[0].can_come_over
    assert found[0].connection.host == "shop.example.com"
    assert found[0].connection.key_file == str(tmp_path / ".ssh" / "id_shop")


def test_the_home_folder_is_worked_out_however_a_setting_writes_it(tmp_path: Path) -> None:
    home = tmp_path
    for writes_it in ("~/x", "${HOME}/x", "$HOME/x", "%d/x"):  # a setting that names a file comes out in this computer's form (D-107)
        assert worked_out(writes_it, home, "anna", "shop", a_path=True) == str(home / "x")
    assert worked_out("/srv/%u/key", home, "anna", "shop", a_path=True) == platforms.native_path("/srv/anna/key")


def test_a_setting_with_something_that_cannot_be_worked_out_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  HostName %x.example.com\n"))
    assert not found[0].can_come_over
    assert "your SSH program fills in itself" in found[0].refusals[0] and "The server it reaches" in found[0].refusals[0]
    assert found[0].connection.host == "shop"  # nothing of it is taken over half
    assert worked_out("~anna/x", tmp_path, "anna", "shop") is None
    assert worked_out("%%d", tmp_path, "anna", "shop") == "%d"  # two percent signs stand for one, as OpenSSH reads them
    assert worked_out("%z", tmp_path, "anna", "shop") is None


def test_a_proxy_that_is_switched_off_refuses_nothing(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host one\n  ProxyJump none\nHost two\n  ProxyCommand None\n"))
    assert [server.can_come_over for server in found] == [True, True]
    assert all(server.refusals == () for server in found)


def test_a_port_that_is_no_port_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host one\n  Port 0\nHost two\n  Port 99999\nHost three\n  Port seventy\n"))
    assert [server.can_come_over for server in found] == [False, False, False]
    assert "1 to 65535" in found[0].refusals[0] and "Its port is 0" in found[0].refusals[0]
    assert [server.connection.port for server in found] == [22, 22, 22]  # unticked, so nothing of them comes over


# --- review round 2 (FJ-07, FJ-08) ------------------------------------------------------


def test_a_comment_after_a_setting_is_no_part_of_it(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop # my shop\n  Port 22 # the usual one\n  HostName h.com # c\n  User anna # me\n"))
    assert [server.connection.name for server in found] == ["shop"]  # the words of the comment are no servers of their own
    assert found[0].can_come_over
    assert (found[0].connection.port, found[0].connection.host, found[0].connection.user) == (22, "h.com", "anna")


def test_a_hash_inside_quotes_belongs_to_the_value(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, 'Host shop\n  IdentityFile "/home/anna/my#key"\n'))
    assert found[0].connection.key_file == platforms.native_path("/home/anna/my#key")
    assert without_comment('IdentityFile "my#key" # c') == 'IdentityFile "my#key" '


def test_no_key_file_means_no_key_file_and_never_one_called_none(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  IdentityFile none\n"))
    assert found[0].can_come_over and found[0].connection.key_file == ""


# --- review round 3 (FJ-01, FJ-08, FJ-09) ----------------------------------------------


def test_a_port_that_only_looks_like_a_number_refuses_its_server_and_nothing_else(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  HostName shop.example.com\nHost odd\n  Port ²\n"))
    assert [server.connection.name for server in found] == ["shop", "odd"]  # the whole file is still read (OR-15)
    assert found[0].can_come_over and found[0].connection.host == "shop.example.com"
    assert not found[1].can_come_over and "1 to 65535" in found[1].refusals[0]


def test_the_settings_of_one_server_that_cannot_be_read_cost_no_other_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refusing(alias: str, directives: list[sshsettings.Directive], home: Path, user: str) -> FoundServer:
        if alias == "odd":
            raise ValueError("whatever one server's settings do")
        return real(alias, directives, home, user)

    real = sshsettings._settings_for
    monkeypatch.setattr(sshsettings, "_settings_for", refusing)
    found = servers_of(folder_with(tmp_path, "Host shop\n  HostName shop.example.com\nHost odd\n"))
    assert [server.connection.name for server in found] == ["shop", "odd"]
    assert found[0].can_come_over
    assert not found[1].can_come_over and "could not read the settings" in found[1].refusals[0]


def test_the_server_a_setting_names_is_the_one_the_tokens_stand_for(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  HostName real.example.com\n  IdentityFile ~/.ssh/%h\n  User %h-admin\n"))
    assert found[0].can_come_over
    assert found[0].connection.key_file == str(tmp_path / ".ssh" / "real.example.com")  # %h is the server it really uses
    assert found[0].connection.user == "real.example.com-admin"


def test_a_setting_longer_than_any_setting_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host big\n  HostName " + "a" * 5000 + "\n"))
    assert not found[0].can_come_over and "far longer" in found[0].refusals[0]
    assert found[0].connection.host == "big"  # never offered as fine with the name after Host as its server


def test_a_server_name_that_is_no_server_name_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host one\n  HostName -oProxyCommand=x\nHost -weird\nHost ok\n  HostName shop.example.com\n"))
    assert [server.can_come_over for server in found] == [False, False, True]
    assert "no server name" in found[0].refusals[0] and "-oProxyCommand=x" in found[0].refusals[0]
    assert "no server name" in found[1].refusals[0]


def test_a_backslash_keeps_the_hash_that_follows_it(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host shop\n  IdentityFile /home/anna/a\\#b\n"))
    assert found[0].connection.key_file == platforms.native_path("/home/anna/a#b")
    assert without_comment("IdentityFile /a\\#b # c") == "IdentityFile /a\\#b "


def test_every_refusal_is_said_in_words_a_person_uses(tmp_path: Path) -> None:
    text = "Host one\n  ProxyJump a.example.com,b.example.com\nHost two\n  Ciphers +aes128-ctr\nHost three\n  PKCS11Provider /a\nHost four\n  IdentityFile ~/.ssh/%r\nMatch host *\n  User x\n"
    said = " ".join(refusal for server in servers_of(folder_with(tmp_path, text)) for refusal in server.refusals)
    for keyword in ("ProxyJump", "Ciphers", "PKCS11Provider", "IdentityFile", "Include", "Match"):
        assert keyword not in said, keyword
    assert "more than one server in a row" in said and "list of ciphers" in said and "smart card" in said and "key file" in said
    assert "by hand" in said  # every refusal says what the person can do


# --- review round 4 (FJ-08, FJ-09) ------------------------------------------------------


def test_a_value_of_more_words_that_is_not_quoted_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, 'Host a\n  HostName my server\nHost b\n  User bob x\nHost c\n  IdentityFile "my key"\n'))
    assert [server.can_come_over for server in found] == [False, False, True]
    assert "more than one word" in found[0].refusals[0] and "my server" in found[0].refusals[0]
    assert found[0].connection.host == "a"  # never the first word of it
    assert "more than one word" in found[1].refusals[0] and found[1].connection.user == ""
    assert found[2].connection.key_file == "my key"  # what is quoted is one value, spaces and all


def test_a_network_address_needs_no_brackets_in_the_settings(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host v\n  HostName 2001:db8::1\nHost w\n  HostName ::1\nHost s\n  HostName fe80::1%eth0\n"))
    assert [server.can_come_over for server in found] == [True, True, True]
    assert [server.connection.host for server in found] == ["2001:db8::1", "::1", "fe80::1%eth0"]  # the name of a network card is no mark


def test_a_network_address_between_brackets_in_the_settings_says_to_drop_them(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host b\n  HostName [::1]\n"))
    assert not found[0].can_come_over
    assert found[0].refusals[0] == "The server it reaches stands between square brackets ([::1]), which belong in an address and not here. Write it as ::1."


def test_a_value_with_a_control_character_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host n\n  User a\x00b\nHost k\n  IdentityFile \x00x\n"))
    assert [server.can_come_over for server in found] == [False, False]
    assert found[0].connection.user == "" and found[1].connection.key_file == ""
    assert "an invisible character (number 0), which can't be in it" in found[0].refusals[0]
    assert "an invisible character (number 0), which can't be in the name of a file" in found[1].refusals[0]


def test_the_same_refusal_stands_once(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host j\n  Ciphers +a\n  MACs ^b\n  KexAlgorithms -c\n  HostKeyAlgorithms +d\n"))
    said = found[0].refusals
    assert len(said) == 4 and len(set(said)) == 4  # four lists, four causes, each named once
    found = servers_of(folder_with(tmp_path, "Host k\n  PKCS11Provider /a\n  PKCS11Provider /b\n"))
    assert len(found[0].refusals) == 1  # one line per cause, however often the file says it


def test_the_refusal_of_a_bad_server_name_says_the_cause_and_keeps_what_it_echoes_short(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host d\n  HostName -x\nHost e\n  HostName a.b.\nHost f\n  HostName " + "a" * 300 + "\n"))
    assert "starts with a hyphen" in found[0].refusals[0]
    assert "between every two dots" in found[1].refusals[0] and "a.b.)" in found[1].refusals[0]
    assert "longer than a name can be" in found[2].refusals[0] and len(found[2].refusals[0]) < 250


def test_the_refusals_that_no_connection_by_hand_can_mend_say_what_is_true(tmp_path: Path) -> None:
    text = "Host one\n  ProxyJump a.example.com,b.example.com\nHost two\n  PKCS11Provider /a\n"
    found = servers_of(folder_with(tmp_path, text))
    for server in found:
        assert "by hand" not in server.refusals[0], server.refusals[0]  # a connection by hand has no field for either of these
        assert "terminal" not in server.refusals[0] and "version" not in server.refusals[0]  # no terminal (OR-25), no promise
        assert len(server.refusals[0].split()) <= 20, server.refusals[0]
    assert "more than one server in a row" in found[0].refusals[0] and "smart card" in found[1].refusals[0]


def test_the_port_refusal_is_a_sentence_like_the_others(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host p\n  Port 0\n"))
    assert found[0].refusals[0].endswith(".") and "by hand" in found[0].refusals[0]
    assert "Its port is 0" in found[0].refusals[0] and "written here" not in found[0].refusals[0]


def test_a_short_hand_of_the_ssh_program_is_said_to_be_one_and_named(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host m\n  IdentityFile ~/.ssh/id_%r\nHost o\n  User ${WHO}\nHost h\n  IdentityFile ~bob/.ssh/id\n"))
    assert "The key file holds %r, which your SSH program fills in itself" in found[0].refusals[0]  # the short-hand itself, not the path
    assert "The user name holds ${WHO}" in found[1].refusals[0]
    assert "another person's home folder (~bob)" in found[2].refusals[0]  # a path of someone else's home is its own thing
    assert all("OpenSSH" not in server.refusals[0] for server in found)  # not a word the person uses


def test_the_settings_are_read_once_however_many_servers_they_hold(tmp_path: Path) -> None:
    """Reading the file again for every server made a big file take seconds, and a person waits for it (G-2)."""
    text = "".join(f"Host server{number}\n  HostName server{number}.example.com\n  User anna\n" for number in range(SERVERS_MEASURED))
    text += "\n".join(f"# comment {number}" for number in range(COMMENTS_MEASURED))
    start = time.monotonic()
    found = servers_in(text, tmp_path, "anna")
    taken = time.monotonic() - start
    assert len(found) == SERVERS_MEASURED and all(server.can_come_over for server in found)
    assert taken < SECONDS_ALLOWED, f"{taken:.2f} s"


# --- review round 5 (FJ-08, FJ-09) ------------------------------------------------------


def test_a_setting_above_the_first_host_line_counts_for_every_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "User anna\n  IdentityFile ~/.ssh/id\nHost a\n  HostName a.example.com\nHost b\n  User bob\n"))
    assert [server.can_come_over for server in found] == [True, True]
    assert [server.connection.user for server in found] == ["anna", "anna"]  # as OpenSSH reads it: the first value wins
    assert all(server.connection.key_file == str(tmp_path / ".ssh" / "id") for server in found)


def test_a_refusing_setting_above_the_first_host_line_refuses_every_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "PKCS11Provider /a\nHost a\n  HostName a.example.com\nHost b\n"))
    assert [server.can_come_over for server in found] == [False, False]
    assert all("smart card" in server.refusals[0] for server in found)


def test_a_setting_above_the_first_host_line_reaches_every_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Compression yes\nHost a\n  HostName a.example.com\nHost b\n"))
    assert [server.connection.ssh.compression for server in found] == [True, True]


def test_the_port_refusal_says_the_port_can_be_given_by_hand(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host p\n  Port 0\n"))
    assert "Port" in found[0].refusals[0].rpartition("by hand")[2]  # the row that is the very thing refused


def test_the_refusal_names_the_character_that_makes_a_name_no_name(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, 'Host q\n  HostName "my server"\nHost r\n  HostName a,b\n'))
    assert [server.can_come_over for server in found] == [False, False]
    assert "and this holds a space" in found[0].refusals[0]  # the quoted name: the space is named
    assert "and this holds the character ," in found[1].refusals[0]


def test_no_refusal_uses_a_word_a_person_would_not_use(tmp_path: Path) -> None:
    text = "Host one\n  ProxyJump a.example.com,b.example.com\nHost two\n  Ciphers +a\nHost three\n  PKCS11Provider /a\nHost four\n  IdentityFile ~/id_%r\nHost five\n  IdentityFile /a\x00b\n"
    said = " ".join(refusal for server in servers_of(folder_with(tmp_path, text)) for refusal in server.refusals)
    for word in ("a token", "jump host", "OpenSSH", "a path", "signs your key", "ProxyJump", "Ciphers", "PKCS11Provider", "terminal"):
        assert word not in said, word
    assert "smart card" in said and "more than one server in a row" in said


def test_the_persons_own_home_folder_is_a_key_file_and_two_percent_signs_are_one(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host t\n  IdentityFile ~\nHost p\n  IdentityFile ~/a%%b\n"))
    assert [server.can_come_over for server in found] == [True, True]
    assert found[0].connection.key_file == str(tmp_path)  # ~ alone is the person's own home folder, not another person's
    assert found[1].connection.key_file == str(tmp_path / "a%b")  # two percent signs stand for one


# --- review round 7 (FJ-08, FJ-09) ------------------------------------------------------


def test_a_name_after_host_that_is_no_server_name_says_that(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, 'Host "b c"\nHost x\n  HostName -y\n'))
    assert [server.can_come_over for server in found] == [False, False]
    assert found[0].refusals[0] == "Your settings call this server b c, which is no server name: a name holds letters, digits, dots, hyphens and underscores, and this holds a space."
    assert len(found[0].refusals[0].split()) <= 26 and "Host" not in found[0].refusals[0]  # short, and no keyword of the file in it
    assert found[1].refusals[0].startswith("The server it reaches is no server name (-y):")  # there the person did write one


def test_no_refusal_promises_a_version(tmp_path: Path) -> None:
    text = ("Include a\nMatch host x\n  User y\nHost one\n  ProxyJump a.example.com,b.example.com\nHost two\n  Ciphers +a\nHost three\n  PKCS11Provider /a\n"
            "Host four\n  IdentityFile ~/id_%r\n")
    said = " ".join(refusal for server in servers_of(folder_with(tmp_path, text)) for refusal in server.refusals)
    for promise in (" yet", "later version", "a version", "come over"):
        assert promise not in said, promise


# --- the SSH options the settings file names (FJ-04, FK) ----------------------------------


def test_the_settings_of_the_network_come_over(tmp_path: Path) -> None:
    text = "Host a\n  Compression yes\n  AddressFamily inet6\n  BindAddress 192.0.2.5\n  ConnectTimeout 45\n"
    found = servers_of(folder_with(tmp_path, text))[0]
    assert found.can_come_over
    assert found.connection.ssh.compression and found.connection.ssh.addresses == "ipv6"
    assert found.connection.ssh.bind_address == "192.0.2.5" and found.connection.ssh.timeout_seconds == 45


def test_a_proxy_command_comes_over_with_its_own_marks_for_the_server_and_the_port(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  HostName a.example.com\n  ProxyCommand nc -X 5 -x 127.0.0.1:1080 %h %p\n"))[0]
    assert found.can_come_over
    assert found.connection.ssh.proxy_kind == "command"
    assert found.connection.ssh.proxy_command == "nc -X 5 -x 127.0.0.1:1080 %h %p"  # %h and %p stay: Chrono FTP fills them in itself


def test_a_proxy_command_in_the_persons_own_home_folder_comes_over_with_that_folder(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  ProxyCommand ~/bin/reach %h %p\n"))[0]
    assert found.connection.ssh.proxy_command == f"{tmp_path}/bin/reach %h %p"


def test_a_proxy_command_with_a_short_hand_chrono_ftp_does_not_know_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  ProxyCommand reach %r %h\n"))[0]
    assert not found.can_come_over and "%r" in found.refusals[0]


def test_the_lists_of_algorithms_come_over_as_they_stand(tmp_path: Path) -> None:
    text = "Host a\n  Ciphers aes256-gcm@openssh.com,aes128-ctr\n  KexAlgorithms curve25519-sha256\n  MACs hmac-sha2-256\n  HostKeyAlgorithms ssh-ed25519\n"
    found = servers_of(folder_with(tmp_path, text))[0]
    assert found.can_come_over
    assert found.connection.ssh.ciphers == "aes256-gcm@openssh.com,aes128-ctr"
    assert found.connection.ssh.key_exchange == "curve25519-sha256"
    assert found.connection.ssh.macs == "hmac-sha2-256" and found.connection.ssh.host_key_types == "ssh-ed25519"


def test_a_list_that_only_changes_the_one_the_ssh_program_has_refuses_its_server(tmp_path: Path) -> None:
    for mark in ("+", "-", "^"):
        found = servers_of(folder_with(tmp_path, f"Host a\n  Ciphers {mark}aes128-ctr\n"))[0]
        assert not found.can_come_over, mark
        assert "only changes the list your SSH program already has" in found.refusals[0]


def test_when_the_keys_are_made_again_comes_over_as_megabytes_and_minutes(tmp_path: Path) -> None:
    for said, wanted in (("1G", (1024, 0)), ("512M 1h", (512, 60)), ("4096K", (4, 0)), ("1048576", (1, 0)), ("default none", (0, 0)), ("none", (0, 0))):
        found = servers_of(folder_with(tmp_path, f"Host a\n  RekeyLimit {said}\n"))[0]
        assert found.can_come_over, said
        assert (found.connection.ssh.rekey_megabytes, found.connection.ssh.rekey_minutes) == wanted, said


def test_a_rekey_limit_that_is_no_number_refuses_its_server(tmp_path: Path) -> None:
    for said in ("soon", "1G 1h extra", "²M"):
        found = servers_of(folder_with(tmp_path, f"Host a\n  RekeyLimit {said}\n"))[0]
        assert not found.can_come_over, said


def test_the_agent_and_the_servers_own_questions_come_over(tmp_path: Path) -> None:
    text = "Host a\n  ForwardAgent yes\n  IdentityAgent none\n  KbdInteractiveAuthentication no\n"
    found = servers_of(folder_with(tmp_path, text))[0]
    assert found.can_come_over
    assert found.connection.ssh.forward_agent and not found.connection.ssh.use_agent and not found.connection.ssh.keyboard_interactive


def test_a_setting_that_is_on_or_off_and_says_neither_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  Compression maybe\n"))[0]
    assert not found.can_come_over and "maybe" in found.refusals[0]


def test_an_address_family_chrono_ftp_does_not_know_refuses_its_server(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  AddressFamily bluetooth\n"))[0]
    assert not found.can_come_over and "bluetooth" in found.refusals[0]


def test_a_timeout_or_a_bind_address_that_is_no_such_thing_refuses_its_server(tmp_path: Path) -> None:
    assert not servers_of(folder_with(tmp_path, "Host a\n  ConnectTimeout soon\n"))[0].can_come_over
    assert not servers_of(folder_with(tmp_path, "Host a\n  ConnectTimeout 999999\n"))[0].can_come_over
    assert not servers_of(folder_with(tmp_path, "Host a\n  BindAddress -x\n"))[0].can_come_over


def test_a_jump_host_that_is_no_server_name_or_has_no_port_refuses_its_server(tmp_path: Path) -> None:
    assert not servers_of(folder_with(tmp_path, "Host a\n  ProxyJump -x\n"))[0].can_come_over
    assert not servers_of(folder_with(tmp_path, "Host a\n  ProxyJump j.example.com:0\n"))[0].can_come_over


def test_a_server_the_file_says_nothing_of_keeps_every_option_at_its_standard(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  HostName a.example.com\n"))[0]
    assert found.connection.ssh == SshOptions()  # nothing of FK changes a connection the file says nothing about


# --- review round 2 (FJ-04, FK) ------------------------------------------


def test_an_agent_of_its_own_refuses_its_server_instead_of_being_dropped(tmp_path: Path) -> None:
    """Silently asking the desktop's agent instead would log in with the wrong keys and say nothing."""
    found = servers_of(folder_with(tmp_path, "Host a\n  IdentityAgent ~/.agent.sock\n"))[0]
    assert not found.can_come_over and "agent of their own" in found.refusals[0]
    off = servers_of(folder_with(tmp_path, "Host b\n  IdentityAgent none\n"))[0]
    assert off.can_come_over and not off.connection.ssh.use_agent  # "none" is a setting Chrono FTP can follow


def test_a_setting_longer_than_the_connection_file_takes_refuses_its_server(tmp_path: Path) -> None:
    """Otherwise it would be written and then refuse its connection at the next start, which sets the whole list aside (OR-15)."""
    for line in (
        f"  ProxyJump {'a' * 300}.example.com",
        f"  ProxyJump {'u' * 300}@j.example.com",
        f"  ProxyCommand nc {'x' * 5000}",
        f"  CertificateFile /{'c' * 5000}",
        f"  BindAddress {'b' * 300}",
    ):
        found = servers_of(folder_with(tmp_path, f"Host a\n{line}\n"))[0]
        assert not found.can_come_over, line


def test_a_jump_host_named_by_the_files_own_name_comes_over_with_everything_that_name_stands_for(tmp_path: Path) -> None:
    """ProxyJump almost always names a server of the file's own, with its own server, port, user and key. Taken as a plain name it
    would send the connection out to whatever "bastion" happens to be on the network (review round 5)."""
    text = (
        "Host bastion\n  HostName 203.0.113.9\n  Port 2222\n  User ops\n  IdentityFile ~/.ssh/bastion\n"
        "Host target\n  HostName 192.0.2.5\n  ProxyJump bastion\n"
    )
    found = {server.connection.name: server for server in servers_of(folder_with(tmp_path, text))}
    target = found["target"]
    assert target.can_come_over
    assert target.connection.ssh.jump_host == "203.0.113.9" and target.connection.ssh.jump_port == 2222
    assert target.connection.ssh.jump_user == "ops"
    assert target.connection.ssh.jump_key_file == str(tmp_path / ".ssh" / "bastion")


def test_a_user_written_before_the_files_own_name_wins_over_the_one_that_name_holds(tmp_path: Path) -> None:
    text = "Host bastion\n  HostName 203.0.113.9\n  User ops\nHost target\n  ProxyJump anna@bastion\n"
    found = {server.connection.name: server for server in servers_of(folder_with(tmp_path, text))}
    assert found["target"].connection.ssh.jump_user == "anna"
    assert found["target"].connection.ssh.jump_host == "203.0.113.9"


def test_a_jump_host_that_is_no_name_of_the_file_is_read_as_a_server_name(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host target\n  ProxyJump gate.example.com:2222\n"))[0]
    assert found.can_come_over
    assert found.connection.ssh.jump_host == "gate.example.com" and found.connection.ssh.jump_port == 2222
    assert found.connection.ssh.jump_key_file == ""


def test_a_jump_host_whose_own_section_cannot_come_over_refuses_the_connection_that_uses_it(tmp_path: Path) -> None:
    """Otherwise the connection would be offered ticked while the server it goes through is not the one the file names."""
    text = "Host bastion\n  HostName -not-a-name\nHost target\n  ProxyJump bastion\n"
    found = {server.connection.name: server for server in servers_of(folder_with(tmp_path, text))}
    assert not found["target"].can_come_over and "no server name" in found["target"].refusals[0]


def test_a_jump_host_that_names_a_rule_and_not_a_server_is_read_as_a_server_name(tmp_path: Path) -> None:
    """A Host line with * or ? in it is a rule for other servers, not a server of its own, so it is no jump host either (FJ-08)."""
    found = servers_of(folder_with(tmp_path, "Host *.example.com\n  User anna\nHost target\n  ProxyJump gate.example.com\n"))
    target = next(server for server in found if server.connection.name == "target")
    assert target.can_come_over and target.connection.ssh.jump_host == "gate.example.com"


def test_a_jump_host_that_is_itself_reached_another_way_refuses_the_connection(tmp_path: Path) -> None:
    """Taking only the jump host's name, port, user and key would drop its own proxy or its own jump host, and Chrono FTP would dial it
    straight out — past the very proxy the person's settings say it is behind (FK-04, OR-19, review round 6)."""
    shapes = (
        "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  ProxyCommand nc -X 5 -x corp:1080 %h %p\n",
        "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  ProxyJump outer.example.com\n",
        "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  BindAddress 192.0.2.5\n",
        "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  AddressFamily inet6\n",
        "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  CertificateFile /keys/b-cert.pub\n",
    )
    for text in shapes:
        found = next(server for server in servers_of(folder_with(tmp_path, text)) if server.connection.name == "target")
        assert not found.can_come_over, text
        assert "itself reached another way" in found.refusals[0]
        assert found.connection.ssh.jump_host == ""  # and nothing of that jump host is taken over half


def test_a_jump_host_that_is_reached_straight_out_still_comes_over(tmp_path: Path) -> None:
    """Being over-careful here would refuse the ordinary shape, which is the one almost everybody has."""
    text = "Host target\n  HostName t.example.com\n  ProxyJump bastion\nHost bastion\n  HostName b.example.com\n  User ops\n  Compression yes\n"
    found = next(server for server in servers_of(folder_with(tmp_path, text)) if server.connection.name == "target")
    assert found.can_come_over and found.connection.ssh.jump_host == "b.example.com" and found.connection.ssh.jump_user == "ops"


def test_a_jump_host_written_as_an_address_comes_over_right(tmp_path: Path) -> None:
    """ssh://bob@gate.example.com:2200 is a form OpenSSH takes. Read as a plain name it gave the user "ssh://bob", which no server
    knows, and nothing told the person (review round 13)."""
    found = servers_of(folder_with(tmp_path, "Host target\n  ProxyJump ssh://bob@gate.example.com:2200\n"))[0]
    assert found.can_come_over
    assert found.connection.ssh.jump_host == "gate.example.com" and found.connection.ssh.jump_port == 2200
    assert found.connection.ssh.jump_user == "bob"


def test_a_setting_that_is_yes_or_no_says_what_it_should_be_and_not_that_it_is_several_words(tmp_path: Path) -> None:
    """The sentence used to say the value held more than one word, about a value of one word, which is simply untrue (OR-23)."""
    for line, said in (
        ("  Compression maybe", "either yes or no"),
        ("  ForwardAgent $SSH_AUTH_SOCK", "either yes or no"),
        ("  KbdInteractiveAuthentication perhaps", "either yes or no"),
        ("  AddressFamily inet7", "any, IPv4 or IPv6"),
    ):
        found = servers_of(folder_with(tmp_path, f"Host a\n{line}\n"))[0]
        assert not found.can_come_over, line
        assert said in found.refusals[0], line
        assert "more than one word" not in found.refusals[0], line


def test_a_setting_that_really_holds_several_words_still_says_so(tmp_path: Path) -> None:
    found = servers_of(folder_with(tmp_path, "Host a\n  HostName my server\n"))[0]
    assert not found.can_come_over and "more than one word" in found.refusals[0]


def test_a_jump_host_given_as_an_ipv6_address_comes_over(tmp_path: Path) -> None:
    """An IPv6 address stands between square brackets and holds colons of its own. Read as a plain name it was refused with "it is no
    network address either", about an address (review round 19)."""
    for line, host, port, person in (
        ("ProxyJump u@[::1]:2222", "::1", 2222, "u"),
        ("ProxyJump [::1]", "::1", 22, ""),
        ("ProxyJump [2001:db8::5]:2200", "2001:db8::5", 2200, ""),
    ):
        found = servers_of(folder_with(tmp_path, f"Host a\n  {line}\n"))[0]
        assert found.can_come_over, line
        assert found.connection.ssh.jump_host == host and found.connection.ssh.jump_port == port, line
        assert found.connection.ssh.jump_user == person, line
    odd = servers_of(folder_with(tmp_path, "Host a\n  ProxyJump u@[::1]x\n"))[0]
    assert not odd.can_come_over and "no server name" in odd.refusals[0]  # anything after the brackets is no port


def test_only_the_settings_that_name_a_file_come_out_in_this_computers_path_form(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The key file and the certificate file are paths and go through the one place that writes a path this computer's way; the server
    name and the user name are not paths and must never go through it, or a name would be mangled on Windows (FW-02)."""
    marked: list[str] = []

    def marker(text: str) -> str:
        marked.append(text)
        return f"<path>{text}"

    monkeypatch.setattr(sshsettings.platforms, "native_path", marker)
    found = servers_of(folder_with(tmp_path, "Host shop\n  HostName real.example.com\n  User anna\n  IdentityFile /keys/id_shop\n  CertificateFile /keys/id_shop-cert.pub\n"))
    assert len(found) == 1
    connection = found[0].connection
    assert connection.key_file == "<path>/keys/id_shop"
    assert connection.ssh.certificate_file == "<path>/keys/id_shop-cert.pub"
    assert connection.host == "real.example.com"  # a server name is no path
    assert connection.user == "anna"  # nor is a user name
    assert sorted(marked) == ["/keys/id_shop", "/keys/id_shop-cert.pub"]
