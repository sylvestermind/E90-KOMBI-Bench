"""
BMW E90/E91 KOMBI Autonomous KWP2000 (0x6F1 -> 0x660) & Check-Control Scanner
==============================================================================
Scans:
  1. KWP2000 Diagnostic Sessions (0x10 xx)
  2. ReadECUIdentification (0x1A 0x00..0xFF) with ISO-TP reassembly
  3. ReadDataByLocalIdentifier (0x21 0x00..0xFF) with ISO-TP reassembly
  4. DTC Read Services (0x17, 0x18, 0x19) across active sessions
  5. InputOutputControlByLocalIdentifier (0x30 0x00..0x3F) discovery + release
  6. Optional Check-Control ACK scan (0x592 -> 0x336/0x338)

Saves structured JSON + readable TXT log under Projects/BMW E90 Cluster/logs/.
"""

from __future__ import annotations

import argparse
import json
import re
import serial
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJ = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJ / "logs"

NRC_NAMES = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported_invalidFormat",
    0x21: "busyRepeatRequest",
    0x22: "conditionsNotCorrect",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x78: "responsePending",
    0x80: "serviceNotSupportedInActiveSession",
}

RX_RE = re.compile(r"^RX\s+0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$")


class KwpProbe:
    def __init__(self, port: str = "COMx", baud: int = 115200):
        self.s = serial.Serial()
        self.s.port = port
        self.s.baudrate = baud
        self.s.timeout = 0.04
        self.s.dtr = False
        self.s.rts = False
        self.s.open()
        time.sleep(0.25)
        self.s.read_all()

    def close(self) -> None:
        self.s.write(b"sniff 1\n")
        self.s.write(b"mode 1\n")
        time.sleep(0.15)
        self.s.close()

    def setup_cli(self) -> None:
        self.s.write(b"mode 2\n")
        time.sleep(0.1)
        self.s.write(b"sniff 2\n")
        time.sleep(0.1)
        self.s.write(b"ign 3\n")
        time.sleep(0.1)
        self.s.read_all()

    def kwp_tx(self, data_bytes: List[int], timeout: float = 0.16) -> Tuple[str, List[int], List[List[int]]]:
        """Send BMW extended-addressed KWP2000 request on 0x6F1 -> target 0x60 and reassemble 0x660."""
        payload = [0x60, len(data_bytes)] + data_bytes
        while len(payload) < 8:
            payload.append(0x00)
        cmd = "tx 6F1 " + " ".join(f"{b:02X}" for b in payload[:8]) + "\n"
        self.s.write(cmd.encode())

        t0 = time.time()
        frames: List[List[int]] = []
        sent_fc = False
        while time.time() - t0 < timeout:
            l = self.s.readline().decode("utf-8", errors="ignore").strip()
            if not l:
                continue
            m = RX_RE.match(l)
            if not m or m.group(1).upper() != "660":
                continue
            bs = [int(x, 16) for x in m.group(3).split()[: int(m.group(2))]]
            frames.append(bs)
            if len(bs) >= 2:
                pci = bs[1]
                if (pci & 0xF0) == 0x10 and not sent_fc:
                    sent_fc = True
                    self.s.write(b"tx 6F1 60 30 00 02 00 00 00 00\n")
                    t0 = time.time()
                    timeout = 0.45
                elif (pci & 0xF0) == 0x00:
                    # Single frame complete (unless NRC 0x78 responsePending)
                    if len(bs) >= 5 and bs[2] == 0x7F and bs[4] == 0x78:
                        t0 = time.time()
                        timeout = 0.6
                    else:
                        break
                elif (pci & 0xF0) == 0x20:
                    # Consecutive frame; extend tiny window for more CFs
                    t0 = time.time()
                    timeout = 0.12

        if not frames:
            return ("NO_RESP", [], [])

        reasm: List[int] = []
        expected_len: Optional[int] = None
        for bs in frames:
            if len(bs) < 2:
                continue
            pci = bs[1]
            if (pci & 0xF0) == 0x00:
                ln = pci & 0x0F
                reasm = bs[2 : 2 + ln]
                break
            elif (pci & 0xF0) == 0x10:
                expected_len = ((pci & 0x0F) << 8) | bs[2]
                reasm.extend(bs[3:8])
            elif (pci & 0xF0) == 0x20:
                reasm.extend(bs[2:8])
        if expected_len is not None:
            reasm = reasm[:expected_len]

        if reasm and reasm[0] == 0x7F and len(reasm) >= 3:
            nrc = reasm[2]
            return (f"NRC_0x{nrc:02X}_{NRC_NAMES.get(nrc, 'unk')}", reasm, frames)
        if reasm and reasm[0] == (data_bytes[0] + 0x40):
            return ("OK", reasm, frames)
        return ("OTHER", reasm, frames)


