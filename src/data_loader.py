"""
External Workspace, SQLite Database, CSV/JSON Log, and Profile Loader.

Reads all live records from external disk files (NEVER hardcoded):
- config/app_config.json
- profiles/*.json
- knowledge_base/bmw_e90_kombi.db
- exports/*.csv
- logs/suite*.csv & logs/e90_*_frames.csv
Redacts donor VINs from displayed/exported records.
"""

from __future__ import annotations

import csv
import glob
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


_VIN_FULL_RE = re.compile(r"\bW[A-Z]{2}[A-HJ-NPR-Z0-9]{14}\b", re.IGNORECASE)
_VIN_TAIL_RE = re.compile(r"(?<=Short VIN )([A-Z0-9]{7})\b", re.IGNORECASE)


def redact_vin(text: Any) -> str:
    if text is None:
        return ""
    s = str(text)
    s = _VIN_FULL_RE.sub("[REDACTED_VIN]", s)
    s = _VIN_TAIL_RE.sub("[REDACTED_VIN]", s)
    return s


def resolve_studio_root(explicit_root: Optional[str] = None) -> Path:
    if explicit_root:
        p = Path(explicit_root).resolve()
        if (p / "config" / "app_config.json").exists() or (p / "profiles").exists():
            return p
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "app" and (exe_dir.parent / "config").exists():
            return exe_dir.parent
        if (exe_dir / "config").exists():
            return exe_dir
    here = Path(__file__).resolve()
    # src/data_loader.py -> BMW_KOMBI_Studio
    if (here.parent.parent / "config").exists() or (here.parent.parent / "profiles").exists():
        return here.parent.parent
    return Path.cwd()


@dataclass
class StudioPaths:
    studio_root: Path
    workspace_root: Path
    config_file: Path
    db_path: Path
    exports_dir: Path
    logs_dir: Path
    profiles_dir: Path


@dataclass
class StudioDataset:
    config: Dict[str, Any] = field(default_factory=dict)
    profiles: List[Dict[str, Any]] = field(default_factory=list)
    active_profile: Dict[str, Any] = field(default_factory=dict)
    can_ids: List[Dict[str, Any]] = field(default_factory=list)
    can_map: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    check_control_rows: List[Dict[str, Any]] = field(default_factory=list)
    cc_map: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    kwp_commands: List[Dict[str, Any]] = field(default_factory=list)
    kwp_ident: List[Dict[str, Any]] = field(default_factory=list)
    kwp_local_data: List[Dict[str, Any]] = field(default_factory=list)
    kwp_common_data: List[Dict[str, Any]] = field(default_factory=list)
    kombi_dtcs: List[Dict[str, Any]] = field(default_factory=list)
    wiring_pinout: List[Dict[str, Any]] = field(default_factory=list)
    electrical_baseline: List[Dict[str, Any]] = field(default_factory=list)
    bench_verifications: List[Dict[str, Any]] = field(default_factory=list)
    sessions: List[Dict[str, Any]] = field(default_factory=list)
    suite_logs: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    csv_files_found: List[str] = field(default_factory=list)
    load_errors: List[str] = field(default_factory=list)


def resolve_paths(studio_root: Path, workspace_override: Optional[str] = None) -> StudioPaths:
    cfg_path = studio_root / "config" / "app_config.json"
    cfg: Dict[str, Any] = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

    if workspace_override:
        ws = Path(workspace_override).resolve()
    else:
        rel_ws = cfg.get("workspace_root", "..")
        ws = (studio_root / rel_ws).resolve()
        if not (ws / "knowledge_base").exists() and not (ws / "database").exists():
            if (studio_root / "database" / "bmw_e90_kombi.db").exists():
                ws = studio_root.resolve()
            elif (studio_root.parent / "knowledge_base").exists():
                ws = studio_root.parent.resolve()

    db_path = (ws / cfg.get("database_relpath", "knowledge_base/bmw_e90_kombi.db")).resolve()
    if not db_path.exists():
        for cand in ("database/bmw_e90_kombi.db", "knowledge_base/bmw_e90_kombi.db"):
            if (ws / cand).exists():
                db_path = (ws / cand).resolve()
                break
    exports_dir = (ws / cfg.get("exports_relpath", "exports")).resolve()
    if not exports_dir.exists():
        for cand in ("reference_tables", "exports"):
            if (ws / cand).exists():
                exports_dir = (ws / cand).resolve()
                break
    logs_dir = (ws / cfg.get("logs_relpath", "logs")).resolve()
    profiles_dir = (studio_root / "profiles").resolve()
    return StudioPaths(
        studio_root=studio_root,
        workspace_root=ws,
        config_file=cfg_path,
        db_path=db_path,
        exports_dir=exports_dir,
        logs_dir=logs_dir,
        profiles_dir=profiles_dir,
    )


