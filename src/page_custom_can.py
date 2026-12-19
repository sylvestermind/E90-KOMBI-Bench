"""
Page 7: Custom CAN Frame Sender, P2 / D2 / KWP2000 Prober, Fuzzer & Raw CLI Console.

Built for discovering new frames and probing BMW/future clusters:
- Raw CAN TX builder + periodic repeater + 500ms RX Delta Diff watcher
- Generic ISO-TP Diagnostic Prober (BMW KWP 0x6F1->0x660, P2/UDS 0x7E0->0x7E8, Custom Pair)
- Safe Byte Fuzzer control (fuzz <id> <byteIdx> <sHex> <eHex> <ms>)
- Raw Arduino Serial CLI terminal.
"""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from data_loader import redact_vin
from widgets_cluster import SectionCard


def _parse_hex_bytes(text: str) -> List[int]:
    toks = [t for t in text.replace(",", " ").split() if t]
    return [int(t, 16) & 0xFF for t in toks[:8]]


class PageCustomCan(QWidget):
    def __init__(self, worker, parent=None):
        super().__init__(parent)
        self.worker = worker

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        host = QWidget()
        scroll.setWidget(host)
        lay = QVBoxLayout(host)
        lay.setContentsMargins(14, 10, 14, 18)
        lay.setSpacing(12)

        # 1. Custom CAN Frame TX + Repeater + Response Diff Watch
        tx_card = SectionCard(
            "CUSTOM CAN TX + PERIODIC REPEATER + RX RESPONSE WATCHER",
            "Send any 11-bit K-CAN frame (0x000..0x7FF) & automatically detect new/changed cluster RX frames",
        )
        tgrid = QGridLayout()
        self.tx_id = QLineEdit("0x21A")
        self.tx_id.setMaximumWidth(100)
        self.tx_bytes = QLineEdit("05 00 FB")
        self.tx_watch_ms = QSpinBox()
        self.tx_watch_ms.setRange(0, 3000)
        self.tx_watch_ms.setValue(500)
        self.tx_watch_ms.setSuffix(" ms watch")

        self.tx_rep_ms = QSpinBox()
        self.tx_rep_ms.setRange(20, 5000)
        self.tx_rep_ms.setValue(200)
        self.tx_rep_ms.setSuffix(" ms rate")

        btn_send_watch = QPushButton("SEND ONCE && CHECK RESPONSE")
        btn_send_watch.setObjectName("ActionHero")
        btn_send_watch.clicked.connect(self._send_once_watch)

        self.btn_repeat = QPushButton("REPEAT PERIODICALLY")
        self.btn_repeat.setObjectName("ActionGreen")
        self.btn_repeat.setCheckable(True)
        self.btn_repeat.toggled.connect(self._toggle_repeat)

        tgrid.addWidget(QLabel("CAN ID (Hex):"), 0, 0)
        tgrid.addWidget(self.tx_id, 0, 1)
        tgrid.addWidget(QLabel("Payload Bytes (Hex):"), 0, 2)
        tgrid.addWidget(self.tx_bytes, 0, 3, 1, 2)
        tgrid.addWidget(self.tx_watch_ms, 0, 5)
        tgrid.addWidget(btn_send_watch, 1, 0, 1, 3)
        tgrid.addWidget(self.tx_rep_ms, 1, 3)
        tgrid.addWidget(self.btn_repeat, 1, 4, 1, 2)
        tx_card.body.addLayout(tgrid)

        self.diff_out = QPlainTextEdit()
        self.diff_out.setReadOnly(True)
        self.diff_out.setMaximumHeight(110)
        self.diff_out.setMaximumBlockCount(400)
        self.diff_out.setPlaceholderText("RX Diff Watch results appear here when you click 'SEND ONCE & CHECK RESPONSE'...")
        tx_card.body.addWidget(self.diff_out)
        lay.addWidget(tx_card)

        # 2. P2 / D2 / KWP2000 / UDS Diagnostic Prober
        diag_card = SectionCard(
            "P2 / D2 / KWP2000 / UDS DIAGNOSTIC PROBER (ISO-TP)",
            "Probe BMW KWP (0x6F1 -> 0x660), P2/UDS (0x7E0 -> 0x7E8), Volvo D2, or custom TX/RX IDs with auto Flow-Control",
        )
        dgrid = QGridLayout()
        self.proto_preset = QComboBox()
        self.proto_preset.addItems([
            "BMW E90 KWP2000 KOMBI (Req 0x6F1, Tgt 0x60 -> Resp 0x660)",
            "Standard P2 / UDS (Req 0x7E0, No Tgt -> Resp 0x7E8)",
            "P2 / UDS Cluster (Req 0x720, No Tgt -> Resp 0x728)",
            "Volvo / Custom D2 Diagnostic (Req 0x7FF, Tgt Custom)",
            "Custom IDs Below",
        ])
        self.proto_preset.currentIndexChanged.connect(self._on_proto_preset)

        self.diag_req_id = QLineEdit("0x6F1")
        self.diag_resp_id = QLineEdit("0x660")
        self.diag_tgt = QLineEdit("60")
        self.chk_use_tgt = QCheckBox("Use Target Byte (BMW Addr)")
        self.chk_use_tgt.setChecked(True)
        self.diag_payload = QLineEdit("1A 80")
        self.chk_allow_unsafe = QCheckBox("Unlock Write/Clear SIDs (0x14,0x23,0x2E,0x3B)")

        btn_send_diag = QPushButton("SEND DIAG / P2 / D2 REQUEST")
        btn_send_diag.setObjectName("ActionPrimary")
        btn_send_diag.clicked.connect(self._send_diag)

        dgrid.addWidget(QLabel("Preset Protocol:"), 0, 0)
        dgrid.addWidget(self.proto_preset, 0, 1, 1, 3)
        dgrid.addWidget(btn_send_diag, 0, 4, 1, 2)
        dgrid.addWidget(QLabel("Req ID:"), 1, 0)
        dgrid.addWidget(self.diag_req_id, 1, 1)
        dgrid.addWidget(QLabel("Resp ID:"), 1, 2)
        dgrid.addWidget(self.diag_resp_id, 1, 3)
        dgrid.addWidget(self.chk_use_tgt, 1, 4)
        dgrid.addWidget(self.diag_tgt, 1, 5)
        dgrid.addWidget(QLabel("Service Payload (Hex):"), 2, 0)
        dgrid.addWidget(self.diag_payload, 2, 1, 1, 3)
        dgrid.addWidget(self.chk_allow_unsafe, 2, 4, 1, 2)
        diag_card.body.addLayout(dgrid)

        # Quick safe KWP/Diag probes grid (2 clean rows of 4 buttons)
        qgrid = QGridLayout()
        qgrid.setSpacing(8)
        for i, (name, pl) in enumerate([
            ("10 81 DiagSession", "10 81"),
            ("3E 01 TesterPresent", "3E 01"),
            ("1A 80 Ident", "1A 80"),
            ("21 07 Pin16 Btns", "21 07"),
            ("21 22 Temp Pot", "21 22"),
            ("18 00 FF FF ActiveDTC", "18 00 FF FF"),
            ("22 10 00 ServiceDID", "22 10 00"),
            ("30 30 01 LCD Test", "30 30 01"),
        ]):
            b = QPushButton(name)
            b.setObjectName("SmallPill")
            b.clicked.connect(lambda _c, p=pl, n=name: (self.diag_payload.setText(p), self._send_diag(n)))
            qgrid.addWidget(b, i // 4, i % 4)
        diag_card.body.addLayout(qgrid)

        self.diag_out = QPlainTextEdit()
        self.diag_out.setReadOnly(True)
        self.diag_out.setMaximumHeight(135)
        self.diag_out.setMaximumBlockCount(400)
        self.diag_out.setPlaceholderText("ISO-TP KWP2000 / P2 / D2 responses & NRCs appear here (VIN strings auto-redacted)...")
        diag_card.body.addWidget(self.diag_out)
        lay.addWidget(diag_card)

        # 3. Hardware Byte Fuzzer + Raw Arduino Serial Console
        cli_card = SectionCard("BYTE FUZZER & RAW ARDUINO SERIAL CLI", "Direct access to KS0411 CLI (`status`, `err`, `loopback`, `fuzz`, etc.)")
        frow = QHBoxLayout()
        self.fz_id = QLineEdit("21A"); self.fz_id.setMaximumWidth(75)
        self.fz_idx = QSpinBox(); self.fz_idx.setRange(0, 7); self.fz_idx.setValue(1)
        self.fz_start = QLineEdit("00"); self.fz_start.setMaximumWidth(55)
        self.fz_end = QLineEdit("FF"); self.fz_end.setMaximumWidth(55)
        self.fz_ms = QSpinBox(); self.fz_ms.setRange(30, 5000); self.fz_ms.setValue(200); self.fz_ms.setSuffix(" ms")
        btn_fz_go = QPushButton("Start Fuzz")
        btn_fz_go.setObjectName("ActionAmber")
        btn_fz_go.clicked.connect(lambda: self.worker.send_cli(
            f"fuzz {self.fz_id.text().replace('0x','').strip()} {self.fz_idx.value()} {self.fz_start.text().strip()} {self.fz_end.text().strip()} {self.fz_ms.value()}"
        ))
        btn_fz_stop = QPushButton("Stop Fuzz (fuzz 0)")
        btn_fz_stop.setObjectName("ActionDanger")
        btn_fz_stop.clicked.connect(lambda: self.worker.send_cli("fuzz 0"))
        for w in (QLabel("Fuzz ID:"), self.fz_id, QLabel("Byte:"), self.fz_idx, QLabel("From:"), self.fz_start, QLabel("To:"), self.fz_end, self.fz_ms, btn_fz_go, btn_fz_stop):
            frow.addWidget(w)
        cli_card.body.addLayout(frow)

        crow = QHBoxLayout()
        self.cli_in = QLineEdit()
        self.cli_in.setPlaceholderText("Enter raw KS0411 command (e.g. status, err, loopback, warns, txmode 1)...")
        self.cli_in.returnPressed.connect(self._send_cli_in)
        btn_cli_send = QPushButton("Send CLI")
        btn_cli_send.setObjectName("ActionPrimary")
        btn_cli_send.clicked.connect(self._send_cli_in)
        for quick in ("status", "err", "loopback", "warns"):
            qb = QPushButton(quick)
            qb.setObjectName("SmallPill")
            qb.clicked.connect(lambda _c, cmd=quick: self.worker.send_cli(cmd))
            crow.addWidget(qb)
        crow.addWidget(self.cli_in, 2)
        crow.addWidget(btn_cli_send)
        cli_card.body.addLayout(crow)

        self.cli_out = QPlainTextEdit()
        self.cli_out.setReadOnly(True)
        self.cli_out.setMaximumHeight(130)
        self.cli_out.setMaximumBlockCount(300)
        cli_card.body.addWidget(self.cli_out)
        lay.addWidget(cli_card)

        self.worker.custom_diff_result.connect(self._on_diff)
        self.worker.diag_result.connect(self._on_diag)
        self.worker.serial_line.connect(self._on_serial)

    def prefill_tx(self, can_id_hex: str, raw_hex: str) -> None:
        self.tx_id.setText(can_id_hex)
        self.tx_bytes.setText(raw_hex)
        self.diff_out.appendPlainText(f"[PREFILLED] Loaded {can_id_hex} [{raw_hex}] from Captured Frames.")

    def _on_proto_preset(self, idx: int) -> None:
        if idx == 0:
            self.diag_req_id.setText("0x6F1"); self.diag_resp_id.setText("0x660"); self.chk_use_tgt.setChecked(True); self.diag_tgt.setText("60")
        elif idx == 1:
            self.diag_req_id.setText("0x7E0"); self.diag_resp_id.setText("0x7E8"); self.chk_use_tgt.setChecked(False)
        elif idx == 2:
            self.diag_req_id.setText("0x720"); self.diag_resp_id.setText("0x728"); self.chk_use_tgt.setChecked(False)
        elif idx == 3:
            self.diag_req_id.setText("0x7FF"); self.diag_resp_id.setText("0x7FE"); self.chk_use_tgt.setChecked(True); self.diag_tgt.setText("51")

    def _send_once_watch(self) -> None:
        try:
            cid = int(self.tx_id.text().strip(), 16)
            data = _parse_hex_bytes(self.tx_bytes.text())
        except Exception as exc:
            self.diff_out.appendPlainText(f"[PARSE ERR] {exc}")
            return
        self.worker.send_raw_can(cid, data, watch_diff_ms=self.tx_watch_ms.value())

    def _toggle_repeat(self, on: bool) -> None:
        if not on:
            self.worker.set_repeater("custom_tx", False)
            return
        try:
            cid = int(self.tx_id.text().strip(), 16)
            data = _parse_hex_bytes(self.tx_bytes.text())
        except Exception as exc:
            self.btn_repeat.setChecked(False)
            self.diff_out.appendPlainText(f"[PARSE ERR] {exc}")
            return
        self.worker.set_repeater("custom_tx", True, cid, data, self.tx_rep_ms.value())

    def _send_diag(self, label: str = "CUSTOM_DIAG") -> None:
        try:
            req_id = int(self.diag_req_id.text().strip(), 16)
            resp_id = int(self.diag_resp_id.text().strip(), 16)
            pl = _parse_hex_bytes(self.diag_payload.text())
            tgt = int(self.diag_tgt.text().strip(), 16) if self.chk_use_tgt.isChecked() else None
        except Exception as exc:
            self.diag_out.appendPlainText(f"[PARSE ERR] {exc}")
            return
        if not pl:
            return
        if pl[0] in (0x11, 0x14, 0x23, 0x2E, 0x34, 0x35, 0x36, 0x37, 0x3B) and not self.chk_allow_unsafe.isChecked():
            self.diag_out.appendPlainText(f"[BLOCKED] SID 0x{pl[0]:02X} is guarded. Check 'Unlock Write/Clear SIDs' to proceed explicitly.")
            return
        self.worker.send_isotp_diag(req_id, resp_id, pl, tgt, 0.55, label if isinstance(label, str) else "CUSTOM_DIAG")

    def _send_cli_in(self) -> None:
        txt = self.cli_in.text().strip()
        if not txt:
            return
        self.worker.send_cli(txt)
        self.cli_out.appendPlainText(f"> {txt}")
        self.cli_in.clear()

    def reset_controls(self) -> None:
        self.btn_repeat.blockSignals(True)
        self.btn_repeat.setChecked(False)
        self.btn_repeat.blockSignals(False)

    def _on_diff(self, res: dict) -> None:
        self.diff_out.appendPlainText(f"TX {res['tx']}:")
        diffs = res.get("diffs") or []
        if not diffs:
            self.diff_out.appendPlainText("  (No new or changed RX frames detected in watch window)")
        else:
            for d in diffs:
                self.diff_out.appendPlainText(f"  {redact_vin(d)}")

    def _on_diag(self, res: dict) -> None:
        self.diag_out.appendPlainText(
            f"[{res.get('label')}] {res.get('req_id')}->{res.get('resp_id')} "
            f"| TX: {res.get('req_hex')} | {res.get('status')}: {redact_vin(res.get('resp_hex'))} ({redact_vin(res.get('decoded'))})"
        )

    def _on_serial(self, line: str) -> None:
        self.cli_out.appendPlainText(redact_vin(line))
