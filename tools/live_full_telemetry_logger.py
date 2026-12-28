#!/usr/bin/env python3
"""
Synchronized 4-Stream Live Diagnostic & Telemetry Logger for BMW E90 KOMBI + BeamNG + SimHub.

Simultaneously captures & timestamps (at millisecond resolution):
  1. BeamNG Game Controls & `electrics.values` + door/hood/trunk couplers via MCP HTTP (`:29292/mcp`)
  2. BeamNG OutGauge UDP packets (`127.0.0.1:4444`)
  3. SimHub Live Telemetry HTTP API (`http://127.0.0.1:8888/api/GetGameData`)
  4. Physical BMW E90 KOMBI via Arduino Uno + KS0411 (`COMx` @ 115200 baud):
     - Full `sniff 2` K-CAN RX frames (`0x1B4`, `0x205`, `0x2CA`, `0x2F8`, `0x330`, `0x336`, `0x338`, `0x5E0`, `0x660`, etc.)
     - Every compact `$S;` / `$T;` serial TX frame sent to Arduino
     - Periodic `[STATUS]` and `[CAN ERR]` (`EFLG`, `TEC`, `REC`, `RX_OVR`)

Also detects abnormalities (SimHub drops, CAN errors, timeouts, serial parse errors, speed echo `0x1B4` lag,
signal mismatches between BeamNG / OutGauge / SimHub / Cluster) and generates on clean stop:
  - SQLite database (`session.db`)
  - CSV tables (`can_frames.csv`, `button_events.csv`, `simhub_telemetry.csv`, `outgauge_telemetry.csv`, `tx_frames.csv`, `anomalies.csv`, `can_id_summary.csv`)
  - Markdown report (`REPORT.md`)
  - PDF report (`REPORT.pdf`)

Usage:
  python tools/live_full_telemetry_logger.py --port COMx --stop-file logs/live_session/STOP.flag
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import queue
import re
import socket
import sqlite3
import struct
import sys
import threading
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import serial
from PIL import Image, ImageGrab
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_ROOT = Path(__file__).resolve().parent.parent
_STUDIO_SRC = _ROOT / "src"
sys.path.insert(0, str(_STUDIO_SRC))

from can_worker import decode_e90_rx_frame
from game_telemetry import GameTelemetryState, _OUTGAUGE_FMT92, _OUTGAUGE_FMT96, _OUTGAUGE_SZ92, _OUTGAUGE_SZ96, _scale_rpm, _build_cc_set

RX_RE = re.compile(r"^(?:\[RX\]\s+\d+\s+|RX\s+)0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$")
ERR_RE = re.compile(r"\[CAN ERR\]\s+EFLG=0x([0-9A-Fa-f]+)\s+TEC=(\d+)\s+REC=(\d+)(.*)")

WATCH_ELECTRICS_KEYS = (
    "ignitionLevel", "ignition", "engineRunning", "rpm", "maxrpm", "wheelspeed", "airspeed",
    "fuel", "fuelVolume", "fuelCapacity", "watertemp", "oiltemp", "throttle", "brake", "clutch",
    "parkingbrake", "parkingbrake_input", "parkingbrakelight", "brakelights",
    "lights_state", "lights", "lowbeam", "lowhighbeam", "highbeam", "fog", "foglight_filament",
    "signal_left_input", "signal_right_input", "signal_L", "signal_R", "hazard_enabled", "hazard",
    "abs", "absActive", "isABSBrakeActive", "hasABS",
    "hasESC", "esc", "escActive", "tcs", "tcsActive", "isTCBrakeActive", "isYCBrakeActive",
    "cruiseControlActive", "cruiseControlTarget", "checkengine", "checkengineCustom",
    "oil", "lowoil", "lowfuel", "coolant",
    "door_FL_coupler_notAttached", "door_FR_coupler_notAttached",
    "door_RL_coupler_notAttached", "door_RR_coupler_notAttached",
    "doorFLCoupler_notAttached", "doorFRCoupler_notAttached",
    "hoodLatchCoupler_notAttached", "hoodCatchCoupler_notAttached",
    "trunkCoupler_notAttached", "tailgateCoupler_notAttached", "doorsOpen",
    "gearIndex", "gear", "gearModeIndex", "disp_Pa", "disp_Ra", "disp_Na", "disp_Da",
)


def load_can_map() -> Dict[int, Dict[str, Any]]:
    can_map: Dict[int, Dict[str, Any]] = {}
    db = _ROOT / "database" / "bmw_e90_kombi.db"
    if db.exists():
        con = sqlite3.connect(str(db))
        con.row_factory = sqlite3.Row
        try:
            for r in con.execute("SELECT * FROM can_ids"):
                try:
                    cid = int(str(r["can_id_hex"]), 16)
                    can_map[cid] = dict(r)
                except Exception:
                    pass
        except Exception:
            pass
        con.close()
    return can_map


def mcp_read_vehicle(mcp_url: str) -> Optional[Dict[str, Any]]:
    lua = """
local ev = electrics and electrics.values
if not ev then return "{}" end
local out = {
  veh = (v and v.data and v.data.information and v.data.information.name) or "",
  model = (v and v.config and v.config.model) or "",
  seated = playerInfo and playerInfo.firstPlayerSeated or false,
  ev = {},
  ev_battery = false,
  fuel_ratio = ev.fuel,
  wheel_defl = {0,0,0,0},
  damage_total = (beamstate and beamstate.damage) or 0,
  dmg = {}
}
if damageTracker and damageTracker.getDamage then
  local dkeys = {"engineDisabled","engineLockedUp","oilpanLeak","radiatorLeak","coolantHot","engineReducedTorque","impactDamage","headGasketDamaged","pistonRingsDamaged","rodBearingsDamaged"}
  for _, dk in ipairs(dkeys) do
    local okd, dv = pcall(damageTracker.getDamage, "engine", dk)
    if okd and dv then out.dmg[dk] = dv end
  end
