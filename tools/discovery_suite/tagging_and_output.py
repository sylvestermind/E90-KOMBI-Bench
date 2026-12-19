"""
Unified CSV + JSONL output logger, interactive manual observer tagger, and summary printer.

Compatible with Projects/BMW E90 Cluster/logs/ and exports/ workflows:
  - Writes timestamped .jsonl (full structured telemetry + tags + RX snapshots)
  - Writes timestamped .csv  (flat analysis table with CAN/KWP metadata + observation tags)
  - Includes a standalone CLI tagger so you can attach or update
    lamp_name, color, location, chime_seen, photo_file, and notes after a batch!
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_TOOLS_DIR = Path(__file__).resolve().parent.parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from discovery_suite.kombi_bench_core import LOGS_DIR, mask_vin


CSV_COLUMNS = [
    "seq",
    "timestamp",
    "suite",
    "step_key",
    "tx_can_id",
    "tx_payload_hex",
    "kwp_status",
    "kwp_resp_hex",
    "bucket",
    "rx_336",
    "rx_338",
    "rx_338_text",
    "rx_205",
    "rx_1b4",
    "rx_202",
    "rx_5e0",
    "other_rx",
    "lamp_name",
    "color",
    "location",
    "chime_seen",
    "photo_file",
    "notes",
]


def prompt_observation(label: str, default_chime: str = "") -> Dict[str, Any]:
    """
    Prompt the engineer while a lamp/warning is latched ON:
      - Press Enter to log blank ('none_seen' / unobserved)
      - Type 'q' to request clean abort (safe release runs automatically)
      - Otherwise fill optional fields: lamp_name, color, location, chime_seen, photo_file, notes
    """
    print(f"\n[OBSERVE] {label}")
    raw_first = input("  lamp_name (Enter=none/skip, 'q'=quit cleanly): ").strip()
    if raw_first.lower() == "q":
        return {"_abort": True}
    if not raw_first:
        return {
            "lamp_name": "",
            "color": "",
            "location": "",
            "chime_seen": default_chime,
            "photo_file": "",
            "notes": "",
        }
    color = input("  color (e.g. dark blue/green/amber/red/white): ").strip()
    location = input("  location (e.g. top-row/upper-LCD/lower-LCD/dial): ").strip()
    chime = input(f"  chime_seen [{default_chime or 'no'}]: ").strip() or default_chime or "no"
    photo = input("  photo_file (optional): ").strip()
    notes = input("  notes (optional): ").strip()
    return {
        "lamp_name": mask_vin(raw_first),
        "color": color,
        "location": location,
        "chime_seen": chime,
        "photo_file": photo,
        "notes": mask_vin(notes),
    }


class SuiteRunRecorder:
    """Simultaneous JSONL + CSV writer matching BMW E90 Cluster logs/ conventions."""

    def __init__(self, suite_name: str, out_dir: Path = LOGS_DIR):
        self.suite_name = suite_name
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.run_id = f"{suite_name}_{ts}"
        self.csv_path = self.out_dir / f"{self.run_id}.csv"
        self.jsonl_path = self.out_dir / f"{self.run_id}.jsonl"
        self.rows: List[Dict[str, Any]] = []
        self.seq = 0

        self._f_csv = self.csv_path.open("w", newline="", encoding="utf-8")
        self._w_csv = csv.DictWriter(self._f_csv, fieldnames=CSV_COLUMNS)
        self._w_csv.writeheader()
        self._f_jsonl = self.jsonl_path.open("w", encoding="utf-8")

    def __enter__(self) -> "SuiteRunRecorder":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def record(self, row: Dict[str, Any]) -> Dict[str, Any]:
        self.seq += 1
        rec: Dict[str, Any] = {k: "" for k in CSV_COLUMNS}
        rec.update({
            "seq": self.seq,
            "timestamp": datetime.now().isoformat(timespec="milliseconds"),
            "suite": self.suite_name,
        })
        for k, v in row.items():
            if k in rec:
                rec[k] = mask_vin(str(v)) if isinstance(v, str) else v

        self._w_csv.writerow({k: rec.get(k, "") for k in CSV_COLUMNS})
        self._f_csv.flush()

        # Preserve any structured extras (e.g., raw frame lists) inside JSONL while redacting VINs
        jrec = dict(rec)
        for k, v in row.items():
            if k not in jrec:
                jrec[k] = mask_vin(v) if isinstance(v, str) else v
        self._f_jsonl.write(json.dumps(jrec, ensure_ascii=False) + "\n")
        self._f_jsonl.flush()
        self.rows.append(rec)
        return rec

    def close(self) -> None:
        if not self._f_csv.closed:
            self._f_csv.close()
        if not self._f_jsonl.closed:
            self._f_jsonl.close()


def summarize_results_table(rows: List[Dict[str, Any]], title: str = "Discovery Batch Summary") -> str:
    """Format a compact terminal table summarizing captured responses and observation tags."""
    lines = [
        "",
        "=" * 108,
        f"{title} ({len(rows)} entries)",
        "=" * 108,
        f"{'STEP':<14} {'TX_ID':<7} {'STATUS / BUCKET':<22} {'0x338 / 0x205':<28} {'TAG (LAMP / COLOR / LOC)'}",
        "-" * 108,
    ]
    for r in rows:
        st = str(r.get("bucket") or r.get("kwp_status") or "-")[:21]
        sig_rx = (str(r.get("rx_338_text") or r.get("rx_338") or "") + (" " + str(r.get("rx_205") or "") if r.get("rx_205") else "")).strip()[:27]
        tag_parts = [str(r.get("lamp_name") or ""), str(r.get("color") or ""), str(r.get("location") or "")]
        tag_str = " / ".join(p for p in tag_parts if p) or "-"
        if r.get("photo_file"):
            tag_str += f" [{r['photo_file']}]"
        lines.append(
            f"{str(r.get('step_key','')):<14} {str(r.get('tx_can_id','')):<7} {st:<22} {sig_rx:<28} {tag_str}"
        )
    lines.append("=" * 108)
    return "\n".join(lines)


def update_csv_and_jsonl_tag(
    csv_path: Path,
    step_key: str,
    lamp_name: Optional[str] = None,
    color: Optional[str] = None,
    location: Optional[str] = None,
    chime_seen: Optional[str] = None,
    photo_file: Optional[str] = None,
    notes: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Update observation tag columns for matching `step_key` in CSV and paired JSONL."""
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    matched = 0
    for r in rows:
        if r.get("step_key") == step_key:
            matched += 1
            if lamp_name is not None:
                r["lamp_name"] = mask_vin(lamp_name)
            if color is not None:
                r["color"] = color
            if location is not None:
                r["location"] = location
            if chime_seen is not None:
                r["chime_seen"] = chime_seen
            if photo_file is not None:
                r["photo_file"] = photo_file
            if notes is not None:
                r["notes"] = mask_vin(notes)
    if matched == 0:
        raise KeyError(f"step_key={step_key!r} not found in {csv_path}")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_COLUMNS})

    jsonl_path = csv_path.with_suffix(".jsonl")
    if jsonl_path.exists():
        jrows = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for jr in jrows:
            if jr.get("step_key") == step_key:
                if lamp_name is not None:
                    jr["lamp_name"] = mask_vin(lamp_name)
                if color is not None:
                    jr["color"] = color
                if location is not None:
                    jr["location"] = location
                if chime_seen is not None:
                    jr["chime_seen"] = chime_seen
                if photo_file is not None:
                    jr["photo_file"] = photo_file
                if notes is not None:
                    jr["notes"] = mask_vin(notes)
        jsonl_path.write_text("\n".join(json.dumps(jr, ensure_ascii=False) for jr in jrows) + "\n", encoding="utf-8")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="BMW E90 KOMBI Discovery Tagging & Summary Helper")
    ap.add_argument("--csv", required=True, type=Path, help="Path to discovery CSV generated by Suite 1..5")
    ap.add_argument("--step", type=str, help="step_key to tag (e.g. mask_0x01, cc_34, tgt_0x29_b01)")
    ap.add_argument("--lamp-name", type=str, default=None)
    ap.add_argument("--color", type=str, default=None)
    ap.add_argument("--location", type=str, default=None)
    ap.add_argument("--chime-seen", type=str, default=None)
    ap.add_argument("--photo-file", type=str, default=None)
    ap.add_argument("--notes", type=str, default=None)
    ap.add_argument("--summary-only", action="store_true", help="Print formatted summary table without editing")
    args = ap.parse_args()

    if args.summary_only or not args.step:
        with args.csv.open("r", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        print(summarize_results_table(rows, title=args.csv.name))
        return

    rows = update_csv_and_jsonl_tag(
        csv_path=args.csv,
        step_key=args.step,
        lamp_name=args.lamp_name,
        color=args.color,
        location=args.location,
        chime_seen=args.chime_seen,
        photo_file=args.photo_file,
        notes=args.notes,
    )
    print(f"[OK] Tagged step_key={args.step!r} in {args.csv}")
    print(summarize_results_table(rows, title=args.csv.name))


if __name__ == "__main__":
    main()
