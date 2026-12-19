"""
BMW E90/E91 KOMBI Tier 1 Reverse-Engineering Suite (Zero Extra Hardware)
========================================================================
Runs systematic bidirectional CAN & KWP2000 (0x6F1 -> 0x660) experiments:
  Phase 1 (--phase kwp):
    - Diagnostic session scan (0x10 0x00..0x0F, 0x80..0x95) at rpm=0, speed=0
    - SecurityAccess seed probe (0x27 0x01/0x03/0x05/0x11) (read-only)
    - Deep 0x30 IO-Control subfunction & payload-length sweep (0x20..0x32)
    - Differential 0x21 scan (all 48 supported LIDs across 3 cluster states!)
    - Differential CAN RX snapshot across those 3 states
  Phase 2 (--phase dtc):
    - Read active DTCs (0x18 00 FF FF)
    - Clear DTCs (0x14 FF FF) and see which stay vs clear
    - Inject missing vehicle bus frames (0x0A8, 0x0CE, 0x175, 0x380, NM 0x480..0x4F8) + clear
    - Re-read 0x18 00 FF FF to map which missing IDs trigger which DTCs
  Phase 3 (--phase cc):
    - Full Check-Control 0x592 -> 0x336/0x338 ACK & 0x205 chime matrix (1..370 + high IDs)

Outputs JSON + human-readable TXT reports under Projects/BMW E90 Cluster/logs/.
"""

from __future__ import annotations

import argparse
import json
import re
import serial
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJ = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJ / "logs"

RX_RE = re.compile(r"^RX\s+0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$")

SUPPORTED_21_LIDS = [
    0x01, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F,
    0x14, 0x15, 0x16, 0x17, 0x20, 0x21, 0x22, 0x25, 0x30, 0x31, 0x32, 0x90,
    0xB0, 0xB1, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xBB, 0xBC, 0xBD, 0xBE,
    0xC0, 0xC1, 0xC2, 0xC3, 0xFA, 0xFC, 0xFD, 0xFE,
]

IO_30_TARGETS = [0x20, 0x21, 0x22, 0x23, 0x26, 0x27, 0x29, 0x2A, 0x2B, 0x2C, 0x30, 0x31, 0x32]


class BenchPort:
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
        self.send_cmds(["sniff 1", "mode 1"], 0.15)
        self.s.close()

    def send_cmds(self, cmds: List[str], wait: float = 0.15) -> None:
        for c in cmds:
            self.s.write((c + "\n").encode())
            time.sleep(0.05)
        time.sleep(wait)
        self.s.read_all()

    def collect_rx(self, duration: float = 1.6) -> Dict[str, List[str]]:
        t0 = time.time()
        out: Dict[str, List[str]] = defaultdict(list)
        while time.time() - t0 < duration:
            l = self.s.readline().decode("utf-8", errors="ignore").strip()
            m = RX_RE.match(l)
            if m:
                out[m.group(1).upper().zfill(3)].append(m.group(3))
        return out

    def kwp(self, data_bytes: List[int], timeout: float = 0.14) -> Tuple[str, List[int]]:
        payload = [0x60, len(data_bytes)] + data_bytes
        while len(payload) < 8:
            payload.append(0x00)
        self.s.write(("tx 6F1 " + " ".join(f"{b:02X}" for b in payload[:8]) + "\n").encode())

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
                    timeout = 0.40
                elif (pci & 0xF0) == 0x00:
                    if len(bs) >= 5 and bs[2] == 0x7F and bs[4] == 0x78:
                        t0 = time.time()
                        timeout = 0.50
                    else:
                        break
                elif (pci & 0xF0) == 0x20:
                    t0 = time.time()
                    timeout = 0.12

        if not frames:
            return ("NO_RESP", [])
        reasm: List[int] = []
        exp_len: Optional[int] = None
        for bs in frames:
            if len(bs) < 2:
                continue
            pci = bs[1]
            if (pci & 0xF0) == 0x00:
                reasm = bs[2 : 2 + (pci & 0x0F)]
                break
            elif (pci & 0xF0) == 0x10:
                exp_len = ((pci & 0x0F) << 8) | bs[2]
                reasm.extend(bs[3:8])
            elif (pci & 0xF0) == 0x20:
                reasm.extend(bs[2:8])
        if exp_len is not None:
            reasm = reasm[:exp_len]
        if reasm and reasm[0] == 0x7F and len(reasm) >= 3:
            return (f"NRC_0x{reasm[2]:02X}", reasm)
        if reasm and reasm[0] == (data_bytes[0] + 0x40):
            return ("OK", reasm)
        return ("OTHER", reasm)


