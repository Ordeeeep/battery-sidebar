from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap

from src.models import DeviceCategory


def battery_color(percent: int, charging: bool = False) -> QColor:
    if charging:
        return QColor("#60CDFF")  # Windows 11 accent cyan
    if percent <= 15:
        return QColor("#FF6B6B")  # Red
    if percent <= 35:
        return QColor("#F5B041")  # Amber
    return QColor("#4CD964")      # Green


def create_tray_icon(lowest_percent: int | None, charging: bool = False) -> QIcon:
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    color = battery_color(lowest_percent, charging) if lowest_percent is not None else QColor("#9CA3AF")

    # Outer battery body
    body = QRectF(8, 16, 42, 32)
    p.setPen(QPen(QColor("#F3F4F6"), 4))
    p.setBrush(QColor(24, 24, 28, 210))
    p.drawRoundedRect(body, 6, 6)

    # Battery tip
    tip = QRectF(52, 25, 5, 14)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#F3F4F6"))
    p.drawRoundedRect(tip, 2, 2)

    # Fill bar
    if lowest_percent is not None:
        ratio = max(0.06, min(1.0, lowest_percent / 100.0))
        fill_w = (body.width() - 10) * ratio
        fill_rect = QRectF(body.left() + 5, body.top() + 5, fill_w, body.height() - 10)
        p.setBrush(color)
        p.drawRoundedRect(fill_rect, 3, 3)

        # Small percentage text badge at bottom-right if <= 99
        if lowest_percent < 100:
            p.setPen(QColor("#FFFFFF"))
            font = QFont("Segoe UI", 13, QFont.Weight.Bold)
            p.setFont(font)
            p.drawText(body, Qt.AlignmentFlag.AlignCenter, f"{lowest_percent}")

    p.end()
    return QIcon(pm)


def create_category_pixmap(category: DeviceCategory, size: int = 28) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#E5E7EB"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    if category == DeviceCategory.HEADPHONES:
        p.drawArc(QRectF(s * 0.2, s * 0.18, s * 0.6, s * 0.6), 0, 180 * 16)
        p.setBrush(QColor("#E5E7EB"))
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.48, s * 0.16, s * 0.3), 3, 3)
        p.drawRoundedRect(QRectF(s * 0.70, s * 0.48, s * 0.16, s * 0.3), 3, 3)
    elif category == DeviceCategory.MOUSE:
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.15, s * 0.44, s * 0.70), 8, 8)
        p.drawLine(QPointF(s * 0.5, s * 0.28), QPointF(s * 0.5, s * 0.42))
    elif category == DeviceCategory.KEYBOARD:
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.26, s * 0.76, s * 0.48), 4, 4)
        for row_y in (0.40, 0.52):
            for col_x in (0.24, 0.38, 0.52, 0.66):
                p.drawPoint(QPointF(s * col_x, s * row_y))
        p.drawLine(QPointF(s * 0.30, s * 0.64), QPointF(s * 0.70, s * 0.64))
    elif category == DeviceCategory.GAMEPAD:
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.28, s * 0.72, s * 0.44), 8, 8)
        p.drawLine(QPointF(s * 0.26, s * 0.50), QPointF(s * 0.38, s * 0.50))
        p.drawLine(QPointF(s * 0.32, s * 0.44), QPointF(s * 0.32, s * 0.56))
        p.setBrush(QColor("#E5E7EB"))
        p.drawEllipse(QPointF(s * 0.66, s * 0.45), 1.8, 1.8)
        p.drawEllipse(QPointF(s * 0.72, s * 0.53), 1.8, 1.8)
    elif category == DeviceCategory.SPEAKER:
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.14, s * 0.48, s * 0.72), 5, 5)
        p.drawEllipse(QPointF(s * 0.5, s * 0.60), s * 0.14, s * 0.14)
        p.drawEllipse(QPointF(s * 0.5, s * 0.32), s * 0.06, s * 0.06)
    else:
        # Bluetooth-like rune
        path = QPainterPath()
        path.moveTo(s * 0.5, s * 0.16)
        path.lineTo(s * 0.5, s * 0.84)
        path.lineTo(s * 0.72, s * 0.66)
        path.lineTo(s * 0.30, s * 0.34)
        path.moveTo(s * 0.5, s * 0.16)
        path.lineTo(s * 0.72, s * 0.34)
        path.lineTo(s * 0.30, s * 0.66)
        p.drawPath(path)

    p.end()
    return pm
