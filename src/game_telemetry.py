"""
Universal Game Telemetry Receiver & Normalizer for BMW E90 KOMBI Studio.

Supports 3 live telemetry backends with zero external dependencies (stdlib only):
  1. BeamNG.drive Direct (Simultaneous UDP :9999 SimHubExtras v2 + UDP :4444 Stock OutGauge)
     - Works with ANY BeamNG vehicle (ICE, Diesel, Hybrid, EV, Air-cooled, Trucks, Mods).
  2. SimHub Live HTTP API (http://127.0.0.1:8888/api/GetGamedata)
     - Works with ETS2, ATS, Assetto Corsa, ACC, Forza, iRacing, Dirt Rally, or BeamNG via SimHub.
  3. Built-In Road Driving Simulation Loop (bench demo without any running game).
"""

from __future__ import annotations

import ctypes
import json
import math
import socket
import struct
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from PySide6.QtCore import QThread, Signal


# ---------------------------------------------------------------------------
# BeamNG OutGauge Binary Layout (92 / 96 bytes, Little-Endian)
# ---------------------------------------------------------------------------
_OUTGAUGE_FMT96 = "<I4sHbB7fII3f16s16si"
_OUTGAUGE_FMT92 = "<I4sHbB7fII3f16s16s"
_OUTGAUGE_SZ96 = struct.calcsize(_OUTGAUGE_FMT96)
_OUTGAUGE_SZ92 = struct.calcsize(_OUTGAUGE_FMT92)

DL_SHIFT     = 1 << 0
DL_FULLBEAM  = 1 << 1
DL_HANDBRAKE = 1 << 2
DL_TC        = 1 << 4
DL_SIGNAL_L  = 1 << 5
DL_SIGNAL_R  = 1 << 6
DL_OILWARN   = 1 << 8
DL_BATTERY   = 1 << 9
DL_ABS       = 1 << 10


