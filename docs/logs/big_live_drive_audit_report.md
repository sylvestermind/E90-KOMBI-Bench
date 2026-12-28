# BMW E90/E91 KOMBI — Big Live Drive Telemetry, Forensic Audit & Post-Fix Verification Report

- **Generated:** `2026-12-28T00:59:32`
- **Cluster Hardware:** 2010 BMW E90/E91 320i RHD Manual Petrol (LCI EPS), SW `89.45.80`
- **Controller & Bus:** Arduino Uno R3 (`<COM_PORT>`, 115200 baud) + Keyestudio KS0411 (`MCP2515 @ 16 MHz`, 100 kbps K-CAN, `CS=D10`, `SD_CS=D9 HIGH`, `INT=D8`)
- **Pre-Fix Backup Snapshot:** `backups/pre_big_test_20261228` (incl. `mcp_can.cpp.orig`)
- **Drive Session Duration:** `411.01 s` (`6m 51s`, elapsed `0.95..411.96 s`)
- **SQLite Database:** [`session.db`](session.db)

## 1. Synchronized Multi-Stream Capture Totals
| Stream / Table | Rows Captured | Artifact |
|---|---:|---|
| `can_frames` | 4,870 | [`can_frames.csv`](can_frames.csv) |
| `button_events` | 1,460 | [`button_events.csv`](button_events.csv) |
| `simhub_frames` | 0 | [`simhub_frames.csv`](simhub_frames.csv) |
| `outgauge_frames` | 24,640 | [`outgauge_frames.csv`](outgauge_frames.csv) |
| `tx_frames` | 11,850 | [`tx_frames.csv`](tx_frames.csv) |
| `damage_events` | 67 | [`damage_events.csv`](damage_events.csv) |
| `screen_captures` | 79 | [`screen_captures.csv`](screen_captures.csv) |
| `anomalies` | 146 | [`anomalies.csv`](anomalies.csv) |

## 2. Live Drive Telemetry Ranges & Hardware Highlights
- **OutGauge UDP (`:4444`):** `24,640` packets | Peak Speed `138.82 km/h` | RPM `-1005.2 .. 7630.9` | Coolant max `93.2 C` | Oil max `109.9 C`
- **<COM_PORT> Serial TX (`$S;` v2.2):** `11,850` packets | Peak Speed `138.9 km/h` | Peak Scaled RPM `7023` | Fuel `97.6..100.0%` | Max Packet `51 B` (< 64 B AVR FIFO)
- **Serial Parse Health:** `Unknown command` = `0` (0 parse errors across 11,850 packets)
- **Crash & Damage Telemetry (`BeamNG MCP`):** `67` events | Peak Damage `228,209.3` (major crash at `245.1 s`: `engineLockedUp + radiatorLeak`, immediately triggering live Red Coolant Overheat `CC-ID 39` on cluster!)
- **Confirmed Working Earlier Fixes:** Front Fog (`ffog`) cleanly toggled with zero `foglight_filament` latch; KWP2000 `0x660` idle flood eliminated (`0` idle responses).

