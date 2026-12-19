"""
Builds the standalone BMW E90/E91 KOMBI database (bmw_e90_kombi.db),
synchronizes verified E90 knowledge into the main workspace databases
(automotive_universal.db, learned_kb.db, tools.db, skills.db), and exports
clean CSV, Markdown, TXT, and JSON reference tables.
"""

from __future__ import annotations

import csv
import html
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(r"")
PROJ = ROOT / "Projects" / "BMW E90 Cluster"
E90_DB = PROJ / "knowledge_base" / "bmw_e90_kombi.db"
EXPORTS_DIR = PROJ / "exports"
MAIN_AUTO_DB = ROOT / "knowledge_base" / "automotive_can_db" / "automotive_universal.db"
MAIN_BMW_DIR = ROOT / "knowledge_base" / "automotive_can_db" / "other_cars" / "BMW"
MAIN_LEARNED_DB = ROOT / "knowledge_base" / "learned_kb.db"
MAIN_TOOLS_DB = ROOT / "knowledge_base" / "tools.db"
MAIN_SKILLS_DB = ROOT / "knowledge_base" / "skills.db"

DUMP_FILES = {
    "e90_m3": PROJ / "Sources/e90-can-cluster-main/logs/e90_m3_dump_veikkos.txt",
    "extra1": PROJ / "Sources/e90-can-cluster-main/logs/e90_m3_dump_extra1_veikkos.txt",
    "extra2": PROJ / "Sources/e90-can-cluster-main/logs/e90_m3_dump_extra2_veikkos.txt",
    "e64":    PROJ / "Sources/e90-can-cluster-main/external/e64_dump_peter_black.trc",
}

