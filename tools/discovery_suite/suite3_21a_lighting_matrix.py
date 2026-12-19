"""
Suite 3 — 0x21A Exterior Lighting & 0x202 Backlight Matrix Sweep
==================================================================
Tests remaining unused bits in 0x21A b0 (0x08, 0x10 alongside known 0x01, 0x02,
0x04, 0x20, 0x40, 0x80), b1 bit sweeps, b2 variants (0xF7 vs 0xFB High-Beam Assist
plus b2 single-bit flips), and 0x202 dimmer levels.

Runs in txmode=1 (Arduino sends ONLY 0x130 keepalive @ 100 ms so txLights() does not
overwrite our raw 0x21A payloads; Python refreshes test frames cleanly every 200 ms).

Usage:
  python tools/discovery_suite/suite3_21a_lighting_matrix.py --port COMx --verify
  python tools/discovery_suite/suite3_21a_lighting_matrix.py --port COMx
  python tools/discovery_suite/suite3_21a_lighting_matrix.py --port COMx --auto --dwell 1.0
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SUITE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SUITE_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from discovery_suite.kombi_bench_core import KombiBenchClient
from discovery_suite.suite1_kwp_2b_telltales import _extract_rx_highlights
from discovery_suite.tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table


def build_21a_vectors(scope: str) -> List[Tuple[str, List[int], Optional[List[int]], str]]:
    """
    Returns tuples: (step_key, tx_21A_bytes, optional_tx_202_bytes, description)
    """
    vectors: List[Tuple[str, List[int], Optional[List[int]], str]] = []
    if scope in ("all", "b0"):
        b0_cases = [
            ("b0_0x01_low", [0x01, 0x00, 0xF7], None, "Known Low beam/sidelight"),
            ("b0_0x02_high", [0x02, 0x00, 0xF7], None, "Known High beam (dark blue)"),
            ("b0_0x04_back", [0x04, 0x00, 0xF7], [0xFA, 0xFF], "Known Backlight + 0x202 dimmer=250"),
            ("b0_0x08_unk", [0x08, 0x00, 0xF7], [0xFA, 0xFF], "Unused b0 bit 3 (0x08) standalone"),
            ("b0_0x0C_unk_bl", [0x0C, 0x00, 0xF7], [0xFA, 0xFF], "Unused b0 bit 3 (0x08) + Backlight"),
            ("b0_0x10_unk", [0x10, 0x00, 0xF7], [0xFA, 0xFF], "Unused b0 bit 4 (0x10) standalone"),
            ("b0_0x14_unk_bl", [0x14, 0x00, 0xF7], [0xFA, 0xFF], "Unused b0 bit 4 (0x10) + Backlight"),
            ("b0_0x18_both_unk", [0x18, 0x00, 0xF7], [0xFA, 0xFF], "Unused b0 bits 3+4 (0x18)"),
            ("b0_0x20_ffog", [0x20, 0x00, 0xF7], None, "Known Front fog (green)"),
            ("b0_0x40_rfog", [0x40, 0x00, 0xF7], None, "Known Rear fog (amber)"),
            ("b0_0x80_brake", [0x80, 0x00, 0xF7], None, "Known Brake light bit"),
        ]
        vectors.extend(b0_cases)

    if scope in ("all", "b1"):
        for bit in (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80):
            vectors.append((f"b1_0x{bit:02X}_b0_00", [0x00, bit, 0xF7], None, f"0x21A b1 bit 0x{bit:02X} (b0=0x00)"))
        for bit in (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80):
            vectors.append((f"b1_0x{bit:02X}_b0_05", [0x05, bit, 0xF7], [0xFA, 0xFF], f"0x21A b1 bit 0x{bit:02X} (Low+Backlight)"))

    if scope in ("all", "b2"):
        vectors.append(("b2_0xF7_high", [0x07, 0x00, 0xF7], [0xFA, 0xFF], "Baseline b2=0xF7 (Low+High+BL)"))
        vectors.append(("b2_0xFB_hba_high", [0x07, 0x00, 0xFB], [0xFA, 0xFF], "HBA test b2=0xFB + High beam"))
        vectors.append(("b2_0xFB_hba_low", [0x05, 0x00, 0xFB], [0xFA, 0xFF], "HBA test b2=0xFB + Low beam only"))
        vectors.append(("b2_0xFB_hba_only", [0x00, 0x00, 0xFB], [0xFA, 0xFF], "HBA test b2=0xFB (b0=0x00)"))
        for bit in (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80):
            b2 = 0xF7 ^ bit
            vectors.append((f"b2_xor_0x{bit:02X}_{b2:02X}", [0x07, 0x00, b2], [0xFA, 0xFF], f"0x21A b2=0x{b2:02X} (0xF7^0x{bit:02X})"))
        vectors.append(("b2_0xFF", [0x07, 0x00, 0xFF], [0xFA, 0xFF], "0x21A b2=0xFF"))
        vectors.append(("b2_0x00", [0x07, 0x00, 0x00], [0xFA, 0xFF], "0x21A b2=0x00"))

    if scope in ("all", "dimmer"):
        for dim in (0x00, 0x40, 0x7E, 0xFD, 0xFE):
            vectors.append((f"dimmer_202_0x{dim:02X}", [0x05, 0x00, 0xF7], [dim, 0xFF], f"0x202 dimmer=0x{dim:02X} with Low+BL"))

    return vectors


def _send_and_capture(cli: KombiBenchClient, p21a: List[int], p202: Optional[List[int]], hold_s: float):
    frames = []
    t_end = time.time() + max(0.3, hold_s)
    next_tx = 0.0
    while time.time() < t_end:
        now = time.time()
        if now >= next_tx:
            cli.tx_raw(0x21A, p21a)
            if p202 is not None:
                cli.tx_raw(0x202, p202)
            next_tx = now + 0.20
        rx, _ = cli.read_rx_window(0.08)
        frames.extend(rx)
    return frames


def run_verify(port: str) -> int:
    with KombiBenchClient(port=port) as cli:
        v = cli.verify_bench(txmode=1, check_kwp=False)
        cli.tx_raw(0x21A, [0x00, 0x00, 0xF7])
        rx, notes = cli.read_rx_window(0.6)
        v["tx_21A_idle_rx_ids"] = sorted({f.can_id_hex for f in rx})
        v["rx_notes"] = notes
        print(json.dumps(v, indent=2))
        return 0 if v["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Suite 3: 0x21A Exterior Lighting & Backlight Matrix Sweep")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--scope", choices=["all", "b0", "b1", "b2", "dimmer"], default="all")
    ap.add_argument("--verify", action="store_true", help="Verify COMx + txmode=1 + 0x21A baseline RX")
    ap.add_argument("--auto", action="store_true", help="Non-interactive timed hold instead of pausing on each vector")
    ap.add_argument("--dwell", type=float, default=1.0)
    args = ap.parse_args()

    if args.verify:
        return run_verify(args.port)

    vectors = build_21a_vectors(args.scope)
    print(f"[SUITE 3] 0x21A matrix ({args.scope}): {len(vectors)} test vectors (txmode=1 + 0x130 keepalive)")

    with KombiBenchClient(port=args.port) as cli, SuiteRunRecorder("suite3_21a_lighting_matrix") as rec:
        cli.setup_wake(txmode=1, sniff=2)
        base_frames = _send_and_capture(cli, [0x00, 0x00, 0xF7], [0xFE, 0xFF], 0.8)
        base_hl = _extract_rx_highlights(base_frames)
        print(f"Baseline idle 0x1B4={base_hl.get('rx_1b4','')} 0x202={base_hl.get('rx_202','')}")

        try:
            for idx, (step_key, p21a, p202, desc) in enumerate(vectors, 1):
                p21a_hex = " ".join(f"{b:02X}" for b in p21a)
                p202_hex = (" | 0x202=" + " ".join(f"{b:02X}" for b in p202)) if p202 else ""
                print(f"\n[{idx}/{len(vectors)}] {step_key}: 0x21A=[{p21a_hex}]{p202_hex} — {desc}")

                frames = _send_and_capture(cli, p21a, p202, max(0.6, args.dwell))
                hl = _extract_rx_highlights(frames)
                changed = []
                for k in ("rx_1b4", "rx_202", "rx_205", "rx_336", "rx_338_text"):
                    if hl.get(k) and hl.get(k) != base_hl.get(k):
                        changed.append(f"{k}={hl[k]}")
                if changed:
                    print(f"  [RX DIFF] {'; '.join(changed)}")

                obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
                abort_now = False
                if not args.auto:
                    # Keep refreshing 0x21A right before prompting so lights remain latched while inspecting
                    cli.tx_raw(0x21A, p21a)
                    if p202 is not None:
                        cli.tx_raw(0x202, p202)
                    obs = prompt_observation(f"0x21A [{p21a_hex}]{p202_hex} ({desc})")
                    if obs.get("_abort"):
                        abort_now = True
                        obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User requested clean stop"}

                rec.record({
                    "step_key": step_key,
                    "tx_can_id": "0x21A",
                    "tx_payload_hex": p21a_hex + p202_hex,
                    "kwp_status": "TX_REFRESHED",
                    "kwp_resp_hex": "",
                    "bucket": "RX_CHANGED" if changed else "NO_RX_DELTA",
                    "rx_336": hl.get("rx_336", ""),
                    "rx_338": hl.get("rx_338", ""),
                    "rx_338_text": hl.get("rx_338_text", ""),
                    "rx_205": hl.get("rx_205", ""),
                    "rx_1b4": hl.get("rx_1b4", ""),
                    "rx_202": hl.get("rx_202", ""),
                    "rx_5e0": hl.get("rx_5e0", ""),
                    "other_rx": hl.get("other_rx", ""),
                    "lamp_name": obs.get("lamp_name", ""),
                    "color": obs.get("color", ""),
                    "location": obs.get("location", ""),
                    "chime_seen": obs.get("chime_seen", ""),
                    "photo_file": obs.get("photo_file", ""),
                    "notes": f"{desc} | {obs.get('notes', '')}".strip(" |"),
                })

                # Clear step cleanly between vectors
                cli.tx_raw(0x21A, [0x00, 0x00, 0xF7])
                cli.tx_raw(0x202, [0xFE, 0xFF])
                time.sleep(0.15)
                if abort_now:
                    break
        finally:
            cli.tx_raw(0x21A, [0x00, 0x00, 0xF7])
            cli.tx_raw(0x202, [0xFE, 0xFF])

        print(summarize_results_table(rec.rows, title=f"Suite 3 — 0x21A Lighting Matrix ({args.scope})"))
        print(f"Saved CSV  : {rec.csv_path}")
        print(f"Saved JSONL: {rec.jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
