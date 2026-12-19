"""
Suite 5 — Additional Bus (0x1F6 / 0x1D2 / 0x2F3) & Passive Chime/Input Listener
==============================================================================
1. `--test 1f6`    : Tests 0x1F6 turn signal states (0x80/0x91/0xA1/0xB1) & b1 0xF0 vs 0xF2/0xF1 relay click toggle.
2. `--test 1d2`    : Tests 0x1D2 gearbox display (P/R/N/D/M1..M6) to confirm manual SW 89.45.80 coding gating.
3. `--test 2f3`    : Tests 0x2F3 shift arrow (up/down) to confirm SCHALT_PKT_BC coding gating.
4. `--test listen` : Passive txmode=1 listener logging 0x205 chimes (0xF1/0xF3/0xF4/0xF0),
                     0x338 text/state, 0x5E0 bursts, 0x2CA/0x366 temp, & 0x2F8 while you sweep
                     Pin 16 (1k/2k/3k) and Pins 4-5 (pot/NTC).
5. `--test all`    : Runs 1f6 -> 1d2 -> 2f3 in sequence.

Usage:
  python tools/discovery_suite/suite5_bus_chime_inputs.py --port COMx --verify
  python tools/discovery_suite/suite5_bus_chime_inputs.py --port COMx --test all --auto
  python tools/discovery_suite/suite5_bus_chime_inputs.py --port COMx --test listen --duration 90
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
from discovery_suite.suite1_kwp_2b_telltales import _extract_rx_highlights
from discovery_suite.tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table


def _hold_periodic_pair(
    cli: KombiBenchClient,
    can_id: int,
    payload_a: List[int],
    payload_b: List[int],
    hold_s: float,
    period_s: float = 0.50,
    re_tx_s: float = 0.20,
) -> List[RxFrame]:
    """Transmit payload_a/payload_b cleanly while capturing RX (ideal for 0x1F6 F2/F1 toggle)."""
    frames: List[RxFrame] = []
    t_start = time.time()
    t_end = t_start + max(0.4, hold_s)
    next_tx = 0.0
    while time.time() < t_end:
        now = time.time()
        if now >= next_tx:
            phase = int((now - t_start) / period_s) % 2
            cli.tx_raw(can_id, payload_a if phase == 0 else payload_b)
            next_tx = now + re_tx_s
        rx, _ = cli.read_rx_window(0.08)
        frames.extend(rx)
    return frames


def run_1f6_test(cli: KombiBenchClient, rec: SuiteRunRecorder, auto: bool, dwell: float) -> bool:
    print("\n--- [Suite 5A] 0x1F6 Turn Signals & Relay Click Toggle ---")
    cases: List[Tuple[str, List[int], List[int], str]] = [
        ("1f6_80_F0_off", [0x80, 0xF0], [0x80, 0xF0], "Baseline OFF"),
        ("1f6_91_F0_static", [0x91, 0xF0], [0x91, 0xF0], "Left static b1=0xF0 (no relay pulse)"),
        ("1f6_91_F2F1_click", [0x91, 0xF2], [0x91, 0xF1], "Left blinking b1=0xF2/0xF1 relay click"),
        ("1f6_A1_F0_static", [0xA1, 0xF0], [0xA1, 0xF0], "Right static b1=0xF0"),
        ("1f6_A1_F2F1_click", [0xA1, 0xF2], [0xA1, 0xF1], "Right blinking b1=0xF2/0xF1 relay click"),
        ("1f6_B1_F2F1_hazard", [0xB1, 0xF2], [0xB1, 0xF1], "Hazard b1=0xF2/0xF1 relay click"),
    ]
    try:
        for key, pa, pb, desc in cases:
            pa_hex = " ".join(f"{b:02X}" for b in pa)
            pb_hex = " ".join(f"{b:02X}" for b in pb)
            print(f"  [{key}] {desc} ({pa_hex} / {pb_hex})")
            frames = _hold_periodic_pair(cli, 0x1F6, pa, pb, max(1.1, dwell))
            hl = _extract_rx_highlights(frames)
            obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
            abort = False
            if not auto:
                cli.tx_raw(0x1F6, pa)
                obs = prompt_observation(f"0x1F6 {key}: {desc}")
                if obs.get("_abort"):
                    abort = True
                    obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User abort"}
            rec.record({
                "step_key": key,
                "tx_can_id": "0x1F6",
                "tx_payload_hex": f"{pa_hex} | {pb_hex}",
                "kwp_status": desc,
                "bucket": "RELAY_TEST",
                "rx_336": hl.get("rx_336", ""),
                "rx_338": hl.get("rx_338", ""),
                "rx_205": hl.get("rx_205", ""),
                "rx_1b4": hl.get("rx_1b4", ""),
                "lamp_name": obs.get("lamp_name", ""),
                "color": obs.get("color", ""),
                "location": obs.get("location", ""),
                "chime_seen": obs.get("chime_seen", ""),
                "photo_file": obs.get("photo_file", ""),
                "notes": obs.get("notes", ""),
            })
            if abort:
                return True
    finally:
        cli.tx_raw(0x1F6, [0x80, 0xF0])
        time.sleep(0.1)
    return False


def run_1d2_test(cli: KombiBenchClient, rec: SuiteRunRecorder, auto: bool, dwell: float) -> bool:
    print("\n--- [Suite 5B] 0x1D2 Gearbox PRND / M1..M6 Coding-Gate Check ---")
    cases: List[Tuple[str, List[int], str]] = [
        ("1d2_P", [0xE1, 0x4F, 0xFF, 0x0C, 0xF0, 0xFF], "Park (P)"),
        ("1d2_R", [0xD2, 0x4F, 0xFF, 0x1C, 0xF0, 0xFF], "Reverse (R)"),
        ("1d2_N", [0xB4, 0x4F, 0xFF, 0x2C, 0xF0, 0xFF], "Neutral (N)"),
        ("1d2_D", [0x78, 0x4F, 0xFF, 0x3C, 0xF0, 0xFF], "Drive (D)"),
        ("1d2_M1", [0x78, 0x5F, 0xFF, 0x4C, 0xF2, 0xFF], "Manual M1 (b4=0xF2)"),
        ("1d2_M3", [0x78, 0x7F, 0xFF, 0x5C, 0xF2, 0xFF], "Manual M3 (b4=0xF2)"),
        ("1d2_M6", [0x78, 0xAF, 0xFF, 0x6C, 0xF2, 0xFF], "Manual M6 (b4=0xF2)"),
    ]
    try:
        for key, pl, desc in cases:
            hx = " ".join(f"{b:02X}" for b in pl)
            print(f"  [{key}] {desc}: {hx}")
            frames = _hold_periodic_pair(cli, 0x1D2, pl, pl, max(0.8, dwell), period_s=0.2, re_tx_s=0.2)
            hl = _extract_rx_highlights(frames)
            obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
            abort = False
            if not auto:
                cli.tx_raw(0x1D2, pl)
                obs = prompt_observation(f"0x1D2 {desc} (confirm if shown or hidden on SW 89.45.80)")
                if obs.get("_abort"):
                    abort = True
                    obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User abort"}
            rec.record({
                "step_key": key,
                "tx_can_id": "0x1D2",
                "tx_payload_hex": hx,
                "kwp_status": desc,
                "bucket": "CODING_GATE_CHECK",
                "rx_336": hl.get("rx_336", ""),
                "rx_338": hl.get("rx_338", ""),
                "rx_205": hl.get("rx_205", ""),
                "lamp_name": obs.get("lamp_name", ""),
                "color": obs.get("color", ""),
                "location": obs.get("location", ""),
                "chime_seen": obs.get("chime_seen", ""),
                "photo_file": obs.get("photo_file", ""),
                "notes": obs.get("notes", ""),
            })
            if abort:
                return True
    finally:
        cli.tx_raw(0x1D2, [0xB4, 0x4F, 0xFF, 0x0C, 0xF0, 0xFF])
    return False


def run_2f3_test(cli: KombiBenchClient, rec: SuiteRunRecorder, auto: bool, dwell: float) -> bool:
    print("\n--- [Suite 5C] 0x2F3 Manual Shift Arrow Coding-Gate Check ---")
    cases: List[Tuple[str, List[int], str]] = [
        ("2f3_up_G3", [0x30, 0x02, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF], "Shift UP arrow -> Gear 3"),
        ("2f3_up_G5", [0x50, 0x02, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF], "Shift UP arrow -> Gear 5"),
        ("2f3_dn_G2", [0x20, 0x01, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF], "Shift DOWN arrow -> Gear 2"),
        ("2f3_off",   [0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF], "Shift arrow OFF"),
    ]
    try:
        for key, pl, desc in cases:
            hx = " ".join(f"{b:02X}" for b in pl)
            print(f"  [{key}] {desc}: {hx}")
            frames = _hold_periodic_pair(cli, 0x2F3, pl, pl, max(0.8, dwell), period_s=0.2, re_tx_s=0.2)
            hl = _extract_rx_highlights(frames)
            obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "", "notes": ""}
            abort = False
            if not auto:
                cli.tx_raw(0x2F3, pl)
                obs = prompt_observation(f"0x2F3 {desc} (confirm if SCHALT_PKT_BC arrow displays)")
                if obs.get("_abort"):
                    abort = True
                    obs = {"lamp_name": "", "color": "", "location": "", "chime_seen": "", "photo_file": "ABORT", "notes": "User abort"}
            rec.record({
                "step_key": key,
                "tx_can_id": "0x2F3",
                "tx_payload_hex": hx,
                "kwp_status": desc,
                "bucket": "CODING_GATE_CHECK",
                "rx_336": hl.get("rx_336", ""),
                "rx_338": hl.get("rx_338", ""),
                "rx_205": hl.get("rx_205", ""),
                "lamp_name": obs.get("lamp_name", ""),
                "color": obs.get("color", ""),
                "location": obs.get("location", ""),
                "chime_seen": obs.get("chime_seen", ""),
                "photo_file": obs.get("photo_file", ""),
                "notes": obs.get("notes", ""),
            })
            if abort:
                return True
    finally:
        cli.tx_raw(0x2F3, [0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
    return False


def run_passive_listener(cli: KombiBenchClient, rec: SuiteRunRecorder, duration_s: float) -> None:
    """
    Passive txmode=1 listener focused on manual Pin 16 (1k/2k/3k) and Pins 4-5 (pot) events:
    highlights every state change on 0x205, 0x338 (+ text), 0x5E0, 0x336, 0x2CA, 0x366, 0x2F8.
    """
    watch_ids = {0x205, 0x338, 0x336, 0x5E0, 0x2CA, 0x366, 0x2F8, 0x202}
    last_hex: Dict[int, str] = {}
    t_end = time.time() + max(5.0, duration_s)
    print(f"\n--- [Suite 5D] Passive Input & Chime Listener ({duration_s:.0f}s, txmode=1, Ctrl+C to stop early) ---")
    print("  Sweep Pins 4-5 (temp pot) or press Pin 16 (1k/2k/3k); only delta events print live:")

    try:
        while time.time() < t_end:
            frames, notes = cli.read_rx_window(0.25)
            for n in notes:
                print(f"  [SERIAL] {n}")
            for f in frames:
                if f.can_id not in watch_ids:
                    continue
                hx = f.raw_hex
                # Always log 0x5E0 01 03 xx bursts even when repeated; otherwise log state changes
                is_menu_burst = f.can_id == 0x5E0 and len(f.data) >= 2 and f.data[0] == 0x01 and f.data[1] == 0x03
                if last_hex.get(f.can_id) == hx and not is_menu_burst:
                    continue
                last_hex[f.can_id] = hx
                dec = decode_can_frame(f.can_id, f.data)
                print(f"  [{f.can_id_hex}] {hx:<24s} | {dec}")
                rec.record({
                    "step_key": f"rx_{f.can_id_hex}",
                    "tx_can_id": "PASSIVE",
                    "tx_payload_hex": hx,
                    "kwp_status": dec,
                    "bucket": "EVENT_DELTA",
                    "rx_336": hx if f.can_id == 0x336 else "",
                    "rx_338": hx if f.can_id == 0x338 else "",
                    "rx_338_text": dec if (f.can_id == 0x338 and "text=" in dec) else "",
                    "rx_205": hx if f.can_id == 0x205 else "",
                    "rx_5e0": hx if f.can_id == 0x5E0 else "",
                    "notes": dec,
                })
    except KeyboardInterrupt:
        print("\n[INFO] Listener stopped cleanly by user.")


def run_verify(port: str) -> int:
    with KombiBenchClient(port=port) as cli:
        v = cli.verify_bench(txmode=1, check_kwp=False)
        cli.tx_raw(0x1F6, [0x80, 0xF0])
        cli.tx_raw(0x2F3, [0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
        print(json.dumps(v, indent=2))
        return 0 if v["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Suite 5: 0x1F6 / 0x1D2 / 0x2F3 Checks & Passive Input Listener")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--test", choices=["all", "1f6", "1d2", "2f3", "listen"], default="all")
    ap.add_argument("--verify", action="store_true", help="Verify COMx + txmode=1 wake + RX")
    ap.add_argument("--auto", action="store_true", help="Non-interactive timed holds for 1f6/1d2/2f3")
    ap.add_argument("--dwell", type=float, default=1.2)
    ap.add_argument("--duration", type=float, default=90.0, help="Duration (s) for `--test listen`")
    args = ap.parse_args()

    if args.verify:
        return run_verify(args.port)

    with KombiBenchClient(port=args.port) as cli, SuiteRunRecorder(f"suite5_{args.test}") as rec:
        cli.setup_wake(txmode=1, sniff=2)
        aborted = False
        if args.test in ("all", "1f6") and not aborted:
            aborted = run_1f6_test(cli, rec, args.auto, args.dwell)
        if args.test in ("all", "1d2") and not aborted:
            aborted = run_1d2_test(cli, rec, args.auto, args.dwell)
        if args.test in ("all", "2f3") and not aborted:
            aborted = run_2f3_test(cli, rec, args.auto, args.dwell)
        if args.test == "listen":
            run_passive_listener(cli, rec, args.duration)

        print(summarize_results_table(rec.rows, title=f"Suite 5 ({args.test}) Summary"))
        print(f"Saved CSV  : {rec.csv_path}")
        print(f"Saved JSONL: {rec.jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
