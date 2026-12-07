"""The left and right sides on this computer: the left is this computer and writes a path the way it does, the right is always a
server and always writes one with slashes (OR-1, FW-05)."""

import os
from pathlib import Path

import pytest

from chrono_ftp.core.language import _
from pytestqt.qtbot import QtBot

from PySide6.QtWidgets import QDialogButtonBox

from chrono_ftp.connections.base import shown_name
from chrono_ftp.engine import localfiles, terminal
from chrono_ftp.ui import mainwindow
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.windowproperties import NO_FILE_MANAGER_TEXT
from chrono_ftp.ui.actiondialogs import LinkDialog
from chrono_ftp.ui.localside import LocalSide
from chrono_ftp.ui.pathbar import SEPARATOR, PathBar
from tests.ui.test_ui_sessions import window

# --- Version ------------------------------------------------------------
__version__ = "test_ui_windows.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: A text put together from texts is read with _, as the program reads it (D-115)
# v0.0.54: Initial: each side shows a path the way its own kind of computer writes one (FW-05)


def test_the_left_side_shows_a_path_the_way_this_computer_writes_one(qtbot: QtBot) -> None:
    """The left side is this computer (OR-1), so the parts of its path stand apart by this computer's own separator (FW-05)."""
    side = LocalSide()
    qtbot.addWidget(side)
    try:
        assert side.path_bar.separator == os.sep
        assert side.path_bar.parts.separator == os.sep
    finally:
        side.deleteLater()


def test_the_right_side_always_shows_a_servers_path_with_slashes(qtbot: QtBot) -> None:
    """A server is a POSIX one, whichever computer the program runs on (OR-1)."""
    bar = PathBar()
    qtbot.addWidget(bar)
    try:
        assert SEPARATOR == "/"
        assert bar.separator == "/"
        assert bar.parts.separator == "/"
    finally:
        bar.deleteLater()


def test_a_path_typed_on_the_left_side_is_read_with_this_computers_separator(qtbot: QtBot) -> None:
    """Typing below a folder whose name is not valid UTF-8 keeps that folder's real bytes and puts the typed part after it. The bar cuts
    the text at its own separator, so with the wrong one it would hand back the shown text, and the folder shown would be lost (FW-05)."""
    bar = PathBar(separator="\\")
    qtbot.addWidget(bar)
    try:
        real = "C:\\caf\udce9"  # a folder of this computer whose name is no valid UTF-8, as os gives it
        bar.show_path(real, [("C:\\", "C:\\"), (shown_name("caf\udce9"), real)])
        bar.start_typing()
        bar.line.setText(shown_name(real) + "\\inner")
        assert bar.typed_path() == real + "\\inner"  # the real bytes, not what was shown
    finally:
        bar.deleteLater()


def test_a_path_typed_on_a_servers_side_is_read_with_slashes(qtbot: QtBot) -> None:
    """The same for the right side, which is always a server: there the separator is "/" whatever this computer is (OR-1)."""
    bar = PathBar()
    qtbot.addWidget(bar)
    try:
        real = "/srv/caf\udce9"
        bar.show_path(real, [("srv", "/srv"), (shown_name("caf\udce9"), real)])
        bar.start_typing()
        bar.line.setText(shown_name(real) + "/inner")
        assert bar.typed_path() == real + "/inner"
    finally:
        bar.deleteLater()


def test_a_computer_without_symbolic_links_offers_a_hard_link_and_says_so(qtbot: QtBot, tmp_path: Path) -> None:
    """The box is ticked and greyed, the window says why, and what comes out is a hard link all the same (FW-04)."""
    (tmp_path / "a file.txt").write_text("x", encoding="utf-8")
    dialog = LinkDialog(
        "", "a file.txt", False, True, "", None,
        soft_allowed=False, soft_why=_(localfiles.NO_SYMBOLIC_LINKS_TEXT),
        why_no_hard=lambda typed: localfiles.why_no_hard_link(str(tmp_path), typed),
    )
    qtbot.addWidget(dialog)
    try:
        dialog.name.setText("link")
        assert dialog.hard.isChecked() and not dialog.hard.isEnabled()
        assert _(localfiles.NO_SYMBOLIC_LINKS_TEXT) in dialog.why.text()
        assert dialog.chosen() == ("link", "a file.txt", True)
        assert dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    finally:
        dialog.deleteLater()


