"""
Page 4: Live Events & Real-Time CAN Frame Translator.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard


class PageLiveEvents(QWidget):
    MAX_ROWS = 220

    def __init__(self, worker, parent=None):
        super().__init__(parent)
        self.worker = worker
        self._paused = False
        self._last_payload: Dict[int, str] = {}
        self._event_rows: List[List[str]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(10)

        card = SectionCard("LIVE TRANSLATED EVENTS STREAM", "Real-time plain-English decoding of KOMBI responses & pin/pot inputs")
        bar = QHBoxLayout()

        self.btn_pause = QPushButton("PAUSE STREAM")
        self.btn_pause.setObjectName("ActionAmber")
        self.btn_pause.setCheckable(True)
        self.btn_pause.toggled.connect(self._toggle_pause)

        self.chk_delta = QCheckBox("Changes Only")
        self.chk_delta.setChecked(True)

        self.chk_sys = QCheckBox("Show KWP / Errors")
        self.chk_sys.setChecked(True)

        self.filter_id = QLineEdit()
        self.filter_id.setPlaceholderText("Filter ID / text (e.g. 0x205, Temp, CC=, 5E0)...")

        btn_clear = QPushButton("Clear")
        btn_clear.setObjectName("SmallPill")
        btn_clear.clicked.connect(self._clear)

        btn_export = QPushButton("Export CSV")
        btn_export.setObjectName("ActionPrimary")
        btn_export.clicked.connect(self._export_csv)

        bar.addWidget(self.btn_pause)
        bar.addWidget(self.chk_delta)
        bar.addWidget(self.chk_sys)
        bar.addWidget(self.filter_id, 2)
        bar.addWidget(btn_clear)
        bar.addWidget(btn_export)
        card.body.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Time", "Bus ms", "CAN ID", "Signal Name", "Raw Hex", "Translated Event"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        hdr = self.table.horizontalHeader()
        for col_i, w_px in ((0, 92), (1, 82), (2, 74), (3, 155), (4, 195)):
            hdr.setSectionResizeMode(col_i, QHeaderView.Interactive)
            self.table.setColumnWidth(col_i, w_px)
        hdr.setSectionResizeMode(5, QHeaderView.Stretch)
        card.body.addWidget(self.table, 1)

        self.serial_lbl = QLabel("Last Serial Note: -")
        self.serial_lbl.setObjectName("MutedLabel")
        card.body.addWidget(self.serial_lbl)
        lay.addWidget(card, 1)

        self.worker.frames_batch.connect(self._on_frames)
        self.worker.serial_line.connect(self._on_serial_line)
        self.worker.diag_result.connect(self._on_diag_res)

    def _toggle_pause(self, paused: bool) -> None:
        self._paused = paused
        self.btn_pause.setText("RESUME STREAM" if paused else "PAUSE STREAM")

    def _clear(self) -> None:
        self._last_payload.clear()
        self._event_rows.clear()
        self.table.setRowCount(0)

    def _append_row(self, row_vals: List[str], color_hex: str | None = None) -> None:
        self._event_rows.append(row_vals)
        if len(self._event_rows) > self.MAX_ROWS:
            self._event_rows = self._event_rows[-self.MAX_ROWS:]
        r = self.table.rowCount()
        if r >= self.MAX_ROWS:
            self.table.removeRow(0)
            r -= 1
        self.table.insertRow(r)
        col_hi = QColor(color_hex) if color_hex else None
        for c, val in enumerate(row_vals):
            it = QTableWidgetItem(val)
            if col_hi and c in (2, 5):
                it.setForeground(col_hi)
            self.table.setItem(r, c, it)

    def _on_serial_line(self, s: str) -> None:
        self.serial_lbl.setText(f"Serial: {s}")
        if self._paused or not self.chk_sys.isChecked():
            return
        if any(k in s for k in ("[CAN ERR]", "[OFFLINE]", "[SERIAL", "TxMode", "Mode ->", "[CC]")):
            tstr = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            col = "#FF6961" if ("ERR" in s or "OFFLINE" in s or "LOST" in s) else "#3FE082"
            self._append_row([tstr, "-", "SERIAL", "FirmwareNotice", "-", s], col)
            self.table.scrollToBottom()

    def _on_diag_res(self, d: dict) -> None:
        if self._paused or not self.chk_sys.isChecked():
            return
        tstr = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        st = d.get("status", "")
        col = "#3FE082" if st == "OK" else "#FFB340"
        self._append_row([
            tstr, "-", d.get("resp_id", "0x660"), f"KWP/{d.get('label','')}",
            d.get("resp_hex", ""), f"{st}: {d.get('decoded','')}",
        ], col)
        self.table.scrollToBottom()

    def _on_frames(self, events: list) -> None:
        if self._paused or not events:
            return
        flt = self.filter_id.text().strip().lower()
        delta_only = self.chk_delta.isChecked()
        if len(events) > 40:
            events = events[-40:]

        sb = self.table.verticalScrollBar()
        at_bottom = sb.value() >= (sb.maximum() - 4)
        self.table.setUpdatesEnabled(False)
        added = False
        try:
            for ev in events:
                if delta_only and self._last_payload.get(ev.can_id) == ev.raw_hex:
                    # Always allow 0x5E0 menu events & 0x660 diag frames through
                    if ev.can_id not in (0x660, 0x205, 0x338):
                        continue
                self._last_payload[ev.can_id] = ev.raw_hex

                if flt:
                    hay = f"{ev.can_id_hex} {ev.signal_name} {ev.raw_hex} {ev.decoded}".lower()
                    if flt not in hay:
                        continue

                tstr = datetime.fromtimestamp(ev.ts).strftime("%H:%M:%S.%f")[:-3]
                row_vals = [tstr, str(ev.bus_ms), ev.can_id_hex, ev.signal_name, ev.raw_hex, ev.decoded]
                self._event_rows.append(row_vals)
                if len(self._event_rows) > self.MAX_ROWS:
                    self._event_rows = self._event_rows[-self.MAX_ROWS:]

                r = self.table.rowCount()
                if r >= self.MAX_ROWS:
                    self.table.removeRow(0)
                    r -= 1
                self.table.insertRow(r)
                col_highlight = None
                if ev.can_id in (0x205, 0x338, 0x660):
                    col_highlight = QColor("#FFB340")
                elif ev.can_id in (0x2CA, 0x366, 0x5E0):
                    col_highlight = QColor("#00A8FF")
                for c, val in enumerate(row_vals):
                    it = QTableWidgetItem(val)
                    if col_highlight and c in (2, 5):
                        it.setForeground(col_highlight)
                    self.table.setItem(r, c, it)
                added = True
        finally:
            self.table.setUpdatesEnabled(True)

        if added and at_bottom and self.table.rowCount() > 0:
            self.table.scrollToBottom()

    def _export_csv(self) -> None:
        default_name = f"live_events_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export Translated Events CSV", default_name, "CSV Files (*.csv)")
        if not path:
            return
        with Path(path).open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Time", "Bus_ms", "CAN_ID", "Signal_Name", "Raw_Hex", "Decoded_Translation"])
            w.writerows(self._event_rows)
