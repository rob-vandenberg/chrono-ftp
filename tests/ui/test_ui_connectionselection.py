"""Several connections selected in the connections window, and every action of its right-click menu acting on all of them (D-110)."""

from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QDropEvent, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
import pytest
from pytestqt.qtbot import QtBot

from chrono_ftp.config import connections
from chrono_ftp.core import credentials
from chrono_ftp.core.connection import Connection
from chrono_ftp.core.errors import CredentialError
from chrono_ftp.ui.connectionlist import ConnectionList
from tests.conftest import MemoryStore
from tests.ui.test_ui_addresses import box_text_in
from tests.ui.test_ui_connectionlist import answer_yes, note_in, place_of, shown, window_with

# --- Version ------------------------------------------------------------
__version__ = "test_ui_connectionselection.py 0.0.57"

# --- Version history ----------------------------------------------------
# v0.0.57: Initial (D-110)

ALPHA = Connection(name="Alpha", host="alpha.example.com", user="anna")
BRAVO = Connection(name="Bravo", host="bravo.example.com", port=2022)
CHARLIE = Connection(name="Charlie", host="charlie.example.com")
DELTA = Connection(name="Delta", host="delta.example.com")


def four(qtbot: QtBot) -> ConnectionList:
    window = window_with(qtbot, ALPHA, BRAVO, CHARLIE, DELTA)
    window.show()
    qtbot.waitExposed(window)
    return window