def run_kwp_phase(bp: BenchPort) -> Dict[str, Any]:
    bp.send_cmds(["mode 2", "sniff 2", "ign 3", "rpm 0", "speed 0", "fuel 50", "hb 0", "low 0", "high 0"], 0.6)
    res: Dict[str, Any] = {"sessions_idle": {}, "security_seed": {}, "io_30_matrix": {}, "diff_21": {}, "diff_rx": {}}

    # 1. Session sweep at rpm=0, speed=0
    for sess in list(range(0x00, 0x10)) + list(range(0x80, 0x98)):
        st, reasm = bp.kwp([0x10, sess], 0.10)
        if st != "NRC_0x12" and st != "NO_RESP":
            res["sessions_idle"][f"0x{sess:02X}"] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm)}
    bp.kwp([0x10, 0x81], 0.12)

    # 2. SecurityAccess seed check (0x27)
    for lvl in [0x01, 0x03, 0x05, 0x07, 0x11, 0x61]:
        st, reasm = bp.kwp([0x27, lvl], 0.12)
        if st != "NRC_0x11":
            res["security_seed"][f"0x{lvl:02X}"] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm)}

    # 3. Deep 0x30 IO-Control subfunction & payload test (always release 0x00!)
    for tgt in IO_30_TARGETS:
        t_res = {}
        # Try subfunctions 0x01..0x07 with varied args
        probes = [
            ("sub01_len3", [0x30, tgt, 0x01]),
            ("sub02_len3", [0x30, tgt, 0x02]),
            ("sub03_len3", [0x30, tgt, 0x03]),
            ("sub04_len3", [0x30, tgt, 0x04]),
            ("sub05_len3", [0x30, tgt, 0x05]),
            ("sub06_len3", [0x30, tgt, 0x06]),
            ("sub06_1B_FF", [0x30, tgt, 0x06, 0xFF]),
            ("sub06_2B_00FF", [0x30, tgt, 0x06, 0x00, 0xFF]),
            ("sub06_2B_03E8", [0x30, tgt, 0x06, 0x03, 0xE8]),
            ("sub07_1B_01", [0x30, tgt, 0x07, 0x01]),
            ("sub07_2B_FFFF", [0x30, tgt, 0x07, 0xFF, 0xFF]),
        ]
        for pname, pcmd in probes:
            st, reasm = bp.kwp(pcmd, 0.10)
            if st == "OK" or (st not in ("NRC_0x12", "NO_RESP")):
                t_res[pname] = {"status": st, "hex": " ".join(f"{b:02X}" for b in reasm)}
        bp.kwp([0x30, tgt, 0x00], 0.08)
        res["io_30_matrix"][f"0x{tgt:02X}"] = t_res

    # 4. Differential 0x21 + CAN RX across 3 clean bench states
    states = {
        "A_idle_off": ["ign 3", "rpm 0", "speed 0", "fuel 10", "temp 50", "hb 0", "low 0", "high 0", "fog 0", "rfog 0", "backlight 50"],
        "B_high_load": ["ign 3", "rpm 4000", "speed 140", "fuel 90", "temp 105", "hb 1", "low 1", "high 1", "fog 1", "rfog 1", "backlight 240"],
        "C_acc_only": ["ign 1", "rpm 0", "speed 0", "fuel 50", "temp 75", "hb 0", "low 0", "high 0", "fog 0", "rfog 0", "backlight 120"],
    }
    state_21: Dict[str, Dict[str, str]] = {}
    state_rx: Dict[str, Dict[str, str]] = {}
    for sname, cmds in states.items():
        bp.send_cmds(cmds, 1.5)
        rx_snap = bp.collect_rx(1.6)
        state_rx[sname] = {cid: vals[-1] for cid, vals in rx_snap.items()}
        d21: Dict[str, str] = {}
        for lid in SUPPORTED_21_LIDS:
            st, reasm = bp.kwp([0x21, lid], 0.11)
            if st == "OK":
                d21[f"0x{lid:02X}"] = " ".join(f"{b:02X}" for b in reasm[2:])
        state_21[sname] = d21

    # Compute exact byte-level diffs for 0x21
    for lid in SUPPORTED_21_LIDS:
        k = f"0x{lid:02X}"
        va = state_21["A_idle_off"].get(k, "")
        vb = state_21["B_high_load"].get(k, "")
        vc = state_21["C_acc_only"].get(k, "")
        if len({va, vb, vc}) > 1:
            res["diff_21"][k] = {"A_idle": va, "B_load": vb, "C_acc": vc}

    for cid in sorted(set().union(*(d.keys() for d in state_rx.values()))):
        va = state_rx["A_idle_off"].get(cid, "-")
        vb = state_rx["B_high_load"].get(cid, "-")
        vc = state_rx["C_acc_only"].get(cid, "-")
        if len({va, vb, vc}) > 1:
            res["diff_rx"][f"0x{cid}"] = {"A_idle": va, "B_load": vb, "C_acc": vc}

    return res


