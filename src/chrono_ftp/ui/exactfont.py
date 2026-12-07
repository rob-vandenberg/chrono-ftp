"""Text exactly as large as the UI scaling asks (D-114), ported in full from Chrono Rename's exact_font.cpp.

Qt draws a font in whole pixels only, so 80 % and 85 % can be the same text. The program's own fonts, Noto Sans and Noto Sans Mono,
come out at every size: the next whole size is drawn from a copy of the font, in memory, that says of itself how much larger or smaller
it is (its units to the em). Fonts that are not the program's own come out in whole pixels."""

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase, QFontInfo, QFontMetricsF
from PySide6.QtWidgets import QApplication, QFontDialog, QListView, QWidget

# --- Version ------------------------------------------------------------
__version__ = "exactfont.py 0.0.65"

# --- Version history ----------------------------------------------------
# v0.0.65: Initial release, ported from Chrono Rename's exact_font.cpp 0.0.2 (D-114)

FONT_FOLDER: Path = Path(__file__).resolve().parent / "resources" / "fonts"
FAMILY: str = "Noto Sans"  # the font of all text of the program
MONO_FAMILY: str = "Noto Sans Mono"  # where every letter is as wide as the next: the log, the licence
FILES: dict[str, tuple[str, ...]] = {
    FAMILY: ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf"),
    MONO_FAMILY: ("NotoSansMono-Regular.ttf",),
}
HEADER_SIZE: int = 12
RECORD_SIZE: int = 16
UNITS_PLACE: int = 18  # in the table "head"
MAC_STYLE_PLACE: int = 44  # in the table "head": its last bit says bold
SMALLEST_UNITS: int = 16
LARGEST_UNITS: int = 16384
CLOSE_ENOUGH: float = 0.01  # what a size may be beside its exact one; a hundredth of a pixel cannot be seen
POINTS_PER_INCH: float = 72.0
_COPY_NAME: re.Pattern[str] = re.compile(r"^Noto Sans( Mono)? \d+u\b")  # also one that was let go, which the list of fonts may still hold


@dataclass
class _Copy:
    family: str  # it is a copy of
    factor: float = 1.0
    ids: list[int] = field(default_factory=list[int])
    last_asked: int = 0  # the scale it was asked for at, counted


class _State:
    copies: dict[str, _Copy] = {}
    times_scaled: int = 0
    loaded: bool = False


def load_fonts() -> None:
    """The program's own fonts, for Qt to draw with; once."""
    if _State.loaded:
        return
    _State.loaded = True
    for files in FILES.values():
        for name in files:
            QFontDatabase.addApplicationFont(str(FONT_FOLDER / name))


def program_font(font: QFont) -> QFont:
    """The program's font in place of the desktop's, at the same size: Noto Sans."""
    load_fonts()
    own = QFont(font)
    own.setFamily(FAMILY)
    return own


def mono_font(font: QFont) -> QFont:
    """Noto Sans Mono at the size of this font."""
    load_fonts()
    own = QFont(font)
    own.setFamily(MONO_FAMILY)
    own.setStyleHint(QFont.StyleHint.Monospace)
    return own


def _files_of(family: str) -> list[Path]:
    return [FONT_FOLDER / name for name in FILES.get(family, ())]


def is_copy_name(name: str) -> bool:
    return _COPY_NAME.match(name) is not None


@dataclass
class _Table:
    tag: bytes
    content: bytes


def _tables_of(file: bytes) -> list[_Table]:
    tables: list[_Table] = []
    if len(file) < HEADER_SIZE:
        return tables
    (count,) = struct.unpack_from(">H", file, 4)
    for index in range(count):
        place = HEADER_SIZE + index * RECORD_SIZE
        if place + RECORD_SIZE > len(file):
            return []
        offset, length = struct.unpack_from(">II", file, place + 8)
        if offset + length > len(file):
            return []
        tables.append(_Table(file[place:place + 4], file[offset:offset + length]))
    return tables


def units_of_font(file: bytes) -> int:
    for table in _tables_of(file):
        if table.tag == b"head" and len(table.content) >= UNITS_PLACE + 2:
            return struct.unpack_from(">H", table.content, UNITS_PLACE)[0]
    return 0


def _utf16(text: str) -> bytes:
    return b"".join(struct.pack(">H", ord(character)) for character in text)


def _name_table(family: str, bold: bool) -> bytes:
    """The names of the font: its family, its style, and both together."""
    style = "Bold" if bold else "Regular"
    together = (family + "-" + style).replace(" ", "")
    names = [(1, _utf16(family)), (2, _utf16(style)), (3, _utf16(together)), (4, _utf16(family + " " + style)), (6, _utf16(together))]
    table = struct.pack(">HHH", 0, len(names), 6 + 12 * len(names))
    texts = b""
    for name_id, text in names:
        table += struct.pack(">HHHHHH", 3, 1, 0x409, name_id, len(text), len(texts))
        texts += text
    return table + texts


