"""
BMW E90/E91 KOMBI K-CAN Raw & Named Data Logger
===============================================
Logs live Arduino Uno + Keyestudio KS0411 (MCP2515) serial telemetry / raw CAN
frames on COMx AND parses real BMW E90/E64 K-CAN bus dumps into human-readable
named logs (.log), structured tables (.csv), JSON lines (.jsonl), and SQLite
(database/bmw_e90_kombi.db).

Usage examples:
  python tools/e90_can_logger.py --live --port COMx --duration 8 --sniff 2 --name bench_sweep_live
  python tools/e90_can_logger.py --live --port COMx --cmd "rpm 3500" --cmd "speed 120" --duration 5
  python tools/e90_can_logger.py --parse-dump "Sources/e90-can-cluster-main/logs/e90_m3_dump_veikkos.txt" --name e90_m3_ref
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import serial
except ImportError:
    serial = None


PROJECT_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_DIR / "logs"
DB_PATH = PROJECT_DIR / "knowledge_base" / "bmw_e90_kombi.db"


# ---------------------------------------------------------------------------
# Authoritative BMW E90 K-CAN Named ID & Check-Control Registries
# ---------------------------------------------------------------------------

CAN_ID_NAMES: Dict[int, Dict[str, Any]] = {
    0x0A8: {"name": "DME_TORQUE_CLUTCH", "module": "DME/DDE", "dir": "BUS_BROADCAST", "cycle_ms": 100, "status": "REAL_CAR_LOG_ONLY"},
    0x0AA: {"name": "DME_ENGINE_RPM_STATUS", "module": "DME/DDE", "dir": "TX_TO_KOMBI", "cycle_ms": 50, "status": "VERIFIED_ON_BENCH"},
    0x0C0: {"name": "DSC_ABS_ALIVE_COUNTER", "module": "DSC/ABS", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x0C1: {"name": "TCU_SOS_KEEPALIVE", "module": "TCU/ULF", "dir": "TX_TO_KOMBI", "cycle_ms": 2000, "status": "VERIFIED_ON_BENCH"},
    0x0C4: {"name": "SZL_STEERING_ANGLE", "module": "SZL", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x0C8: {"name": "SZL_STEERING_ANGLE_FAST", "module": "SZL", "dir": "BUS_BROADCAST", "cycle_ms": 200, "status": "REAL_CAR_LOG_ONLY"},
    0x0CE: {"name": "DSC_WHEEL_SPEEDS_4CH", "module": "DSC/ABS", "dir": "BUS_BROADCAST", "cycle_ms": 100, "status": "REAL_CAR_LOG_ONLY"},
    0x0D7: {"name": "MRS_AIRBAG_ALIVE", "module": "MRS/ACSM", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x0F2: {"name": "CAS_REMOTE_KEY_STATUS", "module": "CAS", "dir": "BUS_BROADCAST", "cycle_ms": 10000, "status": "REAL_CAR_LOG_ONLY"},
    0x12F: {"name": "DME_OPERATING_STATUS", "module": "DME/DDE", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x130: {"name": "CAS_TERMINAL_15_IGNITION", "module": "CAS", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x175: {"name": "DSC_BRAKE_PRESSURE_STATUS", "module": "DSC/ABS", "dir": "BUS_BROADCAST", "cycle_ms": 100, "status": "REAL_CAR_LOG_ONLY"},
    0x193: {"name": "DSC_CRUISE_LCI_STATUS", "module": "DSC/SZL", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "FIRMWARE_TX_CODED"},
    0x19E: {"name": "DSC_ABS_STATUS_FRAME", "module": "DSC/ABS", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x1A0: {"name": "DSC_VEHICLE_DYNAMICS_SPD", "module": "DSC/ABS", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x1A6: {"name": "DSC_WHEEL_PULSE_SPEEDO", "module": "DSC/ABS", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x1B4: {"name": "KOMBI_DISPLAY_SPEED_HB_ECHO", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 100, "status": "VERIFIED_BIDIR_RX"},
    0x1B5: {"name": "IHKA_AUX_HEAT_STATUS", "module": "IHKA", "dir": "BUS_BROADCAST", "cycle_ms": 1000, "status": "REAL_CAR_LOG_ONLY"},
    0x1B6: {"name": "DME_ENG_HEAT_MANAGEMENT", "module": "DME", "dir": "BUS_BROADCAST", "cycle_ms": 1000, "status": "REAL_CAR_LOG_ONLY"},
    0x1C6: {"name": "PDC_PARK_DISTANCE_STATUS", "module": "PDC", "dir": "BUS_BROADCAST", "cycle_ms": 2000, "status": "REAL_CAR_LOG_ONLY"},
    0x1D0: {"name": "DME_TEMPS_AND_FUEL_INJ", "module": "DME/DDE", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x1D2: {"name": "EGS_GEARBOX_PRNDM_DISPLAY", "module": "EGS/DKG", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "FIRMWARE_TX_CODED"},
    0x1D6: {"name": "MFL_STEERING_WHEEL_BUTTONS", "module": "SZL/MFL", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BY_DUMP"},
    0x1EE: {"name": "FRM_STALK_HIGH_BEAM_FLASH", "module": "FRM", "dir": "BUS_BROADCAST", "cycle_ms": 1000, "status": "REAL_CAR_LOG_ONLY"},
    0x1F6: {"name": "FRM_TURN_SIGNALS_HAZARD", "module": "FRM", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x1FB: {"name": "EPS_LCI_STEERING_KEEPALIVE", "module": "EPS", "dir": "TX_TO_KOMBI", "cycle_ms": 100, "status": "VERIFIED_ON_BENCH"},
    0x200: {"name": "DSC_CRUISE_PRELCI_ALT", "module": "DSC/SZL", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x202: {"name": "IHKA_KOMBI_BACKLIGHT_DIMMER", "module": "KOMBI/IHKA", "dir": "BIDIR_TX_RX", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x205: {"name": "Acoustic_request_Kombi", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 500, "status": "VERIFIED_BIDIR_RX"},
    0x21A: {"name": "FRM_EXTERIOR_LIGHTS_STATUS", "module": "FRM", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x26E: {"name": "CAS_IGNITION_KEY_STATUS", "module": "CAS", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x2A6: {"name": "WiperSwitch", "module": "SZL/JBE", "dir": "BUS_BROADCAST", "cycle_ms": 1000, "status": "DBC_MAPPED"},
    0x2BA: {"name": "Stopwatch", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x2C0: {"name": "KOMBI_AMBIENT_LIGHT_SENSOR", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 10000, "status": "VERIFIED_BIDIR_RX"},
    0x2CA: {"name": "KOMBI_OUTSIDE_AIR_TEMP", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x2F3: {"name": "DME_MANUAL_SHIFT_ARROW", "module": "DME", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "FIRMWARE_TX_CODED"},
    0x2F7: {"name": "Units_KOMBI", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 100, "status": "VERIFIED_BIDIR_RX"},
    0x2F8: {"name": "KOMBI_TIME_DATE_BROADCAST", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x311: {"name": "Refill_quantity", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x328: {"name": "Relativzeit_UptimeSec", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x330: {"name": "Range_Mileage_KOMBI", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 10000, "status": "VERIFIED_BIDIR_RX"},
    0x332: {"name": "KOMBI_DIAG_HEARTBEAT_DATA", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "DBC_MAPPED"},
    0x336: {"name": "Display_check_control_roll", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 2000, "status": "VERIFIED_BIDIR_RX"},
    0x338: {"name": "KOMBI_CHECK_CONTROL_ACK", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x349: {"name": "JBE_DUAL_FUEL_SENDERS_RAW", "module": "JBE/EKP", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x34F: {"name": "JBE_HANDBRAKE_SWITCH", "module": "JBE/CAS", "dir": "TX_TO_KOMBI", "cycle_ms": 200, "status": "VERIFIED_ON_BENCH"},
    0x35C: {"name": "Status_onboard_computer", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x35E: {"name": "OBC_trip_data", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x360: {"name": "OBC_start_of_journey", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x362: {"name": "OBC_average_values", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x364: {"name": "OBC_arrival_data", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x366: {"name": "Display_external_temp_range", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 5000, "status": "VERIFIED_BIDIR_RX"},
    0x367: {"name": "Control_CBS_service_display", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 2000, "status": "VERIFIED_BIDIR_RX"},
    0x380: {"name": "CAS_VIN_ASCII_BROADCAST", "module": "CAS", "dir": "BUS_BROADCAST", "cycle_ms": 10000, "status": "DBC_MAPPED"},
    0x381: {"name": "DME_CBS_OIL_LEVEL_STATUS", "module": "DME", "dir": "TX_TO_KOMBI", "cycle_ms": 5000, "status": "FIRMWARE_TX_CODED"},
    0x394: {"name": "RDA_request_data_storage", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 200, "status": "VERIFIED_BIDIR_RX"},
    0x39E: {"name": "CIC_TIME_DATE_SET", "module": "CIC/CCC", "dir": "TX_TO_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_ON_BENCH"},
    0x4E0: {"name": "KOMBI_OSEK_NM_ALIVE_0x60", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x592: {"name": "KOMBI_CHECK_CONTROL_MSG", "module": "MULTI", "dir": "TX_TO_KOMBI", "cycle_ms": 500, "status": "VERIFIED_ON_BENCH"},
    0x5E0: {"name": "ServicesKOMBI", "module": "KOMBI", "dir": "RX_FROM_KOMBI", "cycle_ms": 1000, "status": "VERIFIED_BIDIR_RX"},
    0x612: {"name": "KWP2000_DME_DIAG_RESP", "module": "DME", "dir": "DIAG_RX", "cycle_ms": 0, "status": "REAL_CAR_LOG_ONLY"},
    0x660: {"name": "KWP2000_KOMBI_DIAG_RESP", "module": "KOMBI", "dir": "DIAG_RX", "cycle_ms": 0, "status": "VERIFIED_BIDIR_RX"},
    0x6F1: {"name": "KWP2000_TESTER_DIAG_REQ", "module": "TESTER", "dir": "DIAG_TX", "cycle_ms": 0, "status": "VERIFIED_BIDIR_TX"},
    0x7C3: {"name": "UNKNOWN_DIAG_TELEMETRY_7C3", "module": "ECU", "dir": "BUS_BROADCAST", "cycle_ms": 0, "status": "REAL_CAR_LOG_ONLY"},
}

CC_ID_NAMES: Dict[int, str] = {
    19: "BOOT_OPEN", 21: "FIX_CAR", 24: "YELLOW_WARNING", 26: "CRUISE_CONTROL_FAULT",
    28: "OIL_LEVEL_LOW", 31: "CHECK_ENGINE_EMISSIONS", 34: "CHECK_ENGINE",
    35: "DTC_DOUBLE_EXCL", 36: "DSC_TRIANGLE_DOUBLE", 37: "YELLOW_TRIANGLE",
    39: "OVERHEAT_RED", 40: "START_FOOT_BRAKE", 41: "RED_TRIANGLE",
    42: "ABS_DSC_BRAKE_FAULT", 43: "SUSPENSION_WARNING", 49: "PARTICLE_FILTER",
    50: "TIRE_PRESSURE_YELLOW", 62: "LIMIT_RED", 63: "TIRE_PRESSURE_RED",
    69: "CRUISE_WARNING", 73: "STEERING_EPS_FAULT", 78: "LIMIT_YELLOW",
    79: "COLD_WEATHER_SNOWFLAKE", 97: "MRS_AIRBAG_SEATBELT_FAULT",
    104: "GEARBOX_TEMP_YELLOW", 105: "GEARBOX_TEMP_RED",
    139: "TIRE_FL_LOW", 140: "TIRE_RR_LOW", 141: "TIRE_RL_LOW", 143: "TIRE_FR_LOW",
    147: "TIRE_ALL_LOW", 161: "BATTERY_YELLOW", 162: "ALARM_EXCL",
    166: "COOLANT_LOW", 169: "EXCLAMATION_YELLOW", 184: "DTC_BLINKING",
    207: "CENTRAL_ELECTRONICS_FAILURE", 212: "OIL_PRESSURE_RED", 213: "BATTERY_RED",
    215: "DSC_SYMBOL", 244: "FOOT_TO_BRAKE", 257: "OVERHEAT_YELLOW", 275: "FUEL_LOW",
    281: "SERVICE_CAR_ON_LIFT", 282: "CAR_AHEAD_YELLOW", 283: "CAR_AHEAD_RED",
    286: "KOMBI_INIT_ALERT_286", 288: "GEARBOX_ISSUE_YELLOW", 299: "SOS_TELEMATICS_FAULT", 302: "CAR_CAN_ROLL",
    308: "BRAKE_FLUID_RED", 349: "AUTO_GEARBOX_YELLOW", 353: "BRAKES_HOT",
    357: "DTC_SYMBOL_ONLY", 446: "CHECKERED_FLAG", 508: "ALARM_LIGHT",
    640: "ADBLUE_RED", 643: "ADBLUE_YELLOW", 673: "DSC_OFF",
    715: "DOOR_OPEN_LEFT", 716: "DOOR_OPEN_RIGHT",
}


def _load_dbc_fallback() -> Dict[int, Dict[str, Any]]:
    dbc_map: Dict[int, Dict[str, Any]] = {}
    inet_dir = PROJECT_DIR / "Sources" / "Internet_Research"
    for fn in ["nberlette_bmw_e90.dbc", "opendbc_bmw_e9x_e8x_new.dbc"]:
        fp = inet_dir / fn
        if not fp.exists():
            continue
        for line in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^BO_\s+(\d+)\s+([^:]+):\s*(\d+)\s+(\S+)", line)
            if m:
                cid = int(m.group(1))
                if cid < 0x800 and cid not in dbc_map:
                    dbc_map[cid] = {
                        "name": m.group(2).strip(),
                        "module": m.group(4).strip(),
                        "dir": "BUS_BROADCAST",
                        "cycle_ms": 0,
                        "status": "DBC_MAPPED",
                    }
    return dbc_map


DBC_FALLBACK = _load_dbc_fallback()


def get_id_meta(can_id: int) -> Dict[str, Any]:
    if can_id in CAN_ID_NAMES:
        return CAN_ID_NAMES[can_id]
    if can_id in DBC_FALLBACK:
        return DBC_FALLBACK[can_id]
    if 0x480 <= can_id <= 0x4FF:
        return {
            "name": f"OSEK_NM_ALIVE_NODE_0x{can_id:03X}",
            "module": f"NM_0x{can_id - 0x480:02X}",
            "dir": "BUS_BROADCAST",
            "cycle_ms": 1000,
            "status": "REAL_CAR_LOG_ONLY",
        }
    if 0x580 <= can_id <= 0x5FF:
        return {
            "name": f"CHECK_CONTROL_OR_CBS_0x{can_id:03X}",
            "module": f"ECU_0x{can_id - 0x580:02X}",
            "dir": "BUS_BROADCAST",
            "cycle_ms": 1000,
            "status": "REAL_CAR_LOG_ONLY",
        }
    return {
        "name": f"KCAN_UNMAPPED_0x{can_id:03X}",
        "module": "UNKNOWN",
        "dir": "BUS_BROADCAST",
        "cycle_ms": 0,
        "status": "REAL_CAR_LOG_ONLY",
    }


def decode_frame(can_id: int, data: List[int]) -> str:
    n = len(data)
    if can_id == 0x130 and n >= 5:
        b0 = data[0]
        state = {0x45: "IGN_RUN", 0x55: "IGN_ON", 0x41: "IGN_ACC", 0x00: "IGN_OFF"}.get(b0, f"0x{b0:02X}")
        return f"Term15={state} cnt=0x{data[4]:02X}"
    if can_id == 0x0AA and n >= 6:
        rpm = (data[4] | (data[5] << 8)) / 4.0
        return f"RPM={rpm:.0f}"
    if can_id == 0x1A0 and n >= 8:
        spd = (data[0] | ((data[1] & 0x0F) << 8)) / 10.0
        return f"DynSpeed={spd:.1f}km/h alive={(data[6]>>4)&0xF} csum=0x{data[7]:02X}"
    if can_id == 0x1A6 and n >= 8:
        p1 = data[0] | (data[1] << 8)
        tk = data[6] | ((data[7] & 0x0F) << 8)
        return f"WheelPulseCnt={p1} Tick={tk}"
    if can_id == 0x1B4 and n >= 6:
        raw_spd = ((data[1] & 0x0F) << 8) | data[0]
        mph = raw_spd / 16.0
        kmh = mph * 1.60934
        hb = "ON" if (data[5] & 0x02) else "OFF"
        return f"KombiEcho={mph:.1f}mph({kmh:.1f}km/h) Handbrake={hb}"
    if can_id == 0x1D0 and n >= 6:
        water = data[0] - 48
        oil = data[1] - 48
        inj = data[4] | (data[5] << 8)
        return f"Water={water}C Oil={oil}C Alive=0x{data[2]:02X} InjCnt={inj}"
    if can_id == 0x349 and n >= 4:
        l_raw = data[0] | (data[1] << 8)
        r_raw = data[2] | (data[3] << 8)
        return f"FuelRaw_L={l_raw} FuelRaw_R={r_raw}"
    if can_id == 0x21A and n >= 1:
        b0 = data[0]
        flags = []
        if b0 & 0x01: flags.append("LOW")
        if b0 & 0x02: flags.append("HIGH")
        if b0 & 0x04: flags.append("BACKLIGHT")
        if b0 & 0x20: flags.append("FFOG")
        if b0 & 0x40: flags.append("RFOG")
        if b0 & 0x80: flags.append("BRAKE")
        return "Lights=" + ("|".join(flags) if flags else "OFF")
    if can_id == 0x202 and n >= 1:
        return f"Dimmer={data[0]}/253"
    if can_id == 0x1F6 and n >= 2:
        ind = {0x80: "OFF", 0x91: "LEFT", 0xA1: "RIGHT", 0xB1: "HAZARD"}.get(data[0], f"0x{data[0]:02X}")
        return f"Indicator={ind} phase=0x{data[1]:02X}"
    if can_id == 0x1FB and n >= 2:
        return f"EPS_LCI_Alive={data[0] & 0x0F} b0=0x{data[0]:02X} b1=0x{data[1]:02X}"
    if can_id == 0x34F and n >= 1:
        return f"Handbrake={'ON' if data[0] == 0xFE else 'OFF'}"
    if can_id == 0x1D2 and n >= 5:
        g = {0xE1: "P", 0xD2: "R", 0xB4: "N", 0x78: "D/M", 0xF0: "OFF"}.get(data[0], f"0x{data[0]:02X}")
        return f"Gear={g} b1=0x{data[1]:02X} b4=0x{data[4]:02X}"
    if can_id == 0x2CA and n >= 1:
        if data[0] == 0xFF:
            return "OutsideTemp=OPEN(-40C/no_sensor)"
        return f"OutsideTemp={(data[0]/2.0)-40.0:.1f}C"
    if can_id == 0x205 and n >= 1:
        chime = "CHIME_ON" if data[0] == 0xF1 else ("CHIME_OFF" if data[0] == 0xF0 else f"0x{data[0]:02X}")
        return f"Acoustic={chime} raw=0x{data[0]:02X}"
    if can_id == 0x328 and n >= 2:
        sec = data[0] | (data[1] << 8)
        return f"KombiUptimeSec={sec}s"
    if can_id == 0x35E and n >= 4:
        return f"OBC_JourneyMin={data[2]}min b3=0x{data[3]:02X}"
    if can_id == 0x366 and n >= 2:
        if data[0] == 0xFF:
            return f"ExtDisplayTemp=OPEN status=0x{data[1]:02X}"
        return f"ExtDisplayTemp={(data[0]/2.0)-40.0:.1f}C status=0x{data[1]:02X}"
    if can_id == 0x336 and n >= 5:
        cc1 = data[1] | (data[2] << 8)
        cc2 = data[3] | (data[4] << 8)
        cc3 = (data[5] | (data[6] << 8)) if n >= 7 else 0xFFFE
        parts = [f"{cc1}({CC_ID_NAMES.get(cc1,'-')})", f"{cc2}({CC_ID_NAMES.get(cc2,'-')})"]
        if cc3 not in (0xFEFE, 0xFFFE, 0xFFFF):
            parts.append(f"{cc3}({CC_ID_NAMES.get(cc3,'-')})")
        return f"ActiveCC[p=0x{data[0]:02X}]=[{','.join(parts)}]"
    if can_id == 0x338 and n >= 4:
        cc_id = data[0] | (data[1] << 8)
        st_map = {
            0x01: "ACK_CLEAR", 0x02: "ACTIVE", 0x04: "CHECK_MENU_VIEW",
            0x08: "BLINK_ON", 0x10: "POPUP_TEXT", 0x12: "POPUP_BLINK",
            0x20: "BG_HOLD", 0x21: "MENU_HOLD", 0x22: "BG_ACTIVE",
            0x24: "CHECK_BLINK", 0x28: "BLINK_ALT",
        }
        st_lbl = st_map.get(data[2], f"0x{data[2]:02X}")
        extra = ""
        if n >= 8 and data[4] != 0x00 and (data[4] & 0xF0) in (0x10, 0x20, 0x30):
            txt = bytes(b for b in data[5:8] if b != 0xFE).decode("latin1", errors="replace")
            extra = f" frame={data[4]&0xF}/{data[4]>>4} text={txt!r}"
        return f"CC_ACK_ID={cc_id}({CC_ID_NAMES.get(cc_id, 'UNK')}) state=0x{data[2]:02X}({st_lbl}){extra}"
    if can_id == 0x5E0 and n >= 4:
        if data[0] == 0x01 and data[1] == 0x03:
            return f"ServicesMenuEvent=0x{data[2]:02X}"
        if data[0] == 0x11:
            return f"ServicesKeepalive seq={data[3]}"
        return f"ServicesStatus b0=0x{data[0]:02X} b1=0x{data[1]:02X} b3=0x{data[3]:02X}"
    if can_id == 0x592 and n >= 4:
        cc_id = data[1] | (data[2] << 8)
        state = "ON" if data[3] == 0x31 else ("OFF" if data[3] == 0x30 else f"0x{data[3]:02X}")
        cname = CC_ID_NAMES.get(cc_id, f"CC_{cc_id}")
        return f"CheckCtrl={cname}({cc_id})->{state}"
    if can_id in (0x39E, 0x2F8) and n >= 7:
        yr = data[5] | (data[6] << 8)
        return f"DateTime={data[0]:02d}:{data[1]:02d}:{data[2]:02d} {data[3]:02d}.{data[4]>>4:02d}.{yr}"
    if can_id == 0x330 and n >= 8:
        rng = (data[6] | (data[7] << 8)) / 16.0
        return f"Range={rng:.0f}km AvgFuel={data[3]}"
    if can_id == 0x6F1 and n >= 3:
        return f"KWP_REQ addr=0x{data[0]:02X} sid=0x{data[2]:02X}"
    if can_id in (0x660, 0x612) and n >= 3:
        return f"KWP_RESP src=0x{can_id:03X} to=0x{data[0]:02X} pci=0x{data[1]:02X} b2=0x{data[2]:02X}"
    return "RAW_PAYLOAD"


class E90SessionLogger:
    """Simultaneous .log, .csv, .jsonl, and SQLite logger for BMW E90 K-CAN."""

    def __init__(self, session_name: str, source_mode: str, db_path: Optional[Path] = DB_PATH):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_id = f"{session_name}_{ts}"
        self.source_mode = source_mode
        self.started_at = datetime.now().isoformat(timespec="seconds")

        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        self.log_path = LOGS_DIR / f"{self.session_id}_raw_named.log"
        self.csv_path = LOGS_DIR / f"{self.session_id}_frames.csv"
        self.jsonl_path = LOGS_DIR / f"{self.session_id}_events.jsonl"

        self.f_log = self.log_path.open("w", encoding="utf-8")
        self.f_csv = self.csv_path.open("w", newline="", encoding="utf-8")
        self.f_jsonl = self.jsonl_path.open("w", encoding="utf-8")
        self.csv_writer = csv.writer(self.f_csv)
        self.csv_writer.writerow([
            "seq", "timestamp", "bus_ms", "can_id_hex", "signal_name",
            "module", "direction", "dlc", "raw_hex", "decoded_value", "verification_status"
        ])

        self.seq = 0
        self.id_counts: Counter = Counter()
        self.events_count = 0
        self.db_conn: Optional[sqlite3.Connection] = None
        if db_path is not None and db_path.exists():
            self.db_conn = sqlite3.connect(str(db_path))
            self.db_conn.execute(
                "INSERT OR REPLACE INTO sessions (session_id, started_at, source_mode, port, bitrate_kbps, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (self.session_id, self.started_at, source_mode, "COMx", 100, f"Logged by e90_can_logger.py ({session_name})")
            )

        self.f_log.write(f"========================================================================\n")
        self.f_log.write(f"BMW E90/E91 KOMBI RAW + NAMED CAN LOGGER\n")
        self.f_log.write(f"Session: {self.session_id} | Mode: {source_mode} | Started: {self.started_at}\n")
        self.f_log.write(f"========================================================================\n")

    def log_frame(self, bus_ms: str, can_id: int, data: List[int], timestamp: Optional[str] = None) -> None:
        self.seq += 1
        ts = timestamp or datetime.now().isoformat(timespec="milliseconds")
        meta = get_id_meta(can_id)
        id_hex = f"0x{can_id:03X}"
        raw_hex = " ".join(f"{b:02X}" for b in data)
        decoded = decode_frame(can_id, data)
        self.id_counts[id_hex] += 1

        self.f_log.write(
            f"[{self.seq:06d}] {ts} | bus={bus_ms:>8s} | {id_hex} | {meta['name']:<28s} | "
            f"{meta['module']:<8s} | [{len(data)}] {raw_hex:<23s} | {decoded}\n"
        )
        self.csv_writer.writerow([
            self.seq, ts, bus_ms, id_hex, meta["name"], meta["module"],
            meta["dir"], len(data), raw_hex, decoded, meta["status"]
        ])
        self.f_jsonl.write(json.dumps({
            "seq": self.seq, "ts": ts, "bus_ms": bus_ms, "can_id": id_hex,
            "name": meta["name"], "module": meta["module"], "dir": meta["dir"],
            "dlc": len(data), "raw_hex": raw_hex, "decoded": decoded, "status": meta["status"]
        }) + "\n")

        if self.db_conn is not None:
            self.db_conn.execute(
                "INSERT INTO can_frames_raw (session_id, seq, host_ts, bus_ms, can_id_hex, signal_name, dlc, raw_hex, decoded_text) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (self.session_id, self.seq, ts, bus_ms, id_hex, meta["name"], len(data), raw_hex, decoded)
            )

    def log_serial_event(self, kind: str, line: str) -> None:
        self.events_count += 1
        ts = datetime.now().isoformat(timespec="milliseconds")
        self.f_log.write(f"[SERIAL {kind:<10s}] {ts} | {line}\n")
        self.f_jsonl.write(json.dumps({"event": kind, "ts": ts, "line": line}) + "\n")

    def close(self) -> Dict[str, Any]:
        ended_at = datetime.now().isoformat(timespec="seconds")
        summary = {
            "session_id": self.session_id,
            "frames_logged": self.seq,
            "unique_can_ids": len(self.id_counts),
            "serial_events": self.events_count,
            "log_path": str(self.log_path),
            "csv_path": str(self.csv_path),
            "jsonl_path": str(self.jsonl_path),
        }
        self.f_log.write(f"\n--- SESSION END {ended_at} | frames={self.seq} unique_ids={len(self.id_counts)} events={self.events_count} ---\n")
        self.f_log.close()
        self.f_csv.close()
        self.f_jsonl.close()
        if self.db_conn is not None:
            self.db_conn.execute(
                "UPDATE sessions SET ended_at=?, total_frames=?, unique_ids=? WHERE session_id=?",
                (ended_at, self.seq, len(self.id_counts), self.session_id)
            )
            self.db_conn.commit()
            self.db_conn.close()
        return summary


def run_live(args: argparse.Namespace) -> None:
    if serial is None:
        raise RuntimeError("pyserial is required for --live mode (pip install pyserial)")

    ser = serial.Serial()
    ser.port = args.port
    ser.baudrate = args.baud
    ser.timeout = 0.2
    if args.no_reset:
        ser.dtr = False
        ser.rts = False
    ser.open()
    time.sleep(0.3 if args.no_reset else 1.8)
    ser.read_all()

    logger = E90SessionLogger(args.name, f"LIVE_SERIAL_{args.port}")
    try:
        ser.write(f"sniff {args.sniff}\n".encode())
        time.sleep(0.15)
        ser.write(b"status\n")
        for cmd in args.cmd:
            time.sleep(0.15)
            ser.write((cmd.strip() + "\n").encode())
            logger.log_serial_event("TX_CLI", cmd.strip())

        t_end = time.time() + args.duration
        rx_re = re.compile(r"^RX\s+0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$")
        status_re = re.compile(
            r"\[STATUS\]\s+mode=(\d+)\s+ign=(\d+)\s+rpm=(\d+)\s+kmh=(\d+)\s+fuel=(\d+)%\s+temp=(-?\d+)C\s+gear=(\S+)\s+ind=(\d+)\s+hb=(\d+)\s+low=(\d+)\s+high=(\d+)"
        )
        while time.time() < t_end:
            if args.stop_file and Path(args.stop_file).exists():
                logger.log_serial_event("STOP_FLAG", f"Detected {args.stop_file}")
                break
            raw = ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw:
                continue
            m = rx_re.match(raw)
            if m:
                cid = int(m.group(1), 16)
                bs = [int(x, 16) for x in m.group(3).split()[: int(m.group(2))]]
                logger.log_frame(f"{int(time.time()*1000)%1000000}", cid, bs)
            else:
                logger.log_serial_event("RX_LINE", raw)
                sm = status_re.search(raw)
                if sm and args.synthesize_tx:
                    # Record equivalent canonical TX state frames from live firmware state
                    ign = int(sm.group(2))
                    rpm = int(sm.group(3))
                    kmh = int(sm.group(4))
                    fuel = int(sm.group(5))
                    ind = int(sm.group(8))
                    hb = int(sm.group(9))
                    low = int(sm.group(10))
                    high = int(sm.group(11))
                    b0_ign = {0: 0x00, 1: 0x41, 2: 0x55, 3: 0x45}.get(ign, 0x45)
                    logger.log_frame("TX_STATE", 0x130, [b0_ign, 0x42, 0x69, 0x8F, 0xE2])
                    rv = rpm * 4
                    logger.log_frame("TX_STATE", 0x0AA, [0x5F, 0x59, 0xFF, 0x00, rv & 0xFF, rv >> 8, 0x80, 0x99])
                    logger.log_frame("TX_STATE", 0x1F6, [{0: 0x80, 1: 0x91, 2: 0xA1, 3: 0xB1}.get(ind, 0x80), 0xF0 if ind == 0 else 0xF1])
                    logger.log_frame("TX_STATE", 0x34F, [0xFE if hb else 0xFD, 0xFF])
                    lb = (0x05 if low else 0x00) | (0x06 if high else 0x00)
                    logger.log_frame("TX_STATE", 0x21A, [lb, 0x00, 0xF7])
                    logger.log_frame("TX_STATE", 0x1A0, [(kmh * 10) & 0xFF, 0x80 | (((kmh * 10) >> 8) & 0x0F), 0, 0, 0, 0, 0, 0])
                    logger.log_frame("TX_STATE", 0x349, [int(625 + fuel * 80) & 0xFF, int(625 + fuel * 80) >> 8, int(950 + fuel * 70) & 0xFF, int(950 + fuel * 70) >> 8, 0])

        ser.write(b"status\n")
        ser.write(b"sniff 1\n")
        time.sleep(0.25)
        for line in ser.read_all().decode("utf-8", errors="ignore").splitlines():
            if line.strip():
                logger.log_serial_event("FINAL", line.strip())
    finally:
        ser.close()
        res = logger.close()
        print(json.dumps(res, indent=2))


def run_parse_dump(args: argparse.Namespace) -> None:
    fp = Path(args.parse_dump)
    if not fp.exists():
        raise FileNotFoundError(fp)
    logger = E90SessionLogger(args.name, f"DUMP_PARSE_{fp.name}")
    try:
        with fp.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("Time"):
                    continue
                parts = s.split()
                if len(parts) < 4:
                    continue
                try:
                    bus_ms = parts[0]
                    cid = int(parts[1], 16)
                    dlc = int(parts[2])
                    bs = [int(x, 16) for x in parts[3 : 3 + dlc]]
                    logger.log_frame(bus_ms, cid, bs)
                except Exception:
                    continue
    finally:
        res = logger.close()
        print(json.dumps(res, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description="BMW E90 KOMBI Raw & Named CAN Data Logger")
    ap.add_argument("--live", action="store_true", help="Capture live serial telemetry & CAN frames from COM port")
    ap.add_argument("--parse-dump", type=str, help="Parse a real K-CAN dump (.txt or .trc)")
    ap.add_argument("--port", default="COMx")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--sniff", type=int, default=2, choices=[0, 1, 2])
    ap.add_argument("--no-reset", action="store_true", default=True)
    ap.add_argument("--synthesize-tx", action="store_true", default=True)
    ap.add_argument("--no-synthesize-tx", dest="synthesize_tx", action="store_false")
    ap.add_argument("--stop-file", type=str, default=None)
    ap.add_argument("--cmd", action="append", default=[])
    ap.add_argument("--name", default="e90_kombi_capture")
    args = ap.parse_args()

    if args.live:
        run_live(args)
    elif args.parse_dump:
        run_parse_dump(args)
    else:
        ap.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