def click(window: ConnectionList, name: str, held: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> None:
    QTest.mouseClick(window.tree.viewport(), Qt.MouseButton.LeftButton, held, place_of(window, name))


def test_ctrl_and_shift_with_the_mouse_select_several(qtbot: QtBot) -> None:
    window = four(qtbot)
    click(window, "Alpha")
    click(window, "Charlie", Qt.KeyboardModifier.ControlModifier)
    assert window.tree.selected_names() == ["Alpha", "Charlie"]
    click(window, "Charlie", Qt.KeyboardModifier.ControlModifier)
    assert window.tree.selected_names() == ["Alpha"]
    click(window, "Alpha")
    click(window, "Charlie", Qt.KeyboardModifier.ShiftModifier)
    assert window.tree.selected_names() == ["Alpha", "Bravo", "Charlie"]


def test_shift_with_the_keys_and_ctrl_a_select_several(qtbot: QtBot) -> None:
    window = four(qtbot)
    click(window, "Alpha")
    window.tree.setFocus()
    QTest.keyClick(window.tree, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert window.tree.selected_names() == ["Alpha", "Bravo"]
    QTest.keyClick(window.tree, Qt.Key.Key_End, Qt.KeyboardModifier.ShiftModifier)
    assert window.tree.selected_names() == ["Alpha", "Bravo", "Charlie", "Delta"]
    click(window, "Delta")
    QTest.keyClick(window.tree, Qt.Key.Key_Home, Qt.KeyboardModifier.ShiftModifier)
    assert window.tree.selected_names() == ["Alpha", "Bravo", "Charlie", "Delta"]
    click(window, "Bravo")
    QTest.keyClick(window.tree, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert window.tree.selected_names() == ["Alpha", "Bravo", "Charlie", "Delta"]


def test_the_fields_are_greyed_and_say_how_many_are_selected(qtbot: QtBot) -> None:
    window = four(qtbot)
    window.tree.select_names(["Alpha", "Bravo", "Charlie"])
    assert not window.pages.isEnabled() and window.name.text() == ""
    assert "3 connections are selected" in window.several.text() and window.several.isVisible()
    assert not window.save_button.isEnabled()
    assert not window.use_for_new_action.isEnabled() and "one connection" in window.use_for_new_action.toolTip()
    assert all(action.isEnabled() for action in (window.connect_action, window.duplicate_action, window.delete_action, window.copy_address_action))
    click(window, "Bravo")
    assert window.pages.isEnabled() and window.name.text() == "Bravo" and not window.several.isVisible()
    assert window.use_for_new_action.isEnabled()


def test_the_delete_key_deletes_every_selected_connection_after_one_question(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, memory_store: MemoryStore) -> None:
    memory_store.passwords.update({"Alpha": "a", "Charlie": "c", "Delta": "d"})
    window = four(qtbot)
    asked: list[str] = []

    def yes(*args: object) -> QMessageBox.StandardButton:
        asked.append(str(args[2]))
        return answer_yes()

    monkeypatch.setattr(QMessageBox, "question", yes)
    window.tree.select_names(["Alpha", "Charlie"])
    window.tree.setFocus()
    QTest.keyClick(window.tree, Qt.Key.Key_Delete)
    assert len(asked) == 1 and "Delete these 2 connections?" in asked[0] and "Alpha" in asked[0] and "Charlie" in asked[0]
    assert shown(window) == ["Bravo", "Delta"]
    assert [connection.name for connection in connections.load().connections] == ["Bravo", "Delta"]
    assert memory_store.passwords == {"Delta": "d"}


def test_nothing_is_deleted_when_the_list_can_not_be_written(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, memory_store: MemoryStore) -> None:
    memory_store.passwords.update({"Alpha": "a", "Bravo": "b"})
    window = four(qtbot)
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "question", answer_yes)
    monkeypatch.setattr(QMessageBox, "information", note_in(told))

    def full_disk(*_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(connections, "save", full_disk)
    window.tree.select_names(["Alpha", "Bravo"])
    window.delete()
    assert shown(window) == ["Alpha", "Bravo", "Charlie", "Delta"]
    assert memory_store.passwords == {"Alpha": "a", "Bravo": "b"}
    assert told and "Nothing changed: the 2 connections are as they were" in told[0]


def test_connect_opens_every_selected_connection_in_the_order_of_the_list(qtbot: QtBot) -> None:
    window = four(qtbot)
    window.tree.select_names(["Delta", "Bravo"])
    with qtbot.waitSignal(window.folder_connect_requested) as signal:
        window.connect_action.trigger()
    assert signal.args == [[BRAVO, DELTA]]


def test_duplicate_copies_every_selected_connection_with_its_password(qtbot: QtBot, memory_store: MemoryStore) -> None:
    memory_store.passwords["Alpha"] = "a"
    window = four(qtbot)
    window.tree.select_names(["Alpha", "Bravo"])
    window.duplicate_action.trigger()
    assert [connection.name for connection in connections.load().connections][-2:] == ["Alpha (copy)", "Bravo (copy)"]
    assert memory_store.passwords["Alpha (copy)"] == "a"
    assert window.tree.selected_names() == ["Alpha (copy)", "Bravo (copy)"]


def test_copy_the_address_puts_one_address_per_line(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    window = four(qtbot)
    monkeypatch.setattr(QMessageBox, "exec", box_text_in([]))  # the address shown whole, answered
    window.tree.select_names(["Alpha", "Bravo"])
    window.copy_address_action.trigger()
    lines = QGuiApplication.clipboard().text().splitlines()
    assert len(lines) == 2 and "alpha.example.com" in lines[0] and "bravo.example.com:2022" in lines[1]


def test_a_right_click_inside_the_selection_keeps_it_and_outside_chooses_that_row(qtbot: QtBot) -> None:
    window = four(qtbot)
    window.tree.select_names(["Alpha", "Bravo"])
    menu = window.menu_for(place_of(window, "Bravo"))
    assert menu is not None
    assert window.tree.selected_names() == ["Alpha", "Bravo"]
    window.menu_for(place_of(window, "Delta"))
    assert window.tree.selected_names() == ["Delta"]


def test_several_connections_dragged_onto_a_folder_all_move_into_it(qtbot: QtBot) -> None:
    window = window_with(qtbot, ALPHA, BRAVO, Connection(name="Work/Mail", host="mail.example.com"))
    window.show()
    qtbot.waitExposed(window)
    window.tree.select_names(["Alpha", "Bravo"])
    item = window.tree.item_of("Work/Mail")
    parent = item.parent() if item is not None else None
    assert parent is not None
    folder = window.tree.visualItemRect(parent).center()
    event = QDropEvent(QPoint(folder.x(), folder.y()), Qt.DropAction.MoveAction, QMimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.tree.dropEvent(event)
    assert sorted(connection.name for connection in connections.load().connections) == ["Work/Alpha", "Work/Bravo", "Work/Mail"]


def test_a_password_store_that_does_not_answer_is_told_once_for_several_copies(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    window = four(qtbot)
    told: list[str] = []

    def no_answer(_old: str, _new: str) -> None:
        raise CredentialError("Your password store did not answer.")

    monkeypatch.setattr(credentials, "copied", no_answer)
    monkeypatch.setattr(QMessageBox, "information", note_in(told))
    window.tree.select_names(["Alpha", "Bravo", "Charlie"])
    window.duplicate_action.trigger()
    assert len(told) == 1 and "Your password store did not answer." in told[0]  # once, not once per copy
    assert [connection.name for connection in connections.load().connections][-3:] == ["Alpha (copy)", "Bravo (copy)", "Charlie (copy)"]
