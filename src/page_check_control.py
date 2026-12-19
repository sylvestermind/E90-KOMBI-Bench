"""
Page 3: Check-Control & Telltale Matrix (0x592 -> 0x336 / 0x338 / 0x205).

Dynamically populated from external SQLite DB + Suite 4 triage CSVs.
"""

from __future__ import annotations

from typing import Any, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard, make_big_tile


class PageCheckControl(QWidget):
    def __init__(self, worker, dataset, preview=None, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.dataset = dataset
        self.preview = preview
        self._cc_buttons: Dict[int, QPushButton] = {}
        self._active_order: List[int] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(10)

        # Header & Controls
        top_card = SectionCard("CHECK-CONTROL 0x592 DIAGNOSTIC DECK", "Every named CC-ID from DB + all Suite 4 ACKed / HIGH_INTEREST hits")
        crow = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search CC-ID, alias, description (e.g. 34, oil, brake, 184)...")
        self.search_box.textChanged.connect(self._rebuild_grid)

        self.filter_combo = QComboBox()
        self.filter_combo.addItems([
            "Bench Verified + Named (61)",
            "HIGH_INTEREST Alerts (0xF1 / 0xF3)",
            "All Catalog + Suite 4 ACKed",
            "Bench Verified Only (10)",
            "RED Warnings Only",
            "AMBER Warnings Only",
        ])
        self.filter_combo.currentIndexChanged.connect(self._rebuild_grid)

        self.direct_id = QSpinBox()
        self.direct_id.setRange(1, 999)
        self.direct_id.setValue(34)
        btn_on = QPushButton("Direct ON")
        btn_on.setObjectName("ActionAmber")
        btn_on.clicked.connect(lambda: self._send_cc(self.direct_id.value(), True))
        btn_off = QPushButton("Direct OFF")
        btn_off.setObjectName("SmallPill")
        btn_off.clicked.connect(lambda: self._send_cc(self.direct_id.value(), False))
        btn_clear_all = QPushButton("CLEAR ALL CC (alloff)")
        btn_clear_all.setObjectName("ActionDanger")
        btn_clear_all.clicked.connect(self._clear_all)

        crow.addWidget(self.search_box, 3)
        crow.addWidget(self.filter_combo, 2)
        crow.addWidget(self.direct_id)
        crow.addWidget(btn_on)
        crow.addWidget(btn_off)
        crow.addWidget(btn_clear_all)
        top_card.body.addLayout(crow)

        self.live_cc_lbl = QLabel("Active Cluster Roll (0x336): waiting for RX...  |  Chime (0x205): -")
        self.live_cc_lbl.setObjectName("MutedLabel")
        top_card.body.addWidget(self.live_cc_lbl)
        lay.addWidget(top_card)

        # Scrollable tile grid
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(10)
        self.scroll.setWidget(self.grid_host)
        lay.addWidget(self.scroll, 1)

        self._rebuild_grid()

    def reload_dataset(self, dataset) -> None:
        self.dataset = dataset
        self._rebuild_grid()

    def update_live_stats(self, stats: Dict[str, Any]) -> None:
        cc = stats.get("active_cc") or []
        ch = stats.get("chime_state") or "-"
        names = []
        for c in cc:
            row = self.dataset.cc_map.get(c)
            names.append(f"{c} ({row['description'][:18]})" if row else str(c))
        self.live_cc_lbl.setText(f"Active Cluster Roll (0x336): [{', '.join(names) or 'None'}]  |  Chime (0x205): {ch}")

    def _filtered_rows(self) -> List[Dict[str, Any]]:
        q = self.search_box.text().strip().lower()
        mode = self.filter_combo.currentIndex()
        out = []
        for r in self.dataset.check_control_rows:
            cid = r["cc_id"]
            st = str(r.get("verified_status", ""))
            bkt = str(r.get("triage_bucket", ""))
            sev = str(r.get("severity", ""))
            if mode == 0 and st == "SUITE4_ACKED":
                continue
            if mode == 1 and bkt != "HIGH_INTEREST":
                continue
            if mode == 3 and st != "VERIFIED_ON_BENCH":
                continue
            if mode == 4 and "RED" not in sev:
                continue
            if mode == 5 and "AMBER" not in sev:
                continue
            if q:
                hay = f"{cid} {r.get('cli_alias','')} {r.get('description','')} {st} {bkt}".lower()
                if q not in hay:
                    continue
            out.append(r)
        return out

    def _rebuild_grid(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cc_buttons.clear()

        rows = self._filtered_rows()
        for idx, r in enumerate(rows[:260]):
            cid = r["cc_id"]
            desc = r.get("description") or f"CC {cid}"
            sev = str(r.get("severity") or "AMBER")
            bkt = str(r.get("triage_bucket") or "-")
            tag = "HIGH" if bkt == "HIGH_INTEREST" else (r.get("verified_status") or "")[:12]
            accent = "red" if "RED" in sev else ("blue" if bkt == "HIGH_INTEREST" else "amber")
            sub = f"CC {cid} | {sev} | {tag}"
            btn = make_big_tile(desc[:26], sub, accent=accent, checkable=True, min_h=64)
            btn.toggled.connect(lambda on, c=cid: self._send_cc(c, on))
            self._cc_buttons[cid] = btn
            self.grid.addWidget(btn, idx // 4, idx % 4)

    def _send_cc(self, cc_id: int, on: bool) -> None:
        if on:
            if cc_id not in self._active_order:
                if len(self._active_order) >= 8:
                    evicted = self._active_order.pop(0)
                    self.worker.send_cli(f"cc {evicted} 0")
                    if evicted in self._cc_buttons:
                        b = self._cc_buttons[evicted]
                        b.blockSignals(True)
                        b.setChecked(False)
                        b.blockSignals(False)
                self._active_order.append(cc_id)
        else:
            if cc_id in self._active_order:
                self._active_order.remove(cc_id)
        self.worker.send_cli(f"cc {cc_id} {1 if on else 0}")
        if self.preview is not None:
            self.preview.update_tx_state(cc_set=set(self._active_order))

    def _clear_all(self) -> None:
        self._active_order.clear()
        for b in self._cc_buttons.values():
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        self.worker.send_cli("alloff")
        if self.preview is not None:
            self.preview.update_tx_state(cc_set=set())

    def clear_ui_only(self) -> None:
        self._active_order.clear()
        for b in self._cc_buttons.values():
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        if self.preview is not None:
            self.preview.update_tx_state(cc_set=set())
