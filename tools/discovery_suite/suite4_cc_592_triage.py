"""
Suite 4 — Smart Batched Check-Control (0x592) Scanner & Auto-Triage
===================================================================
Scans unverified CC-IDs in configurable batches (25-50 IDs, skipping the 10 already
bench-verified IDs unless --include-verified), captures 0x336, 0x338 (+ ISO-8859-1 text),
and 0x205 chimes, always sends 0x592 OFF (b3=0x30) after every test, and buckets each ID:
  - HIGH_INTEREST : 0x338 popup/text/state change OR 0x205 chime trigger
  - ACK_ONLY      : Echoed in 0x336/0x338 roll with no new text or chime
  - NO_RESPONSE   : Ignored by cluster

Includes:
  - Interactive `--review-high` mode that ONLY pauses for HIGH_INTEREST IDs while keeping
    0x592 refreshed so you can photograph & tag each one.
  - Key preset checks (`--preset`): check_engine, coolant, oil, battery, brake, gearbox,
    doors_boot, fuel, all_care, plus `--only-unverified-acked` (~203 tier1 hits).

Usage:
  python tools/discovery_suite/suite4_cc_592_triage.py --port COMx --verify
  python tools/discovery_suite/suite4_cc_592_triage.py --port COMx --preset all_care --review-high
  python tools/discovery_suite/suite4_cc_592_triage.py --port COMx --only-unverified-acked --batch-size 30 --review-high
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SUITE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SUITE_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from discovery_suite.kombi_bench_core import (
    KNOWN_CC_NAMES,
    LOGS_DIR,
    VERIFIED_BASELINE_CC_IDS,
    KombiBenchClient,
    RxFrame,
    decode_can_frame,
)
from discovery_suite.tagging_and_output import SuiteRunRecorder, prompt_observation, summarize_results_table


CARE_PRESETS: Dict[str, List[int]] = {
    "check_engine": [31, 34],
    "coolant": [39, 166, 257],
    "oil": [28, 212],
    "battery": [161, 213],
    "brake": [308, 353],
    "gearbox": [104, 105, 288, 349],
    "doors_boot": [19, 715, 716],
    "fuel": [275],
}
CARE_PRESETS["all_care"] = [
    cc for key in ("check_engine", "coolant", "oil", "battery", "brake", "gearbox", "doors_boot", "fuel")
    for cc in CARE_PRESETS[key]
]


def load_tier1_unverified_acked() -> List[int]:
    files = sorted(LOGS_DIR.glob("tier1_reverse_eng_cc_*.json"))
    if not files:
        raise FileNotFoundError(f"No tier1_reverse_eng_cc_*.json found in {LOGS_DIR}")
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    acked = sorted(int(k) for k in data.get("cc", {}).get("acknowledged", {}).keys())
    return [c for c in acked if c not in VERIFIED_BASELINE_CC_IDS]


def build_cc_list(args: argparse.Namespace) -> List[int]:
    if args.preset:
        ids = list(CARE_PRESETS[args.preset])
    elif args.ids:
        ids = [int(x.strip()) for x in args.ids.split(",") if x.strip()]
    elif args.only_unverified_acked:
        ids = load_tier1_unverified_acked()
    else:
        ids = list(range(args.start, args.end + 1))

    if not args.include_verified and not args.preset and not args.ids:
        ids = [c for c in ids if c not in VERIFIED_BASELINE_CC_IDS]
    return ids


def parse_338_text_chunk(data: List[int]) -> str:
    """Extract ISO-8859-1 ASCII snippet from 0x338 bytes 5..7 when frame tag != 0x00."""
    if len(data) < 8 or data[4] == 0x00:
        return ""
    if (data[4] & 0xF0) in (0x10, 0x20, 0x30):
        return bytes(b for b in data[5:8] if b != 0xFE).decode("latin1", errors="replace")
    return ""


def probe_single_cc(
    cli: KombiBenchClient,
    cc_id: int,
    on_window_s: float = 0.35,
    baseline_205_b0: Optional[int] = None,
) -> Dict[str, str]:
    """Turn 0x592 CC-ID ON, capture RX on 0x336/0x338/0x205, then ALWAYS turn 0x592 OFF."""
    rx_336_hit = ""
    rx_338_hit = ""
    rx_338_states: Set[int] = set()
    rx_338_text_chunks: List[Tuple[int, str]] = []
    rx_205_vals: List[int] = []
    other_frames: List[str] = []

    try:
        cli.drain()
        cli.send_592_cc(cc_id, on=True)
        # Re-pulse once mid-window for reliable cluster latch before capture completes
        t_mid = on_window_s * 0.45
        f1, _ = cli.read_rx_window(t_mid, filter_ids=[0x336, 0x338, 0x205, 0x1B4])
        cli.send_592_cc(cc_id, on=True)
        f2, _ = cli.read_rx_window(on_window_s - t_mid, filter_ids=[0x336, 0x338, 0x205, 0x1B4])
        frames: List[RxFrame] = f1 + f2
    finally:
        cli.send_592_cc(cc_id, on=False)
        time.sleep(0.08)

    for f in frames:
        if f.can_id == 0x336 and len(f.data) >= 5:
            slots = [f.data[i] | (f.data[i + 1] << 8) for i in (1, 3, 5) if i + 1 < len(f.data)]
            if cc_id in slots:
                rx_336_hit = f"{f.raw_hex} ({decode_can_frame(0x336, f.data)})"
        elif f.can_id == 0x338 and len(f.data) >= 4:
            ack_cc = f.data[0] | (f.data[1] << 8)
            if ack_cc == cc_id:
                rx_338_hit = f.raw_hex
                rx_338_states.add(f.data[2])
                chunk = parse_338_text_chunk(f.data)
                if chunk:
                    rx_338_text_chunks.append((f.data[4], chunk))
        elif f.can_id == 0x205 and len(f.data) >= 1:
            rx_205_vals.append(f.data[0])
        elif f.can_id == 0x1B4:
            pass
        else:
            other_frames.append(f"{f.can_id_hex}:{f.raw_hex}")

    # Assemble unique ordered text chunks if present
    seen_idx = {}
    for idx_b, ch in rx_338_text_chunks:
        seen_idx[idx_b] = ch
    joined_text = "".join(seen_idx[k] for k in sorted(seen_idx))

    chime_triggered = any(v == 0xF1 for v in rx_205_vals) or (
        baseline_205_b0 is not None and any(v in (0xF1, 0xF3, 0xF4) and v != baseline_205_b0 for v in rx_205_vals)
    )
    popup_or_text = bool(joined_text) or any(s in (0x04, 0x10, 0x12, 0x24) for s in rx_338_states)

    if chime_triggered or popup_or_text:
        bucket = "HIGH_INTEREST"
    elif rx_336_hit or rx_338_hit:
        bucket = "ACK_ONLY"
    else:
        bucket = "NO_RESPONSE"

    return {
        "bucket": bucket,
        "rx_336": rx_336_hit,
        "rx_338": rx_338_hit,
        "rx_338_text": joined_text,
        "rx_205": ",".join(f"0x{v:02X}" for v in dict.fromkeys(rx_205_vals)),
        "chime_triggered": "yes" if chime_triggered else "no",
        "other_rx": "; ".join(other_frames[:4]),
    }


def hold_cc_for_review(cli: KombiBenchClient, cc_id: int, default_chime: str) -> Dict[str, object]:
    """Keep 0x592 CC-ID latched while user inspects/photographs cluster, then send OFF."""
    cli.send_592_cc(cc_id, on=True)
    time.sleep(0.25)
    cli.send_592_cc(cc_id, on=True)
    known = KNOWN_CC_NAMES.get(cc_id, "UNLISTED")
    try:
        obs = prompt_observation(f"HIGH_INTEREST CC-ID {cc_id} ({known}) is LATCHED ON")
    finally:
        cli.send_592_cc(cc_id, on=False)
        time.sleep(0.10)
    if not obs.get("chime_seen"):
        obs["chime_seen"] = default_chime
    return obs


def run_verify(port: str, wake_only: bool) -> int:
    with KombiBenchClient(port=port) as cli:
        v = cli.verify_bench(txmode=1 if wake_only else 2, check_kwp=False)
        # Safe smoke test on ACKed warning CC-ID 31 (Check Engine Emissions) ON -> OFF
        res = probe_single_cc(cli, 31, on_window_s=0.45)
        v["smoke_test_cc_31"] = res
        print(json.dumps(v, indent=2))
        return 0 if (v["ok"] and res["bucket"] != "NO_RESPONSE") else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Suite 4: Smart Batched 0x592 Check-Control Scanner & Triage")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--verify", action="store_true", help="Verify COMx + run safe single CC-ID 34 ON->OFF test")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=370)
    ap.add_argument("--batch-size", type=int, default=25, help="IDs per batch (recommended 25-50)")
    ap.add_argument("--batch-index", type=int, default=0, help="Run only specific 1-based batch (0 = all batches)")
    ap.add_argument("--ids", type=str, help="Comma-separated CC-IDs (e.g. 31,34,212)")
    ap.add_argument("--preset", choices=sorted(CARE_PRESETS.keys()), help="Quick preset of key named warnings")
    ap.add_argument("--only-unverified-acked", action="store_true", help="Load ~203 ACKed IDs from tier1_reverse_eng_cc_*.json minus the 10 verified")
    ap.add_argument("--include-verified", action="store_true", help="Do not skip the 10 already bench-verified IDs")
    ap.add_argument("--wake-only", action="store_true", help="Use txmode=1 (0x130 only) instead of txmode=2 quiet suppress=1")
    ap.add_argument("--review-high", action="store_true", help="Pause only on HIGH_INTEREST hits for live viewing/tagging")
    ap.add_argument("--on-window", type=float, default=0.35, help="Capture window per ID in seconds")
    args = ap.parse_args()

    if args.verify:
        return run_verify(args.port, args.wake_only)

    cc_ids = build_cc_list(args)
    bsz = max(1, min(100, args.batch_size))
    batches = [cc_ids[i : i + bsz] for i in range(0, len(cc_ids), bsz)]
    if args.batch_index > 0:
        if args.batch_index > len(batches):
            print(f"[ERR] batch-index {args.batch_index} > total batches {len(batches)}")
            return 1
        batches = [batches[args.batch_index - 1]]

    print(f"[SUITE 4] Total IDs={len(cc_ids)} across {len(batches)} batch(es) (batch_size={bsz})")

    with KombiBenchClient(port=args.port) as cli, SuiteRunRecorder("suite4_cc_592_triage") as rec:
        txmode = 1 if args.wake_only else 2
        cli.setup_wake(txmode=txmode, sniff=2, suppress=1 if txmode == 2 else None)
        if txmode == 2:
            cli.send_cli("alloff", wait_s=0.15)
        base_205_frames, _ = cli.read_rx_window(0.6, filter_ids=[0x205])
        base_205_b0 = base_205_frames[-1].data[0] if base_205_frames else None
        print(f"Baseline 0x205={f'0x{base_205_b0:02X}' if base_205_b0 is not None else 'quiet'}")

        abort_all = False
        for b_num, batch in enumerate(batches, 1):
            if abort_all:
                break
            print(f"\n--- Batch {b_num}/{len(batches)}: {batch[0]}..{batch[-1]} ({len(batch)} IDs) ---")
            high_hits: List[Tuple[int, Dict[str, str]]] = []
            counts = {"HIGH_INTEREST": 0, "ACK_ONLY": 0, "NO_RESPONSE": 0}

            for cc in batch:
                res = probe_single_cc(cli, cc, on_window_s=args.on_window, baseline_205_b0=base_205_b0)
                counts[res["bucket"]] += 1
                known = KNOWN_CC_NAMES.get(cc, "")
                tag = f"[{res['bucket']}] CC {cc} {known}".strip()
                if res["bucket"] == "HIGH_INTEREST":
                    print(f"  * {tag} | 338={res['rx_338']} text={res['rx_338_text']!r} 205={res['rx_205']}")
                    high_hits.append((cc, res))
                else:
                    if res["bucket"] == "ACK_ONLY":
                        print(f"  - {tag}")
                    rec.record({
                        "step_key": f"cc_{cc}",
                        "tx_can_id": "0x592",
                        "tx_payload_hex": f"40 {cc&0xFF:02X} {(cc>>8)&0xFF:02X} 31->30 FF FF FF FF",
                        "kwp_status": known or "-",
                        "bucket": res["bucket"],
                        "rx_336": res["rx_336"],
                        "rx_338": res["rx_338"],
                        "rx_338_text": res["rx_338_text"],
                        "rx_205": res["rx_205"],
                        "other_rx": res["other_rx"],
                        "lamp_name": known,
                        "chime_seen": res["chime_triggered"],
                    })

            print(f"Batch {b_num} triage: HIGH={counts['HIGH_INTEREST']} ACK_ONLY={counts['ACK_ONLY']} NO_RESP={counts['NO_RESPONSE']}")

            for cc, res in high_hits:
                known = KNOWN_CC_NAMES.get(cc, "")
                obs: Dict[str, object] = {"lamp_name": known, "color": "", "location": "", "chime_seen": res["chime_triggered"], "photo_file": "", "notes": ""}
                if args.review_high and not abort_all:
                    obs = hold_cc_for_review(cli, cc, res["chime_triggered"])
                    if obs.get("_abort"):
                        abort_all = True
                        obs = {"lamp_name": known, "color": "", "location": "", "chime_seen": res["chime_triggered"], "photo_file": "ABORT", "notes": "User requested clean stop"}
                rec.record({
                    "step_key": f"cc_{cc}",
                    "tx_can_id": "0x592",
                    "tx_payload_hex": f"40 {cc&0xFF:02X} {(cc>>8)&0xFF:02X} 31->30 FF FF FF FF",
                    "kwp_status": known or "-",
                    "bucket": "HIGH_INTEREST",
                    "rx_336": res["rx_336"],
                    "rx_338": res["rx_338"],
                    "rx_338_text": res["rx_338_text"],
                    "rx_205": res["rx_205"],
                    "other_rx": res["other_rx"],
                    "lamp_name": obs.get("lamp_name", "") or known,
                    "color": obs.get("color", ""),
                    "location": obs.get("location", ""),
                    "chime_seen": obs.get("chime_seen", res["chime_triggered"]),
                    "photo_file": obs.get("photo_file", ""),
                    "notes": obs.get("notes", ""),
                })

            if not abort_all and b_num < len(batches) and args.review_high:
                cont = input(f"\nProceed to Batch {b_num + 1}/{len(batches)}? [Y/n]: ").strip().lower()
                if cont.startswith("n"):
                    break

        hi_and_ack = [r for r in rec.rows if r.get("bucket") != "NO_RESPONSE"]
        print(summarize_results_table(hi_and_ack or rec.rows, title="Suite 4 — 0x592 Check-Control Auto-Triage (Responded IDs)"))
        print(f"Saved CSV  : {rec.csv_path}")
        print(f"Saved JSONL: {rec.jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