## 3. Observed BMW E90 K-CAN RX IDs
| CAN ID | Signal Name | RX Frames | First (s) | Last (s) | Sample Decoded |
|---|---|---:|---:|---:|---|
| `FW_MSG` | ArduinoMsg | 1690 | 0.90 | 410.89 | `` |
| `0x1B4` | KOMBI_DISPLAY_SPEED_HB_ECHO | 1298 | 26.39 | 411.95 | `SpeedEcho=0.0 mph (0 km/h) | Handbrake=OFF` |
| `0x338` | Control_display_check_control_message | 370 | 26.63 | 411.48 | `CC=19 state=0x02` |
| `0x4E0` | KOMBI_OSEK_NM_ALIVE_0x60 | 214 | 1.33 | 411.53 | `KOMBI OSEK NM Alive node=0x06 state=0x04` |
| `0x2CA` | KOMBI_OUTSIDE_AIR_TEMP | 189 | 0.90 | 411.63 | `OutsideTemp=+6.0 °C (raw 0x5C)` |
| `0x328` | Relativzeit_UptimeSec | 177 | 0.90 | 411.45 | `Uptime=43132s | DaysSince2000=65535` |
| `0x2F8` | KOMBI_TIME_DATE_BROADCAST | 168 | 1.10 | 411.20 | `KOMBI RTC=00:25:47 28.12.2026` |
| `0x5E0` | ServicesKOMBI | 145 | 26.43 | 411.43 | `Pin16/Menu Event: b2=0x80 b3=0xFF` |
| `0x205` | Acoustic_request_Kombi | 81 | 29.85 | 137.53 | `0xF0 (Chime OFF / Quiet)` |
| `0x660` | KWP2000_KOMBI_DIAG_RESP | 71 | 26.35 | 411.71 | `KWP2000 Diag RX: F1 02 70 22 00 00 00 00` |
| `0x366` | Display_Kombination_external_display | 56 | 26.40 | 410.47 | `ExtDisplayTemp=+6.0 °C | status=0x90` |
| `0x367` | Control_display_of_demand_oriented_service | 49 | 40.30 | 407.65 | `Raw [7] 16 01 00 C0 00 70 E1` |
| `0x336` | Display_check_control_message_role | 45 | 26.68 | 409.18 | `ActiveCC Page 0x00 -> [207]` |
| `0x202` | IHKA_KOMBI_BACKLIGHT_DIMMER | 35 | 26.38 | 410.45 | `Backlight Echo Dimmer=126 (0x7E)` |
| `0x35E` | Onboard_computer_data_trip_data | 35 | 26.40 | 410.46 | `Raw [8] 00 F0 29 07 00 91 E8 FF` |
| `0x362` | Data_onboard_computer_average_values | 35 | 26.40 | 410.47 | `Raw [7] 98 60 04 98 60 04 EA` |
| `0x2BA` | Stopwatch | 33 | 26.39 | 411.70 | `Stopwatch 00m:00s` |
| `0x35C` | Status_onboard_computer | 29 | 26.39 | 410.45 | `Raw [4] DF F0 FF 50` |
| `0x360` | Data_onboard_computer_start_of_journey | 27 | 26.40 | 410.46 | `Raw [7] FD FD FF FD DF FD FF` |
| `0x364` | Data_onboard_computer_arrival | 27 | 26.41 | 410.47 | `Raw [7] 0D FD FF FD DF FD FF` |
| `0x330` | Range_Mileage_KOMBI | 22 | 0.90 | 409.86 | `Odo=16777215 km | Range=1 km` |
| `0x311` | Refill_quantity | 20 | 30.15 | 387.17 | `Raw [2] 00 F0` |
| `0x2C0` | KOMBI_AMBIENT_LIGHT_SENSOR | 19 | 26.67 | 405.80 | `Ambient Photodiode b0=0x1F b1=0x81 b2=0x04` |
| `0x394` | RDA_request_data_storage | 18 | 27.50 | 41.87 | `Raw [8] 44 00 FF FF FF FF FF FF` |
| `0x2F7` | Units_KOMBI | 12 | 28.07 | 41.45 | `Raw [4] 02 D6 BA F9` |
| `0x312` | Service_Call_Teleservice | 3 | 26.39 | 41.39 | `Raw [2] F8 FF` |
| `0x02A` | CAN_0x02A | 1 | 28.63 | 28.63 | `Raw [2] 5C FF` |
| `0x0B4` | WheelTorqueDriveTrain1 | 1 | 55.79 | 55.79 | `Raw [8] 00 D0 E2 FA 40 30 FC D1` |

## 4. Forensic Root-Cause Analysis & Applied Fixes (6 Bugs Isolated & Resolved)
### 1. Intermittent Steering Error Popup (CC-ID 73 / DTC 0xA54B)
- **Observed Symptom:** 9 unsolicited CC-ID 73 alerts (36 RX frames) during live drive; 5 hits in 8.5s suppress=0 baseline with active DTC A5 4B 60.
- **Root Cause:** 2010 LCI E90 320i has Electric Power Steering (EPS) expecting periodic 0x1FB Status_EPS keepalive; firmware only sent hydraulic-era 0x0C4.
- **Verified Fix:** Added txEpsKeepalive() sending 0x1FB [0xF0|(cnt%15), 0xFF] @ 100 ms in bmw_e90_can.cpp. Verified live: CC-ID 73 = 0 hits even with suppress=0 and DTC active bit cleared (A5 4B 60 -> A5 4B 20).