# ---------------------------------------------------------------------------
# SimHub Extras (UDP :9999) C-Struct Layout
# ---------------------------------------------------------------------------
class SimHubExtrasPacket(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("magic", ctypes.c_char * 8),
        ("timeStamp", ctypes.c_float),
        ("vehicleName", ctypes.c_char * 256),
        ("vehicleModel", ctypes.c_char * 256),
        ("vehicleConfig", ctypes.c_char * 256),

        ("idle_rpm", ctypes.c_float),
        ("max_rpm", ctypes.c_float),
        ("gear", ctypes.c_int32),
        ("max_gears", ctypes.c_int32),
        ("gearboxGrinding", ctypes.c_int32),

        ("speed", ctypes.c_float),
        ("rpm", ctypes.c_float),
        ("turbo", ctypes.c_float),
        ("turboMax", ctypes.c_float),
        ("engTemp", ctypes.c_float),
        ("fuel", ctypes.c_float),
        ("oilTemp", ctypes.c_float),
        ("waterTemp", ctypes.c_float),
        ("fuelCapacity", ctypes.c_float),
        ("fuelVolume", ctypes.c_float),
        ("engineLoad", ctypes.c_float),
        ("ignitionOn", ctypes.c_int32),

        ("light_HighBeam", ctypes.c_int32),
        ("light_Parkingbrake", ctypes.c_int32),
        ("light_Signal_L", ctypes.c_int32),
        ("light_Signal_R", ctypes.c_int32),
        ("light_Abs", ctypes.c_int32),
        ("light_Oil", ctypes.c_int32),
        ("light_EngineRunning", ctypes.c_int32),
        ("light_TC", ctypes.c_int32),
        ("light_Shift", ctypes.c_int32),
        ("light_HazardEnabled", ctypes.c_int32),
        ("light_LowHighBeam", ctypes.c_int32),
        ("light_LowBeam", ctypes.c_int32),
        ("light_Fog", ctypes.c_int32),

        ("input_throttle", ctypes.c_float),
        ("input_brake", ctypes.c_float),
        ("input_clutch", ctypes.c_float),
        ("input_parkingBrake", ctypes.c_float),
        ("input_steeringPercent", ctypes.c_float),

        ("posX", ctypes.c_float), ("posY", ctypes.c_float), ("posZ", ctypes.c_float),
        ("velX", ctypes.c_float), ("velY", ctypes.c_float), ("velZ", ctypes.c_float),
        ("accX", ctypes.c_float), ("accY", ctypes.c_float), ("accZ", ctypes.c_float),
        ("upVecX", ctypes.c_float), ("upVecY", ctypes.c_float), ("upVecZ", ctypes.c_float),
        ("forwardVecX", ctypes.c_float), ("forwardVecY", ctypes.c_float), ("forwardVecZ", ctypes.c_float),
        ("rollPos", ctypes.c_float), ("pitchPos", ctypes.c_float), ("yawPos", ctypes.c_float),
        ("rollRate", ctypes.c_float), ("pitchRate", ctypes.c_float), ("yawRate", ctypes.c_float),
        ("rollAcc", ctypes.c_float), ("pitchAcc", ctypes.c_float), ("yawAcc", ctypes.c_float),

        ("suspension_position_fl", ctypes.c_float), ("suspension_position_fr", ctypes.c_float),
        ("suspension_position_rl", ctypes.c_float), ("suspension_position_rr", ctypes.c_float),
        ("suspension_velocity_fl", ctypes.c_float), ("suspension_velocity_fr", ctypes.c_float),
        ("suspension_velocity_rl", ctypes.c_float), ("suspension_velocity_rr", ctypes.c_float),
        ("suspension_acceleration_fl", ctypes.c_float), ("suspension_acceleration_fr", ctypes.c_float),
        ("suspension_acceleration_rl", ctypes.c_float), ("suspension_acceleration_rr", ctypes.c_float),

        ("wheel_slip_fl", ctypes.c_float), ("wheel_slip_fr", ctypes.c_float),
        ("wheel_slip_rl", ctypes.c_float), ("wheel_slip_rr", ctypes.c_float),
        ("wheel_RPS_fl", ctypes.c_float), ("wheel_RPS_fr", ctypes.c_float),
        ("wheel_RPS_rl", ctypes.c_float), ("wheel_RPS_rr", ctypes.c_float),
        ("wheel_speed_fl", ctypes.c_float), ("wheel_speed_fr", ctypes.c_float),
        ("wheel_speed_rl", ctypes.c_float), ("wheel_speed_rr", ctypes.c_float),

        ("wheel_isRubberTire_fl", ctypes.c_int32), ("wheel_isRubberTire_fr", ctypes.c_int32),
        ("wheel_isRubberTire_rl", ctypes.c_int32), ("wheel_isRubberTire_rr", ctypes.c_int32),
        ("wheel_contactMaterial_fl", ctypes.c_int32), ("wheel_contactMaterial_fr", ctypes.c_int32),
        ("wheel_contactMaterial_rl", ctypes.c_int32), ("wheel_contactMaterial_rr", ctypes.c_int32),
        ("wheel_isDeflated_fl", ctypes.c_int32), ("wheel_isDeflated_fr", ctypes.c_int32),
        ("wheel_isDeflated_rl", ctypes.c_int32), ("wheel_isDeflated_rr", ctypes.c_int32),

        ("wheel_contactDepth_fl", ctypes.c_float), ("wheel_contactDepth_fr", ctypes.c_float),
        ("wheel_contactDepth_rl", ctypes.c_float), ("wheel_contactDepth_rr", ctypes.c_float),
        ("brake_surfaceTemperature_fl", ctypes.c_float), ("brake_surfaceTemperature_fr", ctypes.c_float),
        ("brake_surfaceTemperature_rl", ctypes.c_float), ("brake_surfaceTemperature_rr", ctypes.c_float),
        ("brake_coreTemperature_fl", ctypes.c_float), ("brake_coreTemperature_fr", ctypes.c_float),
        ("brake_coreTemperature_rl", ctypes.c_float), ("brake_coreTemperature_rr", ctypes.c_float),

        ("check", ctypes.c_int32),
        ("reserved_1", ctypes.c_float),
        ("reserved_2", ctypes.c_float),
        ("reserved_3", ctypes.c_float),
        ("reserved_4", ctypes.c_float),
    ]