end
local keys = {
  "ignitionLevel","ignition","engineRunning","rpm","maxrpm","wheelspeed","airspeed",
  "fuel","fuelVolume","fuelCapacity","watertemp","oiltemp","throttle","brake","clutch",
  "parkingbrake","parkingbrake_input","parkingbrakelight","brakelights",
  "lights_state","lights","lowbeam","lowhighbeam","highbeam","fog","foglight_filament",
  "signal_left_input","signal_right_input","signal_L","signal_R","hazard_enabled","hazard",
  "abs","absActive","isABSBrakeActive","hasABS",
  "hasESC","esc","escActive","tcs","tcsActive","isTCBrakeActive","isYCBrakeActive",
  "cruiseControlActive","cruiseControlTarget","checkengine","checkengineCustom",
  "oil","lowoil","lowfuel","coolant",
  "door_FL_coupler_notAttached","door_FR_coupler_notAttached",
  "door_RL_coupler_notAttached","door_RR_coupler_notAttached",
  "doorFLCoupler_notAttached","doorFRCoupler_notAttached",
  "hoodLatchCoupler_notAttached","hoodCatchCoupler_notAttached",
  "trunkCoupler_notAttached","tailgateCoupler_notAttached","doorsOpen",
  "gearIndex","gear","gearModeIndex","disp_Pa","disp_Ra","disp_Na","disp_Da"
}
for _, k in ipairs(keys) do
  if ev[k] ~= nil then out.ev[k] = ev[k] end
end
if energyStorage and energyStorage.getStorages then
  local ok, stg = pcall(energyStorage.getStorages)
  if ok and stg then
    local cap, rem = 0, 0
    for _, s in pairs(stg) do
      if s and (s.type == "fuelTank" or s.type == "electricBattery") then
        if s.type == "electricBattery" then out.ev_battery = true end
        cap = cap + (s.capacity or 0)
        rem = rem + (s.remainingVolume or ((s.capacity or 0) * (s.remainingRatio or 0)))
      end
    end
    if cap > 0 then out.fuel_ratio = rem / cap end
  end
end
if wheels and wheels.wheelRotators and wheels.wheelRotatorCount then
  for i = 0, wheels.wheelRotatorCount - 1 do
    local w = wheels.wheelRotators[i]
    if w and w.isTireDeflated then
      local idx = (w.name == "FL" and 1) or (w.name == "FR" and 2) or (w.name == "RL" and 3) or (w.name == "RR" and 4) or 0
      if idx > 0 then out.wheel_defl[idx] = 1 end
    end
  end
