"""The top row in a narrow window and with many tabs (D-125): first the texts of the toolbar go, then the tabs behind the active one are
cut off, then the last buttons go behind the arrow; the active tab always shows its whole name."""

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QHelpEvent, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QTabBar, QToolButton, QToolTip
from pytestqt.qtbot import QtBot

from chrono_ftp.config import settings as saved_settings
from chrono_ftp.config.settings import ToolbarChoices
from chrono_ftp.core import colours
from chrono_ftp.ui import scaling, windownavigation
from chrono_ftp.ui.mainwindow import MainWindow
from chrono_ftp.ui.windowbase import CENTRE_MARGIN

# --- Version ------------------------------------------------------------
__version__ = "test_ui_toprow.py 1.0.77"

# --- Version history ----------------------------------------------------
# v1.0.77: New Tab and All Tabs without their texts, the triangle, and a window that never grows for the name of a tab (D-125)
# v1.0.76: Initial (D-125)

LONG: str = "rocky9.technical.example.com"
ICON_ONLY: Qt.ToolButtonStyle = Qt.ToolButtonStyle.ToolButtonIconOnly


def shown_window(qtbot: QtBot) -> MainWindow:
    window = MainWindow()
    qtbot.addWidget(window)
    with qtbot.waitExposed(window):
        window.show()
    settled()
    return window


def resized(qtbot: QtBot, window: MainWindow, tabs: int, bar: int) -> None:
    """The window just wide enough for this width of tabs and of the toolbar: every computer has its own font."""
    row = window.top_row
    beside = row._beside_with_texts if bar >= texts(window) else row._beside_with_icons
    width = max(tabs + row._spacing() + beside + bar + 2 * CENTRE_MARGIN, window.minimumSizeHint().width())
    window.resize(width, 700)
    qtbot.waitUntil(lambda: window.width() == width)
    settled()


def settled() -> None:
    for _round in range(3):
        QApplication.sendPostedEvents()
        QApplication.processEvents()


def texts(window: MainWindow) -> int:
    return window.top_row._with_texts.width()


def only_icons(window: MainWindow) -> int:
    return window.top_row._with_icons.width()


def natural(window: MainWindow) -> int:
    return window.tab_bar.natural_width()


def add_tabs(window: MainWindow, *names: str) -> None:
    """Only the tabs, without a connection: the row looks at nothing else. The window's own answer to another tab is left out."""
    window.tab_bar.currentChanged.disconnect(window._tab_changed)
    for name in names:
        window.tab_bar.addTab(name)
    settled()


def button(window: MainWindow, name: str) -> QToolButton:
    found = window.general_bar.widgetForAction(window.actions_by_name[name])
    assert isinstance(found, QToolButton)
    return found


def whole(window: MainWindow, index: int) -> bool:
    """The tab has room for its whole name, shows it, and all of it is inside the bar."""
    bar = window.tab_bar
    place = bar.tabRect(index)
    return bar.shown_text(index) == bar.tabText(index) and place.width() >= bar.tabSizeHint(index).width() and bar.rect().contains(place)


def arrows(window: MainWindow) -> bool:
    return any(part.isVisible() for part in window.tab_bar.findChildren(QToolButton, options=Qt.FindChildOption.FindDirectChildrenOnly) if part.arrowType() != Qt.ArrowType.NoArrow)


def behind_the_arrow(window: MainWindow) -> list[str]:
    return [name for name, action in window.actions_by_name.items() if action in window.general_bar.actions() and action.isVisible() and not button(window, name).isVisible()]


