"""Settings > General (D-113): Language, Theme, UI scaling and Row height at the top of the page; the UI scaling and the row height in
use on every window, at the start and at once while the settings window shows them, Cancel putting back what is kept; the list of
pages keeping its width."""

import json
from collections.abc import Callable, Generator

import pytest
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QDialog, QFormLayout, QGroupBox, QLabel, QListWidget, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout
from pytestqt.qtbot import QtBot

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config.settings import TREE_HIDDEN, TREE_LEFT, COMPACT, NORMAL_ROWS, ROOMY, ROW_HEIGHTS, STANDARD_SCALE, Settings
from chrono_ftp.core import colours, language, platforms
from chrono_ftp.ui import scaling, theme
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.queueview import QueueView
from chrono_ftp.ui.settingsdialog import DEFAULT_LANGUAGE_NAME, LANGUAGE_LATER_TEXT, SettingsDialog
from tests.ui.test_ui_sessions import window

# --- Version ------------------------------------------------------------
__version__ = "test_ui_appearance.py 0.0.63"

# --- Version history ----------------------------------------------------
# v0.0.63: Every setting takes effect at once and Cancel puts it back; a window scales up and down with the UI scaling
# v0.0.61: Initial release: the General page's Language, Theme, UI scaling and Row height, and the page list's width (D-113)

__all__ = ["window"]  # the fixture, used by name

WIDER: int = 200  # how much wider the settings window is made


@pytest.fixture(autouse=True)
def standard_size(qapp: QApplication) -> Generator[None]:
    """The program's style, as the program starts with it; afterwards 100 % and Compact again, so no later test sees this one's size."""
    theme.apply(qapp)
    yield
    scaling.set_scale(qapp, STANDARD_SCALE)
    scaling.set_row_height(qapp, COMPACT)


def test_the_ui_scaling_and_the_row_height_are_kept_and_a_bad_value_gives_the_standard() -> None:
    saved_settings.save(Settings(ui_scale=150, row_height=ROOMY))
    assert (saved_settings.load().ui_scale, saved_settings.load().row_height) == (150, ROOMY)
    file = platforms.config_folder() / platforms.SETTINGS_FILE_NAME
    for scale, rows in ((300, "huge"), (152, 7), (True, None), ("150", ROOMY.upper())):
        file.write_text(json.dumps({"ui_scale": scale, "row_height": rows}), encoding="utf-8")
        loaded = saved_settings.load()
        assert (loaded.ui_scale, loaded.row_height) == (STANDARD_SCALE, COMPACT)


def test_the_general_page_starts_with_language_theme_ui_scaling_and_row_height(qtbot: QtBot) -> None:
    dialog = SettingsDialog(Settings(look=colours.DARK, ui_scale=125, row_height=NORMAL_ROWS))
    qtbot.addWidget(dialog)
    page = dialog.pages.widget(0)
    assert page is not None
    general = page.findChild(QGroupBox)
    assert general is not None
    form = general.layout()
    assert isinstance(form, QFormLayout)
    labels: list[str] = []
    for row in range(form.rowCount()):
        item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
        label = item.widget() if item is not None else None
        if isinstance(label, QLabel) and label.text():
            labels.append(label.text())
    assert labels == ["Language", "Theme", "UI scaling", "Row height", "Folder tree", "Keys", "Title bar", "Stored data"]
    assert [button.text() for button in dialog.look_buttons.values()] == ["Dark", "Light", "Follow the system"]
    assert dialog.look_buttons[colours.DARK].isChecked()  # a look kept by an earlier version is the same theme now
    assert (dialog.scale.value(), dialog.scale_text.text(), dialog.chosen_rows()) == (125, "125 %", NORMAL_ROWS)
    assert dialog.language.itemText(0) == DEFAULT_LANGUAGE_NAME and dialog.language.itemData(0) == language.DEFAULT_LANGUAGE