def parse_dtcs_from_18(reasm: List[int]) -> List[Tuple[str, str]]:
    if len(reasm) < 2 or reasm[0] != 0x58:
        return []
    cnt = reasm[1]
    out = []
    idx = 2
    for _ in range(cnt):
        if idx + 2 < len(reasm):
            code = f"0x{reasm[idx]:02X}{reasm[idx+1]:02X}"
            st = f"0x{reasm[idx+2]:02X}"
            out.append((code, st))
            idx += 3
    return out


def run_dtc_phase(bp: BenchPort) -> Dict[str, Any]:
    bp.send_cmds(["mode 2", "sniff 2", "ign 3", "rpm 900", "speed 0"], 0.6)
    res: Dict[str, Any] = {}

    _, r_before = bp.kwp([0x18, 0x00, 0xFF, 0xFF], 0.25)
    res["before_clear"] = parse_dtcs_from_18(r_before)

    # Clear KOMBI DTCs directly (0x60 03 14 FF FF) + shadow (0x60 03 31 06)
    bp.kwp([0x14, 0xFF, 0xFF], 0.25)
    bp.kwp([0x31, 0x06, 0x00], 0.25)
    time.sleep(0.8)
    _, r_after_clear = bp.kwp([0x18, 0x00, 0xFF, 0xFF], 0.25)
    res["immediately_after_clear"] = parse_dtcs_from_18(r_after_clear)

    # Now inject missing real-car CAN IDs (0x0A8, 0x0CE, 0x175, 0x380, NM 0x480/0x481/0x4A4/0x4C0) for 2 seconds, clear, re-read!
    inject_frames = [
        "tx 0A8 A9 31 F5 70 FB FD 0F 60",
        "tx 0CE 00 00 00 00 00 00 00 00",
        "tx 175 F9 00 00",
        "tx 380 58 58 58 58 58 58 58",
        "tx 480 01 42 FE 01 FF FF FF FF",
        "tx 4C0 56 42 FF 01 20 20 EC 00",
    ]
    for _ in range(8):
        bp.send_cmds(inject_frames, 0.12)
    bp.kwp([0x14, 0xFF, 0xFF], 0.25)
    for _ in range(6):
        bp.send_cmds(inject_frames, 0.12)
    _, r_after_inj = bp.kwp([0x18, 0x00, 0xFF, 0xFF], 0.25)
    res["after_inject_and_clear"] = parse_dtcs_from_18(r_after_inj)
    return res


