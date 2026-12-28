"""
1:1 3D OpenGL Simulated BMW E90/E91 LCI KOMBI (2010 RHD Petrol SW 89.45.80).

Matched 1:1 to user reference photos (For 3d modelling/1000021063.jpg & 1000021065.jpg):
- Left Dial: 0..160 mph outer scale + 0..260 km/h inner scale + 0..1/2..1 bottom Fuel gauge
- Right Dial: 0..7 (1/min x 1000) Tachometer with 6.5-7 warning zone + bottom mpg (50..30..20..16) gauge
- Center Dead-Front Stealth Matrix: 5-row telltale icons + flanking Left/Right turn chevrons
- Upper Graphic Check-Control Box (Red/Amber icons) + Lower Segmented Amber Odo/Temp/Time LCD
- True 3D Geometry: Hooded binnacle shroud, sloped bezel, trip reset pin, extruded satin-chrome
  rings, raised 3D glowing tapered needles & caps, smoked glass reflection, and interactive mouse orbit.
- Complete Dark Off Mode: When IGN=0 / txmode=0 (unpowered), dials stay unlit crisp white, center
  telltales turn 100% black stealth, both LCDs turn off, and all 4 needles park at rest.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from OpenGL import GL, GLU
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget


# Texture atlas resolution (2:1 matches 3.60 x 1.80 panel cleanly)
TEX_W = 2048
TEX_H = 1024

# World dimensions matching cluster geometry
PLANE_W = 3.56
PLANE_H = 1.78

LEFT_CX, DIAL_CY = -1.01, -0.06
RIGHT_CX = +1.01
DIAL_R = 0.650
RING_R_IN = 0.650
RING_R_OUT = 0.688
SUB_CY = -0.320
DIAL_FONT = "Bahnschrift"


def _sub_ray_deg(outer_deg: float, outer_r_ratio: float = 0.90) -> float:
    """Exact ray angle (deg) from sub-dial hub (cx, SUB_CY) to outer dial perimeter point."""
    a = math.radians(outer_deg)
    rx = math.cos(a) * (DIAL_R * outer_r_ratio)
    ry = DIAL_CY + math.sin(a) * (DIAL_R * outer_r_ratio)
    return math.degrees(math.atan2(ry - SUB_CY, rx))


def _world_to_px(x: float, y: float) -> Tuple[float, float]:
    px = (x / PLANE_W + 0.5) * TEX_W
    py = (0.5 - y / PLANE_H) * TEX_H
    return px, py


def _r_to_px(r: float) -> float:
    return (r / PLANE_W) * TEX_W


def _draw_telltale_icon(p: QPainter, kind: str, rc: QRectF, color: QColor) -> None:
    """Draw crisp 1:1 BMW cluster telltale vector icons inside normalized icon rect."""
    p.save()
    cx, cy = rc.center().x(), rc.center().y()
    s = min(rc.width(), rc.height()) * 0.42
    pen = QPen(color, max(2.2, s * 0.16), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if kind == "left_arrow":
        p.setBrush(color)
        poly = QPolygonF([
            QPointF(cx - s * 1.05, cy),
            QPointF(cx - s * 0.05, cy - s * 0.85),
            QPointF(cx - s * 0.05, cy - s * 0.36),
            QPointF(cx + s * 0.95, cy - s * 0.36),
            QPointF(cx + s * 0.95, cy + s * 0.36),
            QPointF(cx - s * 0.05, cy + s * 0.36),
            QPointF(cx - s * 0.05, cy + s * 0.85),
        ])
        p.drawPolygon(poly)
    elif kind == "right_arrow":
        p.setBrush(color)
        poly = QPolygonF([
            QPointF(cx + s * 1.05, cy),
            QPointF(cx + s * 0.05, cy - s * 0.85),
            QPointF(cx + s * 0.05, cy - s * 0.36),
            QPointF(cx - s * 0.95, cy - s * 0.36),
            QPointF(cx - s * 0.95, cy + s * 0.36),
            QPointF(cx + s * 0.05, cy + s * 0.36),
            QPointF(cx + s * 0.05, cy + s * 0.85),
        ])
        p.drawPolygon(poly)
    elif kind == "steering":
        p.drawEllipse(QPointF(cx - s * 0.22, cy), s * 0.65, s * 0.65)
        p.drawEllipse(QPointF(cx - s * 0.22, cy), s * 0.16, s * 0.16)
        p.drawLine(QPointF(cx - s * 0.85, cy), QPointF(cx + s * 0.40, cy))
        p.drawLine(QPointF(cx - s * 0.22, cy + s * 0.16), QPointF(cx - s * 0.22, cy + s * 0.62))
        p.setFont(QFont("Segoe UI", int(s * 1.05), QFont.Bold))
        p.drawText(QRectF(cx + s * 0.45, cy - s * 0.8, s * 0.7, s * 1.5), Qt.AlignCenter, "!")
    elif kind == "abs":
        p.drawEllipse(QPointF(cx, cy), s * 0.68, s * 0.68)
        p.drawArc(QRectF(cx - s * 0.98, cy - s * 0.98, s * 1.96, s * 1.96), 130 * 16, 100 * 16)
        p.drawArc(QRectF(cx - s * 0.98, cy - s * 0.98, s * 1.96, s * 1.96), -50 * 16, 100 * 16)
        p.setFont(QFont("Segoe UI", max(7, int(s * 0.46)), QFont.Bold))
        p.drawText(rc, Qt.AlignCenter, "ABS")
    elif kind == "airbag":
        p.setBrush(color)
        p.drawEllipse(QPointF(cx + s * 0.25, cy - s * 0.55), s * 0.22, s * 0.22)
        p.drawLine(QPointF(cx + s * 0.25, cy - s * 0.25), QPointF(cx + s * 0.45, cy + s * 0.60))
        p.drawLine(QPointF(cx + s * 0.18, cy - s * 0.05), QPointF(cx - s * 0.18, cy + s * 0.25))
        p.drawLine(QPointF(cx - s * 0.25, cy + s * 0.62), QPointF(cx + s * 0.50, cy + s * 0.62))
        p.drawEllipse(QPointF(cx - s * 0.45, cy - s * 0.15), s * 0.36, s * 0.36)
    elif kind == "seatbelt":
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy - s * 0.62), s * 0.22, s * 0.22)
        body = QPolygonF([
            QPointF(cx - s * 0.35, cy - s * 0.30),
            QPointF(cx + s * 0.35, cy - s * 0.30),
            QPointF(cx + s * 0.24, cy + s * 0.72),
            QPointF(cx - s * 0.24, cy + s * 0.72),
        ])
        p.drawPolygon(body)
        p.setPen(QPen(QColor("#07080A"), max(2.0, s * 0.18)))
        p.drawLine(QPointF(cx - s * 0.36, cy - s * 0.26), QPointF(cx + s * 0.34, cy + s * 0.48))
    elif kind == "brake":
        p.drawEllipse(QPointF(cx, cy), s * 0.64, s * 0.64)
        p.drawArc(QRectF(cx - s * 0.96, cy - s * 0.96, s * 1.92, s * 1.92), 130 * 16, 100 * 16)
        p.drawArc(QRectF(cx - s * 0.96, cy - s * 0.96, s * 1.92, s * 1.92), -50 * 16, 100 * 16)
        p.setFont(QFont("Segoe UI", max(8, int(s * 0.88)), QFont.Bold))
        p.drawText(rc, Qt.AlignCenter, "!")
    elif kind == "highbeam":
        p.drawArc(QRectF(cx - s * 0.15, cy - s * 0.52, s * 1.05, s * 1.04), -90 * 16, 180 * 16)
        p.drawLine(QPointF(cx + s * 0.38, cy - s * 0.52), QPointF(cx + s * 0.38, cy + s * 0.52))
        for dy in (-0.36, -0.12, 0.12, 0.36):
            p.drawLine(QPointF(cx - s * 0.85, cy + s * dy), QPointF(cx - s * 0.05, cy + s * dy))
    elif kind == "mil":
        p.drawRect(QRectF(cx - s * 0.48, cy - s * 0.28, s * 0.96, s * 0.68))
        p.drawLine(QPointF(cx - s * 0.24, cy - s * 0.48), QPointF(cx + s * 0.24, cy - s * 0.48))
        p.drawLine(QPointF(cx, cy - s * 0.48), QPointF(cx, cy - s * 0.28))
        p.drawLine(QPointF(cx - s * 0.72, cy - s * 0.05), QPointF(cx - s * 0.48, cy - s * 0.05))
        p.drawLine(QPointF(cx - s * 0.72, cy - s * 0.22), QPointF(cx - s * 0.72, cy + s * 0.22))
        p.drawLine(QPointF(cx + s * 0.48, cy + s * 0.05), QPointF(cx + s * 0.76, cy + s * 0.05))
        p.drawLine(QPointF(cx + s * 0.76, cy - s * 0.14), QPointF(cx + s * 0.76, cy + s * 0.28))
    elif kind == "ffog":
        p.drawArc(QRectF(cx - s * 0.12, cy - s * 0.50, s * 0.95, s * 1.00), -90 * 16, 180 * 16)
        p.drawLine(QPointF(cx + s * 0.36, cy - s * 0.50), QPointF(cx + s * 0.36, cy + s * 0.50))
        for dy in (-0.30, 0.0, 0.30):
            p.drawLine(QPointF(cx - s * 0.78, cy + s * (dy + 0.18)), QPointF(cx - s * 0.06, cy + s * dy))
        p.drawLine(QPointF(cx - s * 0.45, cy - s * 0.50), QPointF(cx - s * 0.35, cy + s * 0.50))
    elif kind == "rfog":
        p.drawArc(QRectF(cx - s * 0.85, cy - s * 0.50, s * 0.95, s * 1.00), 90 * 16, 180 * 16)
        p.drawLine(QPointF(cx - s * 0.38, cy - s * 0.50), QPointF(cx - s * 0.38, cy + s * 0.50))
        for dy in (-0.30, 0.0, 0.30):
            p.drawLine(QPointF(cx + s * 0.06, cy + s * dy), QPointF(cx + s * 0.78, cy + s * dy))
        p.drawLine(QPointF(cx + s * 0.42, cy - s * 0.46), QPointF(cx + s * 0.32, cy + s * 0.46))
    elif kind == "dsc":
        tri = QPolygonF([QPointF(cx, cy - s * 0.52), QPointF(cx - s * 0.54, cy + s * 0.48), QPointF(cx + s * 0.54, cy + s * 0.48)])
        p.drawPolygon(tri)
        p.drawArc(QRectF(cx - s * 0.84, cy - s * 0.84, s * 1.68, s * 1.68), 115 * 16, 260 * 16)
        p.setFont(QFont("Segoe UI", max(7, int(s * 0.65)), QFont.Bold))
        p.drawText(QRectF(cx - s * 0.35, cy - s * 0.18, s * 0.7, s * 0.75), Qt.AlignCenter, "!")
    elif kind == "dtc":
        p.setFont(QFont("Segoe UI", max(8, int(s * 0.72)), QFont.Bold))
        p.drawText(rc, Qt.AlignCenter, "DTC")
    elif kind == "tpms":
        path = QPainterPath()
        path.moveTo(cx - s * 0.55, cy + s * 0.58)
        path.lineTo(cx + s * 0.55, cy + s * 0.58)
        path.quadTo(cx + s * 0.78, cy + s * 0.25, cx + s * 0.48, cy - s * 0.48)
        path.moveTo(cx - s * 0.55, cy + s * 0.58)
        path.quadTo(cx - s * 0.78, cy + s * 0.25, cx - s * 0.48, cy - s * 0.48)
        p.drawPath(path)
        p.setFont(QFont("Segoe UI", max(8, int(s * 0.82)), QFont.Bold))
        p.drawText(rc, Qt.AlignCenter, "!")
    p.restore()


def _draw_cc_popup_graphic(p: QPainter, box: QRectF, cc_id: int, label: str, is_red: bool) -> None:
    """Render authentic BMW full-square solid backlit Amber or Red Check-Control icon block."""
    p.save()
    grad = QLinearGradient(box.topLeft(), box.bottomLeft())
    if is_red or cc_id in (97, 39, 207, 212, 213, 308):
        grad.setColorAt(0.0, QColor("#C61830"))
        grad.setColorAt(0.5, QColor("#DF1F3B"))
        grad.setColorAt(1.0, QColor("#9C1124"))
        border_col = QColor("#FF4A62")
        fg = QColor("#FFE8EE") if cc_id == 97 else QColor("#FFFFFF")
    else:
        grad.setColorAt(0.0, QColor("#BA7806"))
        grad.setColorAt(0.5, QColor("#DC9008"))
        grad.setColorAt(1.0, QColor("#966004"))
        border_col = QColor("#FFB428")
        fg = QColor("#FFE66D")

    p.setBrush(grad)
    p.setPen(QPen(border_col, 2.2))
    p.drawRoundedRect(box, 5, 5)

    cx, cy = box.center().x(), box.center().y()
    w, h = box.width(), box.height()
    s = min(w, h) * 0.34
    p.setPen(QPen(fg, max(3.6, s * 0.14), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)

    if cc_id == 97:  # Airbag / MRS solid silhouette
        p.setBrush(fg)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx + 22, cy - 24), 11, 11)
        p.drawEllipse(QPointF(cx - 20, cy - 6), 23, 23)
        fig = QPolygonF([
            QPointF(cx + 12, cy - 10), QPointF(cx + 30, cy - 10),
            QPointF(cx + 34, cy + 30), QPointF(cx - 10, cy + 30),
            QPointF(cx - 14, cy + 39), QPointF(cx + 42, cy + 39),
            QPointF(cx + 38, cy + 16), QPointF(cx + 20, cy + 16),
        ])
        p.drawPolygon(fig)
        p.setPen(QPen(QColor("#C61830"), 4.5))
        p.drawLine(QPointF(cx + 8, cy - 4), QPointF(cx + 32, cy + 24))
    elif cc_id == 42 or cc_id == 215:  # Huge (ABS) icon matching IMG_20261219_013215.jpg
        p.drawEllipse(QPointF(cx, cy), s * 0.85, s * 0.85)
        p.drawArc(QRectF(cx - s * 1.18, cy - s * 1.18, s * 2.36, s * 2.36), 128 * 16, 104 * 16)
        p.drawArc(QRectF(cx - s * 1.18, cy - s * 1.18, s * 2.36, s * 2.36), -52 * 16, 104 * 16)
        p.setFont(QFont(DIAL_FONT, max(16, int(s * 0.56)), QFont.Bold))
        p.drawText(box, Qt.AlignCenter, "ABS" if cc_id == 42 else "DSC")
    elif cc_id == 275:  # Huge Fuel Pump icon matching IMG_20261219_013223.jpg
        p.setBrush(fg)
        p.drawRoundedRect(QRectF(cx - 24, cy - 32, 36, 62), 4, 4)
        p.setBrush(QColor("#B87606"))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(cx - 17, cy - 25, 22, 19))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(fg, 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(cx + 12, cy - 16), QPointF(cx + 24, cy - 6))
        p.drawLine(QPointF(cx + 24, cy - 6), QPointF(cx + 24, cy + 20))
        p.drawLine(QPointF(cx + 24, cy + 20), QPointF(cx + 16, cy + 24))
        p.drawLine(QPointF(cx - 28, cy + 31), QPointF(cx + 18, cy + 31))
    elif cc_id in (281, 207):  # Car on Lift (bold clean silhouette, no tiny text)
        car = QPolygonF([
            QPointF(cx - 46, cy + 8), QPointF(cx - 44, cy - 8), QPointF(cx - 24, cy - 24),
            QPointF(cx + 16, cy - 24), QPointF(cx + 34, cy - 8), QPointF(cx + 48, cy - 2),
            QPointF(cx + 48, cy + 8),
        ])
        p.drawPolygon(car)
        p.drawEllipse(QPointF(cx - 24, cy + 10), 8, 8)
        p.drawEllipse(QPointF(cx + 24, cy + 10), 8, 8)
        # Lift T-ramp beneath car
        p.drawLine(QPointF(cx - 38, cy + 22), QPointF(cx + 38, cy + 22))
        p.drawLine(QPointF(cx, cy + 22), QPointF(cx, cy + 36))
    elif cc_id in (31, 34):  # Bold Check Engine MIL
        _draw_telltale_icon(p, "mil", QRectF(cx - 42, cy - 36, 84, 72), fg)
    elif cc_id == 79:  # Bold Snowflake
        for deg in (0, 60, 120):
            ang = math.radians(deg)
            p.drawLine(QPointF(cx - math.cos(ang) * 34, cy - math.sin(ang) * 34),
                       QPointF(cx + math.cos(ang) * 34, cy + math.sin(ang) * 34))
        for deg in range(0, 360, 60):
            ang = math.radians(deg)
            px, py = cx + math.cos(ang) * 24, cy + math.sin(ang) * 24
            p.drawLine(QPointF(px, py), QPointF(px + math.cos(ang + 0.6) * 10, py + math.sin(ang + 0.6) * 10))
            p.drawLine(QPointF(px, py), QPointF(px + math.cos(ang - 0.6) * 10, py + math.sin(ang - 0.6) * 10))
    elif cc_id == 73:  # Bold Steering + !
        _draw_telltale_icon(p, "steering", QRectF(cx - 40, cy - 38, 80, 76), fg)
    elif cc_id == 308:  # Bold (!) Red Brake Fault
        _draw_telltale_icon(p, "brake", QRectF(cx - 40, cy - 38, 80, 76), fg)
    elif cc_id == 673:  # DSC OFF icon
        _draw_telltale_icon(p, "dsc", QRectF(cx - 32, cy - 42, 64, 54), fg)
        p.setFont(QFont(DIAL_FONT, 17, QFont.Bold))
        p.drawText(QRectF(cx - 42, cy + 14, 84, 24), Qt.AlignCenter, "OFF")
    elif cc_id in (39, 166, 257):  # Coolant Thermometer in waves
        p.drawLine(QPointF(cx, cy - 30), QPointF(cx, cy + 8))
        p.setBrush(fg)
        p.drawEllipse(QPointF(cx, cy + 12), 8, 8)
        p.setBrush(Qt.NoBrush)
        for dy in (-22, -13, -4):
            p.drawLine(QPointF(cx + 2, cy + dy), QPointF(cx + 12, cy + dy))
        p.drawLine(QPointF(cx - 34, cy + 26), QPointF(cx - 14, cy + 20))
        p.drawLine(QPointF(cx - 14, cy + 20), QPointF(cx + 14, cy + 26))
        p.drawLine(QPointF(cx + 14, cy + 26), QPointF(cx + 34, cy + 20))
    elif cc_id in (19, 282, 715, 716):  # Top-down Car with Door / Hood / Trunk open
        p.drawRoundedRect(QRectF(cx - 18, cy - 34, 36, 68), 10, 10)
        p.drawLine(QPointF(cx - 14, cy - 12), QPointF(cx + 14, cy - 12))
        p.drawLine(QPointF(cx - 14, cy + 16), QPointF(cx + 14, cy + 16))
        if cc_id == 715:  # Left door open
            p.drawLine(QPointF(cx - 18, cy - 8), QPointF(cx - 38, cy + 10))
        elif cc_id == 716:  # Right door open
            p.drawLine(QPointF(cx + 18, cy - 8), QPointF(cx + 38, cy + 10))
        elif cc_id == 282:  # Hood open
            p.drawLine(QPointF(cx - 16, cy - 34), QPointF(cx - 26, cy - 42))
            p.drawLine(QPointF(cx + 16, cy - 34), QPointF(cx + 26, cy - 42))
        else:  # 19 Boot / Trunk open
            p.drawLine(QPointF(cx - 16, cy + 34), QPointF(cx - 26, cy + 42))
            p.drawLine(QPointF(cx + 16, cy + 34), QPointF(cx + 26, cy + 42))
    elif cc_id == 200:  # BMW Cruise Control Setpoint Banner (speedo dial + mph)
        p.drawArc(QRectF(cx - 26, cy - 36, 52, 52), -20 * 16, 220 * 16)
        p.drawLine(QPointF(cx, cy - 10), QPointF(cx + 16, cy - 26))
        p.setFont(QFont(DIAL_FONT, 19, QFont.Bold))
        spd_txt = label.replace("CRUISE ", "")
        p.drawText(QRectF(box.x() + 4, cy + 10, box.width() - 8, 30), Qt.AlignCenter, spd_txt)
    elif cc_id == 212:  # Oil Can Red
        p.drawRect(QRectF(cx - 26, cy - 6, 40, 20))
        p.drawLine(QPointF(cx - 26, cy - 2), QPointF(cx - 38, cy - 12))
        p.drawLine(QPointF(cx + 14, cy + 2), QPointF(cx + 32, cy - 12))
        p.setBrush(fg)
        p.drawEllipse(QPointF(cx + 34, cy + 4), 5, 7)
    elif cc_id == 213:  # Battery Red
        p.drawRect(QRectF(cx - 34, cy - 18, 68, 42))
        p.drawLine(QPointF(cx - 22, cy - 24), QPointF(cx - 10, cy - 24))
        p.drawLine(QPointF(cx + 10, cy - 24), QPointF(cx + 22, cy - 24))
        p.setFont(QFont(DIAL_FONT, 22, QFont.Bold))
        p.drawText(QRectF(cx - 30, cy - 14, 30, 34), Qt.AlignCenter, "-")
        p.drawText(QRectF(cx + 2, cy - 14, 30, 34), Qt.AlignCenter, "+")
    else:
        tri = QPolygonF([QPointF(cx, cy - 34), QPointF(cx - 38, cy + 28), QPointF(cx + 38, cy + 28)])
        p.drawPolygon(tri)
        p.setFont(QFont(DIAL_FONT, 30, QFont.Bold))
        p.drawText(QRectF(cx - 22, cy - 12, 44, 36), Qt.AlignCenter, "!")
    p.restore()


class KombiFaceAtlasRenderer:
    """Renders crisp 2048x1024 dynamic E90 LCI RHD KOMBI dial, telltale & LCD face texture."""

    def __init__(self) -> None:
        self._base_key: Optional[Tuple[Any, ...]] = None
        self._base_img = QImage(TEX_W, TEX_H, QImage.Format_RGBA8888)
        self._dyn_img = QImage(TEX_W, TEX_H, QImage.Format_RGBA8888)

    def _paint_static_dials(self, lit_level: float) -> None:
        """Paint matte deep-black instrument faces + authentic BMW amber-orange backlighting."""
        self._base_img.fill(QColor("#050608"))
        p = QPainter(self._base_img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        # Unlit: crisp warm ivory-white (never pale-blue); Backlit: rich BMW Amber-Orange (#FF8800..#FFA000)
        r_c = int(226 + (255 - 226) * lit_level)
        g_c = int(224 + (142 - 224) * lit_level)
        b_c = int(218 + (10 - 218) * lit_level)
        tick_col = QColor(r_c, g_c, b_c)
        sub_tick_col = QColor(int(r_c * 0.90), int(g_c * 0.88), int(b_c * 0.85))

        lx, ly = _world_to_px(LEFT_CX, DIAL_CY)
        rx, ry = _world_to_px(RIGHT_CX, DIAL_CY)
        rad = _r_to_px(DIAL_R)

        # Matte deep black dial disks
        for cx, cy in ((lx, ly), (rx, ry)):
            grad = QRadialGradient(cx, cy, rad)
            grad.setColorAt(0.0, QColor("#0E1014"))
            grad.setColorAt(0.80, QColor("#0A0C0F"))
            grad.setColorAt(1.0, QColor("#060709"))
            p.setBrush(QBrush(grad))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(cx, cy), rad, rad)

        # ------------------------------------------------------------------
        # 1. LEFT MAIN GAUGE: RHD 0..160 mph (outer) + 0..260 km/h (inner 14 labeled radial ticks)
        # ------------------------------------------------------------------
        for mph in range(0, 161, 2):
            ang = math.radians(218.0 - (mph / 160.0) * 256.0)
            is_maj = mph % 20 == 0
            is_mid = mph % 10 == 0 and not is_maj
            r_out = rad * 0.960
            r_in = rad * (0.848 if is_maj else (0.882 if is_mid else 0.916))
            p.setPen(QPen(tick_col, 5.2 if is_maj else (2.7 if is_mid else 1.5), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(
                QPointF(lx + math.cos(ang) * r_in, ly - math.sin(ang) * r_in),
                QPointF(lx + math.cos(ang) * r_out, ly - math.sin(ang) * r_out),
            )
            if is_maj:
                tr = rad * 0.715
                p.setPen(tick_col)
                p.setFont(QFont(DIAL_FONT, 27, QFont.Bold))
                tx, ty = lx + math.cos(ang) * tr, ly - math.sin(ang) * tr
                p.drawText(QRectF(tx - 42, ty - 24, 84, 48), Qt.AlignCenter, f"{mph}")
                if mph == 0:
                    p.setFont(QFont(DIAL_FONT, 13, QFont.Bold))
                    p.drawText(QRectF(tx + 24, ty - 2, 46, 22), Qt.AlignLeft | Qt.AlignVCenter, "mph")

        # Inner KM/H ring: exactly 14 labeled short thin radial ticks (0, 20 .. 260) pointing outward
        for kmh in range(0, 261, 20):
            mph_eq = kmh * 0.621371
            ang = math.radians(218.0 - (mph_eq / 160.0) * 256.0)
            r_out = rad * 0.566
            r_in = rad * 0.514
            p.setPen(QPen(sub_tick_col, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(
                QPointF(lx + math.cos(ang) * r_in, ly - math.sin(ang) * r_in),
                QPointF(lx + math.cos(ang) * r_out, ly - math.sin(ang) * r_out),
            )
            tr = rad * 0.422
            p.setPen(sub_tick_col)
            p.setFont(QFont(DIAL_FONT, 15, QFont.Bold))
            tx, ty = lx + math.cos(ang) * tr, ly - math.sin(ang) * tr
            p.drawText(QRectF(tx - 26, ty - 15, 52, 30), Qt.AlignCenter, f"{kmh}")
            if kmh == 0:
                p.setFont(QFont(DIAL_FONT, 10, QFont.Bold))
                p.drawText(QRectF(tx + 17, ty - 9, 40, 18), Qt.AlignLeft | Qt.AlignVCenter, "km/h")

        # ------------------------------------------------------------------
        # 2. LEFT SUB-GAUGE: Fuel Level (230° -> 270° -> 310° symmetric, centered under hub)
        # ------------------------------------------------------------------
        _, sub_py = _world_to_px(LEFT_CX, SUB_CY)
        for idx in range(17):
            frac = idx / 16.0
            outer_deg = 230.0 + frac * 80.0
            ray_ang = math.radians(_sub_ray_deg(outer_deg, 0.960))
            ao = math.radians(outer_deg)
            px_o = lx + math.cos(ao) * (rad * 0.960)
            py_o = ly - math.sin(ao) * (rad * 0.960)
            is_maj = idx in (0, 8, 16)
            is_mid = idx in (4, 12)
            tlen = rad * (0.122 if is_maj else (0.086 if is_mid else 0.055))
            p.setPen(QPen(tick_col, 4.8 if is_maj else (2.7 if is_mid else 1.6), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(
                QPointF(px_o - math.cos(ray_ang) * tlen, py_o + math.sin(ray_ang) * tlen),
                QPointF(px_o, py_o),
            )
            if is_maj:
                lbl = {0: "0", 8: "1/2", 16: "1"}[idx]
                tr_off = rad * 0.210
                tx_f = px_o - math.cos(ray_ang) * tr_off
                ty_f = py_o + math.sin(ray_ang) * tr_off
                p.setPen(tick_col)
                p.setFont(QFont(DIAL_FONT, 18, QFont.Bold))
                p.drawText(QRectF(tx_f - 24, ty_f - 15, 48, 30), Qt.AlignCenter, lbl)

        # Amber Fuel Pump Icon directly above the fuel needle hub (between main hub and sub-hub)
        _, pump_py = _world_to_px(LEFT_CX, (DIAL_CY + SUB_CY) * 0.5 - 0.015)
        p.setPen(QPen(tick_col, 2.2))
        p.setBrush(tick_col)
        p.drawRoundedRect(QRectF(lx - 8, pump_py - 11, 14, 20), 2, 2)
        p.setBrush(QColor("#0B0C10"))
        p.drawRect(QRectF(lx - 5, pump_py - 8, 8, 7))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(lx + 6, pump_py - 5), QPointF(lx + 11, pump_py - 1))
        p.drawLine(QPointF(lx + 11, pump_py - 1), QPointF(lx + 11, pump_py + 7))

        # ------------------------------------------------------------------
        # 3. RIGHT MAIN GAUGE: 0..7+ x1000 RPM (0 @ 222°, 3 @ 112°, 4 @ 76°, 6 @ 4°, 7 @ -32°)
        # ------------------------------------------------------------------
        for step in range(0, 71):
            ang = math.radians(222.0 - (step / 70.0) * 254.0)
            is_maj = step % 10 == 0
            is_mid = step % 5 == 0 and not is_maj
            r_out = rad * 0.960
            r_in = rad * (0.840 if is_maj else (0.880 if is_mid else 0.916))
            p.setPen(QPen(tick_col, 5.2 if is_maj else (2.7 if is_mid else 1.5), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(
                QPointF(rx + math.cos(ang) * r_in, ry - math.sin(ang) * r_in),
                QPointF(rx + math.cos(ang) * r_out, ry - math.sin(ang) * r_out),
            )
            if is_maj:
                tr = rad * 0.715
                p.setPen(tick_col)
                p.setFont(QFont(DIAL_FONT, 28, QFont.Bold))
                tx, ty = rx + math.cos(ang) * tr, ry - math.sin(ang) * tr
                p.drawText(QRectF(tx - 28, ty - 24, 56, 48), Qt.AlignCenter, f"{step // 10}")

        # Redline zone past 7 (-32°): 4 close warning stripes + solid curved arc + end tick (-46.8°, clear of MPG)
        red_col = QColor("#FF4814") if lit_level >= 0.2 else QColor("#DF3E16")
        for deg in (-33.6, -34.8, -36.0, -37.2):
            a_s = math.radians(deg)
            p.setPen(QPen(red_col, 2.3, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(
                QPointF(rx + math.cos(a_s) * (rad * 0.875), ry - math.sin(a_s) * (rad * 0.875)),
                QPointF(rx + math.cos(a_s) * (rad * 0.960), ry - math.sin(a_s) * (rad * 0.960)),
            )
        p.setPen(QPen(red_col, 16.0, Qt.SolidLine, Qt.FlatCap))
        r_arc = rad * 0.910
        p.drawArc(QRectF(rx - r_arc, ry - r_arc, r_arc * 2, r_arc * 2), int(-38.6 * 16), int(-6.4 * 16))
        a_cap = math.radians(-46.8)
        p.setPen(QPen(red_col, 2.8, Qt.SolidLine, Qt.FlatCap))
        p.drawLine(
            QPointF(rx + math.cos(a_cap) * (rad * 0.845), ry - math.sin(a_cap) * (rad * 0.845)),
            QPointF(rx + math.cos(a_cap) * (rad * 0.960), ry - math.sin(a_cap) * (rad * 0.960)),
        )

        p.setPen(tick_col)
        p.setFont(QFont(DIAL_FONT, 14, QFont.Bold))
        p.drawText(QRectF(rx - 74, ry - rad * 0.36, 148, 26), Qt.AlignCenter, "1/min x 1000")

        # ------------------------------------------------------------------
        # 4. RIGHT SUB-GAUGE: Instantaneous MPG (230° -> 306°, clean gap below redline)
        # ------------------------------------------------------------------
        mpg_ticks: List[Tuple[float, bool, str]] = [
            (0.00, True, ""),
            # 7 thin ticks between left end bar and 50
            *[(0.38 * (i / 8.0), False, "") for i in range(1, 8)],
            (0.38, True, "50"),
            # 3 thin ticks between 50 and 30
            *[(0.38 + (0.56 - 0.38) * (i / 4.0), False, "") for i in range(1, 4)],
            (0.56, True, "30"),
            # 1 thin tick between 30 and 20 (~25 mpg)
            (0.64, False, ""),
            (0.72, True, "20"),
            # 1 thin tick between 20 and 16 (~18 mpg)
            (0.795, False, ""),
            (0.87, True, "16"),
            # Blank gap then thick right end bar
            (1.00, True, ""),
        ]
        for frac, is_maj, lbl in mpg_ticks:
            outer_deg = 230.0 + frac * 76.0
            ray_ang = math.radians(_sub_ray_deg(outer_deg, 0.960))
            ao = math.radians(outer_deg)
            px_o = rx + math.cos(ao) * (rad * 0.960)
            py_o = ry - math.sin(ao) * (rad * 0.960)
            tlen = rad * (0.122 if is_maj else 0.060)
            p.setPen(QPen(tick_col, 4.8 if is_maj else 1.7, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(
                QPointF(px_o - math.cos(ray_ang) * tlen, py_o + math.sin(ray_ang) * tlen),
                QPointF(px_o, py_o),
            )
            if lbl:
                tr_off = rad * 0.220
                tx_m = px_o - math.cos(ray_ang) * tr_off
                ty_m = py_o + math.sin(ray_ang) * tr_off
                p.setPen(tick_col)
                p.setFont(QFont(DIAL_FONT, 16, QFont.Bold))
                p.drawText(QRectF(tx_m - 22, ty_m - 15, 44, 30), Qt.AlignCenter, lbl)

        p.setPen(tick_col)
        p.setFont(QFont(DIAL_FONT, 14, QFont.Bold))
        _, mpg_lbl_py = _world_to_px(RIGHT_CX, (DIAL_CY + SUB_CY) * 0.5 - 0.015)
        p.drawText(QRectF(rx - 32, mpg_lbl_py - 12, 64, 24), Qt.AlignCenter, "mpg")

        # Horizontal bezel seam & recessed LCD frames ONLY (zero wireframe boxes around hidden arrows)
        hx0, hy0 = _world_to_px(-0.24, -0.055)
        hx1, hy1 = _world_to_px(+0.24, -0.085)
        p.setPen(QPen(QColor("#171A21"), 1.6))
        p.setBrush(QColor("#090B0F"))
        p.drawRoundedRect(QRectF(hx0, hy0, hx1 - hx0, hy1 - hy0), 3, 3)

        for cy_w, w_u, h_u in ((-0.215, 0.36, 0.245), (-0.495, 0.60, 0.235)):
            x0, y0 = _world_to_px(-w_u / 2, cy_w + h_u / 2)
            x1, y1 = _world_to_px(+w_u / 2, cy_w - h_u / 2)
            p.setPen(QPen(QColor("#1F242D"), 2.0))
            p.setBrush(QColor("#050608"))
            p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 4, 4)

        p.end()

    def build_frame_image(self, st: Dict[str, Any]) -> QImage:
        lit_level = round(float(st.get("backlight_glow", 0.0)), 2)
        if self._base_key != (lit_level,):
            self._paint_static_dials(lit_level)
            self._base_key = (lit_level,)

        self._dyn_img = self._base_img.copy()
        if not st.get("powered", False):
            # Completely OFF: dead-front stealth center & dark LCDs
            return self._dyn_img

        p = QPainter(self._dyn_img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        telltales: Dict[str, Optional[QColor]] = st.get("telltales", {})

        # Symmetrical Upper Telltale Matrix (zero wireframe boxes around hidden arrows)
        grid_coords = {
            "left_arrow":  (-0.315, 0.338, 50),
            "right_arrow": (+0.315, 0.338, 50),
            "steering":    (-0.185, 0.338, 46),
            "abs":         (-0.062, 0.338, 46),
            "airbag":      (+0.062, 0.338, 46),
            "seatbelt":    (+0.185, 0.338, 46),
            "brake":       (-0.130, 0.228, 46),
            "highbeam":    (+0.000, 0.228, 48),
            "mil":         (+0.130, 0.228, 48),
            "ffog":        (-0.130, 0.120, 46),
            "dsc":         (+0.000, 0.120, 46),
            "rfog":        (+0.130, 0.120, 46),
            "dtc":         (+0.000, +0.025, 48),
            "tpms":        (+0.128, +0.025, 42),
        }
        for key, (wx, wy, sz) in grid_coords.items():
            col = telltales.get(key)
            if col is not None:
                px, py = _world_to_px(wx, wy)
                _draw_telltale_icon(p, key, QRectF(px - sz / 2, py - sz / 2, sz, sz), col)

        # Upper Check-Control Popup Box
        popup_cc = st.get("popup_cc")
        if popup_cc:
            x0, y0 = _world_to_px(-0.178, -0.095)
            x1, y1 = _world_to_px(+0.178, -0.335)
            _draw_cc_popup_graphic(
                p,
                QRectF(x0, y0, x1 - x0, y1 - y0),
                popup_cc["cc_id"],
                popup_cc["label"],
                popup_cc["is_red"],
            )

        # Lower Segmented Amber LCD (clean gap between odometer digits & "mls")
        x0, y0 = _world_to_px(-0.298, -0.380)
        x1, y1 = _world_to_px(+0.298, -0.610)
        lcd_rc = QRectF(x0, y0, x1 - x0, y1 - y0)
        amber_bg = QLinearGradient(lcd_rc.topLeft(), lcd_rc.bottomLeft())
        amber_bg.setColorAt(0.0, QColor(122, 60, 4, 244))
        amber_bg.setColorAt(0.5, QColor(145, 74, 6, 246))
        amber_bg.setColorAt(1.0, QColor(96, 46, 2, 244))
        p.setBrush(amber_bg)
        p.setPen(QPen(QColor("#E68B16"), 2.0))
        p.drawRoundedRect(lcd_rc, 4, 4)

        seg_fg = QColor("#FFD04A")
        p.setPen(seg_fg)
        lw, lh = lcd_rc.width(), lcd_rc.height()

        # Row 1 (top line): Clock icon + Time + Outside Temp + ▲▼ scroll triangles
        p.setFont(QFont("Consolas", 19, QFont.Bold))
        rtc_short = st.get("rtc_short", "12:00")
        temp_str = st.get("temp_str", "--.-°C")
        clk_cx, clk_cy = lcd_rc.x() + 19, lcd_rc.y() + 25
        p.setPen(QPen(seg_fg, 2.0))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(clk_cx, clk_cy), 8, 8)
        p.drawLine(QPointF(clk_cx, clk_cy), QPointF(clk_cx, clk_cy - 5))
        p.drawLine(QPointF(clk_cx, clk_cy), QPointF(clk_cx + 4, clk_cy + 2))
        p.drawText(QRectF(lcd_rc.x() + 36, lcd_rc.y() + 10, lw - 76, 32), Qt.AlignLeft | Qt.AlignVCenter, f"{rtc_short}   {temp_str}")

        up_dn_x = lcd_rc.right() - 20
        p.setBrush(seg_fg)
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(up_dn_x, lcd_rc.y() + 10), QPointF(up_dn_x - 8, lcd_rc.y() + 21), QPointF(up_dn_x + 8, lcd_rc.y() + 21)]))
        p.drawPolygon(QPolygonF([QPointF(up_dn_x, lcd_rc.y() + 39), QPointF(up_dn_x - 8, lcd_rc.y() + 28), QPointF(up_dn_x + 8, lcd_rc.y() + 28)]))

        # Row 2 (bottom line): "100419  mls" (zero overlap via exact width metric) + snowflake (<=3C) + ⚠ 008
        odo_str = str(st.get("odo_val", "100419"))
        odo_font = QFont("Consolas", 25, QFont.Bold)
        p.setFont(odo_font)
        p.setPen(seg_fg)
        odo_w = p.fontMetrics().horizontalAdvance(odo_str)
        odo_x = lcd_rc.x() + 10
        p.drawText(QRectF(odo_x, lcd_rc.y() + 52, odo_w + 6, 44), Qt.AlignLeft | Qt.AlignVCenter, odo_str)
        p.setFont(QFont(DIAL_FONT, 15, QFont.Bold))
        p.drawText(QRectF(odo_x + odo_w + 10, lcd_rc.y() + 60, 46, 32), Qt.AlignLeft | Qt.AlignVCenter, "mls")

        cc_num = st.get("lcd_cc_num")
        is_cold = st.get("is_cold", False)
        if is_cold:
            sx, sy = lcd_rc.right() - 122, lcd_rc.y() + 74
            p.setPen(QPen(seg_fg, 1.8))
            for dg in (0, 60, 120):
                ar = math.radians(dg)
                p.drawLine(QPointF(sx - math.cos(ar) * 8, sy - math.sin(ar) * 8), QPointF(sx + math.cos(ar) * 8, sy + math.sin(ar) * 8))

        if cc_num:
            tri_x, tri_y = lcd_rc.right() - 92, lcd_rc.y() + 74
            p.setPen(QPen(seg_fg, 2.3))
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(tri_x, tri_y - 11), QPointF(tri_x - 11, tri_y + 9), QPointF(tri_x + 11, tri_y + 9)]))
            p.setFont(QFont(DIAL_FONT, 12, QFont.Bold))
            p.drawText(QRectF(tri_x - 7, tri_y - 5, 14, 14), Qt.AlignCenter, "!")
            p.setFont(QFont("Consolas", 25, QFont.Bold))
            p.drawText(QRectF(lcd_rc.right() - 78, lcd_rc.y() + 52, 70, 44), Qt.AlignRight | Qt.AlignVCenter, f"{cc_num:03d}")
        else:
            date_str = st.get("date_short", "18.12.26")
            p.setFont(QFont("Consolas", 17, QFont.Bold))
            p.drawText(QRectF(lcd_rc.right() - 124, lcd_rc.y() + 58, 114, 34), Qt.AlignRight | Qt.AlignVCenter, date_str)

        p.end()
        return self._dyn_img


def _make_vis_key(st: Dict[str, Any]) -> Tuple[Any, ...]:
    tt = tuple((k, v.name() if v is not None else "") for k, v in sorted(st.get("telltales", {}).items()))
    pc = st.get("popup_cc")
    pc_key = (pc["cc_id"], pc["label"], pc["is_red"]) if pc else None
    return (
        bool(st.get("powered")),
        round(float(st.get("backlight_glow", 0.0)), 2),
        tt,
        pc_key,
        st.get("odo_val"),
        st.get("rtc_short"),
        st.get("date_short"),
        st.get("temp_str"),
        st.get("lcd_cc_num"),
    )


class Kombi3DOpenGLWidget(QOpenGLWidget):
    """True 3D Hardware OpenGL BMW E90 KOMBI with 1:1 geometry, chrome rings, raised needles & live sync."""

    camera_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(255)
        self.setMouseTracking(True)

        self._atlas = KombiFaceAtlasRenderer()
        self._tex_id: Optional[int] = None
        self._tex_allocated = False
        self._tex_dirty = True
        self._last_tex_key: Optional[Tuple[Any, ...]] = None
        self._quad = None

        # Camera spherical orbit (0,0 = dead-on 1:1 Front view framed cleanly inside viewport)
        self._yaw = 0.0
        self._pitch = 3.0
        self._zoom = 2.95
        self._last_pos: Optional[QPoint] = None

        # Cluster live simulated state
        self._target_rpm = 0.0
        self._cur_rpm = 0.0
        self._target_mph = 0.0
        self._cur_mph = 0.0
        self._target_fuel = 0.0
        self._cur_fuel = 0.0
        self._target_mpg_frac = 0.0  # 0.0 (left park/inf) .. 1.0 (right max load)
        self._cur_mpg_frac = 0.0

        self._ign_mode = 0
        self._txmode = 2
        self._online = False
        self._last_rx_ts = 0.0
        self._low = False
        self._high = False
        self._ffog = False
        self._rfog = False
        self._hb = False
        self._seatbelt_tx = False
        self._backlight = False
        self._dimmer_raw = 220
        self._ind_mode = "off"
        self._blink_phase = True
        self._active_cc: Set[int] = set()
        self._rx_cc_slots: List[int] = []
        self._outside_temp: Optional[float] = None
        self._rtc_str = "--:--  --.--.----"
        self._odo_km: Optional[int] = None
        self._fuel_rate_uls = 0.0
        self._gear_txt = "N"
        self._cruise_active = False
        self._cruise_spd = 0
        self._kwp_overrides: Dict[str, float] = {}

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick_anim)
        self._anim_timer.start(16)

        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._tick_blink)
        self._blink_timer.start(500)

    def set_camera_preset(self, preset: str) -> None:
        if preset == "front":
            self._yaw, self._pitch, self._zoom = 0.0, 2.0, 2.92
        elif preset == "driver":
            self._yaw, self._pitch, self._zoom = -16.0, 10.0, 3.02
        elif preset == "iso_right":
            self._yaw, self._pitch, self._zoom = +18.0, 12.0, 3.02
        elif preset == "center":
            self._yaw, self._pitch, self._zoom = 0.0, 4.0, 1.68
        self.update()

    # ------------------------------------------------------------------
    # State Sync (Both TX Controls & Live Real-Car RX Telemetry)
    # ------------------------------------------------------------------
    def _is_powered(self) -> bool:
        if self._txmode == 0:
            # Silent listen: powered only if real RX frames arrived very recently
            return False
        return self._ign_mode >= 1

    def update_tx_state(self, **kw: Any) -> None:
        if "rpm" in kw:
            self._target_rpm = float(kw["rpm"])
        if "speed" in kw:
            self._target_mph = float(kw["speed"]) * 0.621371
        if "fuel" in kw:
            self._target_fuel = float(kw["fuel"])
        if "fuelrate" in kw:
            self._fuel_rate_uls = float(kw["fuelrate"])
        if "ign" in kw:
            self._ign_mode = int(kw["ign"])
        if "txmode" in kw:
            self._txmode = int(kw["txmode"])
        if "ind" in kw:
            self._ind_mode = str(kw["ind"])
            self._blink_phase = True
        if "low" in kw:
            self._low = bool(kw["low"])
        if "high" in kw:
            self._high = bool(kw["high"])
        if "ffog" in kw:
            self._ffog = bool(kw["ffog"])
        if "rfog" in kw:
            self._rfog = bool(kw["rfog"])
        if "hb" in kw:
            self._hb = bool(kw["hb"])
        if "seatbelt" in kw:
            self._seatbelt_tx = bool(kw["seatbelt"])
        if "backlight" in kw:
            self._backlight = bool(kw["backlight"])
        if "dimmer" in kw:
            self._dimmer_raw = int(kw["dimmer"])
        if "gear" in kw:
            self._gear_txt = str(kw["gear"])
        if "cruise_active" in kw:
            self._cruise_active = bool(kw["cruise_active"])
        if "cruise_spd" in kw:
            self._cruise_spd = int(kw["cruise_spd"])
        elif "cruise_speed" in kw:
            self._cruise_spd = int(round(float(kw["cruise_speed"]) / 1.60934))
        if "cc_set" in kw:
            self._active_cc = set(kw["cc_set"])
        if "kwp_override" in kw:
            k, v = kw["kwp_override"]
            if v is None:
                self._kwp_overrides.pop(k, None)
            else:
                self._kwp_overrides[k] = float(v)
        self._recompute_mpg_target()
        vis_key = _make_vis_key(self._gather_visual_state())
        if vis_key != self._last_tex_key:
            self._tex_dirty = True
        self.update()

    def update_rx_telemetry(self, stats: Dict[str, Any]) -> None:
        rx_tot = int(stats.get("rx_total") or 0)
        changed = False
        if "txmode" in stats:
            nm = int(stats["txmode"])
            if nm != self._txmode:
                self._txmode = nm
                changed = True
        if rx_tot > 0:
            # Prefer real cluster 0x1B4 speed echo if moving
            echo_mph = float(stats.get("speed_echo_mph") or 0.0)
            if echo_mph > 0.2 and abs(echo_mph - self._target_mph) > 0.05:
                self._target_mph = echo_mph
                changed = True
            nhb = bool(stats.get("handbrake", self._hb))
            if nhb != self._hb:
                self._hb = nhb
                changed = True
        self._outside_temp = stats.get("outside_temp_c")
        self._rtc_str = stats.get("rtc_text") or self._rtc_str
        self._odo_km = stats.get("odo_km")
        self._rx_cc_slots = list(stats.get("active_cc") or [])
        old_mpg = self._target_mpg_frac
        self._recompute_mpg_target()
        if abs(self._target_mpg_frac - old_mpg) > 0.005:
            changed = True
        vis_key = _make_vis_key(self._gather_visual_state())
        if vis_key != self._last_tex_key:
            self._tex_dirty = True
            changed = True
        if changed:
            self.update()

    def _recompute_mpg_target(self) -> None:
        # Matches real BMW E90 cluster: MPG needle parks at left (0.0) when stationary (< 2 mph) or engine off
        if not self._is_powered() or self._ign_mode < 2 or self._fuel_rate_uls <= 10 or self._target_mph < 2.0:
            self._target_mpg_frac = 0.0
            return
        spd_kph = self._target_mph * 1.60934
        l_per_100 = (self._fuel_rate_uls * 0.36) / spd_kph
        if l_per_100 <= 2.0:
            self._target_mpg_frac = 0.14
        else:
            mpg = 282.48 / l_per_100
            if mpg >= 50:
                self._target_mpg_frac = 0.38 * max(0.08, (95 - min(95, mpg)) / 45.0)
            elif mpg >= 30:
                self._target_mpg_frac = 0.38 + (50 - mpg) / 20.0 * 0.18
            elif mpg >= 20:
                self._target_mpg_frac = 0.56 + (30 - mpg) / 10.0 * 0.16
            elif mpg >= 16:
                self._target_mpg_frac = 0.72 + (20 - mpg) / 4.0 * 0.15
            else:
                self._target_mpg_frac = min(1.0, 0.87 + (16 - mpg) / 16.0 * 0.13)

    def _tick_anim(self) -> None:
        pwr = self._is_powered() and self._ign_mode >= 2
        tgt_rpm = self._kwp_overrides.get("0x21", self._target_rpm if pwr else 0.0)
        tgt_mph = self._kwp_overrides.get("0x20", self._target_mph if pwr else 0.0)
        tgt_fuel = self._kwp_overrides.get("0x22", self._target_fuel if self._is_powered() else 0.0)
        tgt_mpg = self._kwp_overrides.get("0x23", self._target_mpg_frac if pwr else 0.0)

        changed = False
        for attr, tgt, k in (
            ("_cur_rpm", tgt_rpm, 0.50),
            ("_cur_mph", tgt_mph, 0.50),
            ("_cur_fuel", tgt_fuel, 0.44),
            ("_cur_mpg_frac", tgt_mpg, 0.48),
        ):
            cur = getattr(self, attr)
            d = tgt - cur
            if abs(d) > 0.002 * max(1.0, abs(tgt)):
                setattr(self, attr, cur + d * k)
                changed = True
            elif cur != tgt:
                setattr(self, attr, tgt)
                changed = True
        if changed:
            self.update()

    def _tick_blink(self) -> None:
        if self._ind_mode in ("left", "right", "hazard"):
            self._blink_phase = not self._blink_phase
            self._tex_dirty = True
            self.update()

    # ------------------------------------------------------------------
    # Gather Render State for Atlas + Needles
    # ------------------------------------------------------------------
    def _gather_visual_state(self) -> Dict[str, Any]:
        pwr = self._is_powered()
        bl_on = pwr and (self._backlight or self._low)
        glow = 1.0 if bl_on else 0.0

        all_cc = set(self._active_cc) | set(self._rx_cc_slots)
        telltales: Dict[str, Optional[QColor]] = {}

        if pwr:
            # Left / Right Blinkers (only active blink modes, matching real 0x91/0xA1/0xB1 F0)
            l_lit = self._ind_mode in ("left", "hazard") and self._blink_phase
            r_lit = self._ind_mode in ("right", "hazard") and self._blink_phase
            if l_lit:
                telltales["left_arrow"] = QColor("#2AE858")
            if r_lit:
                telltales["right_arrow"] = QColor("#2AE858")

            if self._seatbelt_tx:
                telltales["seatbelt"] = QColor("#FF3B30")

            if self._ign_mode >= 2:
                if self._high:
                    telltales["highbeam"] = QColor("#0E88FF")
                if self._ffog:
                    telltales["ffog"] = QColor("#2AE858")
                if self._rfog:
                    telltales["rfog"] = QColor("#FF9500")
                if self._hb or 42 in all_cc or 308 in all_cc:
                    telltales["brake"] = QColor("#FF3B30")
                if 73 in all_cc:
                    telltales["steering"] = QColor("#FFB300")
                if 42 in all_cc:
                    telltales["abs"] = QColor("#FFB300")
                    telltales["dsc"] = QColor("#FFB300")
                if 97 in all_cc:
                    telltales["airbag"] = QColor("#FF3B30")
                    telltales["seatbelt"] = QColor("#FF3B30")
                if 31 in all_cc or 34 in all_cc:
                    telltales["mil"] = QColor("#FFB300")
                if 215 in all_cc or 35 in all_cc or 36 in all_cc or 184 in all_cc:
                    telltales["dsc"] = QColor("#FFB300")
                    telltales["dtc"] = QColor("#FFB300")
                if 357 in all_cc or 673 in all_cc:
                    telltales["dtc"] = QColor("#FFB300")
                if 50 in all_cc or 63 in all_cc or 147 in all_cc:
                    telltales["tpms"] = QColor("#FF3B30") if (63 in all_cc or 147 in all_cc) else QColor("#FFB300")

        # Upper Check-Control Graphic Popup selection (highest priority, else Cruise 0x200 banner)
        popup = None
        if pwr and self._ign_mode >= 2:
            if all_cc:
                prio = [39, 212, 213, 97, 207, 308, 63, 147, 34, 31, 42, 257, 166, 715, 716, 282, 19, 79, 281, 275, 28, 73, 673, 50]
                chosen = next((c for c in prio if c in all_cc), sorted(all_cc)[0])
                red_ids = {39, 41, 62, 63, 97, 105, 139, 140, 141, 143, 147, 207, 212, 213, 302, 308, 508, 640, 715, 716}
                lbl_map = {
                    19: "BOOT OPEN", 31: "EMISSIONS", 34: "ENGINE", 39: "OVERHEAT", 42: "ABS/DSC", 50: "TIRE LOW",
                    73: "STEERING", 79: "ICE <=3C", 97: "AIRBAG", 166: "COOLANT", 207: "CENTRAL", 212: "OIL PRESS",
                    213: "BATTERY", 257: "HOT ENG", 275: "FUEL LOW", 281: "SERVICE", 282: "HOOD OPEN",
                    308: "BRAKE RED", 673: "DSC OFF", 715: "DOOR L", 716: "DOOR R",
                }
                popup = {"cc_id": chosen, "label": lbl_map.get(chosen, f"CC {chosen}"), "is_red": chosen in red_ids}
            elif self._cruise_active:
                popup = {"cc_id": 200, "label": f"CRUISE {self._cruise_spd} mph", "is_red": False}

        odo_val = f"{int(self._odo_km * 0.621371)}" if self._odo_km else "------"
        t_str = f"{self._outside_temp:+.1f}°C" if self._outside_temp is not None else "--.-°C"
        rtc_parts = self._rtc_str.split()
        rtc_short = rtc_parts[0][:5] if rtc_parts else "--:--"
        date_short = rtc_parts[1] if len(rtc_parts) > 1 else "--.--.----"
        cc_num = popup["cc_id"] if (popup and popup["cc_id"] != 200) else None

        return {
            "powered": pwr,
            "backlight_glow": glow,
            "telltales": telltales,
            "popup_cc": popup,
            "odo_val": odo_val,
            "rtc_short": rtc_short,
            "date_short": date_short,
            "temp_str": t_str,
            "is_cold": (self._outside_temp is not None and self._outside_temp <= 3.0),
            "lcd_cc_num": cc_num,
        }

    # ------------------------------------------------------------------
    # OpenGL 3D Pipeline
    # ------------------------------------------------------------------
    def initializeGL(self) -> None:
        GL.glClearColor(0.025, 0.032, 0.048, 1.0)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_LIGHT0)
        GL.glEnable(GL.GL_LIGHT1)
        GL.glEnable(GL.GL_COLOR_MATERIAL)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glEnable(GL.GL_NORMALIZE)

        GL.glLightfv(GL.GL_LIGHT0, GL.GL_POSITION, [1.2, 2.4, 3.6, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_DIFFUSE, [0.68, 0.69, 0.71, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_SPECULAR, [0.40, 0.41, 0.44, 1.0])
        GL.glLightfv(GL.GL_LIGHT1, GL.GL_POSITION, [-2.0, 1.2, 2.8, 1.0])
        GL.glLightfv(GL.GL_LIGHT1, GL.GL_DIFFUSE, [0.22, 0.22, 0.24, 1.0])
        GL.glLightModelfv(GL.GL_LIGHT_MODEL_AMBIENT, [0.20, 0.20, 0.22, 1.0])

        self._tex_id = GL.glGenTextures(1)
        self._tex_allocated = False
        self._last_tex_key = None
        self._tex_dirty = True
        if self._quad is None:
            self._quad = GLU.gluNewQuadric()

    def resizeGL(self, w: int, h: int) -> None:
        GL.glViewport(0, 0, max(1, w), max(1, h))
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadIdentity()
        GLU.gluPerspective(34.0, max(1.0, float(w)) / max(1.0, float(h)), 0.1, 20.0)
        GL.glMatrixMode(GL.GL_MODELVIEW)

    def _upload_face_texture(self) -> None:
        if self._tex_id is None:
            return
        st = self._gather_visual_state()
        vis_key = _make_vis_key(st)
        if self._tex_allocated and vis_key == self._last_tex_key:
            self._tex_dirty = False
            return
        img = self._atlas.build_frame_image(st)
        buf = np.frombuffer(img.constBits(), dtype=np.uint8, count=TEX_W * TEX_H * 4)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._tex_id)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        if not self._tex_allocated:
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
            GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, TEX_W, TEX_H, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, buf)
            self._tex_allocated = True
        else:
            GL.glTexSubImage2D(GL.GL_TEXTURE_2D, 0, 0, 0, TEX_W, TEX_H, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, buf)
        self._last_tex_key = vis_key
        self._tex_dirty = False

    def cleanup(self) -> None:
        self._anim_timer.stop()
        self._blink_timer.stop()
        if self._quad is not None:
            try:
                GLU.gluDeleteQuadric(self._quad)
            except Exception:
                pass
            self._quad = None

    def _draw_chrome_bezel_ring(self, cx: float, cy: float, r_in: float, r_out: float, z_front: float) -> None:
        """Draw 3D extruded beveled satin-chrome instrument ring."""
        segs = 64
        r_mid = (r_in + r_out) * 0.52
        z_back = 0.002
        GL.glMaterialfv(GL.GL_FRONT_AND_BACK, GL.GL_SPECULAR, [0.9, 0.92, 0.95, 1.0])
        GL.glMaterialf(GL.GL_FRONT_AND_BACK, GL.GL_SHININESS, 72.0)

        # Inner angled wall + top bevel + outer rim (neutral brushed satin chrome matching photos)
        rings = [
            (r_in, z_back, (0.34, 0.35, 0.37)),
            (r_in + 0.010, z_front, (0.55, 0.56, 0.59)),
            (r_mid, z_front + 0.010, (0.66, 0.67, 0.70)),
            (r_out, z_front - 0.008, (0.42, 0.43, 0.46)),
            (r_out + 0.006, z_back, (0.10, 0.11, 0.12)),
        ]
        for k in range(len(rings) - 1):
            r0, z0, col0 = rings[k]
            r1, z1, col1 = rings[k + 1]
            GL.glBegin(GL.GL_QUAD_STRIP)
            for i in range(segs + 1):
                a = 2.0 * math.pi * i / segs
                ca, sa = math.cos(a), math.sin(a)
                nx, ny = ca * 0.5, sa * 0.5
                GL.glNormal3f(nx, ny, 0.86)
                GL.glColor3f(*col0)
                GL.glVertex3f(cx + ca * r0, cy + sa * r0, z0)
                GL.glColor3f(*col1)
                GL.glVertex3f(cx + ca * r1, cy + sa * r1, z1)
            GL.glEnd()

    def _draw_needle_3d(self, cx: float, cy: float, z: float, angle_deg: float, length: float, width: float, cap_r: float, glow: float) -> None:
        """Draw raised 3D tapered BMW needle + matte black/chrome center hub."""
        GL.glPushMatrix()
        GL.glTranslatef(cx, cy, z)
        GL.glRotatef(angle_deg, 0.0, 0.0, 1.0)

        # Glowing BMW Amber-Orange (#FF6E00..#FF8C00, never yellow/pink) when lit
        if glow > 0.05:
            r_n, g_n, b_n = 1.0, 0.24, 0.0
            GL.glMaterialfv(GL.GL_FRONT_AND_BACK, GL.GL_EMISSION, [0.72 * glow, 0.14 * glow, 0.0, 1.0])
        else:
            r_n, g_n, b_n = 0.74, 0.74, 0.76
            GL.glMaterialfv(GL.GL_FRONT_AND_BACK, GL.GL_EMISSION, [0.0, 0.0, 0.0, 1.0])

        tip_x = length
        tail_x = -cap_r * 0.45
        w_base = width
        w_tip = width * 0.24
        zh = 0.016

        GL.glColor3f(r_n, g_n, b_n)
        # Top prism spine
        GL.glBegin(GL.GL_QUADS)
        GL.glNormal3f(0.0, 0.0, 1.0)
        GL.glVertex3f(tail_x, -w_base, zh)
        GL.glVertex3f(tip_x, -w_tip, zh)
        GL.glVertex3f(tip_x, +w_tip, zh)
        GL.glVertex3f(tail_x, +w_base, zh)
        GL.glEnd()
        # Side facets
        GL.glBegin(GL.GL_QUAD_STRIP)
        for vx, vy in ((tail_x, -w_base), (tip_x, -w_tip), (tip_x, +w_tip), (tail_x, +w_base), (tail_x, -w_base)):
            GL.glColor3f(r_n * 0.72, g_n * 0.72, b_n * 0.72)
            GL.glVertex3f(vx, vy, 0.0)
            GL.glColor3f(r_n, g_n, b_n)
            GL.glVertex3f(vx, vy, zh)
        GL.glEnd()

        GL.glMaterialfv(GL.GL_FRONT_AND_BACK, GL.GL_EMISSION, [0.0, 0.0, 0.0, 1.0])

        # Solid matte black center hub cap matching real hardware
        segs = 36
        cap_h = 0.032
        GL.glColor3f(0.05, 0.055, 0.065)
        GL.glBegin(GL.GL_QUAD_STRIP)
        for i in range(segs + 1):
            a = 2.0 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            GL.glNormal3f(ca, sa, 0.15)
            GL.glVertex3f(ca * cap_r, sa * cap_r, 0.0)
            GL.glVertex3f(ca * (cap_r * 0.94), sa * (cap_r * 0.94), cap_h)
        GL.glEnd()
        GL.glBegin(GL.GL_TRIANGLE_FAN)
        GL.glNormal3f(0.0, 0.0, 1.0)
        GL.glColor3f(0.075, 0.080, 0.090)
        GL.glVertex3f(0.0, 0.0, cap_h)
        GL.glColor3f(0.045, 0.050, 0.058)
        for i in range(segs + 1):
            a = 2.0 * math.pi * i / segs
            GL.glVertex3f(math.cos(a) * (cap_r * 0.94), math.sin(a) * (cap_r * 0.94), cap_h)
        GL.glEnd()
        GL.glPopMatrix()

    def _draw_housing_shroud_and_pin(self) -> None:
        """Draw 3D outer BMW contoured hooded shroud arch, lower bezel & bottom-left trip reset pin."""
        GL.glMaterialfv(GL.GL_FRONT_AND_BACK, GL.GL_SPECULAR, [0.18, 0.19, 0.22, 1.0])
        GL.glMaterialf(GL.GL_FRONT_AND_BACK, GL.GL_SHININESS, 24.0)

        # Curved top hooded binnacle arch (extruded in Z from -0.05 to +0.24)
        segs = 44
        z_back, z_front = -0.06, 0.24
        GL.glColor3f(0.05, 0.055, 0.065)
        GL.glBegin(GL.GL_QUAD_STRIP)
        for i in range(segs + 1):
            t = i / segs
            x = -1.78 + t * 3.56
            arch_y = 0.72 + 0.20 * math.sin(t * math.pi)
            GL.glNormal3f(0.0, -0.35, 0.94)
            GL.glVertex3f(x, arch_y, z_back)
            GL.glVertex3f(x, arch_y + 0.04, z_front)
        GL.glEnd()

        # Side sloped bezels & bottom sill
        bezel_pts = [
            (-1.82, -0.78, -1.76, +0.72),
            (+1.76, +0.72, +1.82, -0.78),
            (-1.82, -0.78, +1.82, -0.78),
        ]
        GL.glColor3f(0.055, 0.060, 0.070)
        for x0, y0, x1, y1 in bezel_pts:
            GL.glBegin(GL.GL_QUADS)
            GL.glNormal3f(0.0, 0.0, 1.0)
            GL.glVertex3f(x0, y0, -0.04)
            GL.glVertex3f(x1, y1, -0.04)
            GL.glVertex3f(x1, y1, 0.14)
            GL.glVertex3f(x0, y0, 0.14)
            GL.glEnd()

        # Physical Trip Odometer Reset Pin (bottom-left bezel)
        px, py = -1.56, -0.60
        GL.glPushMatrix()
        GL.glTranslatef(px, py, 0.01)
        GL.glColor3f(0.08, 0.09, 0.11)
        quad = self._quad
        if quad is not None:
            GLU.gluCylinder(quad, 0.032, 0.028, 0.18, 20, 1)
            GL.glTranslatef(0.0, 0.0, 0.18)
            GLU.gluSphere(quad, 0.028, 16, 12)
        GL.glPopMatrix()

    def _draw_smoked_glass_sheen(self) -> None:
        """Subtle curved acrylic glass glare highlight (purely cosmetic depth cue)."""
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glBegin(GL.GL_QUADS)
        GL.glColor4f(1.0, 1.0, 1.0, 0.055)
        GL.glVertex3f(-1.60, 0.62, 0.11)
        GL.glVertex3f(+1.60, 0.62, 0.11)
        GL.glColor4f(1.0, 1.0, 1.0, 0.0)
        GL.glVertex3f(+1.65, 0.05, 0.11)
        GL.glVertex3f(-1.65, 0.05, 0.11)
        GL.glEnd()
        GL.glDepthMask(GL.GL_TRUE)
        GL.glEnable(GL.GL_LIGHTING)

    def paintGL(self) -> None:
        if self._tex_dirty:
            self._upload_face_texture()

        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        GL.glLoadIdentity()
        GL.glTranslatef(0.0, -0.02, -self._zoom)
        GL.glRotatef(self._pitch, 1.0, 0.0, 0.0)
        GL.glRotatef(self._yaw, 0.0, 1.0, 0.0)

        # 1. Textured main dial + center stealth telltales & LCD quad
        GL.glDisable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_TEXTURE_2D)
        if self._tex_id is not None:
            GL.glBindTexture(GL.GL_TEXTURE_2D, self._tex_id)
        GL.glColor3f(1.0, 1.0, 1.0)
        hw, hh = PLANE_W * 0.5, PLANE_H * 0.5
        GL.glBegin(GL.GL_QUADS)
        GL.glTexCoord2f(0.0, 1.0); GL.glVertex3f(-hw, -hh, 0.0)
        GL.glTexCoord2f(1.0, 1.0); GL.glVertex3f(+hw, -hh, 0.0)
        GL.glTexCoord2f(1.0, 0.0); GL.glVertex3f(+hw, +hh, 0.0)
        GL.glTexCoord2f(0.0, 0.0); GL.glVertex3f(-hw, +hh, 0.0)
        GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_LIGHTING)

        # 2. 3D Binnacle housing + trip reset pin
        self._draw_housing_shroud_and_pin()

        # 3. 3D Satin-Chrome Instrument Rings
        self._draw_chrome_bezel_ring(LEFT_CX, DIAL_CY, RING_R_IN, RING_R_OUT, 0.055)
        self._draw_chrome_bezel_ring(RIGHT_CX, DIAL_CY, RING_R_IN, RING_R_OUT, 0.055)

        # 4. 3D Slim Tapering Needles + Exact Sub-Dial Ray Alignment
        pwr = self._is_powered()
        bl_on = pwr and (self._backlight or self._low)
        n_glow = 1.0 if pwr else 0.0

        spd_ang = 218.0 - (min(162.0, self._cur_mph) / 160.0) * 256.0
        rpm_ang = 222.0 - (min(7300.0, self._cur_rpm) / 7000.0) * 254.0
        fuel_outer = 230.0 + (max(0.0, min(100.0, self._cur_fuel)) / 100.0) * 80.0
        mpg_outer = 230.0 + max(0.0, min(1.0, self._cur_mpg_frac)) * 76.0
        fuel_ang = _sub_ray_deg(fuel_outer, 0.960)
        mpg_ang = _sub_ray_deg(mpg_outer, 0.960)

        self._draw_needle_3d(LEFT_CX, SUB_CY, 0.016, fuel_ang, 0.340, 0.009, 0.052, n_glow)
        self._draw_needle_3d(RIGHT_CX, SUB_CY, 0.016, mpg_ang, 0.340, 0.009, 0.052, n_glow)
        self._draw_needle_3d(LEFT_CX, DIAL_CY, 0.038, spd_ang, 0.605, 0.015, 0.090, n_glow)
        self._draw_needle_3d(RIGHT_CX, DIAL_CY, 0.038, rpm_ang, 0.605, 0.015, 0.090, n_glow)

        # 5. Curved clear smoked lens specular sheen
        self._draw_smoked_glass_sheen()

    # ------------------------------------------------------------------
    # Mouse Orbit + Wheel Zoom + Double-Click Reset
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._last_pos = event.position().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if self._last_pos is not None and (event.buttons() & Qt.LeftButton):
            cur = event.position().toPoint()
            dx = cur.x() - self._last_pos.x()
            dy = cur.y() - self._last_pos.y()
            self._last_pos = cur
            self._yaw = max(-45.0, min(45.0, self._yaw + dx * 0.35))
            self._pitch = max(-18.0, min(32.0, self._pitch + dy * 0.35))
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._last_pos = None

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y() / 120.0
        self._zoom = max(1.30, min(4.20, self._zoom - delta * 0.16))
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        self.set_camera_preset("front")