### 2. mcp_can Library 8 MHz SPI Crosstalk & Unbounded m_nDlc SRAM Overflow
- **Observed Symptom:** 160 mph speedo spike (190.79s), 3 mph dip (264.53s), and potential 7-byte SRAM overwrite past m_nDta[8] on SPI glitch.
- **Root Cause:** mcp_can.cpp used SPISettings(10000000) (= 8 MHz SPI on Uno shared with KS0411 MicroSD traces), did not clamp m_nDlc (0..15) to 8 in mcp2515_read_canMsg(), and over-read 8 bytes in setMsg() for DLC < 8.
- **Verified Fix:** Backed up original mcp_can.cpp to backups/pre_big_test_20261228/mcp_can.cpp.orig; patched SPI clock to 4 MHz (4000000), clamped m_nDlc <= 8 in both read and setMsg() paths.

### 3. Mid-Drive TX/Interrupt Freeze (132.45s), Speedo 0 mph Freeze (309.23s) & RX_OVR Bursts
- **Observed Symptom:** At 132.45s all CAN TX & status CLI froze 21.6s (0x1B4=0x0FFF, CC-ID 207) while canPollRx() kept polling; at 309.23s 0x1B4 decayed to 0 mph until reset; EFLG=0x40 RX_OVR latched on TX bursts.
- **Root Cause:** Back-to-back 3-frame TX slices filled MCP2515 TXB0..2 causing 2.5 ms spin-waits + RX_OVR; no SREG_I interrupt-lockout guard; no g_cal bounds self-healing; 0x1A0 alive/checksum formula off-by-1; dropped USB-CDC newline could merge two $S; frames.
- **Verified Fix:** Replaced bursty scheduler with 2.5 ms paced single-frame TX ring queue (TX_QUEUE_CAP=32), added SREG_I guard in loop(), ensureCalSane() EEPROM self-healing + inc<=450 spike bound, fixed 0x1A0 monotonic alive + carry-folded checksum, static cliLine[96] with '$' re-sync. Verified 0 reboots, 0 spikes, 0 freezes, 14/14 status replies.

### 4. Permanent DSC/TC Warning (CC-ID 215) & 10s Chime Spam in ESC-Off Mode
- **Observed Symptom:** warn_hex=0x2 stayed active on 9,760 / 11,850 TX frames (82.4%) triggering repeated 0x205 acoustic chimes every ~10 s.
- **Root Cause:** BeamNG BMW_E36 running in 'ESC Off' sets ev.esc=1, ev.tcs=1 while escActive=0, tcsActive=0. Lua, SimHub .shsds, and logger mapped static ev.esc/tcs=1 to active DSC/TC (CC-ID 215, which chimes) instead of DSC OFF (CC-ID 673, silent).
- **Verified Fix:** Separated active intervention (escActive/tcsActive/isTCBrakeActive/isYCBrakeActive -> CC-ID 215) from static ESC Off (hasESC & esc/tcs>0 & !active -> CC-ID 673, verified 0x205 chimes = 0) across simhubextras.lua, E90_KOMBI_SimHub_v2.shsds (v2.3), and live_full_telemetry_logger.py.

### 5. Negative OutGauge RPM During Crash Stall / Reverse
- **Observed Symptom:** 154 OutGauge frames reported negative RPM down to -1005.2 RPM (180.45..183.61s).
- **Root Cause:** BeamNG OutGauge outputs signed engine rotational velocity on reverse/crash stall.
- **Verified Fix:** Clamped rpm >= 0 in simhubextras.lua, live_full_telemetry_logger.py, and verified >= 0 clamp in E90_KOMBI_SimHub_v2.shsds & game_telemetry.py.

### 6. Telemetry Logger Report Crash & False Speed-Lag Alerts
- **Observed Symptom:** export_all_artifacts() threw TypeError on NoneType.__format__ when simhub_frames=0; ~90 false Cluster_Speed_Lag alerts vs frozen 0x1B4=411.9 km/h; missed 154.7s reboot banner with dropped space.
- **Root Cause:** last_1b4_mph was not parsed from [KOMBI 0x1B4] Disp=<N> mph lines under sniff=1; reboot check matched exact full string instead of 'MCP_CLOCK:'.
- **Verified Fix:** Fixed None-safe formatting + TX/OutGauge fallback stats, added regex Disp=<N> mph parser, sniff=1 [KOMBI 0x338] CC detector, and 'MCP_CLOCK:' reboot detector in tools/live_full_telemetry_logger.py.

