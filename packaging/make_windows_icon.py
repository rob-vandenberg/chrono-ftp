"""The Windows icon of the program, made from its own SVG so the two never drift apart: one PNG per size in one .ico, as Windows
reads since Vista. Run it when the SVG changes:

    QT_QPA_PLATFORM=offscreen .venv/bin/python packaging/make_windows_icon.py \
        art/chrono-ftp.svg build/windows/chrono-ftp.ico
"""

import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QSize
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

# --- Version ------------------------------------------------------------
__version__ = "make_windows_icon.py 1.0.71"

# --- Version history ----------------------------------------------------
# v1.0.71: Run by build_windows.ps1 at every build, from art/chrono-ftp.svg (G-51)
# v0.0.54: Initial: the .ico of the Windows setup, from the program's own SVG (FW-06)

SIZES = (16, 24, 32, 48, 64, 128, 256)
app = QGuiApplication(sys.argv)
source, target = sys.argv[1], sys.argv[2]
renderer = QSvgRenderer(source)
assert renderer.isValid(), source

pngs = []
for size in SIZES:
    image = QImage(QSize(size, size), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    buffer.close()
    pngs.append((size, bytes(data.data())))

head = struct.pack("<HHH", 0, 1, len(pngs))
offset = len(head) + 16 * len(pngs)
entries, body = b"", b""
for size, data in pngs:
    entries += struct.pack("<BBBBHHII", size if size < 256 else 0, size if size < 256 else 0, 0, 0, 1, 32, len(data), offset)
    body += data
    offset += len(data)
open(target, "wb").write(head + entries + body)
print("sizes:", SIZES, "bytes:", len(head + entries + body))
