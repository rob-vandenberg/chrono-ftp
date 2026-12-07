"""Updates without a screen (D-117, the application requirements, section 7): GitHub's list of releases, the newest version for this
computer's installer, when the automatic check is due, the skip, and the download with its fingerprint, against a fake GitHub on this
computer; one opt-in live test reads the real list and changes nothing."""

import hashlib
import json
import os
import threading
from collections.abc import Generator
from typing import override
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from chrono_ftp.config.connections import config_folder
from chrono_ftp.config.settings import DAILY, MONTHLY, NEVER, WEEKLY
from chrono_ftp.connections import releases
from chrono_ftp.connections.releases import DownloadStopped, GitHubBusy, GitHubUnreachable, Release, ReleaseFile, UpdateFailed
from chrono_ftp.core.appinfo import program_version
from chrono_ftp.engine import updates
from chrono_ftp.engine.updates import DEB, RPM, WINDOWS, UpdateProblem, UpdateState

# --- Version ------------------------------------------------------------
__version__ = "test_updates.py 1.0.69"

# --- Version history ----------------------------------------------------
# v1.0.69: Restart starts the installed program (D-117)
# v1.0.67: Initial: the releases, the newest for each installer, the interval, the skip, the download and its fingerprint (D-117)

DAY: float = 86_400.0
CONTENT: bytes = b"the installer of a newer Chrono FTP" * 1000