def test_a_hard_link_to_a_folder_is_refused_before_the_click_with_its_reason(qtbot: QtBot, tmp_path: Path) -> None:
    """A hard link cannot point at a folder, so where the link has to be a hard one OK is off and the reason stands in the window;
    it never fails after the click (OR-7, OR-20)."""
    (tmp_path / "a folder").mkdir()
    dialog = LinkDialog(
        "", "a folder", False, True, "", None,
        soft_allowed=False, soft_why=_(localfiles.NO_SYMBOLIC_LINKS_TEXT),
        why_no_hard=lambda typed: localfiles.why_no_hard_link(str(tmp_path), typed),
    )
    qtbot.addWidget(dialog)
    try:
        dialog.name.setText("link")
        assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
        assert dialog.why.text() == localfiles.HARD_LINK_NEEDS_A_FILE
        dialog.target.setText("gone.txt")
        assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
        assert dialog.why.text() == localfiles.HARD_LINK_NEEDS_IT_THERE
    finally:
        dialog.deleteLater()


def test_a_computer_that_makes_symbolic_links_asks_nothing_of_the_target(qtbot: QtBot, tmp_path: Path) -> None:
    """Where a symbolic link can be made, it may point at a folder, at nothing yet, at anything: the window asks none of it."""
    dialog = LinkDialog("", "nothing-here", False, True, "", None)
    qtbot.addWidget(dialog)
    try:
        dialog.name.setText("link")
        assert dialog.why_no_hard is None
        assert dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
        assert dialog.chosen() == ("link", "nothing-here", False)
    finally:
        dialog.deleteLater()


def test_the_terminal_is_greyed_with_its_reason_on_a_computer_that_has_none(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    """An action this computer cannot do is greyed and says what is missing, never hidden and never failing after the click (OR-7, OR-20)."""
    monkeypatch.setattr(mainwindow, "terminal_available", lambda: False)
    window.update_actions()
    action = window.actions_by_name["terminal"]
    assert not action.isEnabled()
    assert action.toolTip() == _(terminal.NO_TERMINAL_TEXT)


def test_the_file_manager_is_greyed_with_its_reason_on_a_computer_that_has_none(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(localfiles, "file_manager_available", lambda: False)
    window.update_actions()
    action = window.actions_by_name["local_explore"]
    assert not action.isEnabled()
    assert action.toolTip() == _(NO_FILE_MANAGER_TEXT)


def test_changing_a_local_link_is_greyed_with_its_reason_where_none_can_be_made(window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Leading an existing link elsewhere is done by making a new symbolic link beside it, so a computer that makes none cannot do it:
    greyed with its reason instead of failing after the click (FW-04, OR-7)."""
    target = tmp_path / "file.txt"
    target.write_text("x", encoding="utf-8")
    os.symlink(target, tmp_path / "a link")
    window.local_side.go_to(str(tmp_path))
    window.local_side.file_list.select_names({"a link"})
    monkeypatch.setattr(localfiles, "_symbolic_links", False)  # this computer refused the link itself
    window.update_actions()
    action = window.actions_by_name["local_link"]
    assert not action.isEnabled()
    assert action.toolTip() == localfiles.no_link_change_text() == _(localfiles.NO_LINK_CHANGE_TEXT)
    assert "will be a hard link" not in action.toolTip()  # nothing is made at all here: the text must not promise one
    monkeypatch.setattr(localfiles, "_symbolic_links", True)
    window.update_actions()
    assert window.actions_by_name["local_link"].isEnabled()


def test_the_local_link_window_is_told_this_computers_answer_and_the_folder_it_stands_in(window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The window hands the link window both: whether a symbolic link can be made here, and the folder the link is made in, which is
    what a hard link's target is read from. With the wrong folder it would refuse a target that is really there (FW-04)."""
    (tmp_path / "a folder").mkdir()
    (tmp_path / "a file.txt").write_text("x", encoding="utf-8")
    window.local_side.go_to(str(tmp_path))
    monkeypatch.setattr(localfiles, "_symbolic_links", False)  # this computer refused the link itself: a cause that was found out
    seen: list[LinkDialog] = []

    def catch(self: LinkDialog) -> int:
        seen.append(self)
        return int(LinkDialog.DialogCode.Rejected.value)

    monkeypatch.setattr(LinkDialog, "exec", catch)
    window.local_link()
    assert len(seen) == 1
    dialog = seen[0]
    assert dialog.soft_allowed is False and dialog.why_no_hard is not None
    assert dialog.why_no_hard("a folder") == localfiles.HARD_LINK_NEEDS_A_FILE
    assert dialog.why_no_hard("a file.txt") == ""  # read from the folder the left side stands in