def run_cc_phase(bp: BenchPort) -> Dict[str, Any]:
    bp.send_cmds(["mode 2", "sniff 2", "ign 3", "suppress 0", "alloff"], 0.6)
    # Scan 1..370 plus high IDs (446, 508, 640, 643, 673, 715, 716)
    ids = list(range(1, 371)) + [446, 508, 640, 643, 673, 715, 716]
    supported: Dict[int, Dict[str, Any]] = {}
    for cc in ids:
        lo, hi = cc & 0xFF, (cc >> 8) & 0xFF
        bp.s.write(f"tx 592 40 {lo:02X} {hi:02X} 31 FF FF FF FF\n".encode())
        t0 = time.time()
        seen_336 = None
        seen_338 = None
        seen_205 = None
        while time.time() - t0 < 0.15:
            l = bp.s.readline().decode("utf-8", errors="ignore").strip()
            m = RX_RE.match(l)
            if not m:
                continue
            cid = m.group(1).upper().zfill(3)
            if cid == "336":
                bs = [int(x, 16) for x in m.group(3).split()[:7]]
                # Check if cc appears in 16-bit LE slots b1..2, b3..4, b5..6
                slots = []
                for idx in (1, 3, 5):
                    if idx + 1 < len(bs):
                        slots.append(bs[idx] | (bs[idx + 1] << 8))
                if cc in slots:
                    seen_336 = m.group(3)
            elif cid == "338":
                bs = [int(x, 16) for x in m.group(3).split()[:4]]
                if len(bs) >= 2 and (bs[0] | (bs[1] << 8)) == cc:
                    seen_338 = m.group(3)
            elif cid == "205":
                seen_205 = m.group(3)
        bp.s.write(f"tx 592 40 {lo:02X} {hi:02X} 30 FF FF FF FF\n".encode())
        time.sleep(0.03)
        if seen_336 or seen_338:
            supported[cc] = {"rx_336": seen_336, "rx_338": seen_338, "rx_205": seen_205}
    bp.send_cmds(["suppress 1", "alloff"], 0.2)
    return {"tested_count": len(ids), "acknowledged_count": len(supported), "acknowledged": supported}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--phase", choices=["all", "kwp", "dtc", "cc"], default="all")
    args = ap.parse_args()

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_json = LOGS_DIR / f"tier1_reverse_eng_{args.phase}_{ts}.json"
    out_log = LOGS_DIR / f"tier1_reverse_eng_{args.phase}_{ts}.log"

    bp = BenchPort(args.port)
    report: Dict[str, Any] = {"timestamp": datetime.now().isoformat(timespec="seconds"), "phase": args.phase}
    try:
        if args.phase in ("all", "kwp"):
            report["kwp"] = run_kwp_phase(bp)
        if args.phase in ("all", "dtc"):
            report["dtc"] = run_dtc_phase(bp)
        if args.phase in ("all", "cc"):
            report["cc"] = run_cc_phase(bp)
    finally:
        bp.close()

    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [f"TIER 1 REVERSE ENGINEERING REPORT ({report['timestamp']}) | phase={args.phase}", "=" * 88]
    if "kwp" in report:
        k = report["kwp"]
        lines.append("\n[KWP] Diagnostic Sessions at rpm=0, speed=0:")
        for sk, sv in k["sessions_idle"].items():
            lines.append(f"  {sk}: {sv['status']} | {sv['hex']}")
        lines.append("\n[KWP] SecurityAccess (0x27):")
        for sk, sv in k["security_seed"].items():
            lines.append(f"  {sk}: {sv['status']} | {sv['hex']}")
        lines.append("\n[KWP] Deep 0x30 IO-Control Matrix:")
        for tk, tv in k["io_30_matrix"].items():
            lines.append(f"  {tk}: {json.dumps(tv)}")
        lines.append(f"\n[KWP] Differential 0x21 Blocks Changed Across States ({len(k['diff_21'])}):")
        for lk, lv in k["diff_21"].items():
            lines.append(f"  {lk}: A={lv['A_idle']} | B={lv['B_load']} | C={lv['C_acc']}")
        lines.append(f"\n[CAN RX] Differential KOMBI RX Frames Changed ({len(k['diff_rx'])}):")
        for ck, cv in k["diff_rx"].items():
            lines.append(f"  {ck}: A={cv['A_idle']} | B={cv['B_load']} | C={cv['C_acc']}")
    if "dtc" in report:
        dt = report["dtc"]
        lines.append("\n[DTC] Active DTC Clearing Experiment (0x18 00 FF FF):")
        lines.append(f"  Before clear            ({len(dt['before_clear'])}): {dt['before_clear']}")
        lines.append(f"  Immediately after clear ({len(dt['immediately_after_clear'])}): {dt['immediately_after_clear']}")
        lines.append(f"  After bus-IDs + clear   ({len(dt['after_inject_and_clear'])}): {dt['after_inject_and_clear']}")
    if "cc" in report:
        cc = report["cc"]
        lines.append(f"\n[CC] Check-Control Matrix: {cc['acknowledged_count']} / {cc['tested_count']} acknowledged in 0x336/0x338")
        lines.append(f"  Acked IDs: {list(cc['acknowledged'].keys())}")

    out_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "json": str(out_json),
        "log": str(out_log),
        "summary": {
            "kwp_diff21_count": len(report.get("kwp", {}).get("diff_21", {})),
            "kwp_diffrx_count": len(report.get("kwp", {}).get("diff_rx", {})),
            "dtc_before": len(report.get("dtc", {}).get("before_clear", [])),
            "dtc_after_clear": len(report.get("dtc", {}).get("immediately_after_clear", [])),
            "dtc_after_inject": len(report.get("dtc", {}).get("after_inject_and_clear", [])),
            "cc_acked": report.get("cc", {}).get("acknowledged_count", 0),
        }
    }, indent=2))


if __name__ == "__main__":
    main()