def test_the_window_can_be_made_narrow(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    assert window.top_row.minimumSizeHint().width() < only_icons(window) + window.top_row._beside_with_icons < texts(window)
    assert window.minimumSizeHint().width() < texts(window)


def test_a_wide_window_shows_the_texts_and_a_narrow_one_only_the_icons(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    resized(qtbot, window, 0, texts(window))
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    height = window.top_row.height()
    resized(qtbot, window, 0, texts(window) - 20)
    assert button(window, "settings").toolButtonStyle() == ICON_ONLY and behind_the_arrow(window) == []
    assert window.top_row.height() == height  # nothing below jumps
    resized(qtbot, window, 0, texts(window))
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon


def test_the_first_window_is_wide_enough_for_the_texts(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon and behind_the_arrow(window) == []


def test_a_text_the_person_chose_gives_way_too_and_stays_chosen(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    chosen = ToolbarChoices(text_under=("top/settings",))
    window._toolbars_chosen(chosen)
    window.toolbars.apply(chosen)
    settled()
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextUnderIcon
    resized(qtbot, window, 0, texts(window) - 20)
    assert button(window, "settings").toolButtonStyle() == ICON_ONLY
    assert window.toolbars.choices == chosen and saved_settings.load().toolbars == chosen
    resized(qtbot, window, 0, texts(window))
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextUnderIcon


def test_the_last_buttons_go_behind_the_arrow_only_when_the_icons_do_not_fit(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, LONG)
    resized(qtbot, window, natural(window), only_icons(window))
    assert behind_the_arrow(window) == [] and whole(window, 0)
    resized(qtbot, window, natural(window), only_icons(window) - 60)
    hidden = behind_the_arrow(window)
    assert hidden and hidden[-1] == "settings" and whole(window, 0) and not arrows(window)
    menus = [menu for menu in window.general_bar.findChildren(QMenu) if "Settings" in [action.text() for action in menu.actions()]]
    assert len(menus) == 1  # the arrow opens them, with their names


@pytest.mark.parametrize("others", [0, 5])
def test_a_window_too_narrow_for_the_active_tab_cuts_its_name_off_and_keeps_its_width(qtbot: QtBot, others: int) -> None:
    window = shown_window(qtbot)
    add_tabs(window, "a", *["b"] * others)
    window.resize(1, 700)
    settled()
    narrowest = window.width()
    window.tab_bar.setTabText(0, LONG * 4)  # as when a folder with a long name opens
    settled()
    assert window.width() == narrowest and window.minimumSizeHint().width() <= narrowest
    bar = window.tab_bar
    assert bar.shown_text(0).endswith("…") and bar.shown_text(0).startswith(LONG[:4])
    cross = bar.tabButton(0, QTabBar.ButtonPosition.RightSide)
    assert cross is not None and bar.rect().contains(cross.geometry())
    assert (in_view(window, cut_off=True) if others else not arrows(window))
    assert bar.geometry().right() < window.new_tab_button.x() and window.all_tabs_button.geometry().right() < window.general_bar.x()
    assert "settings" in behind_the_arrow(window)  # the buttons gave way before the name did
    resized(qtbot, window, bar.least_width(), window.top_row._arrow)
    assert whole(window, 0)


def test_the_buttons_beside_the_tabs_lose_their_texts_with_the_toolbar(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    window = shown_window(qtbot)
    beside = (window.new_tab_button, window.all_tabs_button)
    resized(qtbot, window, 0, texts(window))
    assert [part.toolButtonStyle() for part in beside] == [Qt.ToolButtonStyle.ToolButtonTextBesideIcon] * 2
    resized(qtbot, window, 0, texts(window) - 20)
    assert [part.toolButtonStyle() for part in beside] == [ICON_ONLY] * 2
    told: list[str] = []

    def noted(_place: QPoint, text: str, *_more: object) -> None:
        told.append(text)

    monkeypatch.setattr(QToolTip, "showText", noted)
    for part in beside:
        QApplication.sendEvent(part, QHelpEvent(QEvent.Type.ToolTip, QPoint(2, 2), part.mapToGlobal(QPoint(2, 2))))
    assert told == [f"New Tab\n{beside[0].toolTip()}", f"All Tabs\n{beside[1].toolTip()}"]
    resized(qtbot, window, 0, texts(window))
    assert [part.toolButtonStyle() for part in beside] == [Qt.ToolButtonStyle.ToolButtonTextBesideIcon] * 2


@pytest.mark.parametrize(("mode", "colour"), [(QIcon.Mode.Normal, "TEXT"), (QIcon.Mode.Disabled, "DISABLED_TEXT")])
def test_all_tabs_has_a_triangle_that_points_down(qtbot: QtBot, mode: QIcon.Mode, colour: str) -> None:
    window = shown_window(qtbot)
    size = window.all_tabs_button.iconSize()
    assert size.width() > size.height()
    image = window.all_tabs_button.icon().pixmap(size * 4, mode).toImage()
    side = image.height()
    solid = {y: [x for x in range(side, image.width()) if image.pixelColor(x, y).alpha() == 255] for y in range(side)}
    rows = [found for _y, found in sorted(solid.items()) if found]
    assert len(rows) > 3 and len(rows[0]) > len(rows[len(rows) // 2]) > len(rows[-1])  # wide above, a point below
    assert image.pixelColor(rows[0][0], next(y for y, found in sorted(solid.items()) if found)).name() == getattr(colours, colour)


def test_beside_one_short_tab_there_is_still_a_place_for_the_menu_of_the_workspaces(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, "a")
    assert whole(window, 0) and window.tab_bar.tabAt(QPoint(window.tab_bar.width() - 1, 5)) == -1


def test_with_many_tabs_the_texts_go_first(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, *[f"{number}.{LONG}" for number in range(5)])
    resized(qtbot, window, natural(window), texts(window) - 20)
    assert all(whole(window, index) for index in range(5)) and button(window, "settings").toolButtonStyle() == ICON_ONLY
    window.tab_bar.removeTab(4)
    settled()
    assert button(window, "settings").toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon


def test_the_active_tab_is_whole_and_the_others_are_cut_off(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, *[f"{number}.{LONG}" for number in range(6)])
    resized(qtbot, window, natural(window) * 3 // 4, only_icons(window))
    for active in (0, 3, 5, 0):
        window.tab_bar.setCurrentIndex(active)
        settled()
        assert whole(window, active) and not arrows(window)
        assert all(window.tab_bar.shown_text(index).endswith("…") for index in range(6) if index != active)
        assert behind_the_arrow(window) == []


def in_view(window: MainWindow, cut_off: bool = False) -> bool:
    """The active tab is whole (or only its name is cut off), its cross too: no part of it is under the scroll arrows."""
    bar = window.tab_bar
    scrollers = [part for part in bar.findChildren(QToolButton, options=Qt.FindChildOption.FindDirectChildrenOnly) if part.arrowType() != Qt.ArrowType.NoArrow]
    return arrows(window) and (cut_off or whole(window, bar.currentIndex())) and bar.tabRect(bar.currentIndex()).right() < min(part.x() for part in scrollers)


def test_with_more_tabs_than_fit_the_arrows_come_and_the_active_tab_stays_whole(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, *[f"{number}.{LONG}" if number % 2 else f"{number}.short" for number in range(20)])
    window.tab_bar.setCurrentIndex(19)  # the longest name: the window has room for each of them
    for tabs in (window.tab_bar.least_width(), window.tab_bar.least_width() * 2):
        resized(qtbot, window, tabs, only_icons(window))
        for active in (0, 19, 10, 3, 1, 2):
            window.tab_bar.setCurrentIndex(active)
            settled()
            assert in_view(window), (tabs, active)
        window.tab_bar.setTabText(2, "another folder on " + LONG)  # another folder makes the name longer
        settled()
        assert in_view(window)
        window.tab_bar.setTabText(2, "2.short")


def test_the_arrows_that_just_come_do_not_cover_the_active_tab(qtbot: QtBot) -> None:
    window = shown_window(qtbot)
    add_tabs(window, *[f"{number}.{LONG}" for number in range(5)], "x.example.com")
    window.tab_bar.setCurrentIndex(0)
    shortest = sum(window.tab_bar.minimumTabSizeHint(index).width() for index in range(6))
    resized(qtbot, window, shortest - 5, only_icons(window))
    for active in (5, 0, 5):
        window.tab_bar.setCurrentIndex(active)
        settled()
        assert whole(window, active) and (not arrows(window) or in_view(window))


@pytest.mark.parametrize("percent", [75, 150])
def test_the_row_follows_the_ui_scaling(qtbot: QtBot, qapp: QApplication, percent: int) -> None:
    window = shown_window(qtbot)
    add_tabs(window, *[f"{number}.{LONG}" for number in range(6)])
    try:
        scaling.set_scale(qapp, percent)
        settled()
        settled()
        assert whole(window, window.tab_bar.currentIndex()) and window.general_bar.geometry().right() <= window.top_row.width()
        assert window.general_bar.x() > window.all_tabs_button.geometry().right()
    finally:
        scaling.set_scale(qapp, scaling.STANDARD_SCALE)


def test_a_button_without_its_text_says_its_name(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    window = shown_window(qtbot)
    resized(qtbot, window, 0, texts(window) - 20)
    told: list[str] = []

    def noted(_place: QPoint, text: str, *_more: object) -> None:
        told.append(text)

    monkeypatch.setattr(QToolTip, "showText", noted)
    stop_all = button(window, "stop_all")
    QApplication.sendEvent(stop_all, QHelpEvent(QEvent.Type.ToolTip, QPoint(2, 2), stop_all.mapToGlobal(QPoint(2, 2))))
    assert told == [f"Stop All\n{stop_all.toolTip()}"]


def test_the_menu_of_a_button_behind_the_arrow_opens_at_the_arrow(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    window = shown_window(qtbot)
    places: list[QPoint] = []

    def noted(_menu: QMenu, place: QPoint) -> None:
        places.append(place)

    monkeypatch.setattr(windownavigation, "open_menu", noted)
    window.show_profiles()
    shown = button(window, "profiles")
    assert places == [shown.mapToGlobal(shown.rect().bottomLeft())]
    add_tabs(window, LONG * 2)
    resized(qtbot, window, natural(window), window.top_row._arrow)
    assert "profiles" in behind_the_arrow(window)
    window.show_profiles()
    bar = window.general_bar
    assert bar.mapToGlobal(QPoint(0, 0)).x() <= places[1].x() <= bar.mapToGlobal(QPoint(bar.width(), 0)).x()