end
return jsonEncode(out)
"""
    try:
        req = urllib.request.Request(
            mcp_url,
            data=json.dumps({
                "jsonrpc": "2.0", "id": 100, "method": "tools/call",
                "params": {"name": "run_lua_vehicle", "arguments": {"code": lua}},
            }).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        )
        with urllib.request.urlopen(req, timeout=0.35) as r:
            res = json.loads(r.read().decode("utf-8", "replace"))
            txt = res.get("result", {}).get("content", [{}])[0].get("text", "{}")
            outer = json.loads(txt)
            if isinstance(outer, dict) and outer:
                # run_lua_vehicle returns {veh_id: json_string}
                first_val = next(iter(outer.values()))
                if isinstance(first_val, str) and first_val.startswith("{"):
                    return json.loads(first_val)
    except Exception:
        return None
    return None


def _pos(v: Any) -> bool:
    if v is True:
        return True
    try:
        return float(v) > 0.0
    except Exception:
        return False


def build_state(
    simhub_gd: Optional[Dict[str, Any]],
    bng_mcp: Optional[Dict[str, Any]],
    outgauge: Optional[Dict[str, Any]],
    auto_scale_rpm: bool = True,
) -> GameTelemetryState:
    nd = (simhub_gd or {}).get("NewData") or {}
    sh_running = bool((simhub_gd or {}).get("GameRunning") and nd)
    sh_paused = bool((simhub_gd or {}).get("GamePaused"))
    ev = (bng_mcp or {}).get("ev") or {}

    if not sh_running and not ev and not outgauge:
        return GameTelemetryState(source="IDLE", game_name="BeamNG.drive", active=sh_paused, ign_mode=1 if sh_paused else 0)

    # Speed (km/h)
    spd_kmh = float(nd.get("SpeedKmh") or 0.0)
    if spd_kmh <= 0.05 and ev:
        spd_kmh = float(ev.get("wheelspeed") or ev.get("airspeed") or 0.0) * 3.6
    if spd_kmh <= 0.05 and outgauge:
        spd_kmh = float(outgauge.get("speed_ms") or 0.0) * 3.6
    spd_kmh = max(0.0, min(300.0, spd_kmh))

    # RPM + auto high-rev scaling (clamp negative stall/reverse RPM to 0)
    max_rpm = float(nd.get("CarSettings_MaxRPM") or nd.get("MaxRpm") or ev.get("maxrpm") or 7000.0)
    rpm_raw = max(0.0, float(nd.get("Rpms") or ev.get("rpm") or (outgauge or {}).get("rpm") or 0.0))
    rpm = _scale_rpm(rpm_raw, max_rpm, auto_scale_rpm)

    # Fuel / EV battery %
    fuel_pct = nd.get("FuelPercent")
    if fuel_pct is None:
        fr = (bng_mcp or {}).get("fuel_ratio")
        fuel_pct = (float(fr) * 100.0) if fr is not None else ((float((outgauge or {}).get("fuel") or 0.5)) * 100.0)
    fuel_pct = max(0.0, min(100.0, float(fuel_pct)))

    wt = int(round(float(nd.get("WaterTemperature") or ev.get("watertemp") or (outgauge or {}).get("engTemp") or 90.0)))
    ot = int(round(float(nd.get("OilTemperature") or ev.get("oiltemp") or (outgauge or {}).get("oilTemp") or wt)))

    l100 = float(nd.get("InstantConsumption_L100KM") or 0.0)
    thr = float(nd.get("Throttle") or ev.get("throttle") or (outgauge or {}).get("throttle") or 0.0)
    if thr > 1.5:
        thr /= 100.0
    rate_ul = int(l100 * spd_kmh * 2.7778) if (l100 > 0 and spd_kmh > 1) else int((rpm / 7000.0) * max(0.08, thr) * 9500)
    rate_ul = max(0, min(30000, rate_ul))

    # Ignition 0..3
    ign_lvl = ev.get("ignitionLevel")
    if sh_running or ev or outgauge:
        if _pos(nd.get("EngineStarted")) or _pos(ev.get("engineRunning")) or rpm_raw > 50 or spd_kmh > 0.5:
            ign = 3
        elif _pos(nd.get("EngineIgnitionOn")) or (ign_lvl is not None and int(ign_lvl) >= 2):
            ign = 2
        elif sh_paused or (ign_lvl is not None and int(ign_lvl) == 1):
            ign = 1
        else:
            ign = 2 if sh_running else 0
    else:
        ign = 0

    # Indicators (prefer steady BeamNG inputs over flashing flags)
    haz = _pos(ev.get("hazard_enabled")) or _pos(ev.get("hazard")) or _pos(nd.get("HazardLightsActive"))
    sl = _pos(ev.get("signal_left_input")) or _pos(ev.get("signal_L")) or _pos(nd.get("TurnIndicatorLeft"))
    sr = _pos(ev.get("signal_right_input")) or _pos(ev.get("signal_R")) or _pos(nd.get("TurnIndicatorRight"))
    if outgauge and not ev:
        sl = sl or bool((outgauge.get("showLights") or 0) & (1 << 5))
        sr = sr or bool((outgauge.get("showLights") or 0) & (1 << 6))
    ind = "hazard" if (haz or (sl and sr)) else ("left" if sl else ("right" if sr else "off"))

    # Lights (combine SimHub NewData + direct BeamNG electrics for fog/beam completeness)
    l_state = int(ev.get("lights_state") or ev.get("lights") or 0)
    high_b = _pos(nd.get("HighBeamActive")) or _pos(ev.get("highbeam")) or (l_state >= 2) or (bool(((outgauge or {}).get("showLights") or 0) & (1 << 1)))
    low_b = _pos(nd.get("LowBeamActive")) or _pos(nd.get("HeadlightsActive")) or _pos(ev.get("lowbeam")) or _pos(ev.get("lowhighbeam")) or (l_state >= 1) or high_b
    fog_st = int(ev.get("fog") or 0)
    ffog = (fog_st >= 1) or (float(ev.get("foglight_filament") or 0) > 0.5)
    rfog = (fog_st >= 2)
    hb = _pos(nd.get("ParkingBrakeActive")) or _pos(ev.get("parkingbrake")) or _pos(ev.get("parkingbrakelight")) or (float(nd.get("Handbrake") or 0) > 0.1) or (float(ev.get("parkingbrake_input") or 0) > 0.1)
    brk_l = _pos(nd.get("BrakeLightsActive")) or _pos(ev.get("brakelights")) or (float(nd.get("Brake") or ev.get("brake") or 0) > 0.08)

    g_raw = nd.get("Gear") or nd.get("GearDisplayName") or ev.get("gear") or "N"
    g_str = re.sub(r"[^A-Z0-9\-]", "", str(g_raw).upper())[:3] or "N"
    if g_str == "-1":
        g_str = "R"
    elif g_str == "0":
        g_str = "N"

    cc_on = _pos(nd.get("CruiseControlActive")) or _pos(ev.get("cruiseControlActive"))
    cc_raw = float(nd.get("CruiseControlSpeedKmh") or (float(ev.get("cruiseControlTarget") or 0) * 3.6))
    cc_kmh = int(max(0, min(250, round(cc_raw)))) if (cc_on and cc_raw > 0) else 0

    w_mask = 0
    if _pos(nd.get("ABSActive")) or _pos(ev.get("absActive")) or _pos(ev.get("isABSBrakeActive")) or _pos(ev.get("abs")):
        w_mask |= (1 << 0)
    esc_active = _pos(nd.get("TCActive")) or _pos(ev.get("escActive")) or _pos(ev.get("tcsActive")) or _pos(ev.get("isTCBrakeActive")) or _pos(ev.get("isYCBrakeActive"))
    if esc_active:
        w_mask |= (1 << 1)
    if ev.get("esc") == -1 or (_pos(ev.get("hasESC")) and (_pos(ev.get("esc")) or _pos(ev.get("tcs"))) and not esc_active):
        w_mask |= (1 << 2)
    dmg = (bng_mcp or {}).get("dmg") or {}
    if _pos(ev.get("checkengine")) or _pos(ev.get("checkengineCustom")) or dmg.get("engineDisabled") or dmg.get("engineLockedUp") or dmg.get("engineReducedTorque") or dmg.get("headGasketDamaged") or dmg.get("pistonRingsDamaged") or dmg.get("rodBearingsDamaged"):
        w_mask |= (1 << 3)
    if _pos(ev.get("lowoil")) or _pos(ev.get("oil")) or dmg.get("oilpanLeak"):
        w_mask |= (1 << 4)
    if ign >= 2 and not (bng_mcp or {}).get("ev_battery") and not _pos(nd.get("EngineStarted")) and not _pos(ev.get("engineRunning")) and rpm_raw < 50:
        w_mask |= (1 << 5)
    if 106 <= wt < 115:
        w_mask |= (1 << 6)
    elif wt >= 115 or _pos(ev.get("coolant")) or dmg.get("coolantHot") or dmg.get("radiatorLeak"):
        w_mask |= (1 << 7)
    if _pos(ev.get("lowfuel")) or (fuel_pct <= 10.0 and ign >= 2):
        w_mask |= (1 << 8)

    wd = (bng_mcp or {}).get("wheel_defl") or [0, 0, 0, 0]
    t_mask = ((1 if wd[0] else 0) | ((1 if wd[1] else 0) << 1) | ((1 if wd[2] else 0) << 2) | ((1 if wd[3] else 0) << 3))
    if t_mask:
        w_mask |= (1 << 9)

    d_fl = _pos(ev.get("door_FL_coupler_notAttached")) or _pos(ev.get("doorFLCoupler_notAttached")) or (_pos(ev.get("doorsOpen")) and not _pos(ev.get("door_FR_coupler_notAttached")))
    d_fr = _pos(ev.get("door_FR_coupler_notAttached")) or _pos(ev.get("doorFRCoupler_notAttached"))
    d_rl = _pos(ev.get("door_RL_coupler_notAttached"))
    d_rr = _pos(ev.get("door_RR_coupler_notAttached"))
    d_hood = _pos(ev.get("hoodLatchCoupler_notAttached")) or _pos(ev.get("hoodCatchCoupler_notAttached"))
    d_trunk = _pos(ev.get("trunkCoupler_notAttached")) or _pos(ev.get("tailgateCoupler_notAttached"))
    d_mask = ((1 if d_fl else 0) | ((1 if d_fr else 0) << 1) | ((1 if d_rl else 0) << 2) | ((1 if d_rr else 0) << 3) | ((1 if d_hood else 0) << 4) | ((1 if d_trunk else 0) << 5))

    return GameTelemetryState(
        source="SimHub+BeamNG+OutGauge",
        game_name="BeamNG.drive",
        vehicle_name=str((bng_mcp or {}).get("veh") or nd.get("CarModel") or nd.get("CarId") or "BeamNG"),
        active=True,
        speed_kmh=spd_kmh,
        rpm=rpm,
        max_rpm=int(round(max_rpm)),
        fuel_pct=fuel_pct,
        water_temp_c=wt,
        oil_temp_c=ot,
        fuel_rate_ul_sec=rate_ul,
        ign_mode=ign,
        indicators=ind,
        low_beam=low_b,
        high_beam=high_b,
        front_fog=ffog,
        rear_fog=rfog,
        backlight=(ign >= 1),
        brake_light=brk_l,
        handbrake=hb,
        shift_arrow=bool(max_rpm > 1200 and rpm_raw >= max_rpm * 0.93),
        gear_str=g_str,
        cruise_on=cc_on,
        cruise_kmh=cc_kmh,
        warn_mask=w_mask,
        tpms_mask=t_mask,
        door_mask=d_mask,
        active_cc=_build_cc_set(w_mask, t_mask, d_mask),
    )


def export_all_artifacts(out_dir: Path, db_path: Path) -> Dict[str, Any]:
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row

    tables = ["can_frames", "button_events", "simhub_frames", "outgauge_frames", "tx_frames", "damage_events", "screen_captures", "anomalies"]
    counts = {}
    for tbl in tables:
        rows = [dict(r) for r in con.execute(f"SELECT * FROM {tbl} ORDER BY id")]
        counts[tbl] = len(rows)
        csv_p = out_dir / f"{tbl}.csv"
        if rows:
            with open(csv_p, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
        else:
            csv_p.write_text("", encoding="utf-8")

    # CAN ID summary
    can_sum = [
        dict(r)
        for r in con.execute(
            """
            SELECT can_id_hex, signal_name, COUNT(*) AS rx_count,
                   MIN(elapsed_s) AS first_s, MAX(elapsed_s) AS last_s,
                   MIN(decoded) AS sample_decoded
            FROM can_frames
            GROUP BY can_id_hex, signal_name
            ORDER BY rx_count DESC
            """
        )
    ]
    with open(out_dir / "can_id_summary.csv", "w", newline="", encoding="utf-8") as f:
        cols = ["can_id_hex", "signal_name", "rx_count", "first_s", "last_s", "sample_decoded"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(can_sum)

    anom_rows = [dict(r) for r in con.execute("SELECT ts_iso, elapsed_s, source, severity, summary, detail FROM anomalies ORDER BY id LIMIT 100")]
    btn_rows = [dict(r) for r in con.execute("SELECT ts_iso, elapsed_s, source, control_key, old_val, new_val FROM button_events ORDER BY id LIMIT 150")]
    sh_stats = dict(con.execute(
        "SELECT COUNT(*) AS n, MAX(speed_kmh) AS max_spd, MAX(rpm) AS max_rpm, MIN(fuel_pct) AS min_fuel, MAX(water_c) AS max_wt FROM simhub_frames"
    ).fetchone() or {})
    tx_stats = dict(con.execute(
        "SELECT COUNT(*) AS n, MAX(speed_kmh) AS max_spd, MAX(rpm) AS max_rpm, MIN(fuel_pct) AS min_fuel, MAX(pkt_bytes) AS max_pkt FROM tx_frames"
    ).fetchone() or {})
    og_stats = dict(con.execute(
        "SELECT COUNT(*) AS n, MAX(speed_kmh) AS max_spd, MAX(rpm) AS max_rpm, MIN(rpm) AS min_rpm, MAX(eng_temp) AS max_wt, MAX(oil_temp) AS max_ot FROM outgauge_frames"
    ).fetchone() or {})
    disp_echo = dict(con.execute(
        "SELECT COUNT(*) AS n FROM can_frames WHERE can_id_hex='0x1B4' OR raw_line LIKE '%1B4%'"
    ).fetchone() or {})
    con.close()

    sh_n = int(sh_stats.get("n") or 0)
    max_spd = float((sh_stats.get("max_spd") if sh_n else tx_stats.get("max_spd")) or 0.0)
    max_rpm = int(round(float((sh_stats.get("max_rpm") if sh_n else tx_stats.get("max_rpm")) or 0)))
    min_fuel = float((sh_stats.get("min_fuel") if sh_n else tx_stats.get("min_fuel")) or 0.0)
    max_wt = float((sh_stats.get("max_wt") if sh_n else og_stats.get("max_wt")) or 0.0)
    max_ot = float(og_stats.get("max_ot") or 0.0)

    # Markdown report
    md = [
        "# BMW E90 KOMBI Live BeamNG + SimHub + OutGauge + K-CAN Drive Session Report",
        "",
        f"- **Generated:** `{datetime.now().isoformat(timespec='seconds')}`",
        f"- **Session Folder:** `{out_dir}`",
        f"- **Database:** `{db_path.name}`",
        "",
        "## 1. Capture Totals Across All Streams",
        "| Stream / Table | Rows Captured | File |",
        "|---|---:|---|",
    ]
    for t in tables:
        md.append(f"| `{t}` | {counts[t]} | [`{t}.csv`]({t}.csv) |")
    md += [
        "",
        "## 2. Telemetry Summary & Range Observed",
        f"- **SimHub HTTP Frames:** `{sh_n}` | **TX Frames (`COMx`):** `{int(tx_stats.get('n') or 0)}` (max `{int(tx_stats.get('max_pkt') or 0)} B`) | **OutGauge UDP Frames:** `{int(og_stats.get('n') or 0)}`",
        f"- **Peak Speed:** `{max_spd:.1f} km/h` | **Peak RPM:** `{max_rpm}` | **Min Fuel:** `{min_fuel:.1f}%` | **Peak Coolant:** `{max_wt:.1f} C` | **Peak Oil:** `{max_ot:.1f} C`",
        f"- **Cluster Speed Echo (`0x1B4`) Frames:** `{int(disp_echo.get('n') or 0)}`",
        "",
        "## 3. Observed BMW E90 K-CAN RX IDs",
        "| CAN ID | Signal Name | Count | First (s) | Last (s) | Sample Decoded |",
        "|---|---|---:|---:|---:|---|",
    ]
    for r in can_sum:
        md.append(f"| `{r['can_id_hex']}` | {r['signal_name']} | {r['rx_count']} | {r['first_s']:.2f} | {r['last_s']:.2f} | `{str(r['sample_decoded'])[:70]}` |")

    md += ["", "## 4. Button / Control Events Observed (First 150)", "| Elapsed (s) | Source | Control / Key | Old -> New |", "|---:|---|---|---|"]
    for b in btn_rows:
        md.append(f"| {b['elapsed_s']:.3f} | {b['source']} | `{b['control_key']}` | `{b['old_val']}` -> `{b['new_val']}` |")

    md += ["", f"## 5. Detected Abnormalities / Warnings ({counts['anomalies']} total)", "| Elapsed (s) | Source | Severity | Summary | Detail |", "|---:|---|---|---|---|"]
    for a in anom_rows:
        md.append(f"| {a['elapsed_s']:.3f} | {a['source']} | {a['severity']} | {a['summary']} | `{str(a['detail'])[:90]}` |")

    (out_dir / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # PDF report
    pdf_path = out_dir / "REPORT.pdf"
    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("BMW E90 KOMBI - Live Drive Diagnostic & CAN Capture Report", styles["Title"]),
        Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("1. Synchronized Stream Summary", styles["Heading2"]),
    ]
    t_data = [["Stream Table", "Rows"]] + [[t, str(counts[t])] for t in tables]
    tbl = Table(t_data, hAlign="LEFT")
    tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1C69D4")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    story += [tbl, Spacer(1, 12), Paragraph("2. Captured E90 K-CAN RX IDs", styles["Heading2"])]
    c_data = [["CAN ID", "Signal", "Count", "Sample"]] + [[r["can_id_hex"], str(r["signal_name"])[:24], str(r["rx_count"]), str(r["sample_decoded"])[:42]] for r in can_sum[:20]]
    ctbl = Table(c_data, hAlign="LEFT")
    ctbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#152030")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    story += [ctbl, Spacer(1, 12), Paragraph(f"3. Abnormalities / Errors ({counts['anomalies']})", styles["Heading2"])]
    a_data = [["Time(s)", "Source", "Severity", "Summary"]] + [[f"{a['elapsed_s']:.2f}", str(a["source"])[:14], str(a["severity"]), str(a["summary"])[:52]] for a in anom_rows[:25]]
    atbl = Table(a_data, hAlign="LEFT")
    atbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8A1C1C")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    story.append(atbl)
    doc.build(story)

    return {"counts": counts, "anomalies": counts["anomalies"], "can_ids": len(can_sum), "sh_stats": sh_stats}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--stop-file", required=True)
    ap.add_argument("--mcp-url", default="http://127.0.0.1:29292/mcp")
    ap.add_argument("--simhub-url", default="http://127.0.0.1:8888/api/GetGameData")
    ap.add_argument("--screen-interval", type=float, default=8.0)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stop_file = Path(args.stop_file)
    if stop_file.exists():
        stop_file.unlink()
    ready_file = out_dir / "READY.flag"
    if ready_file.exists():
        ready_file.unlink()

    db_path = out_dir / "session.db"
    con = sqlite3.connect(str(db_path), check_same_thread=False)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS can_frames(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, can_id_hex TEXT, dlc INTEGER, raw_hex TEXT, signal_name TEXT, decoded TEXT, raw_line TEXT);
        CREATE TABLE IF NOT EXISTS button_events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, source TEXT, control_key TEXT, old_val TEXT, new_val TEXT);
        CREATE TABLE IF NOT EXISTS simhub_frames(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, game_running INTEGER, paused INTEGER, speed_kmh REAL, rpm REAL, fuel_pct REAL, water_c REAL, oil_c REAL, gear TEXT, ind_l INTEGER, ind_r INTEGER, haz INTEGER, low_b INTEGER, high_b INTEGER, hb INTEGER, cc_on INTEGER, abs_on INTEGER, tc_on INTEGER, car_id TEXT);
        CREATE TABLE IF NOT EXISTS outgauge_frames(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, flags INTEGER, gear INTEGER, speed_kmh REAL, rpm REAL, turbo REAL, eng_temp REAL, fuel_pct REAL, oil_temp REAL, show_lights INTEGER, throttle REAL, brake REAL, clutch REAL);
        CREATE TABLE IF NOT EXISTS tx_frames(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, source TEXT, vehicle TEXT, speed_kmh REAL, rpm INTEGER, fuel_pct REAL, ign INTEGER, ind TEXT, low_b INTEGER, high_b INTEGER, ffog INTEGER, rfog INTEGER, hb INTEGER, gear TEXT, cc_on INTEGER, warn_hex TEXT, door_hex TEXT, pkt_bytes INTEGER, raw_line TEXT);
        CREATE TABLE IF NOT EXISTS damage_events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, damage_total REAL, delta REAL, flags_json TEXT, wheel_defl TEXT);
        CREATE TABLE IF NOT EXISTS screen_captures(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, reason TEXT, file_name TEXT, width INTEGER, height INTEGER);
        CREATE TABLE IF NOT EXISTS anomalies(id INTEGER PRIMARY KEY AUTOINCREMENT, ts_iso TEXT, elapsed_s REAL, source TEXT, severity TEXT, summary TEXT, detail TEXT);
        """
    )
    con.commit()

    scr_dir = out_dir / "screenshots"
    scr_dir.mkdir(parents=True, exist_ok=True)
    simhub_log_path = Path(r"C:\Program Files (x86)\SimHub\Logs\SimHub.txt")
    simhub_log_start_sz = simhub_log_path.stat().st_size if simhub_log_path.exists() else 0

    can_map = load_can_map()
    t0 = time.monotonic()

    # Open COM port cleanly WITHOUT DTR reset, then explicitly reset cluster state
    ser = serial.Serial()
    ser.port = args.port
    ser.baudrate = args.baud
    ser.timeout = 0.015
    ser.dtr = False
    ser.rts = False
    ser.open()
    time.sleep(0.25)
    ser.read(ser.in_waiting or 4096)
    for cmd in ("simstop", "alloff", "mode 2", "sniff 2", "txmode 2", "suppress 1", "status"):
        ser.write((cmd + "\n").encode("ascii"))
        time.sleep(0.03)

    sock_og = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock_og.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock_og.bind(("127.0.0.1", 4444))
    sock_og.setblocking(False)

    shared_lock = threading.Lock()
    latest_sh: Dict[str, Any] = {"data": None}
    latest_bng: Dict[str, Any] = {"data": None}
    latest_og: Dict[str, Any] = {"data": None}
    running_flag = {"on": True}
    prev_sh_btn: Dict[str, Any] = {}
    prev_bng_btn: Dict[str, Any] = {}
    prev_og_lights = None
    prev_damage_total = 0.0
    prev_dmg_flags: Dict[str, Any] = {}
    prev_wheel_defl = [0, 0, 0, 0]
    active_cc_expected: set = set()
    last_unsolicited_cc: Dict[int, float] = {}
    scr_q: "queue.Queue[Tuple[float, str]]" = queue.Queue(maxsize=16)
    scr_rows_q: "queue.Queue[Tuple[str, float, str, str, int, int]]" = queue.Queue()

    def request_screen(reason: str) -> None:
        try:
            scr_q.put_nowait((round(time.monotonic() - t0, 3), reason))
        except queue.Full:
            pass

    def screen_thread() -> None:
        last_cap = 0.0
        idx = 0
        while running_flag["on"]:
            reason = None
            el_req = round(time.monotonic() - t0, 3)
            try:
                el_req, reason = scr_q.get(timeout=0.5)
                if (time.monotonic() - last_cap) < 2.5:
                    continue
            except queue.Empty:
                if args.screen_interval > 0 and (time.monotonic() - last_cap) >= args.screen_interval:
                    reason = "periodic"
                    el_req = round(time.monotonic() - t0, 3)
                else:
                    continue
            try:
                img = ImageGrab.grab()
                w, h = img.size
                if w > 1280:
                    nh = int(h * 1280 / w)
                    img = img.resize((1280, nh), Image.Resampling.BILINEAR)
                    w, h = img.size
                idx += 1
                safe_r = re.sub(r"[^A-Za-z0-9_]+", "_", reason)[:28]
                fname = f"scr_{idx:04d}_{el_req:06.1f}s_{safe_r}.jpg"
                img.convert("RGB").save(scr_dir / fname, "JPEG", quality=72, optimize=True)
                last_cap = time.monotonic()
                scr_rows_q.put((datetime.now().isoformat(timespec="milliseconds"), el_req, reason, fname, w, h))
            except Exception:
                pass

    def add_anomaly(src: str, sev: str, summary: str, detail: str) -> None:
        con.execute(
            "INSERT INTO anomalies(ts_iso, elapsed_s, source, severity, summary, detail) VALUES (?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="milliseconds"), round(time.monotonic() - t0, 3), src, sev, summary, detail),
        )
        if sev in ("ERROR", "CRITICAL"):
            request_screen(f"anom_{src}")

    def poll_threads_sh() -> None:
        while running_flag["on"]:
            try:
                req = urllib.request.Request(args.simhub_url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=0.25) as r:
                    gd = json.loads(r.read().decode("utf-8", "replace"))
                    with shared_lock:
                        latest_sh["data"] = gd
            except Exception:
                pass
            time.sleep(0.04)

    def poll_threads_bng() -> None:
        while running_flag["on"]:
            res = mcp_read_vehicle(args.mcp_url)
            if res is not None:
                with shared_lock:
                    latest_bng["data"] = res
            time.sleep(0.10)

    t_sh = threading.Thread(target=poll_threads_sh, daemon=True)
    t_bng = threading.Thread(target=poll_threads_bng, daemon=True)
    t_scr = threading.Thread(target=screen_thread, daemon=True)
    t_sh.start()
    t_bng.start()
    t_scr.start()
    request_screen("session_start")

    # Wait briefly for first telemetry snapshots, then signal READY
    time.sleep(0.4)
    ready_file.write_text(f"READY {args.port} {datetime.now().isoformat()}\n", encoding="utf-8")
    print(f"[LOGGER READY] port={args.port} out={out_dir}", flush=True)

    hb = 0
    last_tx_ts = 0.0
    last_clk_ts = 0.0
    last_status_ts = 0.0
    last_sh_log_ts = 0.0
    last_commit_ts = time.monotonic()
    last_1b4_mph = 0.0
    last_1b4_ts = 0.0
    last_target_kmh = 0.0
    speed_lag_start = 0.0
    last_rx_buf = bytearray()

    try:
        while not stop_file.exists():
            now = time.monotonic()
            el = round(now - t0, 3)
            iso = datetime.now().isoformat(timespec="milliseconds")

            # 1. Drain OutGauge UDP :4444
            while True:
                try:
                    raw_og, _ = sock_og.recvfrom(512)
                    if len(raw_og) in (_OUTGAUGE_SZ92, _OUTGAUGE_SZ96):
                        fmt = _OUTGAUGE_FMT96 if len(raw_og) >= _OUTGAUGE_SZ96 else _OUTGAUGE_FMT92
                        vals = struct.unpack(fmt, raw_og[:struct.calcsize(fmt)])
                        og = {
                            "flags": int(vals[2]), "gear": int(vals[3]), "speed_ms": vals[5], "rpm": vals[6],
                            "turbo": vals[7], "engTemp": vals[8], "fuel": vals[9], "oilTemp": vals[11],
                            "showLights": int(vals[13]), "throttle": vals[14], "brake": vals[15], "clutch": vals[16],
                        }
                        with shared_lock:
                            latest_og["data"] = og
                        if prev_og_lights != og["showLights"]:
                            con.execute(
                                "INSERT INTO button_events(ts_iso, elapsed_s, source, control_key, old_val, new_val) VALUES (?,?,?,?,?,?)",
                                (iso, el, "OutGauge", "showLights", str(prev_og_lights), f"0x{og['showLights']:04X}"),
                            )
                            prev_og_lights = og["showLights"]
                        con.execute(
                            "INSERT INTO outgauge_frames(ts_iso, elapsed_s, flags, gear, speed_kmh, rpm, turbo, eng_temp, fuel_pct, oil_temp, show_lights, throttle, brake, clutch) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (iso, el, og["flags"], og["gear"], round(og["speed_ms"] * 3.6, 2), round(og["rpm"], 1), round(og["turbo"], 3), round(og["engTemp"], 1), round(og["fuel"] * 100.0, 1), round(og["oilTemp"], 1), og["showLights"], round(og["throttle"], 3), round(og["brake"], 3), round(og["clutch"], 3)),
                        )
                except BlockingIOError:
                    break

            # 2. Drain COMx Serial RX (full K-CAN sniff 2 + diagnostics)
            while ser.in_waiting:
                last_rx_buf.extend(ser.read(ser.in_waiting))
            while b"\n" in last_rx_buf:
                nl = last_rx_buf.find(b"\n")
                rline = bytes(last_rx_buf[:nl]).decode("ascii", "replace").strip()
                del last_rx_buf[:nl + 1]
                if not rline:
                    continue
                m = RX_RE.match(rline)
                if m:
                    cid = int(m.group(1), 16)
                    dlc = int(m.group(2))
                    bts = [int(x, 16) for x in m.group(3).split()[:8]]
                    sig, dec = decode_e90_rx_frame(cid, bts, can_map)
                    hx = " ".join(f"{b:02X}" for b in bts)
                    con.execute(
                        "INSERT INTO can_frames(ts_iso, elapsed_s, can_id_hex, dlc, raw_hex, signal_name, decoded, raw_line) VALUES (?,?,?,?,?,?,?,?)",
                        (iso, el, f"0x{cid:03X}", dlc, hx, sig, dec, rline),
                    )
                    if cid == 0x1B4 and len(bts) >= 2:
                        last_1b4_mph = (((bts[1] & 0x0F) << 8) | bts[0]) / 16.0
                        last_1b4_ts = now
                    elif cid == 0x338 and len(bts) >= 3:
                        cc_id = bts[0] | (bts[1] << 8)
                        cc_st = bts[2]
                        if cc_id > 0 and cc_st in (0x02, 0x22) and cc_id not in active_cc_expected:
                            if (now - last_unsolicited_cc.get(cc_id, 0.0)) >= 4.0:
                                last_unsolicited_cc[cc_id] = now
                                add_anomaly("Cluster_Unsolicited_CC", "WARN", f"Unsolicited CC-ID {cc_id} (0x{cc_id:04X}) state=0x{cc_st:02X}", f"raw={hx} expected={sorted(active_cc_expected)}")
                                request_screen(f"cc_{cc_id}")
                    elif cid == 0x205 and len(bts) >= 1 and bts[0] != 0xF0:
                        if (now - last_unsolicited_cc.get(0x20500 + bts[0], 0.0)) >= 3.0:
                            last_unsolicited_cc[0x20500 + bts[0]] = now
                            con.execute(
                                "INSERT INTO button_events(ts_iso, elapsed_s, source, control_key, old_val, new_val) VALUES (?,?,?,?,?,?)",
                                (iso, el, "KOMBI_0x205", "chime_request", "0xF0", f"0x{bts[0]:02X} ({dec})"),
                            )
                else:
                    if "1B4]" in rline and "Disp=" in rline:
                        last_1b4_ts = now
                        mdisp = re.search(r"Disp=(\d+)\s+mph", rline)
                        if mdisp:
                            last_1b4_mph = float(mdisp.group(1))
                    elif "0x338] CC-ACK:" in rline:
                        try:
                            hx_part = rline.split("CC-ACK:", 1)[1].strip()
                            bts = [int(x, 16) for x in hx_part.split()[:8]]
                            if len(bts) >= 3:
                                cc_id = bts[0] | (bts[1] << 8)
                                cc_st = bts[2]
                                if cc_id > 0 and cc_st in (0x02, 0x22) and cc_id not in active_cc_expected:
                                    if (now - last_unsolicited_cc.get(cc_id, 0.0)) >= 4.0:
                                        last_unsolicited_cc[cc_id] = now
                                        add_anomaly("Cluster_Unsolicited_CC", "WARN", f"Unsolicited CC-ID {cc_id} (0x{cc_id:04X}) state=0x{cc_st:02X}", f"raw={hx_part} expected={sorted(active_cc_expected)}")
                                        request_screen(f"cc_{cc_id}")
                        except Exception:
                            pass
                    elif ("MCP_CLOCK:" in rline or "BMW E90/E91 KOMBI - Uno + KS0411" in rline) and el > 2.5:
                        if (now - last_unsolicited_cc.get(0x99999, 0.0)) >= 3.0:
                            last_unsolicited_cc[0x99999] = now
                            add_anomaly("Arduino_HW", "CRITICAL", "Unexpected Arduino reboot mid-session", rline)
                            for rcmd in ("mode 2", "sniff 2", "txmode 2", "suppress 1"):
                                ser.write((rcmd + "\n").encode("ascii"))
                                time.sleep(0.025)
                    me = ERR_RE.search(rline)
                    if me:
                        eflg, tec, rec, rest = int(me.group(1), 16), int(me.group(2)), int(me.group(3)), me.group(4).strip()
                        if tec > 0 or rec > 0 or (eflg & 0x3F):
                            add_anomaly("Arduino_CAN", "WARN" if tec < 96 else "ERROR", f"CAN ERR EFLG=0x{eflg:02X} TEC={tec} REC={rec}", rest)
                    elif any(k in rline for k in ("Stream timeout", "Unknown command", "FAIL", "Bus-Off")):
                        add_anomaly("Arduino_FW", "ERROR", rline[:60], rline)
                    con.execute(
                        "INSERT INTO can_frames(ts_iso, elapsed_s, can_id_hex, dlc, raw_hex, signal_name, decoded, raw_line) VALUES (?,?,?,?,?,?,?,?)",
                        (iso, el, "FW_MSG", 0, "", "ArduinoMsg", rline, rline),
                    )

            # 3. Diff BeamNG MCP electrics & SimHub NewData at ~20-40 Hz
            with shared_lock:
                gd = latest_sh["data"]
                bm = latest_bng["data"]
                og = latest_og["data"]

            while not scr_rows_q.empty():
                try:
                    con.execute(
                        "INSERT INTO screen_captures(ts_iso, elapsed_s, reason, file_name, width, height) VALUES (?,?,?,?,?,?)",
                        scr_rows_q.get_nowait(),
                    )
                except queue.Empty:
                    break

            if bm and isinstance(bm.get("ev"), dict):
                ev = bm["ev"]
                dmg_tot = float(bm.get("damage_total") or 0.0)
                dmg_fl = bm.get("dmg") or {}
                w_defl = bm.get("wheel_defl") or [0, 0, 0, 0]
                if abs(dmg_tot - prev_damage_total) >= 150.0 or dmg_fl != prev_dmg_flags or w_defl != prev_wheel_defl:
                    delta_d = round(dmg_tot - prev_damage_total, 1)
                    con.execute(
                        "INSERT INTO damage_events(ts_iso, elapsed_s, damage_total, delta, flags_json, wheel_defl) VALUES (?,?,?,?,?,?)",
                        (iso, el, round(dmg_tot, 1), delta_d, json.dumps(dmg_fl, sort_keys=True), json.dumps(w_defl)),
                    )
                    if delta_d >= 500.0 or dmg_fl != prev_dmg_flags or w_defl != prev_wheel_defl:
                        request_screen(f"crash_dmg_{int(dmg_tot)}")
                    prev_damage_total = dmg_tot
                    prev_dmg_flags = dict(dmg_fl)
                    prev_wheel_defl = list(w_defl)
                for k in WATCH_ELECTRICS_KEYS:
                    if k in ("rpm", "wheelspeed", "airspeed", "throttle", "fuelVolume", "watertemp", "oiltemp", "fuel"):
                        continue
                    v = ev.get(k)
                    if k in ("foglight_filament", "lights") and isinstance(v, (int, float)):
                        v = 1 if v > 0.5 else 0
                    elif k in ("brake", "clutch") and isinstance(v, (int, float)):
                        v = round(round(v * 20.0) / 20.0, 2)
                    if prev_bng_btn.get(k) != v:
                        if k in prev_bng_btn:
                            con.execute(
                                "INSERT INTO button_events(ts_iso, elapsed_s, source, control_key, old_val, new_val) VALUES (?,?,?,?,?,?)",
                                (iso, el, "BeamNG_MCP", k, str(prev_bng_btn[k]), str(v)),
                            )
                        prev_bng_btn[k] = v

            if gd and (now - last_sh_log_ts) >= 0.05:
                last_sh_log_ts = now
                nd = gd.get("NewData") or {}
                sh_run = 1 if gd.get("GameRunning") else 0
                sh_pau = 1 if gd.get("GamePaused") else 0
                con.execute(
                    "INSERT INTO simhub_frames(ts_iso, elapsed_s, game_running, paused, speed_kmh, rpm, fuel_pct, water_c, oil_c, gear, ind_l, ind_r, haz, low_b, high_b, hb, cc_on, abs_on, tc_on, car_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        iso, el, sh_run, sh_pau,
                        float(nd.get("SpeedKmh") or 0), float(nd.get("Rpms") or 0),
                        float(nd.get("FuelPercent") or 0), float(nd.get("WaterTemperature") or 0),
                        float(nd.get("OilTemperature") or 0), str(nd.get("Gear") or ""),
                        int(_pos(nd.get("TurnIndicatorLeft"))), int(_pos(nd.get("TurnIndicatorRight"))),
                        int(_pos(nd.get("HazardLightsActive"))), int(_pos(nd.get("LowBeamActive"))),
                        int(_pos(nd.get("HighBeamActive"))), int(_pos(nd.get("ParkingBrakeActive"))),
                        int(_pos(nd.get("CruiseControlActive"))), int(_pos(nd.get("ABSActive"))),
                        int(_pos(nd.get("TCActive"))), str(nd.get("CarId") or ""),
                    ),
                )
                for k in ("Gear", "TurnIndicatorLeft", "TurnIndicatorRight", "HazardLightsActive", "LowBeamActive", "HighBeamActive", "HeadlightsActive", "ParkingBrakeActive", "BrakeLightsActive", "CruiseControlActive", "ABSActive", "TCActive", "EngineIgnitionOn", "EngineStarted", "CarId"):
                    val = nd.get(k)
                    if prev_sh_btn.get(k) != val:
                        if k in prev_sh_btn:
                            con.execute(
                                "INSERT INTO button_events(ts_iso, elapsed_s, source, control_key, old_val, new_val) VALUES (?,?,?,?,?,?)",
                                (iso, el, "SimHub_HTTP", k, str(prev_sh_btn[k]), str(val)),
                            )
                        prev_sh_btn[k] = val
                if prev_sh_btn.get("_Running") != sh_run:
                    if "_Running" in prev_sh_btn and sh_run == 0 and not sh_pau:
                        add_anomaly("SimHub", "WARN", "GameRunning dropped to 0 mid-session", "Check UDP :9999 stream")
                    prev_sh_btn["_Running"] = sh_run

            # 4. Transmit paced serial frames (<=55 B per 22 ms slot so AVR 64 B RX FIFO never overflows)
            if (now - last_clk_ts) >= 20.0 and (now - last_tx_ts) >= 0.022:
                last_clk_ts = now
                last_tx_ts = now
                dt = datetime.now()
                ser.write(f"$T;{dt.hour};{dt.minute};{dt.second};{dt.day};{dt.month};{dt.year}\n".encode("ascii"))
            elif (now - last_status_ts) >= 2.0 and (now - last_tx_ts) >= 0.022:
                last_status_ts = now
                last_tx_ts = now
                ser.write(b"status\n")
            elif (now - last_tx_ts) >= 0.030:
                last_tx_ts = now
                st = build_state(gd, bm, og, auto_scale_rpm=True)
                active_cc_expected = set(st.active_cc)
                last_target_kmh = st.speed_kmh
                disp_kmh = last_1b4_mph * 1.60934
                if st.ign_mode >= 2 and abs(last_target_kmh - disp_kmh) > 22.0 and last_1b4_ts > 0:
                    if speed_lag_start == 0.0:
                        speed_lag_start = now
                    elif (now - speed_lag_start) >= 2.5:
                        add_anomaly("Cluster_Speed_Lag", "ERROR", f"Speed mismatch >22km/h for >2.5s (tx={last_target_kmh:.1f} vs 0x1B4={disp_kmh:.1f})", f"rpm={st.rpm} ign={st.ign_mode}")
                        speed_lag_start = now
                else:
                    speed_lag_start = 0.0
                hb ^= 1
                ln = st.to_firmware_line(kwp_fuel=True, sync_clock=False, hb=hb)
                if len(ln) >= 62:
                    add_anomaly("SerialTX", "WARN", f"Packet >=62 bytes ({len(ln)}B)", ln)
                ser.write((ln + "\n").encode("ascii"))
                con.execute(
                    "INSERT INTO tx_frames(ts_iso, elapsed_s, source, vehicle, speed_kmh, rpm, fuel_pct, ign, ind, low_b, high_b, ffog, rfog, hb, gear, cc_on, warn_hex, door_hex, pkt_bytes, raw_line) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (iso, el, st.source, st.vehicle_name, round(st.speed_kmh, 1), st.rpm, round(st.fuel_pct, 1), st.ign_mode, st.indicators, int(st.low_beam), int(st.high_beam), int(st.front_fog), int(st.rear_fog), int(st.handbrake), st.gear_str, int(st.cruise_on), f"0x{st.warn_mask:X}", f"0x{st.door_mask:X}", len(ln), ln),
                )

                # Check display speed tracking error if > 2.5s stale while IGN>=2
                if last_1b4_ts > 0 and (now - last_1b4_ts) > 2.5 and st.ign_mode >= 2:
                    add_anomaly("Cluster_0x1B4", "WARN", "No 0x1B4 cluster echo >2.5s while IGN>=2", f"elapsed={el}s")
                    last_1b4_ts = now

            if (now - last_commit_ts) >= 1.5:
                last_commit_ts = now
                con.commit()

            time.sleep(0.005)
    finally:
        running_flag["on"] = False
        try:
            ser.write(b"simstop\nsniff 1\nign 0\ntxmode 1\n")
            ser.flush()
            time.sleep(0.1)
            ser.close()
        except Exception:
            pass
        sock_og.close()
        try:
            if simhub_log_path.exists():
                raw_log = simhub_log_path.read_bytes()
                delta_bytes = raw_log[simhub_log_start_sz:] if len(raw_log) >= simhub_log_start_sz else raw_log[-8192:]
                (out_dir / "simhub_log_delta.txt").write_bytes(delta_bytes)
        except Exception:
            pass
        con.commit()
        con.close()

    summary = export_all_artifacts(out_dir, db_path)
    print("[LOGGER STOPPED]", json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