class FakeGitHub:
    """A web server on this computer that answers as GitHub does: paths to (status, body, headers); every request it saw."""

    def __init__(self) -> None:
        self.answers: dict[str, tuple[int, bytes, dict[str, str]]] = {}
        self.agents: list[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
                fake.agents.append(self.headers.get("User-Agent", ""))
                status, body, headers = fake.answers.get(self.path, (404, b"", {}))
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            @override
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - http.server's own name
                pass

        self.server: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address: str = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def github() -> Generator[FakeGitHub]:
    fake = FakeGitHub()
    yield fake
    fake.close()


def asset(name: str, content: bytes, address: str, digest: str | None = None) -> dict[str, object]:
    return {"name": name, "size": len(content), "digest": f"sha256:{digest or hashlib.sha256(content).hexdigest()}", "browser_download_url": address}


def release(tag: str, assets: list[object], draft: bool = False, prerelease: bool = False) -> dict[str, object]:
    return {"tag_name": tag, "html_url": f"https://github.com/rob-vandenberg/chrono-ftp/releases/tag/{tag}", "draft": draft, "prerelease": prerelease, "assets": assets}


def publish(github: FakeGitHub, tag: str = "99.0.1", content: bytes = CONTENT, digest: str | None = None) -> str:
    """A release on the fake GitHub with a .deb of the content; the address of its list."""
    name = f"chrono-ftp-{tag}-amd64.deb"
    no_headers: dict[str, str] = {}
    github.answers[f"/files/{name}"] = (200, content, no_headers)
    github.answers["/releases"] = (200, json.dumps([release(tag, [asset(name, content, f"{github.address}/files/{name}", digest)])]).encode(), no_headers)
    return f"{github.address}/releases"


def test_the_published_releases_are_read_and_odd_ones_left_out() -> None:
    good = asset("chrono-ftp-1.0.70-amd64.deb", b"x", "https://github.com/a")
    no_fingerprint = {**good, "digest": ""}
    body = json.dumps([
        release("1.0.70", [good, no_fingerprint, {"name": 5}, "odd"]),
        release("1.0.71", [good], draft=True),
        release("1.0.72", [good], prerelease=True),
        release("nightly", [good]),
        "not a release",
    ]).encode()
    found = releases.parse_releases(body)
    assert [item.tag for item in found] == ["1.0.70"]
    assert [file.name for file in found[0].files] == ["chrono-ftp-1.0.70-amd64.deb"]


@pytest.mark.parametrize("body", [b"", b"{}", b"\xff\xfe", b"[1, 2"])
def test_an_answer_that_is_no_list_of_releases_fails_calmly(body: bytes) -> None:
    with pytest.raises(UpdateFailed):
        releases.parse_releases(body)


def test_versions_compare_as_numbers_and_only_three_of_them() -> None:
    assert releases.parse_version("1.0.67") == (1, 0, 67)
    assert (releases.parse_version("1.0.67") or ()) < (releases.parse_version("1.0.100") or ())
    for odd in ("v1.0.67", "1.0", "1.0.67.1", "1.0.x", "１.0.67"):
        assert releases.parse_version(odd) is None


def test_the_newest_release_above_this_one_with_this_computers_installer_is_offered() -> None:
    def file(name: str) -> ReleaseFile:
        return ReleaseFile(name, 1, "0" * 64, "https://github.com/a")

    found = (
        Release((1, 0, 70), "1.0.70", "", (file("chrono-ftp-1.0.70-amd64.deb"),)),
        Release((1, 0, 71), "1.0.71", "", (file("chrono-ftp-1.0.71-x86_64.rpm"),)),
        Release((1, 0, 9), "1.0.9", "", (file("chrono-ftp-1.0.9-amd64.deb"), file("chrono-ftp-1.0.9-x64-setup.exe"))),
    )
    newest_deb = updates.newest(found, DEB, (1, 0, 67))
    assert newest_deb is not None and newest_deb[0].tag == "1.0.70"
    newest_rpm = updates.newest(found, RPM, (1, 0, 67))
    assert newest_rpm is not None and newest_rpm[0].tag == "1.0.71"
    assert updates.newest(found, WINDOWS, (1, 0, 67)) is None  # 1.0.9 is older: 9 before 67, never as text
    assert updates.newest(found, DEB, (1, 0, 70)) is None


@pytest.mark.parametrize(("choice", "days", "due"), [
    (DAILY, 0.5, False), (DAILY, 1.0, True), (WEEKLY, 6.9, False), (WEEKLY, 7.0, True), (MONTHLY, 29.0, False), (MONTHLY, 30.0, True),
    (NEVER, 400.0, False), (DAILY, -1.0, True),  # a clock set back past the last check
])
def test_the_automatic_check_is_due_when_the_interval_chosen_has_passed(choice: str, days: float, due: bool) -> None:
    then = 1_800_000_000.0
    assert updates.due(choice, then + days * DAY, UpdateState(then)) is due


def test_a_missing_or_damaged_state_is_no_check_and_no_skip() -> None:
    assert updates.read_state() == UpdateState()
    config_folder().mkdir(parents=True, exist_ok=True)
    for damaged in ("", "[]", '{"checked_at": "yesterday", "skipped": "soon"}', '{"checked_at": true}', '{"checked_at": 1e300}'):
        (config_folder() / updates.STATE_FILE_NAME).write_text(damaged, "utf-8")
        assert updates.read_state() == UpdateState()


def test_a_copy_not_installed_with_an_installer_is_never_updated_here() -> None:
    assert updates.install_kind() == ""  # the tests run from the source tree
    assert updates.check(True).outcome == updates.NOT_INSTALLED


def test_a_newer_version_is_found_and_only_the_program_and_its_version_are_sent(github: FakeGitHub) -> None:
    address = publish(github)
    found = updates.check(True, lambda: 1_800_000_000.0, address, DEB)
    assert (found.outcome, found.version, found.file_name, found.size) == (updates.AVAILABLE, "99.0.1", "chrono-ftp-99.0.1-amd64.deb", len(CONTENT))
    assert github.agents == [f"Chrono-FTP/{program_version()}"]
    assert updates.read_state().checked_at == 1_800_000_000.0


def test_a_skipped_version_is_offered_again_only_by_hand(github: FakeGitHub) -> None:
    address = publish(github)
    updates.skip("99.0.1")
    assert updates.check(False, address=address, kind=DEB).outcome == updates.CURRENT
    assert updates.check(True, address=address, kind=DEB).outcome == updates.AVAILABLE
    publish(github, "99.0.2")
    assert updates.check(False, address=address, kind=DEB).outcome == updates.AVAILABLE  # a newer one is offered


def test_github_not_reached_busy_or_elsewhere_is_said_apart(github: FakeGitHub) -> None:
    no_headers: dict[str, str] = {}
    github.answers["/releases"] = (403, b"rate limited", no_headers)
    with pytest.raises(GitHubBusy):
        updates.check(True, address=f"{github.address}/releases", kind=DEB)
    github.answers["/away"] = (302, b"", {"Location": "https://example.com/sign-in"})
    with pytest.raises(GitHubUnreachable):
        updates.check(True, address=f"{github.address}/away", kind=DEB)
    github.close()
    with pytest.raises(GitHubUnreachable):
        updates.check(True, address=f"{github.address}/releases", kind=DEB)
    assert updates.read_state().checked_at == 0.0  # only a check GitHub answered counts


def test_the_download_is_saved_whole_and_checked(github: FakeGitHub, tmp_path: Path) -> None:
    address = publish(github)
    updates.skip("99.0.1")
    seen: list[tuple[int, int]] = []
    downloaded = updates.fetch("99.0.1", tmp_path, lambda done, size: seen.append((done, size)), lambda: False, lambda _interrupt: None, address, DEB)
    assert Path(downloaded.path).read_bytes() == CONTENT and seen[-1] == (len(CONTENT), len(CONTENT))
    assert [item.name for item in tmp_path.iterdir()] == ["chrono-ftp-99.0.1-amd64.deb"]
    assert updates.read_state().skipped == ""  # downloading a skipped version forgets the skip
    assert updates.unchanged(downloaded, DEB) == Path(downloaded.path)
    Path(downloaded.path).write_bytes(b"changed afterwards")
    with pytest.raises(UpdateProblem, match="changed since it was checked"):
        updates.unchanged(downloaded, DEB)


def test_a_download_that_does_not_match_its_fingerprint_is_removed(github: FakeGitHub, tmp_path: Path) -> None:
    address = publish(github, digest="0" * 64)
    with pytest.raises(UpdateProblem, match="damaged on the way"):
        updates.fetch("99.0.1", tmp_path, lambda done, size: None, lambda: False, lambda _interrupt: None, address, DEB)
    assert list(tmp_path.iterdir()) == []


def test_a_stopped_download_leaves_nothing_behind(github: FakeGitHub, tmp_path: Path) -> None:
    address = publish(github)
    stop = threading.Event()

    def progress(done: int, size: int) -> None:
        stop.set()  # Cancel, as soon as the first piece came in

    with pytest.raises(DownloadStopped):
        updates.fetch("99.0.1", tmp_path, progress, stop.is_set, lambda _interrupt: None, address, DEB)
    assert list(tmp_path.iterdir()) == []


def test_a_folder_that_cannot_be_written_is_said_calmly(github: FakeGitHub, tmp_path: Path) -> None:
    address = publish(github)
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("x")
    with pytest.raises(UpdateProblem, match="could not be saved in"):
        updates.fetch("99.0.1", blocked, lambda done, size: None, lambda: False, lambda _interrupt: None, address, DEB)


@pytest.mark.live
def test_the_real_list_of_releases_on_github_can_be_read() -> None:
    found = releases.fetch_releases(releases.RELEASES_ADDRESS, updates.user_agent())
    assert any(item.tag == "0.0.66" for item in found)


def test_the_setting_check_for_updates_is_daily_at_first_and_an_odd_value_gives_daily() -> None:
    from chrono_ftp.config import settings as saved_settings  # noqa: PLC0415 - only this test reads the settings file

    assert saved_settings.Settings().update_check == DAILY
    config_folder().mkdir(parents=True, exist_ok=True)
    (config_folder() / saved_settings.FILE_NAME).write_text(json.dumps({"update_check": "hourly"}), "utf-8")
    assert saved_settings.load().update_check == DAILY
    (config_folder() / saved_settings.FILE_NAME).write_text(json.dumps({"update_check": "weekly"}), "utf-8")
    assert saved_settings.load().update_check == WEEKLY


def test_restart_starts_the_installed_program_once_this_one_has_ended(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[list[str]] = []

    def popen(arguments: list[str], **_options: object) -> None:
        started.append(arguments)

    monkeypatch.setattr(updates.subprocess, "Popen", popen)
    updates.restart()
    assert started[0][0:2] == ["/bin/sh", "-c"] and started[0][-1] == "/usr/bin/chrono-ftp"  # never sys.executable: a Python that is not there
    assert started[0][-2] == str(os.getpid())