def font_with_units(file: bytes, units: int, family: str) -> bytes:
    """The font file with this many units to its size instead of its own, under this name. Empty when it is no such file."""
    tables = _tables_of(file)
    own = units_of_font(file)
    if own == 0 or units < SMALLEST_UNITS or units > LARGEST_UNITS:
        return b""
    bold = False
    tables = [table for table in tables if table.tag != b"DSIG"]
    for table in tables:
        if table.tag == b"head":
            bold = len(table.content) > MAC_STYLE_PLACE + 1 and (table.content[MAC_STYLE_PLACE + 1] & 1) != 0
            table.content = table.content[:UNITS_PLACE] + struct.pack(">H", units) + table.content[UNITS_PLACE + 2:]
    for table in tables:
        if table.tag == b"name":
            table.content = _name_table(family, bold)
    result = file[:4] + struct.pack(">H", len(tables)) + file[6:12]  # what only speeds up looking for a table
    place = HEADER_SIZE + RECORD_SIZE * len(tables)
    contents = b""
    for table in tables:
        result += table.tag + struct.pack(">III", 0, place, len(table.content))  # the sum nothing looks at is 0
        contents += table.content
        contents += b"\0" * (-len(contents) % 4)
        place = HEADER_SIZE + RECORD_SIZE * len(tables) + len(contents)
    return result + contents


def _copy_of(family: str, factor: float) -> str:
    name = ""
    copy = _Copy(family=family, last_asked=_State.times_scaled)
    for path in _files_of(family):
        try:
            content = path.read_bytes()
        except OSError:
            return ""
        own = units_of_font(content)
        if own == 0:
            return ""
        units = round(own / factor)
        if not name:
            name = f"{family} {units}u"
            copy.factor = own / units
            known = _State.copies.get(name)
            if known is not None:
                known.last_asked = _State.times_scaled
                return name
        font_id = QFontDatabase.addApplicationFontFromData(font_with_units(content, units, name))
        if font_id < 0:
            return ""
        copy.ids.append(font_id)
    if name:
        _State.copies[name] = copy
    return name


def plain_font(font: QFont) -> QFont:
    """The font as it is named without any of this."""
    copy = _State.copies.get(font.family())
    if copy is None:
        return QFont(font)
    plain = QFont(font)
    plain.setFamily(copy.family)
    return plain


def exact_pixel_size(font: QFont) -> float:
    """How large it really is drawn."""
    copy = _State.copies.get(font.family())
    return QFontInfo(font).pixelSize() * (1.0 if copy is None else copy.factor)


def exact_font(font: QFont, pixels: float) -> QFont:
    """This font, so large: in pixels, with parts of them. Fonts that are not the program's own come out in whole pixels."""
    plain = plain_font(font)
    whole = max(1, round(pixels))
    factor = pixels / whole
    exact = QFont(plain)
    if abs(pixels - whole) > CLOSE_ENOUGH and _files_of(plain.family()):
        copy = _copy_of(plain.family(), factor)
        if copy:
            exact.setFamily(copy)
    # In points, as every font of the program: a font in pixels has no size in points to work with.
    pixels_of_point = QFontMetricsF(exact).fontDpi() / POINTS_PER_INCH if exact.pointSizeF() > 0 else 0
    if pixels_of_point > 0:
        exact.setPointSizeF(whole / pixels_of_point)
    else:
        exact.setPixelSize(whole)
    return exact


def hide_exact_fonts(dialog: QFontDialog) -> None:
    """The copies are nothing to choose."""
    view = dialog.findChild(QListView)
    model = view.model() if view is not None else None
    if view is None or model is None:
        return

    def hide() -> None:
        for row in range(model.rowCount()):
            view.setRowHidden(row, is_copy_name(str(model.index(row, 0).data())))

    hide()
    model.modelReset.connect(hide)


def choose_font(parent: QWidget | None, font: QFont, title: str, monospaced: bool = False) -> QFont | None:
    """Asks the person for a font, starting from this one. None when it was cancelled."""
    dialog = QFontDialog(font, parent)
    dialog.setWindowTitle(title)
    dialog.setOption(QFontDialog.FontDialogOption.MonospacedFonts, monospaced)
    hide_exact_fonts(dialog)
    return dialog.selectedFont() if dialog.exec() == QFontDialog.DialogCode.Accepted else None


def start_new_exact_fonts() -> None:
    """From here on other sizes are asked for; the copies that were only for the sizes before are let go by forget_unused_exact_fonts."""
    _State.times_scaled += 1


def forget_unused_exact_fonts() -> None:
    application = QApplication.instance()
    if not isinstance(application, QApplication):
        return
    used = {application.font().family()} | {widget.font().family() for widget in application.allWidgets()}
    for name, copy in list(_State.copies.items()):
        if copy.last_asked == _State.times_scaled or name in used:
            continue
        for font_id in copy.ids:
            QFontDatabase.removeApplicationFont(font_id)
        del _State.copies[name]