_SIMHUB_EXTRAS_SIZE = ctypes.sizeof(SimHubExtrasPacket)


@dataclass
class GameTelemetryState:
    source: str = "IDLE"
    game_name: str = "-"
    vehicle_name: str = "-"
    active: bool = False
    speed_kmh: float = 0.0
    rpm: int = 0
    max_rpm: int = 7000
    fuel_pct: float = 0.0
    water_temp_c: int = 90
    oil_temp_c: int = 90
    fuel_rate_ul_sec: int = 0
    ign_mode: int = 0
    indicators: str = "off"  # off / left / right / hazard
    low_beam: bool = False
    high_beam: bool = False
    front_fog: bool = False
    rear_fog: bool = False
    backlight: bool = False
    brake_light: bool = False
    handbrake: bool = False
    shift_arrow: bool = False
    gear_str: str = "N"
    cruise_on: bool = False
    cruise_kmh: int = 0
    warn_mask: int = 0
    tpms_mask: int = 0
    door_mask: int = 0
    active_cc: Set[int] = field(default_factory=set)

    def to_firmware_line(self, kwp_fuel: bool = True, sync_clock: bool = False, hb: int = 0) -> str:
        spd_x10 = int(max(0, min(3200, round(self.speed_kmh * 10.0))))
        rpm_v = int(max(0, min(8000, self.rpm)))
        fuel_x10 = int(max(0, min(1000, round(self.fuel_pct * 10.0))))
        wt = int(max(-40, min(150, self.water_temp_c)))
        ot = int(max(-40, min(160, self.oil_temp_c)))
        rate = int(max(0, min(30000, self.fuel_rate_ul_sec)))
        ign = int(max(0, min(3, self.ign_mode)))
        ind_map = {"off": 0, "left": 1, "right": 2, "hazard": 3}
        ind_i = ind_map.get(self.indicators, 0)
        lmask = (
            (1 if self.low_beam else 0)
            | ((1 if self.high_beam else 0) << 1)
            | ((1 if self.front_fog else 0) << 2)
            | ((1 if self.rear_fog else 0) << 3)
            | ((1 if self.backlight else 0) << 4)
            | ((1 if self.brake_light else 0) << 5)
            | ((1 if self.handbrake else 0) << 6)
            | ((1 if self.shift_arrow else 0) << 7)
        )
        if sync_clock:
            now = datetime.now()
            return (
                f"$S;{spd_x10};{rpm_v};{fuel_x10};{wt};{ot};{rate};{ign};{ind_i};{lmask};"
                f"{self.gear_str};{1 if self.cruise_on else 0};{max(0, min(250, self.cruise_kmh))};"
                f"{self.warn_mask};{self.tpms_mask};{self.door_mask};"
                f"{now.hour};{now.minute};{now.second};{now.day};{now.month};{now.year};{1 if kwp_fuel else 0}"
            )
        return (
            f"$S;{spd_x10};{rpm_v};{fuel_x10};{wt};{ot};{rate};{ign};{ind_i};{lmask:X};"
            f"{self.gear_str};{1 if self.cruise_on else 0};{max(0, min(250, self.cruise_kmh))};"
            f"{self.warn_mask:X};{self.tpms_mask:X};{self.door_mask:X};{1 if kwp_fuel else 0};{hb & 1}"
        )


def _scale_rpm(rpm_val: float, max_rpm: float, auto_scale: bool) -> int:
    r = max(0.0, float(rpm_val))
    mr = float(max_rpm or 7000.0)
    if auto_scale and mr > 7400.0:
        r = (r / mr) * 7000.0
    return int(max(0, min(7800, round(r))))


