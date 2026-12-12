"""Find Files (FN-01), the editors per file type (FN-03) and the end of an editor (FN-02), in the window: the find window and its buttons,
Find on an FTP connection, the Editors page of Settings, Edit With and Open With, and an edit opened with the editor that fits."""

import os
import time
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMenu, QMessageBox, QWidget
from pytestqt.qtbot import QtBot

from chrono_ftp.connections.base import RemoteEntry
from chrono_ftp.core.connection import FTP, Connection
from chrono_ftp.core.editors import SYSTEM_DEFAULT, Editor
from chrono_ftp.engine.finding import Found
from chrono_ftp.ui import windowedit, windowlocal
from chrono_ftp.ui.editorsettings import EditorsEditor
from chrono_ftp.ui.findwindow import FindWindow
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.openwith import ONE_FILE_TIP, add_open_menus, edit_programs
from chrono_ftp.ui.session import EditedFile
from chrono_ftp.ui.windowserver import _SearchRelay
from tests.fakeservers import USER, ftp_server
from tests.ui.test_ui_sessions import connected, names_on_the_right, select, window, yes

# --- Version ------------------------------------------------------------
__version__ = "test_ui_find.py 1.0.74"

# --- Version history ----------------------------------------------------
# v1.0.74: Initial (FN-01, FN-02, FN-03)

__all__ = ["window"]


def found(folder: str, name: str, size: int = 1, is_folder: bool = False) -> Found:
    return Found(folder, RemoteEntry(name, is_folder, size, 1_700_000_000.0))


# --- the find window -------------------------------------------------------------


def test_results_come_in_while_it_searches_and_the_buttons_follow(qtbot: QtBot) -> None:
    dialog = FindWindow("/srv", (), "bytes")
    qtbot.addWidget(dialog)
    asked: list[str] = []
    dialog.find_requested.connect(asked.append)
    dialog.mask_field.set_text("*.txt")
    dialog.find_button.click()
    assert asked == ["*.txt"] and not dialog.find_button.isEnabled() and dialog.stop_button.isEnabled()
    dialog.add_found([found("/srv/a", "one.txt"), found("/srv/b", "two.txt")])
    assert dialog.results.topLevelItemCount() == 2 and "2 found" in dialog.status.text()
    dialog.results.selectAll()
    assert not dialog.edit_button.isEnabled() and not dialog.delete_button.isEnabled() and dialog.download_button.isEnabled()  # busy connection
    dialog.search_done(True)
    assert dialog.find_button.isEnabled() and not dialog.stop_button.isEnabled() and dialog.delete_button.isEnabled()
    assert dialog.status.text() == "2 found"


def test_a_mask_that_cant_be_read_searches_nothing(qtbot: QtBot) -> None:
    dialog = FindWindow("/srv", (), "bytes")
    qtbot.addWidget(dialog)
    asked: list[str] = []
    dialog.find_requested.connect(asked.append)
    dialog.mask_field.set_text(">")
    dialog.find_button.click()
    assert asked == [] and not dialog.searching


def test_sizes_sort_by_their_value_and_paths_go_to_the_clipboard(qtbot: QtBot) -> None:
    dialog = FindWindow("/", (), "short")
    qtbot.addWidget(dialog)
    dialog.add_found([found("/a", "big.bin", 2_000_000), found("/a", "small.bin", 900), found("/a", "middle.bin", 50_000)])
    dialog.results.sortByColumn(2, Qt.SortOrder.AscendingOrder)
    order = [dialog.results.topLevelItem(row).text(0) for row in range(3)]  # type: ignore[union-attr]
    assert order == ["small.bin", "middle.bin", "big.bin"]
    dialog.results.selectAll()
    dialog.copy_button.click()
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None and sorted(clipboard.text().split("\n")) == ["/a/big.bin", "/a/middle.bin", "/a/small.bin"]