def test_a_language_that_has_no_file_any_more_is_kept_and_a_change_says_it_comes_at_the_next_start(qtbot: QtBot) -> None:
    dialog = SettingsDialog(Settings(language="nl"))  # chosen once; its file is not in this program
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.language.currentData() == "nl" and not dialog.language_later.isVisible()
    dialog.language.setCurrentIndex(dialog.language.findData(language.DEFAULT_LANGUAGE))
    assert dialog.language_later.isVisible() and dialog.language_later.text() == LANGUAGE_LATER_TEXT
    assert dialog.chosen().language == language.DEFAULT_LANGUAGE


def _row_heights(qapp: QApplication, height: Callable[[], int]) -> list[int]:
    found: list[int] = []
    for rows in ROW_HEIGHTS:
        scaling.set_row_height(qapp, rows)
        qapp.processEvents()
        found.append(height())
    return found


def test_each_row_height_gives_every_kind_of_list_taller_rows_than_the_one_before(qtbot: QtBot, qapp: QApplication, window: MainWindow) -> None:
    names = QListWidget()
    names.addItems(["one", "two"])
    tree = QTreeWidget()
    tree.addTopLevelItem(QTreeWidgetItem(["one"]))
    queue = QueueView()
    queue.setRowCount(2)
    for part in (names, tree, queue):
        qtbot.addWidget(part)
        part.show()
    files = window.local_side.file_list
    assert files.model().rowCount(files.rootIndex()) > 0  # the folder this window shows has a row to measure
    for part, height in ((names, lambda: names.sizeHintForRow(0)), (tree, lambda: tree.sizeHintForRow(0)), (queue, lambda: queue.rowHeight(0)),
                         (files, lambda: files.visualRect(files.model().index(0, 0, files.rootIndex())).height())):
        compact, normal, roomy = _row_heights(qapp, height)
        assert compact < normal < roomy, part
    assert scaling.row_room() == scaling.scaled(scaling.ROW_ROOM[ROOMY])


def test_the_ui_scaling_kept_in_the_settings_is_in_use_from_the_start(qtbot: QtBot, qapp: QApplication) -> None:
    button = QPushButton("OK")
    qtbot.addWidget(button)
    at_standard = (qapp.font().pointSizeF(), button.sizeHint().height(), scaling.scaled(16))
    saved_settings.save(Settings(ui_scale=150, row_height=ROOMY))
    started = MainWindow()
    qtbot.addWidget(started)
    qapp.processEvents()
    assert (scaling.scale(), scaling.row_height()) == (150, ROOMY)
    assert qapp.font().pointSizeF() == pytest.approx(at_standard[0] * 1.5)
    assert button.sizeHint().height() >= at_standard[1] * 1.4  # the button, not only its text: its padding grows along
    assert scaling.scaled(16) == 24 and at_standard[2] == 16
    started.close()


def _choose_in_the_window(window: MainWindow, monkeypatch: pytest.MonkeyPatch, ok: bool) -> list[tuple[int, str, str]]:
    """The settings window with 150 %, Roomy and Light chosen, as a person does; what was in use while it stood open, and OK or Cancel."""
    seen: list[tuple[int, str, str]] = []

    def chosen_then_closed(dialog: SettingsDialog) -> int:
        dialog.scale.setValue(150)
        dialog.row_height.setCurrentIndex(dialog.row_height.findData(ROOMY))
        dialog.look_buttons[colours.LIGHT].click()
        QApplication.processEvents()  # a change is put in use right after the field has taken it in
        seen.append((scaling.scale(), scaling.row_height(), colours.in_use()))
        return (SettingsDialog.DialogCode.Accepted if ok else SettingsDialog.DialogCode.Rejected).value

    monkeypatch.setattr(SettingsDialog, "exec", chosen_then_closed)
    window.open_settings()
    return seen


