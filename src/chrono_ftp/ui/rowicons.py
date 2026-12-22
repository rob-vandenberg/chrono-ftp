"""The icons of folders, files and links in the file lists and the folder trees: the program's own, in the colour of the text of their
row (D-126)."""

from pathlib import PurePath
from typing import cast, override

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize
from PySide6.QtGui import QIcon, QPalette
from PySide6.QtWidgets import QApplication, QFileSystemModel, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from chrono_ftp.ui import icons

# --- Version ------------------------------------------------------------
__version__ = "rowicons.py 1.0.76"

# --- Version history ----------------------------------------------------
# v1.0.76: Initial: before, these icons came from the desktop's icon theme, and a dark theme's white folders stayed white on the light
#          look (D-126)

FOLDER: str = "folder-symbolic"
FILE: str = "view-pages-single"
LINK: str = "link"
DRIVE: str = "drive-harddisk"
ROW_ICONS: tuple[str, ...] = (FOLDER, FILE, LINK)


class RowIcons(QStyledItemDelegate):
    """Draws a row as before, with its icon in the colour its text has: a connection's colour, a file colour, a selected row and a
    dropped connection each have a text colour of their own."""

    @override
    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> None:
        super().initStyleOption(option, index)
        name = cast(QIcon, option.icon).name()  # the stub of QStyleOption gives its fields no type
        if name in ROW_ICONS:  # else no icon, or the thumbnail of a picture
            self.draw_with(option, name)

    def draw_with(self, option: QStyleOptionViewItem, name: str) -> None:
        state = cast(QStyle.StateFlag, option.state)
        role = QPalette.ColorRole.HighlightedText if state & QStyle.StateFlag.State_Selected else QPalette.ColorRole.Text
        group = QPalette.ColorGroup.Normal if state & QStyle.StateFlag.State_Active else QPalette.ColorGroup.Inactive
        ink = cast(QPalette, option.palette).color(group, role).name()
        setattr(option, "icon", icons.icon(name, ink))
        features = cast(QStyleOptionViewItem.ViewItemFeature, option.features)
        if not features & QStyleOptionViewItem.ViewItemFeature.HasDecoration:
            # The desktop has no icon for it, so Qt kept no room: ours is there all the same.
            setattr(option, "features", features | QStyleOptionViewItem.ViewItemFeature.HasDecoration)
            pixels = QApplication.style().pixelMetric(QStyle.PixelMetric.PM_SmallIconSize)
            setattr(option, "decorationSize", QSize(pixels, pixels))


class ComputerRowIcons(RowIcons):
    """For the folder tree of this computer: Qt reads its folders on a thread of its own and gives each the icon of the desktop, so the
    program's own icon is put in its place here, where the row is drawn."""

    @override
    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> None:
        super().initStyleOption(option, index)
        model = index.model()
        if isinstance(model, QFileSystemModel):
            path = PurePath(model.filePath(model.index(index.row(), index.column(), index.parent())))
            self.draw_with(option, DRIVE if path.parent == path else FOLDER)  # on Windows the tree starts with the drives