def fmt_ascii(bs: List[int]) -> str:
    return "".join(chr(b) if 32 <= b <= 126 else "." for b in bs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--scan-1a", action="store_true", default=True)
    ap.add_argument("--scan-21", action="store_true", default=True)
    ap.add_argument("--scan-30", action="store_true", default=True)
    args = ap.parse_args()

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_json = LOGS_DIR / f"kwp2000_full_scan_{ts}.json"
    out_log = LOGS_DIR / f"kwp2000_full_scan_{ts}.log"

    probe = KwpProbe(args.port)
    results: Dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "sessions": {},
        "sid_1a_ecu_id": {},
        "sid_21_local_id": {},
        "dtc_reads": {},
        "sid_30_io_ctrl": {},
        "sid_22_common": {},
    }

    try:
        probe.setup_cli()

        # 1. Diagnostic Sessions (0x10)
        for sess in [0x01, 0x02, 0x03, 0x81, 0x83, 0x84, 0x85, 0x86, 0x87, 0x89]:
            st, reasm, _ = probe.kwp_tx([0x10, sess], 0.16)
            results["sessions"][f"0x{sess:02X}"] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm)}
        # Return to standard session 0x81
        probe.kwp_tx([0x10, 0x81], 0.15)

        # 2. Scan 0x1A 0x00..0xFF
        if args.scan_1a:
            for did in range(256):
                st, reasm, _ = probe.kwp_tx([0x1A, did], 0.10)
                if st == "OK":
                    results["sid_1a_ecu_id"][f"0x{did:02X}"] = {
                        "len": len(reasm),
                        "hex": " ".join(f"{b:02X}" for b in reasm),
                        "ascii": fmt_ascii(reasm),
                    }

        # 3. Scan 0x21 0x00..0xFF
        if args.scan_21:
            for lid in range(256):
                st, reasm, _ = probe.kwp_tx([0x21, lid], 0.10)
                if st == "OK":
                    results["sid_21_local_id"][f"0x{lid:02X}"] = {
                        "len": len(reasm),
                        "hex": " ".join(f"{b:02X}" for b in reasm),
                        "ascii": fmt_ascii(reasm),
                    }

        # 4. Try DTC reads across openable sessions (0x81 and any other OK session)
        open_sessions = [int(k, 16) for k, v in results["sessions"].items() if v["status"] == "OK"]
        if 0x81 not in open_sessions:
            open_sessions.insert(0, 0x81)
        dtc_cmds = [
            ("17_FF_00", [0x17, 0xFF, 0x00]),
            ("18_00_FF_00", [0x18, 0x00, 0xFF, 0x00]),
            ("18_01_FF_00", [0x18, 0x01, 0xFF, 0x00]),
            ("18_02_FF_00", [0x18, 0x02, 0xFF, 0x00]),
            ("18_03_FF_00", [0x18, 0x03, 0xFF, 0x00]),
            ("19_01_FF", [0x19, 0x01, 0xFF]),
            ("19_02_FF", [0x19, 0x02, 0xFF]),
        ]
        for sess in open_sessions:
            probe.kwp_tx([0x10, sess], 0.15)
            for label, cmd in dtc_cmds:
                st, reasm, _ = probe.kwp_tx(cmd, 0.18)
                results["dtc_reads"][f"sess_0x{sess:02X}_{label}"] = {
                    "status": st,
                    "hex": " ".join(f"{b:02X}" for b in reasm),
                }

        # 5. Probe common 0x22 DIDs
        probe.kwp_tx([0x10, 0x81], 0.15)
        for did16 in [0xF180, 0xF186, 0xF187, 0xF18A, 0xF18C, 0xF190, 0xF197, 0x2000, 0xD000, 0xD100]:
            st, reasm, _ = probe.kwp_tx([0x22, did16 >> 8, did16 & 0xFF], 0.12)
            if st == "OK" or (st.startswith("NRC_") and "11" not in st):
                results["sid_22_common"][f"0x{did16:04X}"] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm), "ascii": fmt_ascii(reasm)}

        # 6. Probe 0x30 InputOutputControl targets 0x00..0x3F (return control immediately)
        if args.scan_30:
            for tgt in range(0x40):
                # Subfunction 0x01 (report status) or 0x00 (return control) first to detect valid IO targets safely!
                st, reasm, _ = probe.kwp_tx([0x30, tgt, 0x00], 0.10)
                if st == "OK":
                    results["sid_30_io_ctrl"][f"0x{tgt:02X}"] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm)}

    finally:
        probe.close()

    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    lines = [
        "========================================================================",
        f"BMW E90 KOMBI FULL KWP2000 SCAN (0x6F1 -> 0x660) | {results['timestamp']}",
        "========================================================================",
        "\n[1] DIAGNOSTIC SESSIONS (0x10)",
    ]
    for k, v in results["sessions"].items():
        lines.append(f"  {k}: {v['status']} | {v['hex']}")
    lines.append(f"\n[2] SUPPORTED 0x1A ECU IDs ({len(results['sid_1a_ecu_id'])})")
    for k, v in results["sid_1a_ecu_id"].items():
        lines.append(f"  {k} ({v['len']}B): {v['hex']} | ASCII='{v['ascii']}'")
    lines.append(f"\n[3] SUPPORTED 0x21 LOCAL IDs ({len(results['sid_21_local_id'])})")
    for k, v in results["sid_21_local_id"].items():
        lines.append(f"  {k} ({v['len']}B): {v['hex']} | ASCII='{v['ascii']}'")
    lines.append("\n[4] DTC READ ATTEMPTS")
    for k, v in results["dtc_reads"].items():
        lines.append(f"  {k}: {v['status']} | {v['hex']}")
    lines.append(f"\n[5] SUPPORTED 0x30 IO-CONTROL TARGETS ({len(results['sid_30_io_ctrl'])})")
    for k, v in results["sid_30_io_ctrl"].items():
        lines.append(f"  {k}: {v['status']} | {v['hex']}")
    out_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "json": str(out_json),
        "log": str(out_log),
        "sessions_ok": [k for k, v in results["sessions"].items() if v["status"] == "OK"],
        "1A_count": len(results["sid_1a_ecu_id"]),
        "21_count": len(results["sid_21_local_id"]),
        "30_count": len(results["sid_30_io_ctrl"]),
        "1A_keys": list(results["sid_1a_ecu_id"].keys()),
        "21_keys": list(results["sid_21_local_id"].keys()),
        "30_keys": list(results["sid_30_io_ctrl"].keys()),
    }, indent=2))


if __name__ == "__main__":
    main()