def test_the_settings_window_shows_scaling_row_height_and_theme_at_once_and_cancel_puts_them_back(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    window.settings = Settings(look=colours.DARK)
    window.show_appearance(colours.DARK, STANDARD_SCALE, COMPACT)
    assert _choose_in_the_window(window, monkeypatch, ok=False) == [(150, ROOMY, colours.LIGHT)]
    assert (scaling.scale(), scaling.row_height(), colours.in_use()) == (STANDARD_SCALE, COMPACT, colours.DARK)
    assert saved_settings.load().ui_scale == STANDARD_SCALE  # nothing written


def test_ok_in_the_settings_window_keeps_scaling_row_height_and_theme(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    window.settings = Settings(look=colours.DARK)
    window.show_appearance(colours.DARK, STANDARD_SCALE, COMPACT)
    _choose_in_the_window(window, monkeypatch, ok=True)
    assert (scaling.scale(), scaling.row_height(), colours.in_use()) == (150, ROOMY, colours.LIGHT)
    kept = saved_settings.load()
    assert (kept.ui_scale, kept.row_height, kept.look) == (150, ROOMY, colours.LIGHT)


def test_the_list_of_pages_keeps_its_width_and_a_wider_window_gives_the_room_to_the_page(qtbot: QtBot, qapp: QApplication) -> None:
    dialog = SettingsDialog(Settings())
    qtbot.addWidget(dialog)
    narrow = dialog.minimumSizeHint().width()  # widths that fit on any screen: a window is never wider than its screen
    dialog.resize(narrow, 500)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.pages.width() > 0)
    list_width, page_width = dialog.page_list.width(), dialog.pages.width()
    dialog.resize(narrow + WIDER, 500)
    qtbot.waitUntil(lambda: dialog.pages.width() != page_width)
    assert dialog.page_list.width() == list_width
    assert dialog.pages.width() == page_width + WIDER
    longest = max(dialog.page_list.fontMetrics().horizontalAdvance(dialog.page_list.item(row).text()) for row in range(dialog.page_list.count()))
    scaling.set_scale(qapp, 150)
    qapp.processEvents()
    assert dialog.page_list.width() > list_width and dialog.page_list.width() > longest * 1.4  # its names still fit at a larger scale


def test_every_setting_takes_effect_at_once_and_cancel_puts_it_back(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    window.settings = Settings(tree_place=TREE_LEFT, show_hidden=True)
    window._apply_settings()
    tree = window.local_side.tree
    seen: list[tuple[bool, bool]] = []

    def changed_then_cancelled(dialog: SettingsDialog) -> int:
        dialog.tree_place.setCurrentIndex(dialog.tree_place.findData(TREE_HIDDEN))
        dialog.show_hidden.click()
        QApplication.processEvents()
        seen.append((tree.isHidden(), window.settings.show_hidden))
        return SettingsDialog.DialogCode.Rejected.value

    monkeypatch.setattr(SettingsDialog, "exec", changed_then_cancelled)
    window.open_settings()
    assert seen == [(True, False)]  # both in use while the window stood open
    assert (tree.isHidden(), window.settings.tree_place, window.settings.show_hidden) == (False, TREE_LEFT, True)


def test_a_window_scales_up_and_back_down_and_keeps_a_size_given_by_hand(qtbot: QtBot, qapp: QApplication) -> None:
    dialog = QDialog()  # small, so it fits the test's screen at every scale tried: a window never takes more than 90 % of its screen
    QVBoxLayout(dialog).addWidget(QLabel("A dialog"))
    dialog.resize(300, 200)
    qtbot.addWidget(dialog)
    dialog.show()
    found = dialog.findChild(scaling.WindowSize)
    assert found is not None  # every window but the main window has one
    sizer: scaling.WindowSize = found

    def scaled_to(percent: int) -> QSize:
        scaling.set_scale(qapp, percent)
        qapp.processEvents()  # the scale reaches the window
        qtbot.waitUntil(lambda: not sizer.fitting)  # and the window is set to its size at that scale
        return dialog.size()

    natural = scaled_to(STANDARD_SCALE)
    assert natural == QSize(300, 200)
    assert scaled_to(150) == QSize(450, 300)
    assert scaled_to(STANDARD_SCALE) == natural  # back down, not only up
    given = natural + QSize(40, 0)
    dialog.resize(given)
    qapp.processEvents()
    assert scaled_to(120).width() == round(given.width() * 1.2)
