"""Render resources/icon.svg into app.png / app.ico (multi-size) with PySide6.

Run from the project root:  python packaging/make_icon.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication  # noqa: F401  (ensures platform plugin)


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256.0
    p.scale(s, s)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#356AE6"))
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)

    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(QRectF(56, 48, 144, 160), 20, 20)

    p.setBrush(QColor("#356AE6"))
    p.drawRoundedRect(QRectF(120, 34, 16, 30), 8, 8)

    p.setBrush(QColor("#E7EAF0"))
    p.drawRoundedRect(QRectF(78, 82, 100, 12), 6, 6)
    p.drawRoundedRect(QRectF(78, 110, 72, 12), 6, 6)
    p.drawRoundedRect(QRectF(74, 142, 108, 12), 6, 6)

    pen = QPen(QColor("#249B68"))
    pen.setWidthF(14)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path_pts = [(136, 184), (152, 200), (184, 164)]
    from PySide6.QtGui import QPainterPath

    path = QPainterPath()
    path.moveTo(*path_pts[0])
    path.lineTo(*path_pts[1])
    path.lineTo(*path_pts[2])
    p.drawPath(path)
    p.end()
    return img


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = QGuiApplication
    out = Path(__file__).resolve().parent.parent / "resources"
    out.mkdir(exist_ok=True)
    img = draw(256)
    img.save(str(out / "app.png"))
    # ICO with several sizes
    from PySide6.QtGui import QIcon

    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(draw(size)))
    pix = icon.pixmap(256, 256)
    pix.save(str(out / "app.ico"), "ICO")
    if not (out / "app.ico").exists():
        raise SystemExit("ICO write failed")
    print("icons written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
