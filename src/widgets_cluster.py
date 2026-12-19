"""
BMW Obsidian Studio Reusable Widgets & 3D OpenGL Hero Container.

Replaces the legacy 2D preview completely with the 1:1 3D OpenGL E90 KOMBI simulation.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from kombi_3d import Kombi3DOpenGLWidget


class SectionCard(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(14, 12, 14, 14)
        self._layout.setSpacing(10)
        if title:
            hdr = QHBoxLayout()
            lbl = QLabel(title)
            lbl.setObjectName("SectionTitle")
            hdr.addWidget(lbl)
            if subtitle:
                sub = QLabel(subtitle)
                sub.setObjectName("MutedLabel")
                hdr.addSpacing(8)
                hdr.addWidget(sub)
            hdr.addStretch(1)
            self._layout.addLayout(hdr)

    @property
    def body(self) -> QVBoxLayout:
        return self._layout


def make_big_tile(
    title: str,
    sub: str = "",
    accent: str = "blue",
    checkable: bool = True,
    min_h: int = 62,
) -> QPushButton:
    text = f"{title}\n{sub}" if sub else title
    btn = QPushButton(text)
    btn.setObjectName("BigTile")
    btn.setProperty("accent", accent)
    btn.setCheckable(checkable)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setMinimumHeight(min_h)
    return btn


class Kombi3DHeroPanel(QFrame):
    """Container housing the 1:1 3D OpenGL E90 KOMBI + camera presets & live sync banner."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HeroCard")
        self.setMinimumHeight(295)
        self.setMaximumHeight(345)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(4)

        # Compact top camera + status bar
        bar = QHBoxLayout()
        bar.setSpacing(6)
        title = QLabel("3D LIVE E90 KOMBI (1:1 RHD SW 89.45.80)")
        title.setStyleSheet("font-size:11px; font-weight:800; color:#00A8FF; letter-spacing:0.6px;")
        bar.addWidget(title)

        self.banner_lbl = QLabel("CLUSTER OFF — Drag to orbit | Scroll to zoom | Dbl-Click 1:1 Front")
        self.banner_lbl.setObjectName("MutedLabel")
        bar.addWidget(self.banner_lbl, 1)

        for label, key in [("1:1 Front", "front"), ("3D Driver", "driver"), ("3D Right", "iso_right"), ("Zoom LCD", "center")]:
            b = QPushButton(label)
            b.setObjectName("SmallPill")
            b.setStyleSheet("padding:3px 9px; font-size:11px;")
            b.clicked.connect(lambda _c, k=key: self.gl.set_camera_preset(k))
            bar.addWidget(b)
        lay.addLayout(bar)

        self.gl = Kombi3DOpenGLWidget()
        lay.addWidget(self.gl, 1)

    def update_tx_state(self, **kw: Any) -> None:
        if "banner" in kw:
            self.banner_lbl.setText(str(kw["banner"]))
        self.gl.update_tx_state(**kw)

    def update_rx_telemetry(self, stats: dict) -> None:
        self.gl.update_rx_telemetry(stats)

    def grab_3d_framebuffer(self):
        return self.gl.grabFramebuffer()
