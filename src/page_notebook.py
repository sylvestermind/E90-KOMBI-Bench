"""
Page 6: Verified Knowledge Notebook (Offline Encyclopedia).

Displays all verified records dynamically loaded from SQLite DB & CSV exports:
- CAN IDs (381), Check-Control (61 + Suite 4), KWP2000 Commands (29)
- KWP Local IDs 0x21 (48), Common DIDs 0x22 (20), Ident 0x1A (14, VIN redacted)
- KOMBI DTCs (10), Wiring Pinout (11), Electrical Baseline (7), Firmware CLI reference.
Double-click any CLI/KWP command to send it to the bench!
"""

from __future__ import annotations

from typing import Any, Dict, List

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard


class _SearchableTableTab(QWidget):
    def __init__(self, columns: List[str], key_order: List[str], on_double_click=None, extra_filter=None, parent=None):
        super().__init__(parent)
        self.key_order = key_order
        self._all_rows: List[Dict[str, Any]] = []
        self._on_dbl = on_double_click

        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search any column...")
        self.search.textChanged.connect(self._apply)

        self.filter_cb = None
        if extra_filter:
            self.filter_cb = QComboBox()
            self.filter_cb.addItems(extra_filter)
            self.filter_cb.currentIndexChanged.connect(self._apply)

        self.count_lbl = QLabel("0 rows")
        self.count_lbl.setObjectName("MutedLabel")
        bar.addWidget(self.search, 3)
        if self.filter_cb:
            bar.addWidget(self.filter_cb, 2)
        bar.addWidget(self.count_lbl)
        lay.addLayout(bar)

        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        hdr = self.table.horizontalHeader()
        for idx in range(len(columns) - 1):
            hdr.setSectionResizeMode(idx, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(len(columns) - 1, QHeaderView.Stretch)
        if on_double_click:
            self.table.cellDoubleClicked.connect(self._handle_dbl)
        lay.addWidget(self.table, 1)

    def set_rows(self, rows: List[Dict[str, Any]]) -> None:
        self._all_rows = rows
        self._apply()

    def _apply(self) -> None:
        q = self.search.text().strip().lower()
        ftxt = self.filter_cb.currentText() if self.filter_cb else "All"
        shown = []
        for r in self._all_rows:
            if ftxt == "Verified Only" and "VERIFIED" not in str(r.get("verified_status", "")):
                continue
            elif ftxt == "TX_TO_KOMBI" and r.get("direction") != "TX_TO_KOMBI":
                continue
            elif ftxt == "RX_FROM_KOMBI" and r.get("direction") != "RX_FROM_KOMBI":
                continue
            if q:
                hay = " ".join(str(r.get(k, "")) for k in self.key_order).lower()
                if q not in hay:
                    continue
            shown.append(r)
        self._shown = shown
        self.count_lbl.setText(f"{len(shown)} / {len(self._all_rows)} rows")
        self.table.setRowCount(len(shown))
        for ri, r in enumerate(shown):
            for ci, k in enumerate(self.key_order):
                self.table.setItem(ri, ci, QTableWidgetItem(str(r.get(k, ""))))

    def _handle_dbl(self, row: int, _col: int) -> None:
        if self._on_dbl and 0 <= row < len(self._shown):
            self._on_dbl(self._shown[row])


CLI_REFERENCE_ROWS = [
    {"cmd": "status", "syntax": "status", "desc": "Print firmware mode, RPM, speed, fuel, temp, CAN TEC/REC errors"},
    {"cmd": "txmode <0|1|2>", "syntax": "txmode 0 | 1 | 2", "desc": "0=Silence ALL CAN TX, 1=Wake 0x130 Only, 2=Normal Full TX"},
    {"cmd": "sniff <0|1|2>", "syntax": "sniff 0 | 1 | 2", "desc": "0=Off, 1=Decoded highlights, 2=Every raw [RX] frame"},
    {"cmd": "oneshot <0|1>", "syntax": "oneshot 0", "desc": "Toggle MCP2515 One-Shot TX (0=auto-retransmit, 1=no-ACK fallback)"},
    {"cmd": "ign <0..3>", "syntax": "ign 0..3", "desc": "0x130 Ignition: 0=Off, 1=ACC, 2=On, 3=Run"},
    {"cmd": "rpm <0..8000>", "syntax": "rpm 2500", "desc": "Sets 0x0AA tachometer needle (0..8000 RPM)"},
    {"cmd": "speed <0..300>", "syntax": "speed 120", "desc": "Sets 0x1A6 + 0x1A0 speedometer (km/h)"},
    {"cmd": "fuel <0..100>", "syntax": "fuel 50", "desc": "Sets calibrated 5-bar fuel level (0x349 62.5L + KWP 0x30 0x22)"},
    {"cmd": "kwpfuel <0|1>", "syntax": "kwpfuel 1", "desc": "Enable/disable paced instant KWP 0x30 0x22 fuel needle tracking"},
    {"cmd": "fuelraw <L> <R>", "syntax": "fuelraw 3530 3530", "desc": "Raw dual sender values on 0x349 (500=0L, 3530=31.2L, 9800=62.5L)"},
    {"cmd": "temp <C> / oil <C>", "syntax": "temp 90 | oil 95", "desc": "Coolant/Oil temperature on 0x1D0"},
    {"cmd": "fuelrate <uL/s>", "syntax": "fuelrate 2500", "desc": "Drives econometer/MPG needle (0x1D0 + 0x12F)"},
    {"cmd": "ind <off|left|right|hazard>", "syntax": "ind left", "desc": "Controls 0x1F6 blinkers with 500ms relay click"},
    {"cmd": "low/high/fog/rfog/bl/hb <0|1>", "syntax": "low 1 | high 1", "desc": "Sets 0x21A exterior lights & backlight (0x34F for hb)"},
    {"cmd": "cruise <0|1> [kmh] / cruisealt <0|1>", "syntax": "cruise 1 80", "desc": "Sets Cruise Control (cruisealt 1 = 0x200 Pre-LCI, zero CC-ID 26)"},
    {"cmd": "gear <P|R|N|D|1..8> / gearboxtx <0|1>", "syntax": "gearboxtx 0", "desc": "Optional 0x1D2/0x2F3 gearbox/shift frames (0=off on manual 320i)"},
    {"cmd": "time <HH> <MM> [SS]", "syntax": "time 14 30 0", "desc": "Sets cluster RTC time via 0x39E"},
    {"cmd": "date <DD> <MM> <YYYY>", "syntax": "date 18 12 2026", "desc": "Sets cluster calendar date via 0x39E"},
    {"cmd": "cc <id> <0|1> / alloff", "syntax": "cc 34 1 | alloff", "desc": "Triggers or clears 0x592 Check-Control ID"},
    {"cmd": "suppress <0|1>", "syntax": "suppress 1", "desc": "Suppresses stray bench alerts (281, 73, 299, 21, 50); 0x1FB clears EPS"},
    {"cmd": "cal_get / cal_save / cal_reset", "syntax": "cal_get", "desc": "Read, burn to ATmega328P EEPROM (v2), or reset gauge calibration"},
    {"cmd": "cal_fuel_kwp / cal_fuel_can", "syntax": "cal_fuel_kwp 0 680 1359 2038 2718", "desc": "Set 5-point (0/25/50/75/100%) KWP 0x30 0x22 or CAN 0x349 fuel LUT"},
    {"cmd": "cal_rpm / cal_speed / cal_mpg", "syntax": "cal_speed 1000 44", "desc": "Fine-tune gauge scale factors (permille) & speed pulse offset"},
    {"cmd": "cal_step <hexTgt> <raw|-1>", "syntax": "cal_step 22 2718", "desc": "Direct KWP 0x30 stepper override (-1 releases back to KOMBI)"},
    {"cmd": "simstop", "syntax": "simstop", "desc": "Cleanly exits SimHub/BeamNG mode and returns cluster to wake-only"},
    {"cmd": "tx <hexID> <b0..b7>", "syntax": "tx 6F1 60 02 1A 80 00 00 00 00", "desc": "Transmit one raw CAN frame"},
    {"cmd": "fuzz <id> <bIdx> <sHex> <eHex> [ms]", "syntax": "fuzz 21A 1 00 FF 150", "desc": "Sweeps one byte across hex range"},
    {"cmd": "kwpsweep / dtcclear", "syntax": "kwpsweep | dtcclear", "desc": "Built-in KWP stepper sweep or multi-ECU DTC clear"},
]


class PageNotebook(QWidget):
    def __init__(self, worker, dataset, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.dataset = dataset

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)

        card = SectionCard(
            "VERIFIED HARDWARE NOTEBOOK (DB + CSV REFERENCE)",
            "Double-click any KWP2000 or CLI row to transmit/execute directly on connected bench",
        )
        self.tabs = QTabWidget()

        self.tab_can = _SearchableTableTab(
            ["CAN ID", "Signal Name", "Module", "Direction", "DLC", "Cycle", "Status", "Layout & Notes"],
            ["can_id_hex", "signal_name", "module", "direction", "dlc", "cycle_ms", "verified_status", "byte_layout"],
            extra_filter=["All", "Verified Only", "TX_TO_KOMBI", "RX_FROM_KOMBI"],
        )
        self.tab_cc = _SearchableTableTab(
            ["CC-ID", "CLI Alias", "Severity", "Status", "Triage", "205", "Description"],
            ["cc_id", "cli_alias", "severity", "verified_status", "triage_bucket", "rx_205", "description"],
        )
        self.tab_kwp = _SearchableTableTab(
            ["SID", "Target", "Command Name", "Payload", "CLI Cmd", "Verified Notes"],
            ["sid", "target", "name", "payload", "cli_command", "notes"],
            on_double_click=self._exec_kwp_row,
        )
        self.tab_lid = _SearchableTableTab(
            ["LID", "Len", "Raw Hex", "ASCII", "Decoded Meaning"],
            ["lid_hex", "byte_len", "raw_hex", "ascii_preview", "decoded_meaning"],
        )
        self.tab_did = _SearchableTableTab(
            ["DID", "Len", "Raw Hex", "ASCII", "Decoded Meaning"],
            ["did_hex", "byte_len", "raw_hex", "ascii_preview", "decoded_meaning"],
        )
        self.tab_ident = _SearchableTableTab(
            ["DID (0x1A)", "Len", "Raw Hex", "ASCII (VIN Redacted)", "Decoded Meaning"],
            ["did_hex", "byte_len", "raw_hex", "ascii_preview", "decoded_meaning"],
        )
        self.tab_dtc = _SearchableTableTab(
            ["DTC Hex", "Status", "Active", "Service", "Description"],
            ["dtc_hex", "status_byte", "is_active", "source_service", "description"],
        )
        self.tab_wiring = _SearchableTableTab(
            ["Source", "Src Pin", "Target", "Tgt Pin", "Signal", "Bench Notes"],
            ["source_device", "source_pin", "target_device", "target_pin", "signal_name", "notes"],
        )
        self.tab_cli = _SearchableTableTab(
            ["Command", "Syntax Example", "Behavior"],
            ["cmd", "syntax", "desc"],
            on_double_click=self._exec_cli_row,
        )

        self.tabs.addTab(self.tab_can, "CAN IDs")
        self.tabs.addTab(self.tab_cc, "CC-IDs")
        self.tabs.addTab(self.tab_kwp, "KWP Cmds (Dbl-Click TX)")
        self.tabs.addTab(self.tab_lid, "0x21 LIDs")
        self.tabs.addTab(self.tab_did, "0x22 DIDs")
        self.tabs.addTab(self.tab_ident, "0x1A Ident")
        self.tabs.addTab(self.tab_dtc, "DTCs")
        self.tabs.addTab(self.tab_wiring, "Wiring")
        self.tabs.addTab(self.tab_cli, "CLI Ref")

        self.status_lbl = QLabel("Tip: All tables load dynamically from bmw_e90_kombi.db & exports/*.csv.")
        self.status_lbl.setObjectName("MutedLabel")

        card.body.addWidget(self.tabs, 1)
        card.body.addWidget(self.status_lbl)
        lay.addWidget(card, 1)

        self.reload_dataset(dataset)

    def reload_dataset(self, dataset) -> None:
        self.dataset = dataset
        self.tab_can.set_rows(dataset.can_ids)
        self.tab_cc.set_rows(dataset.check_control_rows)
        self.tab_kwp.set_rows(dataset.kwp_commands)
        self.tab_lid.set_rows(dataset.kwp_local_data)
        self.tab_did.set_rows(dataset.kwp_common_data)
        self.tab_ident.set_rows(dataset.kwp_ident)
        self.tab_dtc.set_rows(dataset.kombi_dtcs)
        self.tab_wiring.set_rows(dataset.wiring_pinout)
        self.tab_cli.set_rows(CLI_REFERENCE_ROWS)
        self.tabs.setTabText(0, f"CAN IDs ({len(dataset.can_ids)})")
        self.tabs.setTabText(1, f"CC-IDs ({len(dataset.check_control_rows)})")

    def _exec_kwp_row(self, row: Dict[str, Any]) -> None:
        cli_cmd = str(row.get("cli_command") or "").strip()
        raw_pl = str(row.get("payload") or "").strip()
        payload = None
        if cli_cmd.startswith("tx 6F1 "):
            parts = cli_cmd.split()[2:]
            bs = [int(x, 16) for x in parts if len(x) == 2]
            if len(bs) >= 3 and bs[0] == 0x60:
                ln = bs[1] & 0x0F
                payload = bs[2 : 2 + ln]
        elif raw_pl:
            # Parse template payloads such as '60 05 30 20 06 <HI> <LO> 00'
            tokens = raw_pl.replace("<HI>", "40").replace("<LO>", "00").replace("<MASK>", "00").split()
            bs = []
            for tok in tokens:
                if len(tok) == 2 and all(c in "0123456789abcdefABCDEF" for c in tok):
                    bs.append(int(tok, 16))
            if len(bs) >= 4 and bs[0] == 0x60:
                ln = bs[1] & 0x0F
                payload = bs[2 : 2 + ln]
                # For 0x30 0x2B specifically use verified mask 00 01
                if len(payload) >= 4 and payload[:2] == [0x30, 0x2B]:
                    payload = [0x30, 0x2B, 0x06, 0x00, 0x01]

        if payload:
            if payload[0] in (0x14, 0x23, 0x2E, 0x3B):
                self.status_lbl.setText(f"Blocked unsafe SID 0x{payload[0]:02X} on double-click (use Custom Terminal).")
                return
            if payload[0] == 0x30 and len(payload) >= 2:
                self.worker.send_isotp_diag(0x6F1, 0x660, [0x10, 0x81], 0x60, 0.25, "SESSION_81")
            self.worker.send_isotp_diag(0x6F1, 0x660, payload, 0x60, 0.45, row.get("name", "KWP"))
            self.status_lbl.setText(f"Sent KWP {row.get('name')}: {' '.join(f'{b:02X}' for b in payload)}")
        elif cli_cmd and cli_cmd not in ("-", "dtcclear"):
            self.worker.send_cli(cli_cmd)
            self.status_lbl.setText(f"Sent CLI: {cli_cmd}")

    def _exec_cli_row(self, row: Dict[str, Any]) -> None:
        syn = str(row.get("syntax") or "").split("|")[0].strip()
        if syn:
            self.worker.send_cli(syn)
            self.status_lbl.setText(f"Sent CLI: {syn}")
