"""
Suite 1 — KWP2000 0x30/0x2B Telltale Bitmask Sweep (Run First)
=================================================================
Steps single bits one at a time on 0x6F1 -> 0x660 using:
  60 05 30 2B 06 <MASK> 00 00   (byte0: 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80)
and optional multi-byte mask offsets (`60 05 30 2B 06 00 <MASK> 00` and `60 06 30 2B 06 00 00 <MASK>`).
Automatically releases with `60 03 30 2B 00 00 00 00` after every step and verifies release.

Usage:
  python tools/discovery_suite/suite1_kwp_2b_telltales.py --port COMx --verify
  python tools/discovery_suite/suite1_kwp_2b_telltales.py --port COMx
  python tools/discovery_suite/suite1_kwp_2b_telltales.py --port COMx --probe-multibyte --auto --dwell 1.0
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

SUITE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SUITE_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from discovery_suite.kombi_bench_core import KombiBenchClient, RxFrame, decode_can_frame
from discovery_suite.tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table


SINGLE_BITS = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80]


def _extract_rx_highlights(frames: List[RxFrame]) -> Dict[str, str]:
    rx_map: Dict[str, str] = {}
    rx_338_text = ""
    others: List[str] = []
    for f in frames:
        dec = decode_can_frame(f.can_id, f.data)
        if f.can_id == 0x336:
            rx_map["rx_336"] = f"{f.raw_hex} ({dec})"
        elif f.can_id == 0x338:
            rx_map["rx_338"] = f.raw_hex
            if "text=" in dec:
                rx_338_text = (rx_338_text + " " + dec).strip()
        elif f.can_id == 0x205:
            rx_map["rx_205"] = f"{f.raw_hex} ({dec})"
        elif f.can_id == 0x1B4:
            rx_map["rx_1b4"] = f.raw_hex
        elif f.can_id == 0x202:
            rx_map["rx_202"] = f.raw_hex
        elif f.can_id == 0x5E0:
            rx_map["rx_5e0"] = f.raw_hex
        else:
            others.append(f"{f.can_id_hex}:{f.raw_hex}")
    rx_map["rx_338_text"] = rx_338_text
    rx_map["other_rx"] = "; ".join(others[:6])
    return rx_map


def run_verify(port: str) -> int:
    with KombiBenchClient(port=port) as cli:
        v = cli.verify_bench(txmode=1, check_kwp=True)
        rel_st, rel_r, _, _ = cli.kwp_tx([0x30, 0x2B, 0x00], timeout=0.25)
        st1, r1, _, _ = cli.kwp_tx([0x30, 0x2B, 0x01], timeout=0.25)
        v["kwp_30_2B_release"] = f"{rel_st} ({' '.join(f'{b:02X}' for b in rel_r)})"
        v["kwp_30_2B_status01"] = f"{st1} ({' '.join(f'{b:02X}' for b in r1)})"
        print(json.dumps(v, indent=2))
        return 0 if (v["ok"] and rel_st == "OK") else 1


def build_test_vectors(probe_multibyte: bool) -> List[Tuple[str, List[int]]]:
    vectors: List[Tuple[str, List[int]]] = []
    for m in SINGLE_BITS:
        vectors.append((f"mask_b0_0x{m:02X}", [0x30, 0x2B, 0x06, m, 0x00]))
    if probe_multibyte:
        for m in SINGLE_BITS:
            vectors.append((f"mask_b1_0x{m:02X}", [0x30, 0x2B, 0x06, 0x00, m]))
        for m in (0x01, 0x02, 0x04, 0x08):
            vectors.append((f"mask_b2_0x{m:02X}", [0x30, 0x2B, 0x06, 0x00, 0x00, m]))
    return vectors


def main() -> int:
    ap = argparse.ArgumentParser(description="Suite 1: KWP2000 0x30/0x2B Telltale Bitmask Sweep")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--verify", action="store_true", help="Run non-destructive COMx + KWP 0x30/0x2B check and exit")
    ap.add_argument("--probe-multibyte", action="store_true", help="Also test longer 0x2B masks (bytes 4..5)")
    ap.add_argument("--auto", action="store_true", help="Non-interactive timed dwell instead of pausing at each bit")
    ap.add_argument("--dwell", type=float, default=1.2, help="Hold time (seconds) before release in --auto mode")
    args = ap.parse_args()

    if args.verify:
        return run_verify(args.port)

    vectors = build_test_vectors(args.probe_multibyte)
    print(f"[SUITE 1] Testing {len(vectors)} telltale mask vector(s) on 0x6F1 -> 0x660 (txmode=1 + 0x130 keepalive)")

    with KombiBenchClient(port=args.port) as cli, SuiteRunRecorder("suite1_kwp_2b_telltales") as rec:
        cli.setup_wake(txmode=1, sniff=2)
        st_s, _, _, _ = cli.kwp_tx([0x10, 0x81], timeout=0.25)
        if st_s != "OK":
            print(f"[ERR] Failed to open diagnostic session 0x81: {st_s}")
            return 1

        try:
            for idx, (step_key, req) in enumerate(vectors, 1):
                if idx % 6 == 0:
                    cli.kwp_tx([0x10, 0x81], timeout=0.15)

                wire_hex = f"60 {len(req):02X} " + " ".join(f"{b:02X}" for b in req)
                st, r, _, sideband = cli.kwp_tx(req, timeout=0.25)
                resp_hex = " ".join(f"{b:02X}" for b in r)
                print(f"\n[{idx}/{len(vectors)}] {step_key} | TX: {wire_hex} -> {st} ({resp_hex or 'NO_DATA'})")

                extra_rx, _ = cli.read_rx_window(0.25 if args.auto else 0.35)
                highlights = _extract_rx_highlights(sideband + extra_rx)

                obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
                abort_now = False
                if st == "OK" and not args.auto:
                    obs = prompt_observation(f"0x30 0x2B {step_key} ({wire_hex}) is ACTIVE right now")
                    if obs.get("_abort"):
                        abort_now = True
                        obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User requested clean stop"}
                elif st == "OK" and args.auto:
                    time.sleep(max(0.1, args.dwell))

                # Mandatory release after every step
                rel_st, rel_r, _, rel_sb = cli.kwp_tx([0x30, 0x2B, 0x00], timeout=0.25)
                rel_hex = " ".join(f"{b:02X}" for b in rel_r)
                ver_off = rel_st == "OK" and (len(rel_r) >= 2 and rel_r[0] == 0x70 and rel_r[1] == 0x2B)
                if not args.auto and st == "OK" and not abort_now and obs.get("lamp_name"):
                    off_chk = input(f"  Released (70 2B={rel_hex}). Did '{obs['lamp_name']}' turn OFF? [Y/n]: ").strip().lower()
                    if off_chk.startswith("n"):
                        obs["notes"] = (obs["notes"] + " | DID_NOT_TURN_OFF_AFTER_RELEASE").strip(" |")
                time.sleep(0.12)

                rec.record({
                    "step_key": step_key,
                    "tx_can_id": "0x6F1",
                    "tx_payload_hex": wire_hex,
                    "kwp_status": st,
                    "kwp_resp_hex": resp_hex,
                    "bucket": "RELEASE_VERIFIED" if (st == "OK" and ver_off) else ("RELEASE_WARN" if st == "OK" else st),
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
                    "notes": f"release={rel_st}({rel_hex}) {obs.get('notes', '')}".strip(),
                    "sideband_frames": [{"id": f.can_id_hex, "hex": f.raw_hex} for f in (sideband + extra_rx + rel_sb)],
                })
                if abort_now:
                    break
        finally:
            # Final failsafe release before closing
            cli.kwp_tx([0x30, 0x2B, 0x00], timeout=0.25)

        print(summarize_results_table(rec.rows, title="Suite 1 — 0x30/0x2B Telltale Bitmask Sweep"))
        print(f"Saved CSV  : {rec.csv_path}")
        print(f"Saved JSONL: {rec.jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