## 5. Unsolicited Cluster Check-Control Popups (Before Fix)
| Summary | Occurrences | Window (s) |
|---|---:|---|
| Unsolicited CC-ID 73 (0x0049) state=0x02 | 9 | 32.9..129.2 |
| Unsolicited CC-ID 281 (0x0119) state=0x02 | 3 | 26.7..41.7 |
| Unsolicited CC-ID 207 (0x00CF) state=0x22 | 3 | 143.5..152.5 |
| Unsolicited CC-ID 207 (0x00CF) state=0x02 | 2 | 134.5..138.5 |
| Unsolicited CC-ID 716 (0x02CC) state=0x02 | 1 | 53.8..53.8 |
| Unsolicited CC-ID 715 (0x02CB) state=0x02 | 1 | 50.8..50.8 |

## 6. Major BeamNG Crash & Damage Events Captured
| Elapsed (s) | Total Damage | Delta | Engine/Cooling Damage Flags |
|---:|---:|---:|---|
| 192.5 | 39,386.5 | +35,040.8 | `{}` |
| 245.1 | 225,814.6 | +225,814.6 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 245.2 | 227,403.3 | +1,588.7 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 245.5 | 227,578.9 | +175.6 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 247.1 | 227,750.6 | +171.7 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 248.1 | 227,906.9 | +156.3 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 249.7 | 228,058.9 | +152.0 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 255.4 | 228,209.3 | +150.4 | `{"engineLockedUp": true, "radiatorLeak": true}` |
| 286.8 | 72,088.1 | +62,509.2 | `{}` |
| 312.6 | 169,390.5 | +166,387.5 | `{"radiatorLeak": true}` |

## 7. Live Post-Fix Hardware Stress Verification (`<COM_PORT>`, Reflashed Firmware)
| Verification Check | Pre-Fix Drive Result | Post-Fix Live Result (`<COM_PORT>`) | Status |
|---|---|---|---|
| EPS Steering Error (`CC-ID 73`) with `suppress=0` | 5 hits / 8.5s (9 alerts in drive) | **0 hits** / 10s (`suppress=0`) | **PASS** |
| KOMBI EPS DTC `0xA54B` Active Fault Bit (`0x40`) | `A5 4B 60` (ACTIVE FAULT) | **`A5 4B 20` (CLEARED / HEALTHY)** | **PASS** |
| 28s High-Rate 31Hz `$S;` Stress (`20->140->75->ign0->110->0`) | 2 reboots, 160 mph spike, 75s 0 mph freeze | **0 reboots, 0 spikes, 0 freezes, 0 `0x0FFF`** | **PASS** |
| Speedometer Tracking Accuracy (`0x1B4` vs TX) | Frozen at 0 mph for 75s | `140->88mph (141.6)`, `75->47mph (75.6)`, `110->69mph (111.0)`, `0->0mph` | **PASS** |
| `Unknown command` / Serial Framing Errors | 0 (with dropped spaces) | **0** (`cliLine[96]` + `$` re-sync) | **PASS** |
| `ESC Off` Mode Warning Mapping | `CC-ID 215` + 10s chime spam (9,760 frames) | **`CC-ID 673` (DSC OFF, 0 chimes)** | **PASS** |
| SimHub `sniff=0` 10s Stream CAN Health (`EFLG`) | `EFLG=0x40 RX_OVR` | **`[CAN ERR] EFLG=0x00 TEC=0 REC=0`** | **PASS** |
| EEPROM Calibration Integrity (`cal_before == cal_after`) | Unverified | **Exact match (`rpm=1000 spd=1000 spdpulse=44`)** | **PASS** |

## 8. Synced Deployment Files
- Firmware (`E90_Cluster_KS0411_MCP2515`): flashed to `<COM_PORT>` (26,474 B Flash / 1,164 B SRAM, 884 B free) and synced to `For 3d modelling/firmware/` & `For GITHUB/firmware/`.
- `mcp_can.cpp`: patched to 4 MHz SPI + bounded `m_nDlc <= 8` (original backed up at `backups/pre_big_test_20261228/mcp_can.cpp.orig`).
- BeamNG Lua (`simhubextras.lua`): updated in `Simhub/`, `BMW_KOMBI_Studio/`, `For 3d modelling/`, `For GITHUB/`, BeamNG AppData `current/lua/vehicle/protocols/`, and repacked `mods/simhubextras.zip`.
- SimHub Profile (`E90_KOMBI_SimHub_v2.shsds` v2.3): synced to `Simhub/`, `BMW_KOMBI_Studio/`, live `CustomSerialPlugin.GeneralSettings2.json` (`<COM_PORT>`), and leak-free `AUTO` copies in `For 3d modelling/` & `For GITHUB/`.