def test_what_was_deleted_leaves_the_results(qtbot: QtBot) -> None:
    dialog = FindWindow("/", (), "bytes")
    qtbot.addWidget(dialog)
    dialog.add_found([found("/a", "x.txt"), found("/b", "x.txt")])
    dialog.forget({"/a/x.txt"})
    assert dialog.results.topLevelItemCount() == 1 and dialog.results.topLevelItem(0).text(1) == "/b"  # type: ignore[union-attr]


def test_closing_the_window_stops_its_search(qtbot: QtBot) -> None:
    dialog = FindWindow("/", (), "bytes")
    qtbot.addWidget(dialog)
    stopped: list[bool] = []
    dialog.stop_requested.connect(lambda: stopped.append(True))
    dialog.mask_field.set_text("*")
    dialog.find_button.click()
    dialog.reject()
    assert stopped == [True]


def test_find_works_on_ftp_and_goes_to_the_file(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "wanted.txt").write_text("x", encoding="utf-8")
    (tmp_path / "other.log").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        action = window.actions_by_name["search"]
        assert action.isVisible() and action.isEnabled()  # no shell needed any more (FN-01)
        action.trigger()
        dialog = next(child for child in window.findChildren(FindWindow) if child.isVisible())
        dialog.mask_field.set_text("*.txt")
        dialog.find_button.click()
        qtbot.waitUntil(lambda: not dialog.searching)
        assert dialog.status.text() == "1 found"
        dialog.results.selectAll()
        dialog.go_button.click()
        qtbot.waitUntil(lambda: window.remote_side.folder == "/deep" and "wanted.txt" in names_on_the_right(window))
        qtbot.waitUntil(lambda: [entry.name for entry in window.remote_side.file_list.selected_entries()] == ["wanted.txt"])


def test_a_folder_deleted_with_something_found_in_it_deletes_both_without_an_error(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "old2024").mkdir()
    (tmp_path / "old2024" / "notes2024.txt").write_text("x", encoding="utf-8")
    (tmp_path / "old2024" / "other.txt").write_text("x", encoding="utf-8")
    told: list[str] = []

    def note(_parent: object, _title: str, text: str) -> None:
        told.append(text)

    monkeypatch.setattr(QMessageBox, "question", yes)
    monkeypatch.setattr(QMessageBox, "information", note)
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        dialog = FindWindow("/", (), "bytes")
        qtbot.addWidget(dialog)
        inner, folder = found("/old2024", "notes2024.txt"), found("/", "old2024", is_folder=True)
        dialog.add_found([inner, folder, found("/old2024", "other.txt")])
        window._delete_found(window.sessions[-1], [folder, inner], dialog, dialog.forget)  # the folder first: the file went with it
        qtbot.waitUntil(lambda: dialog.results.topLevelItemCount() == 0)
    assert told == [] and not (tmp_path / "old2024").exists()


def test_a_folder_downloaded_with_something_found_in_it_is_offered_once(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "a.log").write_text("x", encoding="utf-8")
    offered: list[list[str]] = []
    monkeypatch.setattr(window, "_offer", lambda _session, paths, _target, _upload: offered.append(paths))  # type: ignore[misc]
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        window.actions_by_name["search"].trigger()
        dialog = next(child for child in window.findChildren(FindWindow) if child.isVisible())
        dialog.add_found([found("/", "logs", is_folder=True), found("/logs", "a.log")])
        dialog.results.selectAll()
        dialog.download_button.click()
        dialog.close()
    assert offered == [["/logs"]]