def _build_cc_set(warn_mask: int, tpms_mask: int, door_mask: int) -> Set[int]:
    cc: Set[int] = set()
    warn_map = (
        (0, 42), (1, 215), (2, 673), (3, 34), (4, 212), (5, 213),
        (6, 257), (7, 39), (8, 275), (9, 50), (10, 308), (11, 73),
        (12, 288), (13, 79), (14, 19), (15, 37),
    )
    for bit, cid in warn_map:
        if warn_mask & (1 << bit):
            cc.add(cid)
    tpms_map = ((0, 139), (1, 143), (2, 141), (3, 140))
    for bit, cid in tpms_map:
        if tpms_mask & (1 << bit):
            cc.add(cid)
    if door_mask & 0x05:
        cc.add(715)
    if door_mask & 0x0A:
        cc.add(716)
    if door_mask & 0x10:
        cc.add(282)
    if door_mask & 0x20:
        cc.add(19)
    return cc


class GameTelemetryWorker(QThread):
    """Receives live telemetry from BeamNG UDP, SimHub HTTP API, or Demo Loop."""

    telemetry_updated = Signal(object)  # GameTelemetryState
    status_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = False
        self._mode = "beamng_udp"  # "beamng_udp" | "simhub_api" | "demo"
        self._auto_scale_rpm = True
        self._enable_warnings = True
        self._outgauge_port = 4444
        self._extras_port = 9999
        self._simhub_url = "http://127.0.0.1:8888/api/GetGamedata"
        self._blink_hold_l = 0.0
        self._blink_hold_r = 0.0

    def configure(
        self,
        mode: str = "beamng_udp",
        auto_scale_rpm: bool = True,
        enable_warnings: bool = True,
        outgauge_port: int = 4444,
        extras_port: int = 9999,
        simhub_url: str = "http://127.0.0.1:8888/api/GetGamedata",
    ) -> None:
        self._mode = mode
        self._auto_scale_rpm = auto_scale_rpm
        self._enable_warnings = enable_warnings
        self._outgauge_port = int(outgauge_port)
        self._extras_port = int(extras_port)
        self._simhub_url = simhub_url

    def start_stream(self) -> None:
        self._running = True
        if not self.isRunning():
            self.start()

    def stop_stream(self) -> None:
        self._running = False
        self.wait(1200)

    def _debounce_indicators(self, sig_l: bool, sig_r: bool, haz: bool, pulsing: bool) -> str:
        now = time.monotonic()
        if haz or (sig_l and sig_r):
            return "hazard"
        if pulsing:
            if sig_l:
                self._blink_hold_l = now + 0.85
            if sig_r:
                self._blink_hold_r = now + 0.85
            l_on = sig_l or (now < self._blink_hold_l)
            r_on = sig_r or (now < self._blink_hold_r)
        else:
            l_on, r_on = sig_l, sig_r
        if l_on and r_on:
            return "hazard"
        if l_on:
            return "left"
        if r_on:
            return "right"
        return "off"

    def _parse_extras_pkt(self, raw: bytes) -> Optional[GameTelemetryState]:
        if len(raw) < _SIMHUB_EXTRAS_SIZE:
            return None
        pkt = SimHubExtrasPacket.from_buffer_copy(raw[:_SIMHUB_EXTRAS_SIZE])
        if not pkt.magic.startswith(b"magic"):
            return None

        res1 = int(round(pkt.reserved_1)) if pkt.reserved_1 >= 0 else -1
        has_ext = res1 >= 0
        spd_kmh = max(0.0, float(pkt.speed) * 3.6)
        max_rpm = float(pkt.max_rpm) if pkt.max_rpm > 500 else 7000.0
        rpm = _scale_rpm(pkt.rpm, max_rpm, self._auto_scale_rpm)
        fuel_pct = max(0.0, min(100.0, float(pkt.reserved_4) if (has_ext and pkt.reserved_4 > 0) else float(pkt.fuel) * 100.0))
        wt = int(round(pkt.waterTemp if -40 <= pkt.waterTemp <= 200 else 90))
        ot = int(round(pkt.oilTemp if -40 <= pkt.oilTemp <= 200 else wt))

        if has_ext:
            rate_ul = int(max(0, min(30000, round(pkt.reserved_3))))
            ign = (res1 >> 20) & 3
            low_b = bool(res1 & (1 << 5))
            high_b = bool(res1 & (1 << 6))
            ffog = bool(res1 & (1 << 7))
            rfog = bool(res1 & (1 << 8))
            brk_l = bool(res1 & (1 << 9))
            hb = bool(res1 & (1 << 10))
            shft = bool(res1 & (1 << 19))
            cc_on = bool(res1 & (1 << 1))
            cc_kmh = int(max(0, min(250, round(pkt.reserved_2))))
        else:
            load = max(0.0, float(pkt.input_throttle or 0.0))
            rate_ul = int(max(0, min(30000, (rpm / 7000.0) * load * 9500 + spd_kmh * load * 15)))
            ign = 3 if pkt.light_EngineRunning else (2 if pkt.ignitionOn else 0)
            low_b = bool(pkt.light_LowBeam or pkt.light_LowHighBeam or pkt.light_HighBeam)
            high_b = bool(pkt.light_HighBeam)
            ffog = bool(pkt.light_Fog)
            rfog = False
            brk_l = float(pkt.input_brake or 0.0) > 0.08
            hb = bool(pkt.light_Parkingbrake or (pkt.input_parkingBrake or 0.0) > 0.1)
            shft = bool(pkt.light_Shift)
            cc_on, cc_kmh = False, 0

        if high_b:
            low_b = True

        g = int(pkt.gear)
        gear_str = "R" if g <= 0 else ("N" if g == 1 else str(min(8, g - 1)))
        ind = self._debounce_indicators(
            bool(pkt.light_Signal_L), bool(pkt.light_Signal_R), bool(pkt.light_HazardEnabled), pulsing=not has_ext
        )

        w_mask = 0
        tpms_mask = 0
        door_mask = 0
        if self._enable_warnings:
            if pkt.light_Abs:
                w_mask |= (1 << 0)
            if pkt.light_TC:
                w_mask |= (1 << 1)
            if fuel_pct <= 10.0 and ign >= 2:
                w_mask |= (1 << 8)
            if 106 <= wt < 115:
                w_mask |= (1 << 6)
            elif wt >= 115:
                w_mask |= (1 << 7)
            if has_ext:
                if res1 & (1 << 0):
                    w_mask |= (1 << 3)  # Check Engine
                if res1 & (1 << 2):
                    w_mask |= (1 << 2)  # ESC OFF
                if res1 & (1 << 3):
                    w_mask |= (1 << 4)  # Oil pressure/damage
                if res1 & (1 << 4):
                    w_mask |= (1 << 5)  # Battery
                if res1 & (1 << 17):
                    w_mask |= (1 << 7)  # Overheat red
                door_mask = (
                    (1 if (res1 & (1 << 11)) else 0)
                    | ((1 if (res1 & (1 << 12)) else 0) << 1)
                    | ((1 if (res1 & (1 << 13)) else 0) << 2)
                    | ((1 if (res1 & (1 << 14)) else 0) << 3)
                    | ((1 if (res1 & (1 << 15)) else 0) << 4)
                    | ((1 if (res1 & (1 << 16)) else 0) << 5)
                )
            elif pkt.light_Oil:
                w_mask |= (1 << 4)

            tpms_mask = (
                (1 if pkt.wheel_isDeflated_fl else 0)
                | ((1 if pkt.wheel_isDeflated_fr else 0) << 1)
                | ((1 if pkt.wheel_isDeflated_rl else 0) << 2)
                | ((1 if pkt.wheel_isDeflated_rr else 0) << 3)
            )
            if tpms_mask:
                w_mask |= (1 << 9)

        vname = pkt.vehicleName.split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip() or "BeamNG Vehicle"
        return GameTelemetryState(
            source="BeamNG SimHubExtras (:9999)",
            game_name="BeamNG.drive",
            vehicle_name=vname,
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
            shift_arrow=shft,
            gear_str=gear_str,
            cruise_on=cc_on,
            cruise_kmh=cc_kmh,
            warn_mask=w_mask,
            tpms_mask=tpms_mask,
            door_mask=door_mask,
            active_cc=_build_cc_set(w_mask, tpms_mask, door_mask),
        )

    def _parse_outgauge_pkt(self, raw: bytes) -> Optional[GameTelemetryState]:
        if len(raw) >= _OUTGAUGE_SZ96:
            u = struct.unpack(_OUTGAUGE_FMT96, raw[:_OUTGAUGE_SZ96])
        elif len(raw) >= _OUTGAUGE_SZ92:
            u = struct.unpack(_OUTGAUGE_FMT92, raw[:_OUTGAUGE_SZ92])
        else:
            return None

        gear_i = int(u[3])
        spd_kmh = max(0.0, float(u[5]) * 3.6)
        rpm = _scale_rpm(float(u[6]), 7000.0, self._auto_scale_rpm)
        wt = int(round(u[8])) if -40 <= u[8] <= 200 else 90
        fuel_pct = max(0.0, min(100.0, float(u[9]) * 100.0))
        ot = int(round(u[11])) if -40 <= u[11] <= 200 else wt
        show = int(u[13])
        thr = max(0.0, float(u[14]))
        brk = float(u[15])

        high_b = bool(show & DL_FULLBEAM)
        hb = bool(show & DL_HANDBRAKE)
        shft = bool(show & DL_SHIFT)
        ind = self._debounce_indicators(bool(show & DL_SIGNAL_L), bool(show & DL_SIGNAL_R), False, pulsing=True)
        ign = 3 if (rpm > 100 or not (show & DL_BATTERY)) else 2
        rate_ul = int(max(0, min(30000, (rpm / 7000.0) * max(0.05, thr) * 9000 + spd_kmh * thr * 15)))
        gear_str = "R" if gear_i <= 0 else ("N" if gear_i == 1 else str(min(8, gear_i - 1)))

        w_mask = 0
        if self._enable_warnings:
            if show & DL_ABS:
                w_mask |= (1 << 0)
            if show & DL_TC:
                w_mask |= (1 << 1)
            if show & DL_OILWARN:
                w_mask |= (1 << 4)
            if (show & DL_BATTERY) and rpm <= 80:
                w_mask |= (1 << 5)
            if 106 <= wt < 115:
                w_mask |= (1 << 6)
            elif wt >= 115:
                w_mask |= (1 << 7)
            if fuel_pct <= 10.0:
                w_mask |= (1 << 8)

        car = u[1].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip() or "OutGauge"
        return GameTelemetryState(
            source="BeamNG OutGauge (:4444)",
            game_name="BeamNG.drive",
            vehicle_name=car,
            active=True,
            speed_kmh=spd_kmh,
            rpm=rpm,
            max_rpm=7000,
            fuel_pct=fuel_pct,
            water_temp_c=wt,
            oil_temp_c=ot,
            fuel_rate_ul_sec=rate_ul,
            ign_mode=ign,
            indicators=ind,
            low_beam=True,
            high_beam=high_b,
            front_fog=False,
            rear_fog=False,
            backlight=True,
            brake_light=(brk > 0.08),
            handbrake=hb,
            shift_arrow=shft,
            gear_str=gear_str,
            warn_mask=w_mask,
            active_cc=_build_cc_set(w_mask, 0, 0),
        )

    def _poll_simhub_http(self) -> Optional[GameTelemetryState]:
        try:
            req = urllib.request.Request(self._simhub_url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=0.25) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception:
            return None

        nd = data.get("NewData") or data.get("newData") or {}
        running = bool((data.get("GameRunning") or data.get("gameRunning")) and nd)
        game_name = str(data.get("GameName") or data.get("CurrentGame") or "SimHub")
        if not running:
            return GameTelemetryState(source="SimHub HTTP (:8888)", game_name=game_name, active=False)

        spd = max(0.0, float(nd.get("SpeedKmh") or 0.0))
        max_rpm = float(nd.get("CarSettings_MaxRPM") or nd.get("MaxRPM") or 7000.0)
        rpm = _scale_rpm(float(nd.get("Rpms") or 0.0), max_rpm, self._auto_scale_rpm)
        fuel_pct = max(0.0, min(100.0, float(nd.get("FuelPercent") or 50.0)))
        wt = int(round(float(nd.get("WaterTemperature") or 90.0)))
        ot = int(round(float(nd.get("OilTemperature") or wt)))
        thr = float(nd.get("Throttle") or 0.0)
        if thr > 1.5:
            thr /= 100.0
        l100 = float(nd.get("InstantConsumption_L100KM") or 0.0)
        rate_ul = int(l100 * spd * 2.7778) if (l100 > 0 and spd > 1) else int((rpm / 7000.0) * max(0.08, thr) * 9500)

        def _pos(key: str) -> bool:
            v = nd.get(key)
            if v is True:
                return True
            try:
                return float(v) > 0.0
            except Exception:
                return False

        sl = _pos("TurnIndicatorLeft")
        sr = _pos("TurnIndicatorRight")
        haz = _pos("HazardLightsActive")
        ind = self._debounce_indicators(sl, sr, haz, pulsing=True)
        high_b = _pos("HighBeamActive") or _pos("LightHighBeamOn")
        low_b = _pos("LowBeamActive") or _pos("HeadlightsActive") or _pos("LightLowBeamOn") or high_b
        hb = _pos("ParkingBrakeActive") or (float(nd.get("Handbrake") or 0) > 0.1)
        ign = 3 if (_pos("EngineStarted") or rpm > 80 or spd > 0.5) else (2 if _pos("EngineIgnitionOn") else 2)
        cc_on = _pos("CruiseControlActive")
        cc_spd_raw = float(nd.get("CruiseControlSpeedKmh") or 0.0)
        cc_spd = int(max(0, min(250, round(cc_spd_raw)))) if cc_on and cc_spd_raw > 0 else 0

        w_mask = 0
        if self._enable_warnings:
            if _pos("ABSActive"):
                w_mask |= (1 << 0)
            if _pos("TCActive"):
                w_mask |= (1 << 1)
            if fuel_pct <= 10.0:
                w_mask |= (1 << 8)
            if 106 <= wt < 115:
                w_mask |= (1 << 6)
            elif wt >= 115:
                w_mask |= (1 << 7)

        return GameTelemetryState(
            source="SimHub HTTP (:8888)",
            game_name=game_name,
            vehicle_name=str(nd.get("CarModel") or nd.get("CarId") or "SimHub Car"),
            active=True,
            speed_kmh=spd,
            rpm=rpm,
            max_rpm=int(round(max_rpm)),
            fuel_pct=fuel_pct,
            water_temp_c=wt,
            oil_temp_c=ot,
            fuel_rate_ul_sec=max(0, min(30000, rate_ul)),
            ign_mode=ign,
            indicators=ind,
            low_beam=low_b,
            high_beam=high_b,
            backlight=True,
            brake_light=_pos("BrakeLightsActive") or (float(nd.get("Brake") or 0.0) > 0.08),
            handbrake=hb,
            gear_str=str(nd.get("Gear") or "N").upper(),
            cruise_on=cc_on,
            cruise_kmh=cc_spd,
            warn_mask=w_mask,
            active_cc=_build_cc_set(w_mask, 0, 0),
        )

    def run(self) -> None:
        if self._mode == "beamng_udp":
            self._run_beamng_udp()
        elif self._mode == "simhub_api":
            self._run_simhub_api()
        else:
            self._run_demo()

    def _run_beamng_udp(self) -> None:
        sock_og = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock_ex = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock_og.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock_ex.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock_og.bind(("127.0.0.1", self._outgauge_port))
            sock_ex.bind(("127.0.0.1", self._extras_port))
            sock_og.setblocking(False)
            sock_ex.setblocking(False)
            self.status_changed.emit(f"Listening BeamNG UDP :{self._extras_port} (SimHubExtras) + :{self._outgauge_port} (OutGauge)")
        except Exception as exc:
            self.status_changed.emit(f"UDP Bind Warning (port in use by SimHub?): {exc}")
            for s in (sock_og, sock_ex):
                try:
                    s.close()
                except Exception:
                    pass
            return

        last_emit = 0.0
        last_ex_ts = 0.0
        latest: Optional[GameTelemetryState] = None
        while self._running:
            got_ex = False
            while True:
                try:
                    pkt, _ = sock_ex.recvfrom(2048)
                    st = self._parse_extras_pkt(pkt)
                    if st is not None:
                        latest = st
                        last_ex_ts = time.monotonic()
                        got_ex = True
                except BlockingIOError:
                    break
                except Exception:
                    break

            while True:
                try:
                    pkt, _ = sock_og.recvfrom(256)
                    if not got_ex and (time.monotonic() - last_ex_ts) > 1.0:
                        st = self._parse_outgauge_pkt(pkt)
                        if st is not None:
                            latest = st
                except BlockingIOError:
                    break
                except Exception:
                    break

            now = time.monotonic()
            if latest is not None and (now - last_emit) >= 0.025:
                self.telemetry_updated.emit(latest)
                last_emit = now
            time.sleep(0.008)

        for s in (sock_og, sock_ex):
            try:
                s.close()
            except Exception:
                pass
        self.status_changed.emit("BeamNG UDP listener stopped")

    def _run_simhub_api(self) -> None:
        self.status_changed.emit(f"Polling SimHub Live API ({self._simhub_url})...")
        while self._running:
            st = self._poll_simhub_http()
            if st is not None:
                self.telemetry_updated.emit(st)
            time.sleep(0.030)
        self.status_changed.emit("SimHub HTTP listener stopped")

    def _run_demo(self) -> None:
        self.status_changed.emit("Running built-in driving telemetry demo...")
        t0 = time.monotonic()
        while self._running:
            t = time.monotonic() - t0
            phase = (math.sin(t * 0.65) + 1.0) * 0.5
            spd = phase * 185.0
            rpm = int(850 + phase * 5800)
            seg = int(t / 3.0) % 5
            ind = ("off", "left", "right", "hazard", "off")[seg]
            w_mask = (1 << 1) if phase > 0.85 else 0
            st = GameTelemetryState(
                source="Demo Simulator",
                game_name="Road Demo",
                vehicle_name="E90 320i Bench Sim",
                active=True,
                speed_kmh=spd,
                rpm=rpm,
                max_rpm=7000,
                fuel_pct=max(5.0, 100.0 - (t * 2.5) % 90.0),
                water_temp_c=90,
                oil_temp_c=95,
                fuel_rate_ul_sec=int(400 + phase * 7800),
                ign_mode=3,
                indicators=ind,
                low_beam=True,
                high_beam=(seg == 4),
                backlight=True,
                handbrake=(spd < 4.0),
                shift_arrow=(rpm > 6200),
                gear_str="N" if spd < 3 else str(min(6, 1 + int(spd / 32))),
                cruise_on=(seg == 2),
                cruise_kmh=110 if (seg == 2) else 0,
                warn_mask=w_mask,
                active_cc=_build_cc_set(w_mask, 0, 0),
            )
            self.telemetry_updated.emit(st)
            time.sleep(0.030)
        self.status_changed.emit("Demo stopped")