# Detailed canonical definitions for all documented K-CAN IDs
CAN_CATALOG: List[Dict[str, Any]] = [
    {"id": 0x130, "name": "CAS_TERMINAL_15_IGNITION", "mod": "CAS", "dir": "TX_TO_KOMBI", "dlc": "5/8", "ms": 100,
     "layout": "b0=TermState(0x45 RUN,0x55 ON,0x41 ACC,0x00 OFF); b1=0x42; b2=0x69; b3=0x8F; b4=rolling cnt++",
     "formula": "Wake-up & keepalive; b0=0x45 keeps KOMBI awake & needles active",
     "status": "VERIFIED_ON_BENCH", "notes": "First frame that woke KOMBI once MCP_16MHZ was set (IMG_002557)."},
    {"id": 0x0AA, "name": "DME_ENGINE_RPM_STATUS", "mod": "DME/DDE", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 50,
     "layout": "b0=0x5F; b1=0x59; b2=0xFF; b3=0x00; b4..b5=RPM*4 (LE uint16); b6=0x80; b7=0x99",
     "formula": "RPM = ((b5 << 8) | b4) / 4",
     "status": "VERIFIED_ON_BENCH", "notes": "Swept smoothly 750..6750 RPM across First prototype photos (950..4350 RPM seen)."},
    {"id": 0x1A6, "name": "DSC_WHEEL_PULSE_SPEEDO", "mod": "DSC/ABS", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 100,
     "layout": "b0..b1=FL, b2..b3=FR, b4..b5=RL cumulative wheel pulses (LE); b6..b7=0xF000 | 12-bit tick(+400)",
     "formula": "acc += kmh_x10*(1360 - SPEED_CAL); inc = acc/10000; speedCnt += inc",
     "status": "VERIFIED_ON_BENCH", "notes": "Drives speedometer needle & odometer pulses cleanly across 0..260 km/h."},
    {"id": 0x1A0, "name": "DSC_VEHICLE_DYNAMICS_SPD", "mod": "DSC/ABS", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 100,
     "layout": "b0..b1=0.1 km/h (12-bit LE) + dir bit 0x1000; b6=(alive<<4); b7=BMW checksum",
     "formula": "vRaw = kmh*10; sum=0xA0+sum(b0..b6); b7=(sum+(sum>>8)+1)&0xFF",
     "status": "VERIFIED_ON_BENCH", "notes": "Supplies OBC vehicle speed & enables MPG gauge movement alongside 0x12F+0x1D0."},
    {"id": 0x12F, "name": "DME_OPERATING_STATUS", "mod": "DME/DDE", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 100,
     "layout": "b0=0x3F; b1..b4=0x00; b5=0x40; b6=0x01; b7=0x00",
     "formula": "Static engine-running gate flag",
     "status": "VERIFIED_ON_BENCH", "notes": "Required companion frame so KOMBI enables the instantaneous MPG sub-dial."},
    {"id": 0x1D0, "name": "DME_TEMPS_AND_FUEL_INJ", "mod": "DME/DDE", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 100,
     "layout": "b0=waterC+48; b1=oilC+48; b2=(runBits<<4)|alive; b3=0xCD; b4..b5=injTotal uL (LE); b6=0xCD; b7=0xA8",
     "formula": "T_C = byte - 48; injTotal += fuelRate_uL_s * dt / 1000",
     "status": "VERIFIED_ON_BENCH", "notes": "Drives instantaneous MPG needle (verified moving in IMG_003740..003757) & hidden menu #07 temp."},
    {"id": 0x349, "name": "JBE_DUAL_FUEL_SENDERS_RAW", "mod": "JBE/EKP", "dir": "TX_TO_KOMBI", "dlc": "5/8", "ms": 200,
     "layout": "b0..b1=Left sender (LE); b2..b3=Right sender (LE); b4=0x00",
     "formula": "6-pt non-linear PROGMEM lookup (0%->625/950 to 100%->9700/8400)",
     "status": "VERIFIED_ON_BENCH", "notes": "Fuel needle verified sweeping from 0 past 1/4 in IMG_003740..003751."},
    {"id": 0x1F6, "name": "FRM_TURN_SIGNALS_HAZARD", "mod": "FRM", "dir": "TX_TO_KOMBI", "dlc": "2/8", "ms": 200,
     "layout": "b0: 0x80=Off, 0x91=Left, 0xA1=Right, 0xB1=Hazard; b1: 0xF0=Off, 0xF2/0xF1 toggle @500ms",
     "formula": "Toggle b1 between 0xF2 (relay click) & 0xF1 (hold) every 500 ms",
     "status": "VERIFIED_ON_BENCH", "notes": "Left arrow verified in IMG_003746; Right arrow verified in IMG_003751."},
    {"id": 0x21A, "name": "FRM_EXTERIOR_LIGHTS_STATUS", "mod": "FRM", "dir": "TX_TO_KOMBI", "dlc": "3/8", "ms": 200,
     "layout": "b0: 0x01=Low, 0x02=High, 0x04=Backlight, 0x20=FrontFog, 0x40=RearFog, 0x80=Brake; b1=0x00; b2=0xF7",
     "formula": "Bitmask; b2=0xFB enables High-Beam Assist if coded",
     "status": "VERIFIED_ON_BENCH", "notes": "Orange backlight, Green Front Fog (IMG_003740/003757), Blue High Beam (IMG_003757) verified."},
    {"id": 0x202, "name": "IHKA_KOMBI_BACKLIGHT_DIMMER", "mod": "IHKA/FRM", "dir": "TX_TO_KOMBI", "dlc": "2", "ms": 1000,
     "layout": "b0=brightness(0..253, 0xFE=off/auto); b1=0xFF",
     "formula": "PWM dimmer scale 0x00..0xFD",
     "status": "VERIFIED_ON_BENCH", "notes": "Orange dial illumination active at level 250 across sweep photos."},
    {"id": 0x34F, "name": "JBE_HANDBRAKE_SWITCH", "mod": "JBE/CAS", "dir": "TX_TO_KOMBI", "dlc": "2/8", "ms": 200,
     "layout": "b0=0xFE(ON) / 0xFD(OFF); b1=0xFF",
     "formula": "Boolean state byte",
     "status": "VERIFIED_ON_BENCH", "notes": "Red PARK ((P)) LCD alert verified ON in IMG_003740."},
    {"id": 0x592, "name": "KOMBI_CHECK_CONTROL_MSG", "mod": "MULTI", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 500,
     "layout": "b0=0x40; b1..b2=CC-ID (LE uint16); b3=0x31(ON)/0x30(OFF); b4..b7=0xFF",
     "formula": "Refreshes active warnings & suppresses startup IDs (281,73,299,21,50)",
     "status": "VERIFIED_ON_BENCH", "notes": "Toggled ABS/DSC/TPMS/SERVICE icons cleanly between IMG_002557 & IMG_003744."},
    {"id": 0x0C0, "name": "DSC_ABS_ALIVE_COUNTER", "mod": "DSC/ABS", "dir": "TX_TO_KOMBI", "dlc": "2/8", "ms": 200,
     "layout": "b0=0xF0..0xFF rolling; b1=0xFF",
     "formula": "cnt = (cnt==0xFF) ? 0xF0 : cnt+1",
     "status": "VERIFIED_ON_BENCH", "notes": "Keepalive preventing ABS timeout fault."},
    {"id": 0x19E, "name": "DSC_ABS_STATUS_FRAME", "mod": "DSC/ABS", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 200,
     "layout": "b0=0x00; b1=0xE0; b2=((step%3)<<4)|0x03; b3=0xFC; b4=0xCC; b5..b6=0; b7=step++",
     "formula": "DSC/ABS heartbeat frame",
     "status": "VERIFIED_ON_BENCH", "notes": "Keepalive suppressing DSC/DTC warning lock."},
    {"id": 0x0D7, "name": "MRS_AIRBAG_ALIVE", "mod": "MRS/ACSM", "dir": "TX_TO_KOMBI", "dlc": "2/8", "ms": 200,
     "layout": "b0=rolling cnt++; b1=0xFF",
     "formula": "8-bit rolling alive counter",
     "status": "VERIFIED_ON_BENCH", "notes": "Keepalive preventing airbag/restraint fault."},
    {"id": 0x0C4, "name": "SZL_STEERING_ANGLE", "mod": "SZL", "dir": "TX_TO_KOMBI", "dlc": "7/8", "ms": 200,
     "layout": "b0=0x83; b1..b4=0x00; b5=0xFF; b6=0xF1",
     "formula": "Centered steering angle keepalive",
     "status": "VERIFIED_ON_BENCH", "notes": "Prevents steering angle / DSC fault."},
    {"id": 0x26E, "name": "CAS_IGNITION_KEY_STATUS", "mod": "CAS", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 200,
     "layout": "40 40 7F 50 FF FF FF FF",
     "formula": "Key-in-slot / terminal status",
     "status": "VERIFIED_ON_BENCH", "notes": "Accompanies 0x130 during ignition ON/RUN."},
    {"id": 0x0C1, "name": "TCU_SOS_KEEPALIVE", "mod": "TCU/ULF", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 2000,
     "layout": "b0=0xF0..0xFF; b1=0xFF; b2..b7=0x00",
     "formula": "cnt = (cnt+1)|0xF0",
     "status": "VERIFIED_ON_BENCH", "notes": "Suppresses SOS telematics fault."},
    {"id": 0x193, "name": "DSC_CRUISE_LCI_STATUS", "mod": "DSC/SZL", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 200,
     "layout": "b0=timer+=17; b1=spd(0xFE=off); b2=0xF5(mph)/0xF4(kmh)/0xF1(off); b5=0x58/0x50; b6=upd",
     "formula": "Set speed 1 km/h or mph per LSB; suppresses CC-ID 26",
     "status": "FIRMWARE_TX_CODED", "notes": "Default for 2009+ SW 89.45.80; toggleable to 0x200 via cruisealt 1."},
    {"id": 0x200, "name": "DSC_CRUISE_PRELCI_ALT", "mod": "DSC/SZL", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 200,
     "layout": "b0..b1=12-bit (spd*16)|active(0x2000); b2..b7=0",
     "formula": "Set speed = raw / 16",
     "status": "VERIFIED_ON_BENCH", "notes": "Verified on 2010 320i SW 89.45.80: cruisealt 1 (0x200) cleared CC-ID 26 in 0x336! Set CRUISE_USE_0X200=1."},
    {"id": 0x1D2, "name": "EGS_GEARBOX_PRNDM_DISPLAY", "mod": "EGS/DKG", "dir": "TX_TO_KOMBI", "dlc": "6/8", "ms": 200,
     "layout": "b0=E1(P)/D2(R)/B4(N)/78(D); b1=(gear+4)<<4; b3=(cnt<<4)|0D/0C; b4=F0/F2",
     "formula": "Automatic/DCT PRND + M1..M8",
     "status": "FIRMWARE_TX_CODED", "notes": "TX active; manual-coded 320i SW 89.45.80 hides PRND unless coded."},
    {"id": 0x2F3, "name": "DME_MANUAL_SHIFT_ARROW", "mod": "DME", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 200,
     "layout": "b0=(nextGear<<4); b1=0x02(up)/0x01(down)",
     "formula": "Recommended gear shift arrow",
     "status": "FIRMWARE_TX_CODED", "notes": "Requires SCHALT_PKT_BC cluster coding to display."},
    {"id": 0x39E, "name": "CIC_TIME_DATE_SET", "mod": "CIC/CCC", "dir": "TX_TO_KOMBI", "dlc": "8", "ms": 1000,
     "layout": "b0=HH, b1=MM, b2=SS, b3=DD, b4=(Mo<<4)|0x0F, b5..b6=Year(LE), b7=0xF2",
     "formula": "Sets KOMBI RTC clock/date",
     "status": "VERIFIED_ON_BENCH", "notes": "Verified live: time 14 35 10 + date 18 12 2026 echoed on 0x2F8 & 0x21 0x20!"},
    {"id": 0x381, "name": "DME_CBS_OIL_LEVEL_STATUS", "mod": "DME", "dir": "TX_TO_KOMBI", "dlc": "2/8", "ms": 5000,
     "layout": "b0=0x35(mid); b1=0xF0(OK); b2=0xFF",
     "formula": "Oil level CBS status",
     "status": "FIRMWARE_TX_CODED", "notes": "Transmitted every 5000 ms."},
    {"id": 0x6F1, "name": "KWP2000_TESTER_DIAG_REQ", "mod": "TESTER", "dir": "DIAG_TX", "dlc": "8", "ms": 0,
     "layout": "b0=0x60(KOMBI); b1=len/PCI; b2=SID(0x10/0x1A/0x21/0x22/0x23/0x30/0x31/0x3E/0x14); b3=sub/tgt",
     "formula": "BMW KWP2000 extended addressing over K-CAN (target 0x60 -> resp 0x660)",
     "status": "VERIFIED_BIDIR_TX", "notes": "Live verified 0x10(81/88), 0x1A(14 IDs), 0x21(48 LIDs incl 0x07/0x22), 0x22(20 DIDs), 0x30(13 targets), 0x18/0x14 DTCs."},
    {"id": 0x1B4, "name": "KOMBI_DISPLAY_SPEED_HB_ECHO", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 100,
     "layout": "b0..b1=12-bit speed*16 (high nibble 0xC pre-LCI / 0xD LCI SW 89.45.80); b5&0x02=Handbrake",
     "formula": "mph = (((b1 & 0x0F) << 8) | b0) / 16.0; HB = (b5 & 0x02) != 0",
     "status": "VERIFIED_BIDIR_RX", "notes": "Live verified after 121 removal: 0/50/100/160/234.5 km/h & HB ON/OFF match exactly."},
    {"id": 0x2CA, "name": "KOMBI_OUTSIDE_AIR_TEMP", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "2", "ms": 1000,
     "layout": "b0=raw temp (0x28=-20.0C .. 0x56=+3.0C .. 0x64=+10.0C .. 0xB4=+50.0C, 0xFF=open); b1=0xFF",
     "formula": "Temp_C = (b0 / 2.0) - 40.0 (0xFF = OPEN / < -20C limit)",
     "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 B50K pot sweep verified full range -20.0C (0x28) to +50.0C (0xB4); triggers CC-ID 79 + 0x205 chime at <= +3.0C (0x56)."},
    {"id": 0x338, "name": "Control_display_check_control_message", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 1000,
     "layout": "b0..b1=CC-ID(LE); b2=state(01=ACK,04=CHECK_VIEW,08/28=BLINK,10/12=POPUP,20=HOLD); b3=0xF0; b4=(cnt<<4)|idx; b5..b7=ISO-8859-1 text (0xFE pad)",
     "formula": "CC_ID = b0 | (b1 << 8); dynamic strings e.g. '+3.0°C' / '-10.0°C' in b5..b7",
     "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 verified: Pin 16 1k dismiss emits state=0x01 + ~28s hold; CHECK menu emits state=0x04 across CC 97/207/73; CC 79 emits multi-frame ASCII temp."},
    {"id": 0x660, "name": "KWP2000_KOMBI_DIAG_RESP", "mod": "KOMBI", "dir": "DIAG_RX", "dlc": "8", "ms": 0,
     "layout": "b0=0xF1(Tester); b1=ISO-TP PCI (0x0n SF / 0x10 FF / 0x2n CF); b2=SID+0x40 positive resp",
     "formula": "Response CAN ID = 0x600 + ECU_ADDR(0x60) = 0x660 (ISO-TP FC: 60 30 00 05 ...)",
     "status": "VERIFIED_BIDIR_RX", "notes": "Live verified! Extracted 14x 0x1A IDs, 48x 0x21 IDs (incl 0x07 Pin16 mask & 0x22 thermal filter), 20x 0x22 DIDs, 13x 0x30 targets, and DTCs."},
    {"id": 0x612, "name": "KWP2000_DME_DIAG_RESP", "mod": "DME", "dir": "DIAG_RX", "dlc": "8", "ms": 0,
     "layout": "b0=0xF1; b1=len; b2=SID+0x40",
     "formula": "Response CAN ID = 0x600 + 0x12 (DME/DDE)",
     "status": "REAL_CAR_LOG_ONLY", "notes": "DME diag response ID (KOMBI responds on 0x660, not 0x612)."},
    {"id": 0x1D6, "name": "MFL_STEERING_WHEEL_BUTTONS", "mod": "SZL/MFL", "dir": "RX_FROM_KOMBI", "dlc": "2", "ms": 1000,
     "layout": "b0=0xC0 idle, buttons in b0/b1; b1=0x0C idle",
     "formula": "Steering wheel button bitmask",
     "status": "REAL_CAR_LOG_ONLY", "notes": "Decoded in firmware & logger (sent by SZL/MFL on full car bus)."},
    {"id": 0x2C0, "name": "KOMBI_AMBIENT_LIGHT_SENSOR", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "3/4", "ms": 10000,
     "layout": "b0..b2=photodiode ambient light level (e.g. 1F 81 04 / 3F 81 0A)",
     "formula": "Cluster face ambient sensor",
     "status": "VERIFIED_BIDIR_RX", "notes": "Live RX verified on bench: 0x2C0 [3] 1F 81 0A / 3F 81 0A."},
    {"id": 0x2F8, "name": "KOMBI_TIME_DATE_BROADCAST", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 1000,
     "layout": "b0=HH, b1=MM, b2=SS, b3=DD, b4=(Mo<<4)|0F, b5..b6=Year(LE), b7=0xFD",
     "formula": "KOMBI RTC broadcast",
     "status": "VERIFIED_BIDIR_RX", "notes": "Live RX verified via 0x39E AND Pin 16 SET TIME/DATE (04 4F DF 07 = 04.04.2015; SET TIME emits off-schedule :00 reset)."},
    {"id": 0x330, "name": "Range_Mileage_KOMBI", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 10000,
     "layout": "b0..b2=odometer; b3=avgFuel; b4..b5=L/R; b6..b7=range*16 (LE)",
     "formula": "Range_km = ((b7<<8)|b6) / 16",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Range_Mileage (Kombi) / loopybunny. Verified FF FF FF 29 0C 0D 1C 25 (594 km range / 355 mi on LCD)."},
    {"id": 0x205, "name": "Acoustic_request_Kombi", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "2", "ms": 500,
     "layout": "b0=chime/status (0xF1=3s freeze chime ON, 0xF0=OFF, 0xF3/F4=HB warn); b1=0xFF",
     "formula": "KOMBI acoustic chime request (opendbc)",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Acoustic_request_Kombi. Tier 2 proved 0xF1 FF fires 3.0s pulse on <= +3.0C crossing (+ F3/F4 with handbrake)."},
    {"id": 0x328, "name": "Relativzeit_UptimeSec", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "6", "ms": 1000,
     "layout": "b0..b3=seconds since power-on/reset (LE); b4..b5=days since 2000",
     "formula": "Uptime_s = b0 | (b1 << 8) | (b2 << 16)",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Relativzeit (Kombi). Live RX verified incrementing 1/sec."},
    {"id": 0x336, "name": "Display_check_control_message_role", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "7", "ms": 2000,
     "layout": "b0=ISO-TP idx(00/10/11); b1..b6=3x 16-bit LE CC-ID slots (0xFEFF pad)",
     "formula": "Active Check-Control message roll (opendbc)",
     "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 verified: inserts CC-ID 79 (4F 00) for 8.0s popup on <= +3.0C crossing alongside [97, 286, 207, 73]."},
    {"id": 0x362, "name": "Data_onboard_computer_average_values", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "7", "ms": 1000,
     "layout": "b0..b2 & b3..b5=OBC Average Speed & Average MPG; b6=0xEA",
     "formula": "OBC Average MPH/km/h & MPG (opendbc + loopybunny)",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Data_onboard_computer_average_values."},
    {"id": 0x4E0, "name": "KOMBI_OSEK_NM_ALIVE_0x60", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 1000,
     "layout": "b0=0x60(KOMBI node); b1=0x04; b2..b7=0xFF",
     "formula": "OSEK Network Management ring (0x480 + 0x60)",
     "status": "VERIFIED_BIDIR_RX", "notes": "Live RX verified: 60 04 FF FF FF FF FF FF."},
    {"id": 0x5E0, "name": "ServicesKOMBI", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 1000,
     "layout": "b0=11/8C/01; b1=FF/00/01/03; b2=81(menu event)/D5(init); b3=seq/temp",
     "formula": "KOMBI CBS & menu service broadcast (opendbc)",
     "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 proved bursts of 01 03 81 FF FF FF FF FF (100ms x5) emit when navigating SERVICE-INFO/OIL/TIME/DATE menus!"},
    {"id": 0x2F7, "name": "Units_KOMBI", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "4", "ms": 100,
     "layout": "b0..b3=units & display settings (e.g. 02 D6 BA F9)",
     "formula": "Cluster unit settings (km/h vs mph, C vs F)",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Units (Kombi). Live RX verified on bench."},
    {"id": 0x394, "name": "RDA_request_data_storage", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 200,
     "layout": "b0..b7=hours/distance since last CBS service (e.g. 44 0E/00 FF..)",
     "formula": "Demand-oriented service data storage (opendbc + loopybunny)",
     "status": "VERIFIED_BIDIR_RX", "notes": "DBC: RDA_request_data_storage."},
    {"id": 0x2BA, "name": "Stopwatch", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "5", "ms": 5000, "layout": "00 MM SS 00 00 (1s tick) + 00 00 00 00 10/20 (10s)", "formula": "KOMBI Stopwatch / 1s heartbeat (opendbc + loopybunny)", "status": "VERIFIED_BIDIR_RX", "notes": "Verified incrementing 1s/tick (b1:b2) + 10s pulse."},
    {"id": 0x311, "name": "Refill_quantity", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "2", "ms": 5000, "layout": "00 F0", "formula": "Fuel refill quantity (opendbc)", "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Refill_quantity."},
    {"id": 0x35C, "name": "Status_onboard_computer", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "4", "ms": 5000, "layout": "DF F0 FF 50", "formula": "OBC status flags (opendbc)", "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Status_onboard_computer."},
    {"id": 0x35E, "name": "Onboard_computer_data_trip_data", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "8", "ms": 5000, "layout": "00 F0 <JourneyMin> 05/24 00 91 E8 FF", "formula": "b2 increments +1 every 60.0s (out-of-cycle event)", "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 proved b2 increments +1/min (0x04..0x28), firing ~520ms early at minute boundary."},
    {"id": 0x360, "name": "Data_onboard_computer_start_of_journey", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "7", "ms": 5000, "layout": "FD FD FF FD DF FD FF", "formula": "OBC journey start data (opendbc)", "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Data_onboard_computer_start_of_journey."},
    {"id": 0x364, "name": "Data_onboard_computer_arrival", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "7", "ms": 5000, "layout": "FD FD FF FD DF FD FF", "formula": "OBC arrival / ETA data (opendbc)", "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Data_onboard_computer_arrival."},
    {"id": 0x366, "name": "Display_Kombination_external_display", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "4", "ms": 5000, "layout": "b0=ExtTemp((b0/2)-40C); b1=status(00/20/30/40/F0); b2=00..17; b3=0xFC", "formula": "Temp_C=(b0/2)-40; holds B4 (+50.0C) when 0x2CA=FF OPEN", "status": "VERIFIED_BIDIR_RX", "notes": "Tier 2 B50K sweep verified -20.0C (0x28) to +50.0C (0xB4); clamps B4 F0 00 FC when 0x2CA hits FF FF."},
    {"id": 0x367, "name": "Control_display_of_demand_oriented_service", "mod": "KOMBI", "dir": "RX_FROM_KOMBI", "dlc": "7", "ms": 2000, "layout": "16 01 00 C0 00 70 E1 -> 36 06 00 C0 FF 7F E1", "formula": "CBS service interval display (opendbc)", "status": "VERIFIED_BIDIR_RX", "notes": "DBC: Control_display_of_demand_oriented_service."},
    {"id": 0x0A8, "name": "DME_TORQUE_CLUTCH", "mod": "DME/DDE", "dir": "BUS_BROADCAST", "dlc": "8", "ms": 100,
     "layout": "b0..b7=engine torque, clutch & starter state",
     "formula": "DME drivetrain torque frame",
     "status": "REAL_CAR_LOG_ONLY", "notes": "Observed 1588 times across e90_m3 & e64 dumps."},
    {"id": 0x0CE, "name": "DSC_WHEEL_SPEEDS_4CH", "mod": "DSC/ABS", "dir": "BUS_BROADCAST", "dlc": "8", "ms": 100,
     "layout": "4x 16-bit individual wheel speeds",
     "formula": "Individual wheel velocity telemetry",
     "status": "REAL_CAR_LOG_ONLY", "notes": "Observed 1588 times across e90_m3 & e64 dumps."},
    {"id": 0x175, "name": "DSC_BRAKE_PRESSURE_STATUS", "mod": "DSC/ABS", "dir": "BUS_BROADCAST", "dlc": "3", "ms": 100,
     "layout": "b0..b2=brake pressure / hill hold",
     "formula": "DSC hydraulic line status",
     "status": "REAL_CAR_LOG_ONLY", "notes": "Observed 1154 times in e90_m3 dump."},
    {"id": 0x380, "name": "CAS_VIN_ASCII_BROADCAST", "mod": "CAS", "dir": "BUS_BROADCAST", "dlc": "7", "ms": 10000,
     "layout": "b0..b6=7 ASCII chars of VIN tail",
     "formula": "ASCII string",
     "status": "REAL_CAR_LOG_ONLY", "notes": "Sample in e90_m3: 'ABCDEFG' anonymized."},
]

CC_LIST: List[Dict[str, Any]] = [
    {"id": 19,  "alias": "boot",       "name": "Boot / Tailgate Open",          "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 21,  "alias": "-",          "name": "Fix Car / Workshop",            "severity": "AMBER", "verified": "FIRMWARE_SUPPRESSED"},
    {"id": 24,  "alias": "-",          "name": "Yellow General Warning",        "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 26,  "alias": "-",          "name": "Cruise Control Fault",          "severity": "AMBER", "verified": "SUPPRESSED_BY_0X193"},
    {"id": 28,  "alias": "oillow",     "name": "Engine Oil Level Low",          "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 31,  "alias": "emissions",  "name": "Check Engine (Emissions)",      "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 34,  "alias": "checkeng",   "name": "Check Engine (Half-Power/MIL)", "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 35,  "alias": "-",          "name": "DTC Triangle Double Excl",      "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 36,  "alias": "-",          "name": "DSC Triangle Double",           "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 37,  "alias": "triangle_y", "name": "Yellow Warning Triangle",       "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 39,  "alias": "overheat_r", "name": "Engine Overheat Red",           "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 40,  "alias": "-",          "name": "Press Foot Brake to Start",     "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 41,  "alias": "triangle_r", "name": "Red Warning Triangle",          "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 42,  "alias": "abs",        "name": "ABS + DSC + Brake Triad",       "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 43,  "alias": "-",          "name": "Suspension Warning",            "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 49,  "alias": "-",          "name": "Diesel Particulate Filter",     "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 50,  "alias": "tire_y",     "name": "Tire Pressure Low Yellow",      "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 62,  "alias": "-",          "name": "Speed Limit Red",               "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 63,  "alias": "tire_r",     "name": "Flat Tire Red",                 "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 69,  "alias": "cruise",     "name": "Cruise Control Warning",        "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 73,  "alias": "steering",   "name": "Steering / EPS Fault",          "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 78,  "alias": "-",          "name": "Speed Limit Yellow",            "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 79,  "alias": "cold",       "name": "Cold Weather / Ice Warning",    "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 97,  "alias": "mrs_airbag", "name": "Multiple Restraint System (MRS/Airbag)", "severity": "RED", "verified": "VERIFIED_ON_BENCH"},
    {"id": 104, "alias": "-",          "name": "Gearbox Temp Yellow",           "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 105, "alias": "-",          "name": "Gearbox Temp Red",              "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 139, "alias": "-",          "name": "Tire FL Deflated",              "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 140, "alias": "-",          "name": "Tire RR Deflated",              "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 141, "alias": "-",          "name": "Tire RL Deflated",              "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 143, "alias": "-",          "name": "Tire FR Deflated",              "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 147, "alias": "tire_all",   "name": "All Tires Pressure Warning",    "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 161, "alias": "battery_y",  "name": "Battery / Charging Yellow",     "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 162, "alias": "-",          "name": "Alarm Exclamation",             "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 166, "alias": "coolant",    "name": "Coolant Level Low",             "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 169, "alias": "-",          "name": "Exclamation Mark Yellow",       "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 184, "alias": "-",          "name": "DTC Double Blinking",           "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 207, "alias": "ctrl_elec",  "name": "Central Electronics Failure (Car on Lift)", "severity": "RED", "verified": "VERIFIED_ON_BENCH"},
    {"id": 212, "alias": "oilred",     "name": "Oil Pressure Low Red",          "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 213, "alias": "battery_r",  "name": "Battery / Alternator Red",      "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 215, "alias": "dsc",        "name": "DSC Dynamic Stability",         "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 244, "alias": "-",          "name": "Foot on Brake Symbol",          "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 257, "alias": "overheat_y", "name": "Engine Overheat Yellow",        "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 275, "alias": "fuel",       "name": "Low Fuel Reserve",              "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 281, "alias": "service",    "name": "Service Car on Lift",           "severity": "RED/AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 282, "alias": "-",          "name": "ACC Car Ahead Yellow",          "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 283, "alias": "-",          "name": "ACC Car Ahead Red",             "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 286, "alias": "-",          "name": "KOMBI Init Alert (Bench Active)", "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 288, "alias": "gearbox",    "name": "Gearbox Fault Yellow",          "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 299, "alias": "sos",        "name": "SOS Telematics Fault",          "severity": "AMBER", "verified": "FIRMWARE_SUPPRESSED"},
    {"id": 302, "alias": "-",          "name": "Car Can Roll (No P)",           "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 308, "alias": "brakered",   "name": "Brake Fluid / System Red",      "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 349, "alias": "-",          "name": "Auto Gearbox Yellow",           "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 353, "alias": "brakehot",   "name": "Brakes Overheated",             "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 357, "alias": "-",          "name": "DTC Symbol Only",               "severity": "AMBER", "verified": "VERIFIED_ON_BENCH"},
    {"id": 446, "alias": "flag",       "name": "Checkered Flag Icon",           "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 508, "alias": "alarm",      "name": "Alarm / Beacon Symbol",         "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 640, "alias": "-",          "name": "AdBlue Refill Red",             "severity": "RED",   "verified": "SOURCE_REF"},
    {"id": 643, "alias": "-",          "name": "AdBlue Refill Yellow",          "severity": "AMBER", "verified": "SOURCE_REF"},
    {"id": 673, "alias": "dscoff",     "name": "DSC Disabled Symbol",           "severity": "AMBER", "verified": "FIRMWARE_NAMED"},
    {"id": 715, "alias": "door_l",     "name": "Left Door Open",                "severity": "RED",   "verified": "FIRMWARE_NAMED"},
    {"id": 716, "alias": "door_r",     "name": "Right Door Open",               "severity": "RED",   "verified": "FIRMWARE_NAMED"},
]

KWP_COMMANDS: List[Dict[str, Any]] = [
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x1A", "target": "0x80", "name": "READ_ECU_IDENT_FULL",    "payload": "60 02 1A 80 00 00 00 00",    "max_raw": "31B",  "cli": "tx 6F1 60 02 1A 80", "notes": "VERIFIED: Returns ZB [HW_ID_REDACTED], HW25, COD08, DIAG 08D0, date [DATE_REDACTED]"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x1A", "target": "0x86", "name": "READ_USER_INFO_AIF",     "payload": "60 02 1A 86 00 00 00 00",    "max_raw": "20B",  "cli": "tx 6F1 60 02 1A 86", "notes": "VERIFIED: Returns short VIN [VIN_REDACTED] + prog date [DATE_REDACTED]"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x1A", "target": "0x90", "name": "READ_VIN_SHORT",         "payload": "60 02 1A 90 00 00 00 00",    "max_raw": "9B",   "cli": "tx 6F1 60 02 1A 90", "notes": "VERIFIED: Returns ASCII VIN tail '[VIN_REDACTED]'"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x1A", "target": "0x9A", "name": "READ_HW_VERSION",        "payload": "60 02 1A 9A 00 00 00 00",    "max_raw": "3B",   "cli": "tx 6F1 60 02 1A 9A", "notes": "VERIFIED: Returns 5A 9A 25 (HW 25)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x21", "target": "0x01", "name": "READ_LOCAL_ID_01",       "payload": "60 02 21 01 00 00 00 00",    "max_raw": "-",    "cli": "tx 6F1 60 02 21 01", "notes": "VERIFIED: Returns 61 01 00"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x21", "target": "0x05", "name": "READ_LOCAL_ID_05",       "payload": "60 02 21 05 00 00 00 00",    "max_raw": "-",    "cli": "tx 6F1 60 02 21 05", "notes": "VERIFIED: Returns 61 05 00 C1 (live vehicle speed)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x21", "target": "0x07", "name": "READ_LOCAL_ID_07_BTNS",  "payload": "60 02 21 07 00 00 00 00",    "max_raw": "3B",   "cli": "tx 6F1 60 02 21 07", "notes": "TIER 2 VERIFIED: Pin 16 bitmask (0x00=Idle, 0x80=1k BC, 0x10=2k Up, 0x20=3k Down)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x21", "target": "0x22", "name": "READ_LOCAL_ID_22_TEMP",  "payload": "60 02 21 22 00 00 00 00",    "max_raw": "4B",   "cli": "tx 6F1 60 02 21 22", "notes": "TIER 2 VERIFIED: [raw, filtered] OutsideTemp (0.5C - 40C); falls instant, warms damped"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x22", "target": "0x10..30", "name": "READ_COMMON_DID_22",  "payload": "60 03 22 <HI> <LO> 00 00 00", "max_raw": "65B", "cli": "tx 6F1 60 03 22 10 00", "notes": "TIER 2 VERIFIED: 20 readable DIDs across 0x10xx(CBS), 0x25xx(AIF), 0x30xx(Coding/Tables)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x23", "target": "-",    "name": "READ_MEMORY_PROBE",      "payload": "60 01 23 ...",               "max_raw": "-",    "cli": "-",                  "notes": "TIER 2 DISCOVERED: Supported service (returns NRC 0x12 invalidFormat on 1B test)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x3E", "target": "0x01", "name": "TESTER_PRESENT",         "payload": "60 02 3E 01 00 00 00 00",    "max_raw": "-",    "cli": "tx 6F1 60 02 3E 01", "notes": "VERIFIED: Returns 7E"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x18", "target": "0x00", "name": "READ_DTC_ACTIVE_ONLY",   "payload": "60 04 18 00 FF FF 00 00",    "max_raw": "32B",  "cli": "tx 6F1 60 04 18 00 FF FF", "notes": "VERIFIED: Returns 10 active KOMBI DTCs (A550,A54B,A3BD,A554,A562,A3B6,A3AF,A3BB,E107,E104)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x18", "target": "0x01", "name": "READ_DTC_ALL_SUPPORTED","payload": "60 04 18 01 FF FF 00 00",    "max_raw": "164B", "cli": "tx 6F1 60 04 18 01 FF FF", "notes": "VERIFIED: Returns all 54 supported KOMBI DTCs + status flags"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x20", "name": "IO_CTRL_SPEEDO_NEEDLE",  "payload": "60 05 30 20 06 <HI> <LO> 00", "max_raw": "4625", "cli": "kwpsweep",          "notes": "Direct stepper override to max/min; release with sub=0x00"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x21", "name": "IO_CTRL_TACHO_NEEDLE",   "payload": "60 05 30 21 06 <HI> <LO> 00", "max_raw": "4625", "cli": "kwpsweep",          "notes": "Direct tachometer stepper sweep"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x22", "name": "IO_CTRL_FUEL_NEEDLE",    "payload": "60 05 30 22 06 <HI> <LO> 00", "max_raw": "1810", "cli": "kwpsweep",          "notes": "Direct fuel gauge stepper sweep"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x23", "name": "IO_CTRL_MPG_OIL_NEEDLE", "payload": "60 05 30 23 06 <HI> <LO> 00", "max_raw": "1810", "cli": "kwpsweep",          "notes": "Direct MPG (320i) / Oil temp stepper sweep"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x24", "name": "IO_CTRL_CRUISE_RING",    "payload": "60 05 30 24 06 <HI> <LO> 00", "max_raw": "-",    "cli": "-",                 "notes": "Cruise ring stepper (high-cluster variants)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x26", "name": "IO_CTRL_TARGET_26",      "payload": "60 03 30 26 00 ...",          "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED supported IO-Ctrl target (0x70 0x26 on release)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x27", "name": "IO_CTRL_TARGET_27",      "payload": "60 03 30 27 00 ...",          "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED supported IO-Ctrl target (0x70 0x27 on release)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x29", "name": "IO_CTRL_TARGET_29",      "payload": "60 03 30 29 00 ...",          "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED supported IO-Ctrl target (0x70 0x29 on release)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x2A", "name": "IO_CTRL_TARGET_2A",      "payload": "60 05 30 2A 06 01 00 00",     "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED accepted sub=0x06 (70 2A)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x2B", "name": "IO_CTRL_TELLTALES",      "payload": "60 05 30 2B 06 <MASK>",       "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED indicator lamp bitmask test target"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x2C", "name": "IO_CTRL_TARGET_2C",      "payload": "60 03 30 2C 00 ...",          "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED supported IO-Ctrl target (0x70 0x2C on release)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x30", "name": "IO_CTRL_TARGET_30_DIM",  "payload": "60 03 30 30 01/06 ...",       "max_raw": "0xD0", "cli": "-",                 "notes": "VERIFIED accepted sub=0x01 (70 30 01 D0) & sub=0x06 (70 30)!"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x31", "name": "IO_CTRL_TARGET_31",      "payload": "60 03 30 31 00 ...",          "max_raw": "-",    "cli": "-",                 "notes": "VERIFIED supported IO-Ctrl target (0x70 0x31 on release)"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x30", "target": "0x32", "name": "IO_CTRL_TARGET_32_READ", "payload": "60 03 30 32 01 ...",          "max_raw": "0x20", "cli": "-",                 "notes": "VERIFIED accepted sub=0x01 (70 32 20)!"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x14", "target": "ALL",  "name": "CLEAR_DIAG_DTC_MEM",     "payload": "<MOD> 03 14 FF FF 00 00 00",  "max_raw": "0x8B", "cli": "dtcclear",          "notes": "Sweeps modules 0x00..0x8B clearing primary DTCs"},
    {"req_id": "0x6F1", "resp_id": "0x660", "sid": "0x31", "target": "0x06", "name": "CLEAR_SHADOW_DTC_MEM",   "payload": "<MOD> 03 31 06 00 00 00 00",  "max_raw": "0x8B", "cli": "dtcclear",          "notes": "Sweeps modules 0x00..0x8B clearing shadow memory"},
]


def scan_real_dumps() -> Dict[int, Dict[str, Any]]:
    stats: Dict[int, Dict[str, Any]] = defaultdict(lambda: {"count": 0, "dlcs": set(), "sources": Counter(), "sample": ""})
    for name, fp in DUMP_FILES.items():
        if not fp.exists():
            continue
        with fp.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("Time"):
                    continue
                parts = s.split()
                if len(parts) < 4:
                    continue
                try:
                    cid = int(parts[1], 16)
                    dlc = int(parts[2])
                    payload = " ".join(parts[3 : 3 + dlc])
                    st = stats[cid]
                    st["count"] += 1
                    st["dlcs"].add(dlc)
                    st["sources"][name] += 1
                    if not st["sample"]:
                        st["sample"] = f"[{dlc}] {payload}"
                except Exception:
                    continue
    return stats


def load_internet_dbcs() -> Dict[int, Dict[str, Any]]:
    """Parse opendbc, nberlette DBC, and loopybunny HTML into canonical fallback metadata."""
    inet_dir = PROJ / "Sources" / "Internet_Research"
    dbc_map: Dict[int, Dict[str, Any]] = {}

    for fn in ["nberlette_bmw_e90.dbc", "opendbc_bmw_e9x_e8x_new.dbc"]:
        fp = inet_dir / fn
        if not fp.exists():
            continue
        cur = None
        for line in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^BO_\s+(\d+)\s+([^:]+):\s*(\d+)\s+(\S+)", line)
            if m:
                cid = int(m.group(1))
                if cid < 0x800:
                    cur = cid
                    if cid not in dbc_map:
                        dbc_map[cid] = {
                            "name": m.group(2).strip(),
                            "dlc": m.group(3).strip(),
                            "tx": m.group(4).strip(),
                            "sigs": [],
                            "source": fn,
                        }
                else:
                    cur = None
            elif cur is not None:
                sm = re.match(r"^\s+SG_\s+(\S+)\s*:\s*(\d+\|\d+@[^\s]+)\s+\(([^)]+)\)\s+\[([^\]]+)\]\s+\"([^\"]*)\"", line)
                if sm and len(dbc_map[cur]["sigs"]) < 6:
                    dbc_map[cur]["sigs"].append(f"{sm.group(1)}({sm.group(2)},{sm.group(3)},{sm.group(5)})")

    lb_fp = inet_dir / "loopybunny_k_can.html"
    if lb_fp.exists():
        lb_html = lb_fp.read_text(encoding="utf-8", errors="ignore")
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", lb_html, re.S | re.I):
            tds = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", td))).strip()
                   for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
            if tds:
                m = re.match(r"^(?:0x)?([0-7][0-9A-Fa-f]{2})\b", tds[0])
                if m:
                    cid = int(m.group(1), 16)
                    desc = " | ".join(tds[1:])[:180]
                    if cid not in dbc_map:
                        dbc_map[cid] = {"name": f"LB_0x{cid:03X}", "dlc": tds[1] if len(tds) > 1 else "8", "tx": "E90_BUS", "sigs": [desc], "source": "loopybunny_k_can.html"}
                    elif desc and len(dbc_map[cid]["sigs"]) == 0:
                        dbc_map[cid]["sigs"].append(desc)
    return dbc_map


def build_merged_can_rows(dump_stats: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    inet_dbc = load_internet_dbcs()
    by_id: Dict[int, Dict[str, Any]] = {}
    for item in CAN_CATALOG:
        cid = item["id"]
        st = dump_stats.get(cid, {})
        by_id[cid] = {
            "can_id_hex": f"0x{cid:03X}",
            "can_id_int": cid,
            "signal_name": item["name"],
            "module": item["mod"],
            "direction": item["dir"],
            "dlc": item["dlc"],
            "cycle_ms": item["ms"],
            "byte_layout": item["layout"],
            "scaling_formula": item["formula"],
            "verified_status": item["status"],
            "dump_frame_count": st.get("count", 0),
            "dump_sources": ", ".join(f"{k}:{v}" for k, v in st.get("sources", {}).items()) or "firmware_only",
            "sample_payload": st.get("sample", "-"),
            "notes": item["notes"],
        }

    all_extra_ids = sorted(set(dump_stats.keys()) | set(inet_dbc.keys()))
    for cid in all_extra_ids:
        if cid in by_id:
            continue
        st = dump_stats.get(cid, {})
        dbc = inet_dbc.get(cid)
        if dbc:
            sname = dbc["name"]
            mod = dbc["tx"]
            sigs_txt = "; ".join(dbc["sigs"])
            layout = sigs_txt if sigs_txt else f"DBC {dbc['source']} ({dbc['tx']})"
            notes = f"Imported from {dbc['source']}" + (" + real K-CAN dumps." if st else ".")
            status = "DBC_MAPPED"
            dlcs = ",".join(str(x) for x in sorted(st["dlcs"])) if st else dbc["dlc"]
        elif 0x480 <= cid <= 0x4FF:
            sname = f"OSEK_NM_ALIVE_NODE_0x{cid:03X}"
            mod = f"NM_0x{cid-0x480:02X}"
            layout = "b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt"
            notes = "OSEK Network Management wake/sleep ring frame in real K-CAN dumps."
            status = "REAL_CAR_LOG_ONLY"
            dlcs = ",".join(str(x) for x in sorted(st["dlcs"]))
        elif 0x580 <= cid <= 0x5FF:
            sname = f"CHECK_CONTROL_OR_CBS_0x{cid:03X}"
            mod = f"ECU_0x{cid-0x580:02X}"
            layout = "b0..b7=Check-Control / CBS / Service telemetry"
            notes = "Service / Check-Control / CBS status frame observed in real K-CAN dumps."
            status = "REAL_CAR_LOG_ONLY"
            dlcs = ",".join(str(x) for x in sorted(st["dlcs"]))
        else:
            sname = f"KCAN_BUS_FRAME_0x{cid:03X}"
            mod = "VEHICLE_BUS"
            layout = "See sample_payload from real E90/E64 K-CAN dump"
            notes = "Captured in real BMW E90 M3 / E64 K-CAN logs."
            status = "REAL_CAR_LOG_ONLY"
            dlcs = ",".join(str(x) for x in sorted(st["dlcs"]))

        by_id[cid] = {
            "can_id_hex": f"0x{cid:03X}",
            "can_id_int": cid,
            "signal_name": sname,
            "module": mod,
            "direction": "BUS_BROADCAST",
            "dlc": dlcs,
            "cycle_ms": 0,
            "byte_layout": layout,
            "scaling_formula": "DBC_SIGNALS" if dbc else "RAW_HEX",
            "verified_status": status,
            "dump_frame_count": st.get("count", 0),
            "dump_sources": ", ".join(f"{k}:{v}" for k, v in st.get("sources", {}).items()) if st else "dbc_only",
            "sample_payload": st.get("sample", "-"),
            "notes": notes,
        }

    return sorted(by_id.values(), key=lambda r: (
        {"VERIFIED_ON_BENCH": 0, "VERIFIED_BIDIR_RX": 1, "VERIFIED_BIDIR_TX": 2, "FIRMWARE_TX_CODED": 3, "DBC_MAPPED": 4, "REAL_CAR_LOG_ONLY": 5}.get(r["verified_status"], 9),
        r["can_id_int"]
    ))


def build_e90_db(can_rows: List[Dict[str, Any]]) -> None:
    E90_DB.parent.mkdir(parents=True, exist_ok=True)
    if E90_DB.exists():
        E90_DB.unlink()

    now = datetime.now().isoformat(timespec="seconds")
    conn = sqlite3.connect(str(E90_DB))
    conn.executescript("""
        CREATE TABLE hardware_profiles (
            profile_id TEXT PRIMARY KEY,
            component_type TEXT NOT NULL,
            model TEXT NOT NULL,
            manufacturer TEXT,
            specs_json TEXT NOT NULL,
            verified_at TEXT NOT NULL
        );
        CREATE TABLE wiring_pinout (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_device TEXT NOT NULL,
            source_pin TEXT NOT NULL,
            target_device TEXT NOT NULL,
            target_pin TEXT NOT NULL,
            signal_name TEXT NOT NULL,
            notes TEXT
        );
        CREATE TABLE electrical_baseline (
            metric_id TEXT PRIMARY KEY,
            condition TEXT NOT NULL,
            measurement_point TEXT NOT NULL,
            expected_value TEXT NOT NULL,
            verified_notes TEXT
        );
        CREATE TABLE can_ids (
            can_id_hex TEXT PRIMARY KEY,
            can_id_int INTEGER NOT NULL,
            signal_name TEXT NOT NULL,
            module TEXT NOT NULL,
            direction TEXT NOT NULL,
            dlc TEXT NOT NULL,
            cycle_ms INTEGER NOT NULL,
            byte_layout TEXT NOT NULL,
            scaling_formula TEXT NOT NULL,
            verified_status TEXT NOT NULL,
            dump_frame_count INTEGER NOT NULL,
            dump_sources TEXT NOT NULL,
            sample_payload TEXT NOT NULL,
            notes TEXT
        );
        CREATE TABLE check_control_ids (
            cc_id INTEGER PRIMARY KEY,
            cli_alias TEXT,
            description TEXT NOT NULL,
            severity TEXT NOT NULL,
            verified_status TEXT NOT NULL
        );
        CREATE TABLE kwp2000_commands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            req_id TEXT NOT NULL,
            resp_id TEXT NOT NULL,
            sid TEXT NOT NULL,
            target TEXT NOT NULL,
            name TEXT NOT NULL,
            payload TEXT NOT NULL,
            max_raw TEXT,
            cli_command TEXT,
            notes TEXT
        );
        CREATE TABLE bench_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp_local TEXT NOT NULL,
            artifact_ref TEXT NOT NULL,
            stage TEXT NOT NULL,
            observation TEXT NOT NULL,
            verified_signals TEXT NOT NULL
        );
        CREATE TABLE installed_libraries (
            name TEXT NOT NULL,
            ecosystem TEXT NOT NULL,
            version TEXT,
            purpose TEXT NOT NULL,
            PRIMARY KEY (name, ecosystem)
        );
        CREATE TABLE sessions (
            session_id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            source_mode TEXT NOT NULL,
            port TEXT,
            bitrate_kbps INTEGER,
            total_frames INTEGER DEFAULT 0,
            unique_ids INTEGER DEFAULT 0,
            notes TEXT
        );
        CREATE TABLE can_frames_raw (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            host_ts TEXT NOT NULL,
            bus_ms TEXT,
            can_id_hex TEXT NOT NULL,
            signal_name TEXT,
            dlc INTEGER NOT NULL,
            raw_hex TEXT NOT NULL,
            decoded_text TEXT
        );
        CREATE TABLE tools_registry (
            tool_id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            path TEXT NOT NULL,
            usage_command TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE learned_skills (
            skill_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE kwp2000_ecu_ident (
            did_hex TEXT PRIMARY KEY,
            byte_len INTEGER NOT NULL,
            raw_hex TEXT NOT NULL,
            ascii_preview TEXT NOT NULL,
            decoded_meaning TEXT
        );
        CREATE TABLE kwp2000_local_data (
            lid_hex TEXT PRIMARY KEY,
            byte_len INTEGER NOT NULL,
            raw_hex TEXT NOT NULL,
            ascii_preview TEXT NOT NULL,
            decoded_meaning TEXT
        );
        CREATE TABLE kwp2000_common_data (
            did_hex TEXT PRIMARY KEY,
            byte_len INTEGER NOT NULL,
            raw_hex TEXT NOT NULL,
            ascii_preview TEXT NOT NULL,
            decoded_meaning TEXT
        );
        CREATE TABLE kombi_dtcs (
            dtc_hex TEXT PRIMARY KEY,
            status_byte TEXT NOT NULL,
            is_active INTEGER NOT NULL,
            source_service TEXT NOT NULL,
            description TEXT NOT NULL
        );
    """)

    hw = [
        ("e90_kombi_[HW_ID_REDACTED]", "INSTRUMENT_CLUSTER", "BMW E90/E91 KOMBI ([HW_ID_REDACTED])", "Johnson Controls",
         json.dumps({"part": "[HW_ID_REDACTED]", "zb_nr": "[HW_ID_REDACTED]", "hw": "25", "sw": "89.45.80", "cod": "08", "diag": "08D0", "ai": "02", "date": "[DATE_REDACTED]", "vehicle": "2010 RHD Manual Petrol 320i", "dials": "0-160 mph / 0-260 km/h, fuel, 0-7000 RPM, mpg", "bus": "K-CAN 100 kbps (ISO 11898-3 fault-tolerant)", "connector": "X11175 18-pin"}), now),
        ("ks0411_shield", "CAN_SHIELD", "Keyestudio KS0411 CAN-BUS Shield", "Keyestudio",
         json.dumps({"can_controller": "MCP2515", "transceiver": "MCP2551", "level_shifter": "CD4050BCM", "crystal_mhz": 16, "mcp_clock_define": "MCP_16MHZ", "termination_smd": "121 (120 Ohm) REMOVED -> full bidirectional TEC=0/REC=0", "cs_pin": "D10", "sd_cs_pin": "D9 (OUTPUT HIGH)", "int_pin": "D8 (polled)"}), now),
        ("arduino_uno_r3", "MCU_BOARD", "Arduino Uno R3 (ATmega328P)", "Arduino",
         json.dumps({"mcu": "ATmega328P", "clock_mhz": 16, "sram_bytes": 2048, "flash_bytes": 32256, "port": "COMx", "baud": 115200, "compiled_flash": "21972 bytes (68%)", "compiled_sram": "840 bytes (41%)"}), now),
    ]
    conn.executemany("INSERT INTO hardware_profiles VALUES (?,?,?,?,?,?)", hw)

    pins = [
        ("12V Bench PSU", "+12 V (2-3A fused)", "KOMBI X11175", "Pin 9", "Terminal 30 Constant +12 V", "Regulated 12.0 V DC only"),
        ("12V Bench PSU", "GND (-)", "KOMBI X11175", "Pin 18", "Power Ground", "Tied to common star ground"),
        ("12V PSU / Pin 18", "GND", "KS0411 4-pin", "GND", "CAN Reference Ground", "Mandatory common GND across PSU, KOMBI, Uno"),
        ("KS0411 4-pin", "CAN-H", "KOMBI X11175", "Pin 6", "K-CAN High", "Twisted pair with CAN-L"),
        ("KS0411 4-pin", "CAN-L", "KOMBI X11175", "Pin 7", "K-CAN Low", "Twisted pair with CAN-L"),
        ("KOMBI X11175", "Pin 4", "KOMBI X11175", "Pin 5", "Outside Air Temp NTC", "Tier 2 B50K verified -20.0C..+50.0C (+3.0C freeze chime); 10k=+10.0C"),
        ("KOMBI X11175", "Pin 16", "KOMBI X11175", "Pin 18 (GND)", "BC / Stalk Analog Ladder", "Tier 2 verified: 1k=BC/Enter (0x21 07=0x80), 2k=Up (0x10), 3k=Down (0x20)"),
        ("Arduino Uno", "D10", "KS0411", "D10", "MCP2515 SPI CS", "Hardware SPI chip select"),
        ("Arduino Uno", "D9", "KS0411", "D9", "MicroSD SPI CS", "Forced OUTPUT HIGH in setup()"),
        ("Arduino Uno", "D8", "KS0411", "D8", "MCP2515 INT", "Polled via CAN.checkReceive() (not D2)"),
        ("Arduino Uno", "D11/D12/D13", "KS0411", "D11/D12/D13", "SPI MOSI/MISO/SCK", "Hardware SPI bus"),
    ]
    conn.executemany("INSERT INTO wiring_pinout (source_device,source_pin,target_device,target_pin,signal_name,notes) VALUES (?,?,?,?,?,?)", pins)

    elec = [
        ("unpowered_r_canh_canl_open", "Power OFF, KOMBI disconnected", "X11175 Pin 6 <-> Pin 7", "~300 kOhm", "Confirms no internal 120 Ohm resistor inside KOMBI"),
        ("unpowered_r_canl_gnd", "Power OFF, KOMBI disconnected", "X11175 Pin 7 <-> Pin 18", "~170 kOhm", "Fault-tolerant transceiver quiescent impedance"),
        ("unpowered_r_canh_gnd", "Power OFF, KOMBI disconnected", "X11175 Pin 6 <-> Pin 18", "~322 kOhm+", "Quiescent impedance to ground"),
        ("unpowered_r_with_ks0411", "Power OFF, KS0411 connected", "CAN-H <-> CAN-L", "~120 Ohm", "From onboard '121' SMD resistor on KS0411"),
        ("powered_sleep_canl", "12V ON, bus asleep", "CAN-L to Pin 18 GND", "~10.6 V", "Fault-tolerant K-CAN sleep pull-up"),
        ("powered_awake_dc_avg", "12V ON, 0x130 active", "CAN-H / CAN-L to GND", "CAN-H ~1.468 V, CAN-L ~3.7 V", "Active 100 kbps bus levels"),
        ("scope_bit_width_100k", "100 kbps verified bit time", "CAN-H / CAN-L (SDS1202X-E)", "10.0 us/bit", "20.0 us = wrong MCP_16MHZ on 8MHz; 5.0 us = wrong MCP_8MHZ on 16MHz"),
    ]
    conn.executemany("INSERT INTO electrical_baseline VALUES (?,?,?,?,?)", elec)

    conn.executemany(
        "INSERT INTO can_ids VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["can_id_hex"], r["can_id_int"], r["signal_name"], r["module"], r["direction"], r["dlc"],
          r["cycle_ms"], r["byte_layout"], r["scaling_formula"], r["verified_status"], r["dump_frame_count"],
          r["dump_sources"], r["sample_payload"], r["notes"]) for r in can_rows]
    )

    conn.executemany(
        "INSERT INTO check_control_ids VALUES (?,?,?,?,?)",
        [(c["id"], c["alias"], c["name"], c["severity"], c["verified"]) for c in CC_LIST]
    )

    conn.executemany(
        "INSERT INTO kwp2000_commands (req_id,resp_id,sid,target,name,payload,max_raw,cli_command,notes) VALUES (?,?,?,?,?,?,?,?,?)",
        [(k["req_id"], k["resp_id"], k["sid"], k["target"], k["name"], k["payload"], k["max_raw"], k["cli"], k["notes"]) for k in KWP_COMMANDS]
    )

    verifs = [
        ("2026-12-18 00:00:11", "COMx boot log (MCP_8MHZ)", "Initial Flash & Loopback", "Loopback PASS; TEC=128 REC=0; cluster stayed asleep because shield is 16 MHz -> transmitted at 200 kbps", "SPI,MCP2515_LOOPBACK"),
        ("2026-12-18 00:25:57", "First prototype/IMG_20261218_002557.jpg", "MCP_16MHZ Wake-Up Breakthrough", "Switched config.h to MCP_16MHZ -> 0x130 woke KOMBI! Needles stayed at 0 because MCP2515 TX buffers stalled retrying un-ACKed 0x130 across '121' resistor. LCD showed mls -7000, 09/2019, red SERVICE, ABS, Brake, DSC, DTC, TPMS, Seatbelt", "0x130,0x592,WAKEUP"),
        ("2026-12-18 00:31:06", "bmw_e90_can.cpp (AUTO_ONESHOT_ON_NO_ACK)", "One-Shot TX Fix Flashed", "Enabled CAN.enOneShotTX() after 3 un-ACKed TX errors so 0x0AA/0x1A6/0x1A0/0x349/0x1D0/0x21A/0x1F6/0x34F/0x592 all transmit continuously without TX stall", "ONE_SHOT_TX,ALL_GAUGES"),
        ("2026-12-18 00:37:40", "First prototype/IMG_20261218_003740.jpg", "Live Sweep Verified #1", "Speedo ~65 mph, Tach ~2900 RPM, Fuel ~1/8, MPG active, Green Front Fog ON, Red PARK ((P)) LCD, odometer + snowflake alert, orange backlight", "0x0AA,0x1A6,0x349,0x1D0,0x21A,0x202,0x34F"),
        ("2026-12-18 00:37:43", "First prototype/IMG_20261218_003743.jpg", "Live Sweep Verified #2", "Speedo ~15 mph, Tach ~950 RPM, Fuel ~1/8, Amber SERVICE car-on-lift, mls ------, top warning lamps active", "0x0AA,0x1A6,0x349,0x592"),
        ("2026-12-18 00:37:44", "First prototype/IMG_20261218_003744.jpg", "Live Sweep Verified #3", "Speedo ~13 mph, Tach ~1150 RPM, top warning icons cleared by 0x0C0/0x19E/0x0D7/0x0C4 keepalives", "0x0C0,0x19E,0x0D7,0x0C4"),
        ("2026-12-18 00:37:46", "First prototype/IMG_20261218_003746.jpg", "Live Sweep Verified #4", "Speedo ~61 mph, Tach ~3950 RPM, Green LEFT Turn Signal arrow lit cleanly", "0x1F6(0x91)"),
        ("2026-12-18 00:37:51", "First prototype/IMG_20261218_003751.jpg", "Live Sweep Verified #5", "Speedo ~106 mph (~170 km/h), Tach ~4350 RPM, Fuel >1/4, Green RIGHT Turn Signal arrow lit cleanly", "0x0AA,0x1A6,0x349,0x1F6(0xA1)"),
        ("2026-12-18 00:37:57", "First prototype/IMG_20261218_003757.jpg", "Live Sweep Verified #6", "Speedo ~102+ mph, Tach ~3150 RPM, Blue HIGH BEAM + Green FRONT FOG simultaneously lit", "0x21A(0x02|0x20)"),
        ("2026-12-18 01:24:10", "COMx Bidirectional Capture (121 removed)", "Bidirectional RX & 0x1B4 Calibration", "Removing '121' SMD dropped TEC=0 REC=0 immediately! Captured 24 unique live KOMBI TX IDs and calibrated 0x1B4 LCI speed formula (((b1&0x0F)<<8)|b0)/16 across 0/50/100/160/234.5 km/h", "0x1B4,0x202,0x205,0x2BA,0x2C0,0x2CA,0x2F7,0x2F8,0x311,0x328,0x330,0x336,0x338,0x35C,0x35E,0x360,0x362,0x364,0x366,0x367,0x394,0x4E0,0x5E0"),
        ("2026-12-18 01:25:13", "COMx KWP2000 Probe (0x6F1 -> 0x660)", "KWP2000 KOMBI ECU ID & VIN Extraction", "Discovered KOMBI responds on 0x660 (0x600+0x60, not 0x612). Extracted ZB [HW_ID_REDACTED], HW 25, [DATE_REDACTED], donor VIN [VIN_REDACTED], and dealer prog date [DATE_REDACTED]", "0x6F1,0x660,0x1A_80,0x1A_86,0x1A_90,0x21_01,0x21_05,0x3E_01"),
        ("2026-12-18 01:26:20", "logs/bidir_rx_verified_COMx_20261218_012620_raw_named.log", "Live Bidirectional Logger Verified", "Reflashed 0x1B4 & 0x660 firmware fixes and logged 144 live frames across 27 CAN IDs in 6s with TEC=0 REC=0", "ALL_BIDIR_TX_RX"),
        ("2026-12-18 01:49:11", "COMx + 10k Resistor (Pins 4-5)", "10k Outside Temp, 0x200 Cruise, 0x39E Time/Date", "10 kOhm resistor verified: 0x2CA=64 FF (+10.0 C) & 0x366=64 40 09 FC (+10.0 C). cruisealt 1 (0x200) cleared CC-ID 26 in 0x336! 0x39E updated 0x2F8 RTC to 18.12.2026!", "0x2CA,0x366,0x200,0x336,0x39E,0x2F8"),
        ("2026-12-18 01:49:47", "logs/kwp2000_full_scan_20261218_014947.json", "Full KWP2000 ECU/Data/IO Scan", "Scanned 0x10, 0x1A (14 IDs), 0x21 (48 IDs incl. odometer [ODO_REDACTED] km & +10.0C), 0x30 (13 IO targets), and 0x18 00/01 FF FF (10 active DTCs / 54 supported DTCs)", "0x6F1,0x660,0x1A,0x21,0x30,0x18"),
        ("2026-12-18 01:51:35", "config.h (CRUISE_USE_0X200=1)", "Cruise 0x200 + 10k Temp Flash Verified", "Flashed CRUISE_USE_0X200=1 to COMx; boot verified OutsideTemp=10 C, Disp=12..22 mph HB=ON, TEC=0 REC=0", "0x200,0x2CA,0x1B4"),
        ("2026-12-18 02:10:24", "logs/tier1_reverse_eng_kwp_20261218_020944.log", "Tier 1 KWP2000 & Differential 0x21 Decode", "Opened Session 0x88 (50 88), mapped 0x29/0x2C multi-byte IO reads, decoded 10 live 0x21 blocks (0x05 Spd, 0x06 RPM, 0x0A Fuel ADCs, 0x0B Odo, 0x0E Ign, 0x25 HB), and proved 0x14 FF FF clears 10->0 DTCs (0x0A8/0CE/175/380/NM prevent 6/10 timeouts)", "0x10_88,0x21,0x30,0x14,0x18"),
        ("2026-12-18 02:11:59", "logs/tier1_reverse_eng_cc_20261218_021042.log", "Tier 1 Full Check-Control 0x592 Matrix", "Scanned 377 CC-IDs on 0x592 -> 213 acknowledged live in 0x336/0x338", "0x592,0x336,0x338"),
        ("2026-12-18 02:30:00", "E90_Cluster_KS0411_MCP2515 (txmode CLI)", "Firmware Quiet Listen / 0x130 Wake-Only Mode Added", "Added txmode <0=silent|1=wake_0x130_only|2=all> CLI + non-blocking capture isolation compiled at 21972B flash / 840B SRAM", "TXMODE_0_1_2,0x130"),
        ("2026-12-18 03:10:31", "logs/tier2_pin16_1k_retest2_20261218_030941_frames.csv", "Tier 2 Pin 16 1k BC Button Verified", "1k on Pin 16 <-> GND cycled LCD OBC pages (74.3 mpg / v=0 / blank / 355 mi / 73 mph) locally; dismissing active warning emitted 0x338 state=0x01 + 28s hold; 0x35E b2 proved 1-min journey timer", "PIN16_1K,0x338,0x35E"),
        ("2026-12-18 03:33:06", "logs/tier2_pin16_menus_redo_20261218_032756_frames.csv", "Tier 2 Pin 16 1k/2k/3k Menus & CHECK CC-IDs", "Verified 2k=Forward, 3k=Backward, 1k=Enter across CHECK/OIL/TIME/DATE/SERVICE-INFO. CHECK view emitted 0x338 state=0x04 across CC 97/207/73; SET TIME/DATE updated 0x2F8; SERVICE-INFO emitted 0x5E0=01 03 81 bursts", "PIN16_2K_3K,0x338,0x2F8,0x5E0"),
        ("2026-12-18 03:45:08", "logs/tier2_pins45_b50k_temp_sweep_20261218_034239_frames.csv", "Tier 2 Pins 4-5 B50K Temp Sweep (-20C..+50C)", "Swept B50K across -20.0C (0x28) to +50.0C (0xB4) on 0x2CA/0x366 (0x2CA=FF OPEN below -20C, 0x366=B4); <=+3.0C triggered CC-ID 79 + 8s 0x336 popup + 3.0s 0x205 chime + 0x338 multi-frame ASCII ('+3.0C', '-10.0C')", "PINS4_5_B50K,0x2CA,0x366,0x205,0x336,0x338"),
        ("2026-12-18 03:55:36", "logs/kwp2000_0x21_watch_20261218_035018.json", "Tier 2 KWP2000 0x22 DIDs & 0x21 07/22 Bitmasks", "Discovered SID 0x22 (20 coding/CBS/AIF DIDs in 0x10xx/0x25xx/0x30xx) + 0x23/0x31 support; mapped Pin 16 bitmask in 0x21 0x07 (0x80=1k, 0x10=2k, 0x20=3k) and asymmetric heat-soak filter in 0x21 0x22", "SID_0x22,0x21_0x07,0x21_0x22,0x21_0x25"),
    ]
    conn.executemany("INSERT INTO bench_verifications (timestamp_local,artifact_ref,stage,observation,verified_signals) VALUES (?,?,?,?,?)", verifs)

    libs = [
        ("mcp_can", "Arduino", "1.5.1", "Primary MCP2515 driver (Cory J. Fowler) - supports enOneShotTX() & 100 kbps"),
        ("CAN", "Arduino", "0.3.1", "Sandeep Mistry CAN library (used by Adam-Sidor reference)"),
        ("autowp-mcp2515", "Arduino", "1.3.1", "Alternative MCP2515 C++ library"),
        ("ACAN2515", "Arduino", "2.1.5", "Pierre Molinaro MCP2515 driver"),
        ("ACAN2515Tiny", "Arduino", "1.0.6", "Lightweight MCP2515 driver"),
        ("107-Arduino-MCP2515", "Arduino", "1.5.2", "107-Systems MCP2515 driver"),
        ("AA_MCP2515", "Arduino", "1.0.7", "MCP2515 alternative driver"),
        ("Adafruit MCP2515", "Arduino", "0.2.1", "Adafruit MCP2515 CAN driver"),
        ("Adafruit CAN", "Arduino", "0.2.3", "Adafruit CAN abstraction"),
        ("Adafruit BusIO", "Arduino", "1.17.4", "Dependency for Adafruit CAN/MCP2515"),
        ("mcp_canbus", "Arduino", "1.0.0", "Legacy CAN-BUS shield driver"),
        ("ACAN_ESP32", "Arduino", "3.0.3", "ESP32 TWAI CAN driver for future projects"),
        ("due_can", "Arduino", "2.0.1", "Arduino Due CAN driver"),
        ("OBD2", "Arduino", "0.0.1", "OBD-II PID helper"),
        ("OBD2 CanBus", "Arduino", "1.0.1", "OBD-II CAN helper"),
        ("ESP32 TWAI ISO-TP", "Arduino", "0.0.1", "ISO 15765-2 multi-frame transport"),
        ("ELMDuino", "Arduino", "3.4.1", "ELM327 Arduino client"),
        ("SD", "Arduino", "1.3.0", "MicroSD library (KS0411 D9 slot)"),
        ("elapsedMillis", "Arduino", "1.0.6", "Non-blocking millisecond timers"),
        ("pyserial", "Python", "installed", "COMx serial telemetry & raw logger communication"),
        ("reportlab", "Python", "installed", "PDF engineering report generation"),
        ("pillow", "Python", "installed", "Prototype photo inspection & PDF thumbnail embedding"),
        ("matplotlib", "Python", "installed", "Telemetry/sweep plotting"),
    ]
    conn.executemany("INSERT INTO installed_libraries VALUES (?,?,?,?)", libs)

    tools = [
        ("e90_kombi_firmware", "FIRMWARE", "E90_Cluster_KS0411_MCP2515.ino",
         str(PROJ / "E90_Cluster_KS0411_MCP2515" / "E90_Cluster_KS0411_MCP2515.ino"),
         "arduino-cli compile -b arduino:avr:uno && arduino-cli upload -p COMx -b arduino:avr:uno", now),
        ("e90_can_logger", "PYTHON_LOGGER", "e90_can_logger.py",
         str(PROJ / "tools" / "e90_can_logger.py"),
         "python \"Projects/BMW E90 Cluster/tools/e90_can_logger.py\" --live --port COMx --duration 10", now),
        ("e90_kwp2000_scanner", "KWP2000_SCANNER", "e90_kwp2000_scanner.py",
         str(PROJ / "tools" / "e90_kwp2000_scanner.py"),
         "python \"Projects/BMW E90 Cluster/tools/e90_kwp2000_scanner.py\" --port COMx", now),
        ("e90_db_builder", "DATABASE_TOOL", "build_e90_database_and_exports.py",
         str(PROJ / "tools" / "build_e90_database_and_exports.py"),
         "python \"Projects/BMW E90 Cluster/tools/build_e90_database_and_exports.py\"", now),
        ("e90_report_gen", "REPORT_GENERATOR", "generate_e90_report_and_logs.py",
         str(PROJ / "tools" / "generate_e90_report_and_exports.py").replace("and_exports", "and_logs"),
         "python \"Projects/BMW E90 Cluster/tools/generate_e90_report_and_logs.py\"", now),
    ]
    conn.executemany("INSERT INTO tools_registry VALUES (?,?,?,?,?,?)", tools)

    skills = [
        ("bmw_e90_kombi_bench_bringup", "BMW E90 KOMBI ([HW_ID_REDACTED], SW 89.45.80) K-CAN Bench Bring-Up",
         "100 kbps K-CAN on Uno + KS0411 requires MCP_16MHZ (verified crystal), D9 SD_CS forced HIGH, D8 polled INT, common GND, and One-Shot TX (CAN.enOneShotTX()) while the 121 (120 Ohm) SMD resistor remains populated.", now),
    ]
    conn.executemany("INSERT INTO learned_skills VALUES (?,?,?,?)", skills)

    # Ingest live KWP2000 scan JSON (0x1A + 0x21) and live DTCs
    kwp_json_files = sorted((PROJ / "logs").glob("kwp2000_full_scan_*.json"))
    meaning_1a = {
        "0x80": "Full BMW AIF/ZUSB header (ZB [HW_ID_REDACTED], HW25, COD08, DIAG 08D0, [DATE_REDACTED], RP)",
        "0x86": "User Info Field (Short VIN [VIN_REDACTED], Dealer Prog Date [DATE_REDACTED], ZB [HW_ID_REDACTED])",
        "0x87": "Original Factory Boot/Program ZUSB ([HW_ID_REDACTED] x3)",
        "0x89": "Supplier Assembly/Serial ASCII ([SERIAL_REDACTED])",
        "0x90": "Donor Car Short VIN ([VIN_REDACTED])",
        "0x91": "Active ZUSB Blocks ([HW_ID_REDACTED] x3)",
        "0x97": "Supplier Variant Code (RP)",
        "0x9A": "Hardware Index (HW 25)",
        "0x9B": "Coding Index (COD 08)",
        "0x9C": "Diagnostic Index (08D0)",
        "0x9D": "Production Date ([DATE_REDACTED])",
    }
    meaning_21 = {
        "0x05": "Live Speed Value (0x0087 = 135 @ 140 km/h)",
        "0x06": "Live Engine RPM (0x0FA0 = 4000 RPM)",
        "0x07": "Pin 16 Stalk Analog Ladder Bitmask (0x00=Idle, 0x80=1k BC/Enter, 0x10=2k Up, 0x20=3k Down)",
        "0x08": "Dealer Programming Date ([DATE_REDACTED])",
        "0x09": "Active Check-Control Count + CC-IDs (e.g. 97, 286, 207, 73)",
        "0x0A": "4x 16-bit Fuel/Gauge Stepper ADCs (0x0196 @ 10% -> 0x079C @ 50% -> 0x0E01 @ 90%)",
        "0x0B": "Odometer in km (0x0276E7..0x027703 = 161,511..161,539 km)",
        "0x0E": "Ignition Terminal State (0x01=ACC, 0x03=RUN)",
        "0x0F": "Check-Control History + Odometer Timestamp Pairs (0x4EE0)",
        "0x14": "Check-Control 77-byte active/history bitmap",
        "0x20": "Live KOMBI RTC Clock/Date (HH MM SS DD MM YYYY)",
        "0x21": "Internal Voltage / Thermistor ADC (0x30AF..0x30E7)",
        "0x22": "Outside Air Temp [Raw, Damped] (0.5C - 40C; falls instant, warms damped)",
        "0x25": "Handbrake / Temp Sensor Invalid Flag (0x00=OFF, 0x01=ON, 0xFF=NTC OPEN)",
        "0x90": "Donor Car Short VIN ([VIN_REDACTED])",
        "0xB0": "KOMBI CBS Configuration Header (37B)",
        "0xB1": "CBS Engine Oil Service Record",
        "0xB2": "CBS Front Brakes Record",
        "0xB3": "CBS Brake Fluid Record",
        "0xB5": "CBS Rear Brakes Record",
        "0xB9": "CBS Vehicle Check Record",
        "0xBD": "CBS Microfilter / Inspection Record",
        "0xC0": "Active Fault Memory Snapshot (10 DTCs)",
        "0xC1": "Active Fault / CC Snapshot (Echoes active CC-IDs in bytes 21..30)",
    }
    if kwp_json_files:
        kj = json.loads(kwp_json_files[-1].read_text(encoding="utf-8"))
        for k, v in kj.get("sid_1a_ecu_id", {}).items():
            conn.execute("INSERT OR REPLACE INTO kwp2000_ecu_ident VALUES (?,?,?,?,?)",
                         (k, v["len"], v["hex"], v["ascii"], meaning_1a.get(k, "BMW KOMB87 ECU ID block")))
        for k, v in kj.get("sid_21_local_id", {}).items():
            conn.execute("INSERT OR REPLACE INTO kwp2000_local_data VALUES (?,?,?,?,?)",
                         (k, v["len"], v["hex"], v["ascii"], meaning_21.get(k, "BMW KOMB87 Local Data block")))

    sid22_files = sorted((PROJ / "logs").glob("kwp2000_sid22_scan_*.json"))
    meaning_22 = {
        "0x1000": "CBS General Status Summary (14 FF 14)",
        "0x1001": "CBS Service Items Structs (0x11 BrakeFluid, 0x20 Microfilter, 0x03 Inspection)",
        "0x100A": "CBS Service Reset Counter / Flag",
        "0x2500": "BMW AIF / Program Calibration ID x3 ('0631I40F130A' + 09 18 32 12)",
        "0x2501": "Firmware Header Control Flag (40 80 02)",
        "0x2502": "BMW Base Coding Index x3 ('0631I40')",
        "0x2503": "BMW Secondary Coding Variant x3 ('0631I41F170A')",
        "0x2504": "Calibration Check Status (00)",
        "0x2506": "Firmware Variant Word (00 C1)",
        "0x3000": "NETCODED Config Block 0 (BC / Units / Chime Config)",
        "0x3001": "Check-Control & Bus Feature Enable Bitmask (63B)",
        "0x3002": "EEPROM Calibration Block 2",
        "0x3003": "Display / Scale Parameter Pair (1C 1C)",
        "0x3004": "KOMBI Feature Config Block 4",
        "0x3005": "Indicator / Dimmer / Illumination Map",
        "0x3006": "NTC / Gauge Sensor Lookup Table (16-bit LE monotonic curve)",
        "0x3007": "Cluster Configuration Block 7",
        "0x3008": "Gauge Scaling & Warning Thresholds (0x05DC=1500, 0x012C=300, 0x003C=60)",
        "0x3009": "CBS Coding Matrix (mirrors 0x21 0xB0)",
        "0x3050": "Extended Coding Checksum / Option Block",
    }
    if sid22_files:
        sj = json.loads(sid22_files[-1].read_text(encoding="utf-8"))
        for k, v in sj.get("found_22", {}).items():
            hx = v["hex"]
            blen = len(hx.split())
            conn.execute("INSERT OR REPLACE INTO kwp2000_common_data VALUES (?,?,?,?,?)",
                         (k, blen, hx, v.get("ascii", ""), meaning_22.get(k, "BMW KOMB87 SID 0x22 Coding/Status DID")))

    # Re-ingest all captured CSV sessions so rebuilds never wipe Tier 1 & Tier 2 raw frames!
    import sys as _sys
    if str(PROJ / "tools") not in _sys.path:
        _sys.path.insert(0, str(PROJ / "tools"))
    from e90_can_logger import get_id_meta, decode_frame
    for csv_fp in sorted((PROJ / "logs").glob("*_frames.csv")):
        sid = csv_fp.name[:-len("_frames.csv")]
        rows_to_ins = []
        ids_seen = set()
        first_ts = None
        last_ts = None
        with csv_fp.open("r", newline="", encoding="utf-8") as cf:
            for r in csv.DictReader(cf):
                ts_val = r["timestamp"]
                if first_ts is None:
                    first_ts = ts_val
                last_ts = ts_val
                cid_hex = r["can_id_hex"]
                cid_int = int(cid_hex, 16)
                ids_seen.add(cid_hex)
                bs = [int(x, 16) for x in r["raw_hex"].split() if x]
                meta = get_id_meta(cid_int)
                dec = decode_frame(cid_int, bs)
                rows_to_ins.append((sid, int(r["seq"]), ts_val, r["bus_ms"], cid_hex, meta["name"], int(r["dlc"]), r["raw_hex"], dec))
        src_mode = "DUMP_PARSE" if "m3_" in sid else "LIVE_SERIAL_COMx"
        conn.execute(
            "INSERT OR REPLACE INTO sessions (session_id, started_at, ended_at, source_mode, port, bitrate_kbps, total_frames, unique_ids, notes) VALUES (?,?,?,?,?,?,?,?,?)",
            (sid, first_ts or now, last_ts or now, src_mode, "COMx" if src_mode.startswith("LIVE") else "-", 100, len(rows_to_ins), len(ids_seen), f"Synced from logs/{csv_fp.name}")
        )
        if rows_to_ins:
            conn.executemany(
                "INSERT INTO can_frames_raw (session_id, seq, host_ts, bus_ms, can_id_hex, signal_name, dlc, raw_hex, decoded_text) VALUES (?,?,?,?,?,?,?,?,?)",
                rows_to_ins
            )

    active_dtcs = [
        ("0xA550", "0x20", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (DME / engine / speed)"),
        ("0xA54B", "0x60", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (DSC / brake)"),
        ("0xA3BD", "0x20", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (FRM / JBE lights)"),
        ("0xA554", "0x20", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (drivetrain/body)"),
        ("0xA562", "0x60", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (EGS/CAS/body)"),
        ("0xA3B6", "0x60", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (CAS / reverse / terminal)"),
        ("0xA3AF", "0x60", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (missing vehicle bus node)"),
        ("0xA3BB", "0x60", 1, "0x18 00 FF FF", "KOMBI: CAN ID timeout (missing vehicle bus node)"),
        ("0xE107", "0x24", 1, "0x18 00 FF FF", "KOMBI: K-CAN communication / missing vehicle nodes"),
        ("0xE104", "0x20", 1, "0x18 00 FF FF", "KOMBI: K-CAN bus fault / bench isolation"),
    ]
    conn.executemany("INSERT OR REPLACE INTO kombi_dtcs VALUES (?,?,?,?,?)", active_dtcs)

    conn.commit()
    conn.close()


def sync_main_databases(can_rows: List[Dict[str, Any]]) -> Dict[str, int]:
    now = datetime.now().isoformat(timespec="seconds")

    # 1. automotive_universal.db
    c_u = sqlite3.connect(str(MAIN_AUTO_DB))
    c_u.execute("""
        CREATE TABLE IF NOT EXISTS bmw_e90_can_ids (
            can_id_hex TEXT PRIMARY KEY,
            can_id_int INTEGER NOT NULL,
            signal_name TEXT NOT NULL,
            module TEXT NOT NULL,
            direction TEXT NOT NULL,
            dlc TEXT NOT NULL,
            cycle_ms INTEGER NOT NULL,
            byte_layout TEXT NOT NULL,
            scaling_formula TEXT NOT NULL,
            verified_status TEXT NOT NULL,
            dump_frame_count INTEGER NOT NULL,
            sample_payload TEXT NOT NULL,
            notes TEXT
        )
    """)
    c_u.execute("""
        CREATE TABLE IF NOT EXISTS bmw_e90_check_control (
            cc_id INTEGER PRIMARY KEY,
            cli_alias TEXT,
            description TEXT NOT NULL,
            severity TEXT NOT NULL,
            verified_status TEXT NOT NULL
        )
    """)
    c_u.executemany(
        "INSERT OR REPLACE INTO bmw_e90_can_ids VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["can_id_hex"], r["can_id_int"], r["signal_name"], r["module"], r["direction"], r["dlc"],
          r["cycle_ms"], r["byte_layout"], r["scaling_formula"], r["verified_status"], r["dump_frame_count"],
          r["sample_payload"], r["notes"]) for r in can_rows]
    )
    c_u.executemany(
        "INSERT OR REPLACE INTO bmw_e90_check_control VALUES (?,?,?,?,?)",
        [(c["id"], c["alias"], c["name"], c["severity"], c["verified"]) for c in CC_LIST]
    )

    e90_refs = [
        ("BMW", "E90/E91 KOMBI ([HW_ID_REDACTED])", "BMW E90/E91 K-CAN 100 kbps Bench Project (Verified)",
         "local://Projects/BMW E90 Cluster/knowledge_base/bmw_e90_kombi.db",
         "Verified 2010 RHD 320i SW 89.45.80 KOMBI on Arduino Uno + Keyestudio KS0411 (MCP_16MHZ + One-Shot TX)."),
        ("BMW", "E90/E91 K-CAN", "veikkos/e90-can-cluster (Local Sources + Real M3/E64 Dumps)",
         "https://github.com/veikkos/e90-can-cluster",
         "Reference K-CAN protocol, 162-ID real E90 M3 & E64 K-CAN logs, E92 Check-Control IDs."),
        ("BMW", "E90/E91 K-CAN", "open-can-controller (KWP2000 0x6F1 -> 0x612)",
         "local://Projects/BMW E90 Cluster/Sources/open-can-controller-main",
         "KWP2000 over K-CAN needle sweep (SID 0x30) and DTC/shadow memory clear (SID 0x14 / 0x31)."),
        ("BMW", "E90/E91 K-CAN", "loopybunny E90 K-CAN Reference",
         "https://www.loopybunny.co.uk/CarPC/k_can.html",
         "Fault-tolerant ISO 11898-3 100 kbps K-CAN physical & message catalog."),
    ]
    for brand, sub, title, url, desc in e90_refs:
        exists = c_u.execute("SELECT 1 FROM other_car_can_refs WHERE title=? AND url=?", (title, url)).fetchone()
        if not exists:
            c_u.execute("INSERT INTO other_car_can_refs VALUES (?,?,?,?,?)", (brand, sub, title, url, desc))
    c_u.commit()
    u_can_cnt = c_u.execute("SELECT COUNT(*) FROM bmw_e90_can_ids").fetchone()[0]
    u_cc_cnt = c_u.execute("SELECT COUNT(*) FROM bmw_e90_check_control").fetchone()[0]
    u_ref_cnt = c_u.execute("SELECT COUNT(*) FROM other_car_can_refs").fetchone()[0]
    c_u.close()

    # 2. learned_kb.db
    c_l = sqlite3.connect(str(MAIN_LEARNED_DB))
    exp_rows = [
        ("AUTOMOTIVE_CAN", "bmw_e90_kombi_hardware_and_16mhz_crystal",
         json.dumps({
             "cluster": "BMW E90/E91 KOMBI Johnson Controls [HW_ID_REDACTED] ZB [HW_ID_REDACTED] HW25 SW 89.45.80",
             "pinout_x11175": {"Pin9": "+12V", "Pin18": "GND", "Pin6": "K-CAN H", "Pin7": "K-CAN L", "Pin4_5": "Outside Temp NTC (6.2-10 kOhm)"},
             "shield": "Keyestudio KS0411 (MCP2515 + MCP2551 + CD4050BCM)",
             "shield_pins": {"CAN_CS": "D10", "SD_CS": "D9 (must force OUTPUT HIGH)", "INT": "D8 (polled)"},
             "crystal_verified": "MCP_16MHZ (8 MHz caused 200 kbps / 5us bit width; 16 MHz hit exact 100 kbps / 10us bit width and woke cluster via 0x130)"
         }), "First prototype IMG_20261218_002557.jpg + COMx", now),
        ("AUTOMOTIVE_CAN", "bmw_e90_kombi_oneshot_tx_and_121_resistor",
         json.dumps({
             "root_cause": "KS0411 has '121' (120 Ohm) SMD termination populated. KOMBI uses fault-tolerant K-CAN (ISO 11898-3, ~300 kOhm internal) whose weak driver cannot pull across 120 Ohm strongly enough for MCP2551 ACK/RX (TEC=128, REC=0).",
             "fix_applied": "AUTO_ONESHOT_ON_NO_ACK -> CAN.enOneShotTX() prevents MCP2515 from stalling all 3 TX buffers retrying un-ACKed 0x130, letting 0x0AA/0x1A6/0x1A0/0x349/0x1D0/0x21A/0x1F6/0x34F/0x592 sweep all gauges & icons cleanly.",
             "future_rx_note": "To enable bidirectional RX (0x1B4, 0x2CA, 0x338, 0x660) and TEC=0, desolder the '121' SMD resistor on KS0411."
         }), "First prototype IMG_003740..003757 + bmw_e90_can.cpp", now),
        ("AUTOMOTIVE_CAN", "bmw_e90_kombi_tier1_reverse_eng_20261218",
         json.dumps({
             "sessions": {"0x81": "Standard", "0x88": "Extended/Dev (opens at rpm=0,speed=0)"},
             "kwp_0x21_decoded": {
                 "0x05": "Speed (135 @ 140kmh)", "0x06": "RPM (0x0FA0=4000)", "0x09": "Active CC count+IDs",
                 "0x0A": "4x16b Fuel/Gauge ADCs", "0x0B": "Odometer km ([ODO_REDACTED] km)", "0x0E": "Ign (1=ACC,3=RUN)",
                 "0x20": "Live RTC", "0x21": "Supply/Thermistor ADC", "0x22": "OutsideTemp (0x64=+10.0C)", "0x25": "Handbrake (0/1)", "0xC1": "Active CC snapshot"
             },
             "kwp_0x30_targets": ["0x20..0x23 (needles)", "0x29 (01 FF -> 14B)", "0x2A (06)", "0x2C (01 FF -> 17B)", "0x30 (01->D1, 06)", "0x31 (06)", "0x32 (01->20, 06)"],
             "dtc_clearing": "0x60 03 14 FF FF clears 10->0 DTCs; injecting 0x0A8,0x0CE,0x175,0x380,0x480,0x4C0 eliminates A550,A3BD,A554,A3AF,E107,E104 (leaving 6)",
             "check_control_acked": "213 / 377 CC-IDs acknowledged live in 0x336/0x338",
             "dbc_catalog_total": 381
         }), "tier1_reverse_eng + kwp2000_full_scan + deepdive_10k", now),
        ("AUTOMOTIVE_CAN", "bmw_e90_kombi_tier2_inputs_and_kwp22_20261218",
         json.dumps({
             "pin16_analog_ladder_to_gnd": {
                 "1k": "BC/Enter (cycles OBC mpg/v=0/blank/355mi/avg73mph locally; dismisses warning -> 0x338 state=0x01 + ~28s hold; 0x21 0x07=0x80)",
                 "2k": "Up/Forward (CHECK->OIL->TIME->DATE->SERVICE-INFO; 0x21 0x07=0x10)",
                 "3k": "Down/Backward (0x21 0x07=0x20)"
             },
             "pins4_5_b50k_ntc_sweep": {
                 "range_valid": "-20.0C (0x28) .. +50.0C (0xB4) via (byte*0.5)-40 on 0x2CA & 0x366",
                 "open_limit": "Below -20.0C -> 0x2CA=FF FF OPEN, 0x366 clamps B4 F0 00 FC (+50.0C), 0x21 0x25=0xFF",
                 "asymmetric_thermal_filter_0x21_22": "Falling moves [raw, filtered] together; rising moves raw immediately while damping displayed temp against heat-soak",
                 "freeze_alert_3c": "Crossing <= +3.0C (0x56) triggers CC-ID 79 (4F 00), 8.0s popup in 0x336, 3.0s chime (F1 FF) in 0x205, and 0x338 multi-frame ISO-8859-1 text e.g. '+3.0°C' / '-10.0°C'"
             },
             "kcan_menu_events": {
                 "0x338_states": {"0x01": "ACK_CLEAR", "0x04": "CHECK_MENU_VIEW(97/207/73)", "0x08/0x28": "WARN_BLINK", "0x10/0x12": "POPUP_TEXT", "0x20/0x21": "HOLD"},
                 "0x5E0_menus": "01 03 81 FF FF FF FF FF (100ms x5) on SERVICE-INFO/OIL/TIME/DATE",
                 "0x2F8_time_date": "SET TIME resets seconds to :00 off-schedule; SET DATE sets 04 4F DF 07 = 04.04.2015",
                 "0x35E_b2": "1-minute journey/uptime timer incrementing at :00.40s"
             },
             "kwp_sid22_dids": "20 DIDs across 0x1000..0x100A (CBS), 0x2500..0x2506 (0631I40F130A AIF), 0x3000..0x3050 (coding bitmasks & lookup tables); 0x23 & 0x31 confirmed supported"
         }), "tier2_pin16 + tier2_pins45_b50k + kwp2000_sid22 + kwp2000_0x21_watch", now),
    ]
    for cat, kname, kjson, src, ts in exp_rows:
        c_l.execute("DELETE FROM learned_experiences WHERE category=? AND key_name=?", (cat, kname))
        c_l.execute("INSERT INTO learned_experiences (category, key_name, knowledge_json, source, created_at) VALUES (?,?,?,?,?)",
                    (cat, kname, kjson, src, ts))

    c_l.execute("DELETE FROM hardware_profiles WHERE component_type='AUTOMOTIVE_CLUSTER' AND model='BMW E90/E91 KOMBI [HW_ID_REDACTED]'")
    c_l.execute("INSERT INTO hardware_profiles (component_type, model, manufacturer, profile_data, notes, updated_at) VALUES (?,?,?,?,?,?)",
                ("AUTOMOTIVE_CLUSTER", "BMW E90/E91 KOMBI [HW_ID_REDACTED]", "Johnson Controls",
                 json.dumps({"sw": "89.45.80", "hw": "25", "zb_updated": "[HW_ID_REDACTED]", "bus": "K-CAN 100kbps", "controller": "Arduino Uno + KS0411 MCP_16MHZ (121 removed)", "db": str(E90_DB)}),
                 "Tier 1 + Tier 2 verified on bench with full bidirectional RX (TEC=0 REC=0), Pin 16 1k/2k/3k, Pins 4-5 B50K, and KWP2000 0x1A/0x21/0x22/0x30", now))
    c_l.commit()
    l_exp_cnt = c_l.execute("SELECT COUNT(*) FROM learned_experiences").fetchone()[0]
    c_l.close()

    # 3. tools.db
    c_t = sqlite3.connect(str(MAIN_TOOLS_DB))
    t_rows = [
        ("e90_can_logger", "AUTOMOTIVE_CAN", "BMW E90 Logger", "BMW E90 K-CAN Raw & Named Logger", "1.0",
         str(PROJ / "tools" / "e90_can_logger.py"),
         "python \"Projects/BMW E90 Cluster/tools/e90_can_logger.py\" --live --port COMx --duration 10",
         "Logs COMx serial telemetry & real K-CAN dumps to .log, .csv, .jsonl, and bmw_e90_kombi.db", 1, now),
        ("e90_kombi_firmware", "AUTOMOTIVE_CAN", "Arduino Firmware", "BMW E90 KOMBI Uno + KS0411 Firmware", "1.2-txmode-bidir",
         str(PROJ / "E90_Cluster_KS0411_MCP2515" / "E90_Cluster_KS0411_MCP2515.ino"),
         "arduino-cli upload -p COMx -b arduino:avr:uno \"Projects/BMW E90 Cluster/E90_Cluster_KS0411_MCP2515\"",
         "MCP_16MHZ + txmode <0|1|2> + 0x200 cruise + One-Shot TX verified on COMx driving 2010 320i KOMBI", 1, now),
        ("e90_kwp2000_scanner", "AUTOMOTIVE_CAN", "KWP2000 Scanner", "BMW E90 KOMBI KWP2000 (0x6F1->0x660) Scanner", "1.1-sid22",
         str(PROJ / "tools" / "e90_kwp2000_scanner.py"),
         "python \"Projects/BMW E90 Cluster/tools/e90_kwp2000_scanner.py\" --port COMx",
         "Scans 0x10 sessions, 0x1A ECU IDs, 0x21 local blocks, 0x22 coding DIDs, 0x18 DTCs, and 0x30 IO-Control", 1, now),
    ]
    c_t.executemany("INSERT OR REPLACE INTO tools VALUES (?,?,?,?,?,?,?,?,?,?)", t_rows)
    c_t.commit()
    t_cnt = c_t.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
    c_t.close()

    # 4. skills.db
    c_s = sqlite3.connect(str(MAIN_SKILLS_DB))
    c_s.execute(
        "INSERT OR REPLACE INTO skills VALUES (?,?,?,?,?,?,?,?)",
        ("bmw_e90_kombi_kcan_bench", "BMW_E90_CAN",
         "BMW E90/E91 KOMBI 100 kbps K-CAN Bench Control, Tier 2 Inputs & KWP2000 (Uno + KS0411)",
         "Verified bring-up, 121 removal for TEC=0/REC=0, Tier 1 KWP/CC/DTCs, Tier 2 Pin 16 1k/2k/3k ladder, Pins 4-5 NTC sweep (-20..+50C), and 0x22 DIDs.",
         "User works on BMW E90/E91 instrument cluster, KS0411 MCP2515 shield, or K-CAN 100 kbps.",
         "1) Wire X11175 Pin9=+12V, Pin18=GND(common), Pin6=CAN-H, Pin7=CAN-L, Pin4-5=NTC/B50K, Pin16->GND via 1k(BC)/2k(Up)/3k(Down). 2) Set MCP_16MHZ, D9 HIGH, CRUISE_USE_0X200=1; remove '121' SMD for TEC=0/REC=0 bidir RX. 3) Use txmode 1 for quiet 0x130-only captures. 4) Log via tools/e90_can_logger.py & query KWP2000 on 0x6F1->0x660.",
         "Projects/BMW E90 Cluster/knowledge_base/bmw_e90_kombi.db; Projects/BMW E90 Cluster/tools/e90_can_logger.py", now)
    )
    facts = [
        ("e90_ks0411_crystal", "BMW_E90_CAN", "KS0411 Crystal Frequency", "16 MHz (MCP_16MHZ)", "0x130 woke KOMBI immediately on MCP_16MHZ (IMG_002557)", now),
        ("e90_oneshot_tx_fix", "BMW_E90_CAN", "One-Shot TX & '121' Removal", "CAN.enOneShotTX() prevents stalls; removing '121' SMD restores TEC=0, REC=0 full bidirectional RX", "Verified 23 RX IDs & KWP2000 0x660", now),
        ("e90_kombi_identity", "BMW_E90_CAN", "Target KOMBI Hardware/SW", "Johnson Controls [HW_ID_REDACTED], ZB [HW_ID_REDACTED] (updated ZB [HW_ID_REDACTED]), HW 25, SW 89.45.80, VIN [VIN_REDACTED]", "Label + KWP2000 0x1A 80/86/90", now),
        ("e90_database_path", "BMW_E90_CAN", "E90 Standalone & Main DBs", "bmw_e90_kombi.db synced to automotive_universal.db, learned_kb.db, tools.db, skills.db", "Built and verified 2026-12-18 (Tier 1 + Tier 2)", now),
        ("e90_pin16_ladder", "BMW_E90_CAN", "X11175 Pin 16 Button Ladder", "1k=BC/Enter (0x21 07=0x80), 2k=Up (0x10), 3k=Down (0x20); CHECK emits 0x338 state=0x04; SERVICE emits 0x5E0=01 03 81", "Verified in Tier 2 + KWP2000 watcher", now),
        ("e90_pins45_temp_curve", "BMW_E90_CAN", "X11175 Pins 4-5 NTC Curve & Freeze Alert", "-20.0C(0x28)..+50.0C(0xB4) on 0x2CA/0x366; <=+3.0C triggers CC 79, 8s 0x336 popup, 3s 0x205 chime, 0x338 multi-frame ASCII; 0x21 0x22 damped on warm-up", "Verified via B50K sweep + KWP2000", now),
        ("e90_kwp_sid22_dids", "BMW_E90_CAN", "KWP2000 SID 0x22 & 0x21", "20 readable 0x22 DIDs (0x10xx CBS, 0x25xx AIF 0631I40F130A, 0x30xx coding/tables) + 48x 0x21 LIDs", "Verified in kwp2000_sid22_scan", now),
    ]
    c_s.executemany("INSERT OR REPLACE INTO key_facts VALUES (?,?,?,?,?,?)", facts)
    c_s.commit()
    s_cnt = c_s.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
    kf_cnt = c_s.execute("SELECT COUNT(*) FROM key_facts").fetchone()[0]
    c_s.close()

    return {
        "univ_bmw_can_ids": u_can_cnt,
        "univ_bmw_cc_ids": u_cc_cnt,
        "univ_other_refs": u_ref_cnt,
        "learned_experiences": l_exp_cnt,
        "tools": t_cnt,
        "skills": s_cnt,
        "key_facts": kf_cnt,
    }


def write_exports(can_rows: List[Dict[str, Any]]) -> Dict[str, str]:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    MAIN_BMW_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = EXPORTS_DIR / "E90_KOMBI_CAN_Master_Reference.csv"
    md_path = EXPORTS_DIR / "E90_KOMBI_CAN_Master_Reference.md"
    txt_path = EXPORTS_DIR / "E90_KOMBI_CAN_Master_Reference.txt"
    json_path = EXPORTS_DIR / "E90_KOMBI_CAN_Master_Reference.json"
    cc_csv = EXPORTS_DIR / "E90_KOMBI_CheckControl_and_KWP2000.csv"
    cc_txt = EXPORTS_DIR / "E90_KOMBI_CheckControl_and_KWP2000.txt"

    # CSV (also mirror to main automotive_can_db/other_cars/BMW/)
    cols = ["can_id_hex", "signal_name", "module", "direction", "dlc", "cycle_ms",
            "verified_status", "dump_frame_count", "byte_layout", "scaling_formula", "sample_payload", "notes"]
    for p in (csv_path, MAIN_BMW_DIR / "bmw_e90_kombi_can_ids.csv"):
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in can_rows:
                w.writerow({k: r[k] for k in cols})

    # JSON
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_cluster": "BMW E90/E91 KOMBI (Johnson Controls [HW_ID_REDACTED], ZB [HW_ID_REDACTED], HW 25, SW 89.45.80)",
        "controller": "Arduino Uno R3 + Keyestudio KS0411 (MCP2515 @ MCP_16MHZ + One-Shot TX)",
        "total_can_ids": len(can_rows),
        "can_ids": can_rows,
        "check_control_ids": CC_LIST,
        "kwp2000_commands": KWP_COMMANDS,
    }
    for p in (json_path, MAIN_BMW_DIR / "bmw_e90_kombi_can_ids.json"):
        p.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # Markdown
    md_lines = [
        "# BMW E90/E91 KOMBI (`SW 89.45.80`) — Master Verified K-CAN Reference",
        "",
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **Target Cluster:** BMW E90/E91 2010 RHD 320i (`Johnson Controls [HW_ID_REDACTED]`, `ZB [HW_ID_REDACTED]` / KWP `ZB [HW_ID_REDACTED]`, `HW 25`, `SW 89.45.80`)",
        "- **Shield:** Keyestudio KS0411 (`MCP2515` + `MCP2551`, `MCP_16MHZ`, `121` 120 Ω SMD **removed** -> full bidirectional `TEC=0, REC=0`)",
        f"- **Total Cataloged K-CAN IDs:** `{len(can_rows)}` (Bench-verified + Tier 1/Tier 2 RX + 162 Real Car Dump IDs + DBC)",
        "",
        "## Status Legend",
        "- `VERIFIED_ON_BENCH`: Directly proven active/working on your physical cluster (`First prototype/` photos + live `COMx` Tier 1/2).",
        "- `VERIFIED_BIDIR_RX`: Live K-CAN frames received from KOMBI after `121` resistor removal (`TEC=0, REC=0`).",
        "- `VERIFIED_BIDIR_TX`: Bidirectional diagnostic tester request (`0x6F1`).",
        "- `FIRMWARE_TX_CODED`: Implemented and transmitted by Uno firmware; requires cluster coding or visual test.",
        "- `DBC_MAPPED` / `REAL_CAR_LOG_ONLY`: Mapped from E90 DBCs or real BMW E90 M3 (`veikkos`) / E64 (`peter_black`) K-CAN logs.",
        "",
        "## Master K-CAN ID & Frame Table",
        "",
        "| CAN ID | Signal Name | Module | Dir | DLC | Cycle (ms) | Status | Dump Cnt | Byte Layout & Formula | Notes |",
        "|---|---|---|---|---|---:|---|---:|---|---|",
    ]
    for r in can_rows:
        md_lines.append(
            f"| `{r['can_id_hex']}` | `{r['signal_name']}` | {r['module']} | {r['direction']} | {r['dlc']} | {r['cycle_ms']} | "
            f"**{r['verified_status']}** | {r['dump_frame_count']} | {r['byte_layout']} (`{r['scaling_formula']}`) | {r['notes']} |"
        )
    md_lines += [
        "",
        "## Check-Control IDs (`0x592`)",
        "",
        "| CC-ID | CLI Alias | Description | Severity | Status |",
        "|---:|---|---|---|---|",
    ]
    for c in CC_LIST:
        md_lines.append(f"| {c['id']} | `{c['alias']}` | {c['name']} | {c['severity']} | {c['verified']} |")
    md_text = "\n".join(md_lines) + "\n"
    for p in (md_path, MAIN_BMW_DIR / "bmw_e90_kombi_can_ids.md"):
        p.write_text(md_text, encoding="utf-8")

    # Plain-text readable table (.txt)
    txt_lines = [
        "==========================================================================================================",
        "BMW E90/E91 KOMBI (ZB [HW_ID_REDACTED] | HW 25 | SW 89.45.80) - VERIFIED K-CAN MASTER REFERENCE TABLE",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Bitrate: 100 kbps K-CAN | Shield: KS0411 (MCP_16MHZ + One-Shot TX)",
        "==========================================================================================================",
        "",
        f"{'ID':<7} {'SIGNAL NAME':<30} {'MOD':<9} {'DIR':<14} {'DLC':<4} {'MS':>5} {'STATUS':<22} {'DUMPS':>6}  LAYOUT / FORMULA",
        "-" * 145,
    ]
    for r in can_rows:
        txt_lines.append(
            f"{r['can_id_hex']:<7} {r['signal_name']:<30} {r['module']:<9} {r['direction']:<14} {r['dlc']:<4} "
            f"{r['cycle_ms']:>5} {r['verified_status']:<22} {r['dump_frame_count']:>6}  {r['byte_layout']} [{r['scaling_formula']}]"
        )
    txt_lines += [
        "",
        "==========================================================================================================",
        "CLI QUICK COMMANDS (115200 baud, Newline, COMx)",
        "==========================================================================================================",
        "  mode 1 / 2 -> Switch: 1=Bench Sweep, 2=Manual Serial CLI (Default Idle)",
        "  ign <0..3>           -> 0=Off, 1=Acc, 2=On, 3=Engine Run (0x130)",
        "  rpm <0..8000>        -> Tachometer needle (0x0AA)",
        "  speed <0..300>       -> Speedometer needle km/h (0x1A6 + 0x1A0)",
        "  fuel <0..100>        -> Fuel tank gauge % (0x349)",
        "  fuelrate <0..30000>  -> Instant MPG needle uL/s (0x1D0, needs speed>0)",
        "  left/right/hazard 1  -> Turn signals (0x1F6) | ind off",
        "  low/high/fog/rfog 1  -> Lights & backlight (0x21A) | backlight <0..253>",
        "  hb 1 / hb 0          -> Handbrake PARK ((P)) (0x34F)",
        "  w <name> <1|0>       -> Toggle Check-Control icon (warns lists all 31 aliases)",
        "  sniff <0|1|2>        -> 0=Off, 1=Decoded RX, 2=All Raw RX",
        "  kwpsweep / dtcclear  -> KWP2000 0x6F1 needle sweep / fault memory clear",
    ]
    txt_text = "\n".join(txt_lines) + "\n"
    for p in (txt_path, MAIN_BMW_DIR / "bmw_e90_kombi_can_ids.txt"):
        p.write_text(txt_text, encoding="utf-8")

    # Check-control & KWP2000 CSV + TXT
    with cc_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cc_id", "cli_alias", "description", "severity", "verified_status"])
        for c in CC_LIST:
            w.writerow([c["id"], c["alias"], c["name"], c["severity"], c["verified"]])

    cc_lines = [
        "BMW E90 CHECK-CONTROL IDs (CAN ID 0x592 / 0x336 / 0x338) & KWP2000 COMMANDS (0x6F1 -> 0x660)",
        "=" * 92,
        f"{'CC-ID':>5}  {'ALIAS':<12} {'SEVERITY':<10} {'STATUS':<22} DESCRIPTION",
        "-" * 92,
    ]
    for c in CC_LIST:
        cc_lines.append(f"{c['id']:>5}  {c['alias']:<12} {c['severity']:<10} {c['verified']:<22} {c['name']}")
    cc_lines += ["", "KWP2000 DIAGNOSTICS (0x6F1 -> 0x660)", "-" * 92]
    for k in KWP_COMMANDS:
        cc_lines.append(f"{k['req_id']}->{k['resp_id']} SID={k['sid']} TGT={k['target']:<8} {k['name']:<24} | {k['payload']} | cli={k['cli']} | {k['notes']}")
    cc_lines += [
        "",
        "TIER 2 HARDWARE INPUTS (X11175): Pin 16 Analog Ladder (1k=BC/0x80, 2k=Up/0x10, 3k=Down/0x20 on 0x21 0x07) | Pins 4-5 NTC (-20C..+50C, <=+3C CC-ID 79 + 0x205 chime + 0x338 ASCII text)"
    ]
    cc_txt.write_text("\n".join(cc_lines) + "\n", encoding="utf-8")

    return {
        "csv": str(csv_path),
        "md": str(md_path),
        "txt": str(txt_path),
        "json": str(json_path),
        "cc_csv": str(cc_csv),
        "cc_txt": str(cc_txt),
    }


def main() -> None:
    dump_stats = scan_real_dumps()
    can_rows = build_merged_can_rows(dump_stats)
    build_e90_db(can_rows)
    sync_counts = sync_main_databases(can_rows)
    exports = write_exports(can_rows)
    print(json.dumps({
        "e90_db": str(E90_DB),
        "total_dump_ids": len(dump_stats),
        "total_cataloged_can_ids": len(can_rows),
        "check_control_ids": len(CC_LIST),
        "kwp2000_commands": len(KWP_COMMANDS),
        "main_db_sync": sync_counts,
        "exports": exports,
    }, indent=2))


if __name__ == "__main__":
    main()
