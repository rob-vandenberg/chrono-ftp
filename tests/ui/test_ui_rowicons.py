"""The icons of folders, files and links in the lists and the folder tree have the colour of the text of their row (D-126)."""

from collections.abc import Iterator
from pathlib import Path
from typing import override

import pytest
from PySide6.QtCore import QModelIndex, QSize
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication, QFileIconProvider, QStyle, QStyleOptionViewItem, QTreeView
from pytestqt.qtbot import QtBot

from chrono_ftp.connections.base import RemoteEntry
from chrono_ftp.core import colours
from chrono_ftp.core.filecolours import ColourRule
from chrono_ftp.ui import rowicons, theme
from chrono_ftp.ui.filelist import FROM_REMOTE, FileList
from chrono_ftp.ui.mainwindow import MainWindow

# --- Version ------------------------------------------------------------
__version__ = "test_ui_rowicons.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: Initial (D-126)

ENTRIES: list[RemoteEntry] = [RemoteEntry("folder", True), RemoteEntry("file.txt", False, 10), RemoteEntry("link", False, 0, link_target="file.txt", is_link=True)]
NAMES: tuple[str, ...] = ("folder", "file.txt", "link")
SIZE: QSize = QSize(48, 48)  # large enough for whole pixels of the thin lines


@pytest.fixture(autouse=True)
def look_put_back(qapp: QApplication) -> Iterator[None]:
    before = colours.in_use()
    yield
    theme.apply(qapp, before)


def ink(view: QTreeView, index: QModelIndex, selected: bool = False) -> set[str]:
    """The solid colours of the icon as the view draws it in this row."""
    option = QStyleOptionViewItem()
    option.initFrom(view)
    if selected:
        setattr(option, "state", QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Active | QStyle.StateFlag.State_Selected)
    delegate = view.itemDelegate()
    assert isinstance(delegate, rowicons.RowIcons)
    delegate.initStyleOption(option, index)
    icon = getattr(option, "icon")
    assert isinstance(icon, QIcon)
    image = icon.pixmap(SIZE, QIcon.Mode.Selected if selected else QIcon.Mode.Normal).toImage()
    return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height()) if image.pixelColor(x, y).alpha() == 255}


class NoIcons(QFileIconProvider):
    """A desktop without an icon theme."""

    @override
    def icon(self, *_asked: object) -> QIcon:
        return QIcon()


def row(view: FileList, name: str) -> QModelIndex:
    return view.files.index(view.index_of(name).row(), 0)


@pytest.mark.parametrize("look", [colours.LIGHT, colours.DARK])
def test_every_icon_has_the_colour_of_the_text_also_after_a_change_of_look(qtbot: QtBot, qapp: QApplication, look: str) -> None:
    theme.apply(qapp, colours.DARK if look == colours.LIGHT else colours.LIGHT)
    view = FileList(7, FROM_REMOTE, frozenset())
    qtbot.addWidget(view)
    view.show_entries(list(ENTRIES), False, False)
    with qtbot.waitExposed(view):
        view.show()
    theme.apply(qapp, look)
    qtbot.waitUntil(lambda: view.palette().text().color().name() == colours.TEXT)  # Qt tells the list a moment later
    for name in NAMES:
        assert ink(view, row(view, name)) == {QColor(colours.TEXT).name()}, name
        assert ink(view, row(view, name), selected=True) == {QColor(colours.ON_SELECTION).name()}, name


@pytest.mark.parametrize("colour", ["#ffee00", "#101060", "", None])
def test_on_the_right_side_they_are_readable_on_the_colour_of_the_connection(qtbot: QtBot, colour: str | None) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    side = window.remote_side
    side.file_list.show_entries(list(ENTRIES), False, False)
    side.fill_tree("/", [ENTRIES[0]])
    side.set_colour(colour)
    text = colours.ON_NOT_CONNECTED if colour is None else colours.readable_text(colour) if colour else colours.TEXT
    selected = QColor(colour).name() if colour else colours.ON_SELECTION
    for index in [row(side.file_list, name) for name in NAMES]:
        assert ink(side.file_list, index) == {QColor(text).name()}
        assert ink(side.file_list, index, selected=True) == {QColor(selected).name()}
    assert ink(side.tree, side.tree_model.index(0, 0)) == {QColor(text).name()}


def test_a_file_colour_colours_the_icon_with_its_text(qtbot: QtBot) -> None:
    view = FileList(7, FROM_REMOTE, frozenset())
    qtbot.addWidget(view)
    view.show_entries(list(ENTRIES), False, False)
    view.set_file_colours((ColourRule("*.txt", "#cc0000", ""),), True)
    assert ink(view, row(view, "file.txt")) == {"#cc0000"}


@pytest.mark.parametrize("look", [colours.LIGHT, colours.DARK])
def test_the_folder_tree_of_this_computer_has_them_too(qtbot: QtBot, qapp: QApplication, look: str) -> None:
    theme.apply(qapp, look)
    window = MainWindow()
    qtbot.addWidget(window)
    window._apply_look(look)
    tree = window.local_side.tree
    folder = window.local_side.tree_model.index(str(Path.home()))
    assert folder.isValid()
    assert ink(tree, folder) == {QColor(colours.TEXT).name()}
    assert ink(tree, folder, selected=True) == {QColor(colours.ON_SELECTION).name()}


@pytest.mark.parametrize("look", [colours.LIGHT, colours.DARK])
def test_the_arrow_of_a_narrow_toolbar_can_be_seen(qapp: QApplication, look: str) -> None:
    theme.apply(qapp, look)
    image = qapp.style().standardIcon(QStyle.StandardPixmap.SP_ToolBarHorizontalExtensionButton).pixmap(SIZE).toImage()
    solid = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height()) if image.pixelColor(x, y).alpha() == 255}
    assert solid == {QColor(colours.TEXT).name()}


def test_the_folder_tree_of_this_computer_has_room_for_them_when_the_desktop_has_no_icons(qtbot: QtBot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    model = window.local_side.tree_model
    model.setIconProvider(NoIcons())
    option = QStyleOptionViewItem()
    delegate = window.local_side.tree.itemDelegate()
    assert isinstance(delegate, rowicons.RowIcons)
    delegate.initStyleOption(option, model.index(str(Path.home())))
    assert getattr(option, "features") & QStyleOptionViewItem.ViewItemFeature.HasDecoration
    assert getattr(option, "decorationSize").width() > 0
