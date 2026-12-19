"""
Suite 2 — Unnamed KWP2000 SID 0x30 IO-Control Target Probe
============================================================
Safely probes remaining unnamed targets: 0x26, 0x27, 0x29, 0x2A, 0x2C, 0x31, 0x32.
  1. Starts with read/status sub=0x01 and safe single-bit sub=0x06 checks.
  2. Tracks 0x328 KOMBI uptime before & after each probe to detect any reset immediately.
  3. Halts immediately if a target returns an unexpected NRC (other than 0x12/0x13/0x22/0x31/0x80)
     or causes a cluster reset.
  4. Always sends `60 03 30 <TGT> 00 00 00 00` release after every step.

Usage:
  python tools/discovery_suite/suite2_kwp_30_targets.py --port COMx --verify
  python tools/discovery_suite/suite2_kwp_30_targets.py --port COMx
  python tools/discovery_suite/suite2_kwp_30_targets.py --port COMx --targets 0x26,0x27,0x29,0x2A,0x2C,0x31,0x32 --auto
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Tuple

SUITE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SUITE_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from discovery_suite.kombi_bench_core import KombiBenchClient
from discovery_suite.suite1_kwp_2b_telltales import _extract_rx_highlights
from discovery_suite.tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table


DEFAULT_TARGETS = [0x26, 0x27, 0x29, 0x2A, 0x2C, 0x31, 0x32]
# Expected non-destructive negative responses when probing unknown IO subfunctions/lengths
SAFE_EXPECTED_NRCS = ("NRC_0x12_", "NRC_0x13_", "NRC_0x22_", "NRC_0x31_", "NRC_0x80_")


def parse_targets(raw: str) -> List[int]:
    return [int(tok.strip(), 0) & 0xFF for tok in raw.split(",") if tok.strip()]


def build_safe_probes(tgt: int, full_bits: bool = False) -> List[Tuple[str, List[int]]]:
    probes: List[Tuple[str, List[int]]] = [
        (f"tgt_0x{tgt:02X}_sub01", [0x30, tgt, 0x01]),
        (f"tgt_0x{tgt:02X}_sub06_1B_01", [0x30, tgt, 0x06, 0x01]),
        (f"tgt_0x{tgt:02X}_sub06_2B_0100", [0x30, tgt, 0x06, 0x01, 0x00]),
        (f"tgt_0x{tgt:02X}_sub06_2B_0001", [0x30, tgt, 0x06, 0x00, 0x01]),
    ]
    if full_bits:
        for bit in (0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80):
            probes.append((f"tgt_0x{tgt:02X}_sub06_b{bit:02X}", [0x30, tgt, 0x06, bit, 0x00]))
    return probes


def run_verify(port: str, targets: List[int]) -> int:
    with KombiBenchClient(port=port) as cli:
        v = cli.verify_bench(txmode=1, check_kwp=True)
        uptime = cli.read_kombi_uptime_s(1.2)
        v["kombi_uptime_s"] = uptime
        probe_rel = {}
        for tgt in targets:
            st, r, _, _ = cli.kwp_tx([0x30, tgt, 0x00], timeout=0.2)
            probe_rel[f"0x{tgt:02X}"] = f"{st} ({' '.join(f'{b:02X}' for b in r)})"
        v["targets_release_check"] = probe_rel
        print(json.dumps(v, indent=2))
        return 0 if (v["ok"] and uptime is not None) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Suite 2: Unnamed KWP2000 SID 0x30 Target Probe")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--targets", default=",".join(f"0x{t:02X}" for t in DEFAULT_TARGETS))
    ap.add_argument("--verify", action="store_true", help="Verify COMx, session 0x81, uptime counter, and target release ACKs")
    ap.add_argument("--full-bits", action="store_true", help="Also sweep bits 0x02..0x80 with sub=0x06 per target")
    ap.add_argument("--auto", action="store_true", help="Non-interactive dwell on positive OK hits")
    ap.add_argument("--dwell", type=float, default=1.0)
    args = ap.parse_args()

    targets = parse_targets(args.targets)
    if args.verify:
        return run_verify(args.port, targets)

    with KombiBenchClient(port=args.port) as cli, SuiteRunRecorder("suite2_kwp_30_targets") as rec:
        cli.setup_wake(txmode=1, sniff=2)
        st_s, _, _, _ = cli.kwp_tx([0x10, 0x81], timeout=0.25)
        if st_s != "OK":
            print(f"[ERR] Could not enter KWP session 0x81: {st_s}")
            return 1

        last_uptime = cli.read_kombi_uptime_s(1.2)
        print(f"[SUITE 2] Targets={[f'0x{t:02X}' for t in targets]} | Baseline uptime={last_uptime}s")

        halted = False
        for tgt in targets:
            if halted:
                break
            probes = build_safe_probes(tgt, full_bits=args.full_bits)
            try:
                for step_key, req in probes:
                    wire_hex = f"60 {len(req):02X} " + " ".join(f"{b:02X}" for b in req)
                    st, r, _, sideband = cli.kwp_tx(req, timeout=0.24)
                    resp_hex = " ".join(f"{b:02X}" for b in r)
                    print(f"  [{step_key}] TX {wire_hex} -> {st} ({resp_hex or 'NO_RESP'})")

                    unexpected_nrc = (st != "OK") and (not st.startswith(SAFE_EXPECTED_NRCS))
                    extra_rx, _ = cli.read_rx_window(0.25 if st == "OK" else 0.12)
                    cur_uptime = None
                    for f in sideband + extra_rx:
                        if f.can_id == 0x328 and len(f.data) >= 3:
                            cur_uptime = f.data[0] | (f.data[1] << 8) | (f.data[2] << 16)
                    if cur_uptime is None and st == "OK":
                        cur_uptime = cli.read_kombi_uptime_s(1.1)

                    reset_detected = (last_uptime is not None and cur_uptime is not None and cur_uptime < last_uptime)
                    if cur_uptime is not None:
                        last_uptime = cur_uptime

                    highlights = _extract_rx_highlights(sideband + extra_rx)
                    obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
                    abort_user = False

                    if reset_detected or unexpected_nrc:
                        reason = "CLUSTER_RESET_DETECTED" if reset_detected else f"UNEXPECTED_STATUS_{st}"
                        print(f"[HALT] Safety stop on target 0x{tgt:02X}: {reason}")
                        obs["notes"] = reason
                        halted = True
                    elif st == "OK" and not args.auto:
                        obs = prompt_observation(f"Target 0x{tgt:02X} ({step_key}) responded OK ({resp_hex})")
                        if obs.get("_abort"):
                            abort_user = True
                            halted = True
                            obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User requested clean stop"}
                    elif st == "OK" and args.auto:
                        time.sleep(max(0.1, args.dwell))

                    # Always release IO-control after every step
                    rel_st, rel_r, _, _ = cli.kwp_tx([0x30, tgt, 0x00], timeout=0.22)
                    rel_hex = " ".join(f"{b:02X}" for b in rel_r)

                    rec.record({
                        "step_key": step_key,
                        "tx_can_id": "0x6F1",
                        "tx_payload_hex": wire_hex,
                        "kwp_status": st,
                        "kwp_resp_hex": resp_hex,
                        "bucket": "SAFE_HALT" if (reset_detected or unexpected_nrc) else ("OK_ACTIVE" if st == "OK" else st),
                        "rx_336": highlights.get("rx_336", ""),
                        "rx_338": highlights.get("rx_338", ""),
                        "rx_338_text": highlights.get("rx_338_text", ""),
                        "rx_205": highlights.get("rx_205", ""),
                        "rx_1b4": highlights.get("rx_1b4", ""),
                        "rx_202": highlights.get("rx_202", ""),
                        "rx_5e0": highlights.get("rx_5e0", ""),
                        "other_rx": highlights.get("other_rx", ""),
                        "lamp_name": obs.get("lamp_name", ""),
                        "color": obs.get("color", ""),
                        "location": obs.get("location", ""),
                        "chime_seen": obs.get("chime_seen", ""),
                        "photo_file": obs.get("photo_file", ""),
                        "notes": f"release={rel_st}({rel_hex}) uptime={cur_uptime} {obs.get('notes', '')}".strip(),
                    })
                    if halted or abort_user:
                        break
            finally:
                cli.kwp_tx([0x30, tgt, 0x00], timeout=0.2)

        print(summarize_results_table(rec.rows, title="Suite 2 — Unnamed KWP2000 0x30 Target Probe"))
        print(f"Saved CSV  : {rec.csv_path}")
        print(f"Saved JSONL: {rec.jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