def _fetch_table(con: sqlite3.Connection, sql: str) -> List[Dict[str, Any]]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    out: List[Dict[str, Any]] = []
    for row in cur.fetchall():
        rec = {}
        for c, v in zip(cols, row):
            rec[c] = redact_vin(v) if isinstance(v, str) else v
        out.append(rec)
    return out


def _read_csv_rows(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        return [{k: redact_vin(v) for k, v in r.items()} for r in csv.DictReader(f)]


def load_studio_dataset(paths: StudioPaths) -> StudioDataset:
    ds = StudioDataset()

    if paths.config_file.exists():
        try:
            ds.config = json.loads(paths.config_file.read_text(encoding="utf-8"))
        except Exception as exc:
            ds.load_errors.append(f"config read error: {exc}")

    # Load external cluster profiles
    if paths.profiles_dir.exists():
        for pf in sorted(paths.profiles_dir.glob("*.json")):
            try:
                p = json.loads(pf.read_text(encoding="utf-8"))
                p["_file"] = str(pf)
                ds.profiles.append(p)
            except Exception as exc:
                ds.load_errors.append(f"profile {pf.name}: {exc}")
    if ds.profiles:
        ds.active_profile = ds.profiles[0]

    # Load SQLite knowledge base
    if paths.db_path.exists():
        try:
            con = sqlite3.connect(str(paths.db_path))
            ds.can_ids = _fetch_table(con, "SELECT * FROM can_ids ORDER BY can_id_int")
            cc_db = _fetch_table(con, "SELECT * FROM check_control_ids ORDER BY cc_id")
            ds.kwp_commands = _fetch_table(con, "SELECT * FROM kwp2000_commands ORDER BY id")
            ds.kwp_ident = _fetch_table(con, "SELECT * FROM kwp2000_ecu_ident ORDER BY did_hex")
            ds.kwp_local_data = _fetch_table(con, "SELECT * FROM kwp2000_local_data ORDER BY lid_hex")
            ds.kwp_common_data = _fetch_table(con, "SELECT * FROM kwp2000_common_data ORDER BY did_hex")
            ds.kombi_dtcs = _fetch_table(con, "SELECT * FROM kombi_dtcs ORDER BY dtc_hex")
            ds.wiring_pinout = _fetch_table(con, "SELECT * FROM wiring_pinout ORDER BY id")
            ds.electrical_baseline = _fetch_table(con, "SELECT * FROM electrical_baseline")
            ds.bench_verifications = _fetch_table(con, "SELECT * FROM bench_verifications ORDER BY id DESC")
            ds.sessions = _fetch_table(con, "SELECT * FROM sessions ORDER BY session_id DESC")
            con.close()
        except Exception as exc:
            ds.load_errors.append(f"sqlite read error: {exc}")
            cc_db = []
    else:
        ds.load_errors.append(f"DB not found: {paths.db_path}")
        cc_db = []

    # Fallback / supplement from exports CSVs if DB missing or extra fields
    master_csv = paths.exports_dir / "E90_KOMBI_CAN_Master_Reference.csv"
    if master_csv.exists():
        ds.csv_files_found.append(str(master_csv))
        if not ds.can_ids:
            for r in _read_csv_rows(master_csv):
                try:
                    cid = int(r["can_id_hex"], 16)
                except Exception:
                    cid = 0
                r["can_id_int"] = cid
                ds.can_ids.append(r)

    cc_csv = paths.exports_dir / "E90_KOMBI_CheckControl_and_KWP2000.csv"
    if cc_csv.exists():
        ds.csv_files_found.append(str(cc_csv))

    for row in ds.can_ids:
        try:
            cid = int(row["can_id_int"]) if row.get("can_id_int") is not None else int(str(row["can_id_hex"]), 16)
            ds.can_map[cid] = row
        except Exception:
            pass

    # Merge Check-Control DB + Suite 4 CSV triage files
    cc_dict: Dict[int, Dict[str, Any]] = {}
    for row in cc_db:
        cid = int(row["cc_id"])
        cc_dict[cid] = {
            "cc_id": cid,
            "cli_alias": row.get("cli_alias") or "-",
            "description": row.get("description") or f"CC-ID {cid}",
            "severity": row.get("severity") or "AMBER",
            "verified_status": row.get("verified_status") or "CATALOG",
            "triage_bucket": "-",
            "rx_205": "",
            "rx_338": "",
            "source_tag": "DB",
        }

    # Discover all suite CSV logs
    if paths.logs_dir.exists():
        for suite_name in ("suite1", "suite2", "suite3", "suite4", "suite5"):
            matches = sorted(paths.logs_dir.glob(f"{suite_name}_*.csv"))
            if matches:
                ds.suite_logs[suite_name] = []
                for m in matches:
                    ds.csv_files_found.append(str(m))
                    rows = _read_csv_rows(m)
                    ds.suite_logs[suite_name].extend(rows)
                    if suite_name == "suite4":
                        for r in rows:
                            sk = str(r.get("step_key", ""))
                            if not sk.startswith("cc_"):
                                continue
                            try:
                                cid = int(sk.split("_", 1)[1])
                            except Exception:
                                continue
                            entry = cc_dict.setdefault(cid, {
                                "cc_id": cid,
                                "cli_alias": "-",
                                "description": r.get("lamp_name") or f"Unmapped ACKed CC-ID {cid}",
                                "severity": "AMBER",
                                "verified_status": "SUITE4_ACKED",
                                "triage_bucket": r.get("bucket", "-"),
                                "rx_205": "",
                                "rx_338": "",
                                "source_tag": "Suite4 CSV",
                            })
                            bkt = r.get("bucket", "")
                            if bkt and (entry["triage_bucket"] != "HIGH_INTEREST"):
                                entry["triage_bucket"] = bkt
                            if r.get("rx_205"):
                                entry["rx_205"] = r["rx_205"]
                                if "F3" in r["rx_205"] or "F1" in r["rx_205"]:
                                    entry["triage_bucket"] = "HIGH_INTEREST"
                            if r.get("rx_338") and not entry["rx_338"]:
                                entry["rx_338"] = r["rx_338"]
                            if r.get("lamp_name") and entry["description"].startswith("Unmapped"):
                                entry["description"] = r["lamp_name"]

    ds.cc_map = cc_dict
    ds.check_control_rows = [cc_dict[k] for k in sorted(cc_dict.keys())]
    return ds


def load_session_frames(db_path: Path, session_id: str, limit: int = 2000) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    con = sqlite3.connect(str(db_path))
    cur = con.execute(
        "SELECT seq, host_ts, bus_ms, can_id_hex, signal_name, dlc, raw_hex, decoded_text "
        "FROM can_frames_raw WHERE session_id = ? ORDER BY id LIMIT ?",
        (str(session_id), int(limit)),
    )
    cols = [d[0] for d in cur.description]
    rows = [
        {c: (redact_vin(v) if isinstance(v, str) else v) for c, v in zip(cols, r)}
        for r in cur.fetchall()
    ]
    con.close()
    return rows


def list_log_csv_files(logs_dir: Path) -> List[Path]:
    if not logs_dir.exists():
        return []
    return sorted(logs_dir.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)


def save_app_config(cfg_path: Path, cfg: Dict[str, Any]) -> None:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