def test_a_delete_that_ends_after_find_files_was_closed_still_reloads_the_tab(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "gone.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(QMessageBox, "question", yes)
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        qtbot.waitUntil(lambda: "gone.txt" in names_on_the_right(window))
        window.actions_by_name["search"].trigger()
        dialog = next(child for child in window.findChildren(FindWindow) if child.isVisible())
        dialog.add_found([found("/", "gone.txt")])
        dialog.results.selectAll()
        dialog.delete_button.click()  # on the tab's thread now
        dialog.close()  # deleted before the delete ends
        qtbot.waitUntil(lambda: "gone.txt" not in names_on_the_right(window))
    assert not (tmp_path / "gone.txt").exists()


def test_the_delete_question_of_a_large_result_names_twenty_and_counts_the_rest(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def no(_parent: object, _title: str, text: str) -> QMessageBox.StandardButton:
        asked.append(text)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", no)
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        dialog = FindWindow("/", (), "bytes")
        qtbot.addWidget(dialog)
        window._delete_found(window.sessions[-1], [found("/", f"f{number}.log") for number in range(500)], dialog, dialog.forget)
    assert "/f19.log" in asked[0] and "/f20.log" not in asked[0] and "and 480 more" in asked[0]


# --- the editors page of Settings --------------------------------------------------


def test_the_editors_page_keeps_order_and_leaves_out_a_program_never_named(qtbot: QtBot) -> None:
    page = EditorsEditor((Editor("*.md", "kate"),))
    qtbot.addWidget(page)
    page.add_editor()
    page.mask_field.setText("*.txt")
    page.mask_field.textEdited.emit("*.txt")
    page.program_button.setChecked(True)  # This program, and nothing typed: no editor
    assert page.chosen() == (Editor("*.md", "kate"),) and page.problem.text()
    page.command_field.setText("gedit --new-window")
    page.command_field.textEdited.emit("gedit --new-window")
    page.move_editor(-1)
    assert page.chosen() == (Editor("*.txt", "gedit --new-window"), Editor("*.md", "kate"))
    page.default_button.setChecked(True)
    assert page.chosen() == (Editor("*.txt", SYSTEM_DEFAULT), Editor("*.md", "kate"))


# --- Edit With and Open With ------------------------------------------------------


def test_edit_with_offers_each_program_once_and_is_greyed_without_one_file(qtbot: QtBot) -> None:
    holder = QWidget()
    qtbot.addWidget(holder)
    assert edit_programs((Editor("*.txt"), Editor("*.md", "kate"), Editor("*.rst", "kate"))) == [SYSTEM_DEFAULT, "kate"]
    menu = QMenu(holder)
    add_open_menus(menu, (Editor("*.md", "kate"),), None, lambda _command, _follow: None, holder)
    submenus = [action for action in menu.actions() if action.menu() is not None or action.text().startswith("Open")]
    assert submenus and all(not action.isEnabled() and action.toolTip() == ONE_FILE_TIP for action in submenus)
    chosen: list[tuple[str, bool]] = []
    menu = QMenu(holder)
    add_open_menus(menu, (Editor("*.md", "kate"),), "notes.md", lambda command, follow: chosen.append((command, follow)), holder)
    edit_with = next(action.menu() for action in menu.actions() if action.text() == "Edit With")
    assert isinstance(edit_with, QMenu)
    texts = [action.text() for action in edit_with.actions() if action.text()]
    assert texts[:2] == ["The System's Default Program", "kate"]
    edit_with.actions()[1].trigger()
    assert chosen == [("kate", True)]


# --- an edit opened with its editor, and the end of that editor ---------------------


def test_edit_opens_the_copy_with_the_editor_that_fits_in_folders_of_the_server_path(qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "www").mkdir()
    (tmp_path / "www" / "notes.md").write_text("old", encoding="utf-8")
    started: list[tuple[str, str]] = []

    class Running:
        def poll(self) -> int | None:
            return None

    def start(command: str, path: str) -> Running:
        started.append((command, path))
        return Running()

    monkeypatch.setattr(windowedit, "start_program", start)
    window.settings = replace(window.settings, editors=(Editor("*.md", "ghostwriter"),))
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/www"))
        qtbot.waitUntil(lambda: "notes.md" in names_on_the_right(window))
        select(window, "notes.md")
        window.actions_by_name["edit"].trigger()
        qtbot.waitUntil(lambda: bool(started))
    command, copy = started[0]
    assert command == "ghostwriter" and copy.endswith(os.path.join("127.0.0.1", "www", "notes.md"))
    edited = window.edited[copy]
    assert edited.process is not None and copy.startswith(edited.temporary)


class Ended:
    def poll(self) -> int | None:
        return 0


def edit_of(window: MainWindow, tmp_path: Path, seconds_ago: float) -> tuple[str, EditedFile]:
    temporary = tmp_path / "edit"
    (temporary / "host").mkdir(parents=True)
    copy = temporary / "host" / "a.txt"
    copy.write_text("x", encoding="utf-8")
    status = copy.stat()
    edited = EditedFile(session=object(), folder="/", name="a.txt", temporary=str(temporary), process=Ended(), started=time.monotonic() - seconds_ago, seen=(status.st_mtime_ns, status.st_size))  # type: ignore[arg-type]
    window.edited[str(copy)] = edited
    return str(copy), edited


def test_the_end_of_its_editor_ends_an_edit_whose_saves_are_all_on_the_server(window: MainWindow, tmp_path: Path) -> None:
    copy, edited = edit_of(window, tmp_path, 30)
    edited.saves = 1  # it saved, and that save reached the server
    window._editors_ended()
    assert copy not in window.edited and not (tmp_path / "edit").exists()


def test_an_editor_that_ended_at_once_handed_the_file_on_and_the_edit_goes_on(window: MainWindow, tmp_path: Path) -> None:
    copy, edited = edit_of(window, tmp_path, 0.5)
    window._editors_ended()
    assert copy in window.edited and edited.process is None and not edited.closed and Path(copy).exists()


def test_a_slow_launcher_that_ended_without_a_save_handed_the_file_on_and_the_edit_goes_on(window: MainWindow, tmp_path: Path) -> None:
    copy, edited = edit_of(window, tmp_path, 30)
    window._editors_ended()
    assert copy in window.edited and edited.process is None and not edited.closed and Path(copy).exists()


def test_an_editor_that_ended_with_a_save_on_its_way_ends_the_edit_once_it_arrived(window: MainWindow, tmp_path: Path) -> None:
    copy, edited = edit_of(window, tmp_path, 30)
    edited.saves = 1
    edited.unsent = True
    window._editors_ended()
    assert copy in window.edited and edited.closed  # the save still goes; then the copy goes


def test_a_save_made_as_the_editor_closed_goes_up_before_the_copy_goes(window: MainWindow, tmp_path: Path) -> None:
    copy, edited = edit_of(window, tmp_path, 30)
    Path(copy).write_text("saved and quit at once", encoding="utf-8")  # the watcher has not told it yet
    window._editors_ended()
    assert copy in window.edited and edited.closed and edited.unsent and Path(copy).exists()


def test_closing_find_files_while_it_searches_is_quiet(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    for number in range(30):
        (tmp_path / f"folder{number}").mkdir()
        (tmp_path / f"folder{number}" / "a.txt").write_text("x", encoding="utf-8")
    with ftp_server(tmp_path) as port:
        connected(qtbot, window, Connection(name="Shop", host="127.0.0.1", port=port, user=USER, protocol=FTP, start_folder="/"))
        window.actions_by_name["search"].trigger()
        dialog = next(child for child in window.findChildren(FindWindow) if child.isVisible())
        dialog.mask_field.set_text("*.txt")
        dialog.find_button.click()
        dialog.close()  # deleted at once: what the search still finds or says has no window to go to
        qtbot.waitUntil(lambda: not window.findChildren(_SearchRelay))  # it goes only once the search's end was delivered
        assert not [child for child in window.findChildren(FindWindow) if child.isVisible()]


# --- a file of this computer --------------------------------------------------------


def test_a_local_file_opens_with_the_editor_that_fits(window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[tuple[str, str]] = []
    opened: list[str] = []
    def start(command: str, path: str) -> object:
        started.append((command, path))
        return object()

    monkeypatch.setattr(windowlocal, "start_program", start)
    monkeypatch.setattr(window, "_open_local_file", opened.append)
    window.settings = replace(window.settings, editors=(Editor("*.md", "ghostwriter"),))
    window._open_local_with(str(tmp_path / "a.md"), None)
    window._open_local_with(str(tmp_path / "b.jpg"), None)
    assert started == [("ghostwriter", str(tmp_path / "a.md"))] and opened == [str(tmp_path / "b.jpg")]

