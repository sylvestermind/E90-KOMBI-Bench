# E90 KOMBI-Bench with SimHub support

**Open-source Arduino Uno + Keyestudio KS0411 (`MCP2515`) controller, BMW E90/E91 LCI K-CAN & KWP2000 reverse-engineering suite, BeamNG.drive + SimHub live telemetry bridge, real-time 1:1 3D OpenGL simulator, and multi-format protocol database (`100 kbps` K-CAN).**

[![Download Release](https://img.shields.io/badge/Release-v2.0_SimHub_%2B_Launcher-1c69d4?style=for-the-badge)](https://github.com/sylvestermind/E90-KOMBI-Bench-with-SimHub-support/releases/latest)
[![Platform](https://img.shields.io/badge/Hardware-Arduino_Uno_%2B_KS0411-ff7a00?style=for-the-badge)](#hardware--wiring)
[![BeamNG + SimHub](https://img.shields.io/badge/SimHub-BeamNG.drive_Universal-2ea043?style=for-the-badge)](#how-to-set-up--use-simhub-beamngdrive)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)](LICENSE)

> **Independent Project Notice:** This is an independent, unofficial open-source bench project and is not affiliated with, endorsed by, or associated with BMW AG. All unit-specific VINs, serial/part numbers, dealer timestamps, local usernames/paths, and PC details have been stripped from public files.

---

## Live Proof — Real E90 Cluster Running BeamNG.drive & Fuel v2 Calibration

All 7 photos and 6 compressed H.264 MP4 proof clips below were captured on a physical 2010 RHD BMW E90 KOMBI driven live from **BeamNG.drive** over `100 kbps` K-CAN — click **[Open Interactive Photo & Video Proof Gallery (`docs/proof_media/index.html`)](docs/proof_media/index.html)** or stream individual clips below:

### Proof Videos (H.264 Web-Ready MP4)
| Clip | Duration & Test Shown | Video Link |
|---|---|---|
| **1. Idle + Full 100% Fuel** | `1000 RPM` idle & fuel needle calibrated squarely on **Bar 5 (`1` Full)** | [`vid_01_beamng_idle_and_fuel100.mp4`](docs/proof_media/vid_01_beamng_idle_and_fuel100.mp4) (`0.9 MB`) |
| **2. Redline 7000 RPM Sweep** | Stationary BeamNG throttle rev to `7000 RPM` redline | [`vid_02_beamng_redline_7000rpm_sweep.mp4`](docs/proof_media/vid_02_beamng_redline_7000rpm_sweep.mp4) (`3.4 MB`) |
| **3. Signals & Steering Wheel** | Turn signals, hazard flashers & low beam while driving | [`vid_03_beamng_blinkers_lights_wheel.mp4`](docs/proof_media/vid_03_beamng_blinkers_lights_wheel.mp4) (`5.0 MB`) |
| **4. City Driving + MPG** | Smooth speedometer, tachometer & instantaneous econometer (`mpg`) | [`vid_04_beamng_city_driving_37kmh_mpg.mp4`](docs/proof_media/vid_04_beamng_city_driving_37kmh_mpg.mp4) (`3.3 MB`) |
| **5. High-Speed Acceleration** | Full pull to `~153 km/h` (`95 mph`) & `~6500 RPM` with `0` stutter | [`vid_05_beamng_highspeed_153kmh_pull.mp4`](docs/proof_media/vid_05_beamng_highspeed_153kmh_pull.mp4) (`4.8 MB`) |
| **6. Crash -> Hazards + CC** | Impact triggers real hazard flashers, handbrake `(!)` & Check-Control `006` | [`vid_06_beamng_crash_hazards_cc006.mp4`](docs/proof_media/vid_06_beamng_crash_hazards_cc006.mp4) (`1.4 MB`) |

### Proof Photos — BeamNG.drive Live Telemetry + Calibrated Fuel Bar 5 (`1`)
| `1000 RPM` Idle (`1` Full Fuel) | `3000 RPM` Rev Sync | `5000 RPM` Rev Sync | `31 km/h` Driving + `mpg` |
| :---: | :---: | :---: | :---: |
| <img src="docs/proof_media/photo_01_beamng_idle_1000rpm_fuel_full.jpg" width="210" alt="BeamNG idle 1000 RPM with E90 fuel dial at Bar 5 Full" /> | <img src="docs/proof_media/photo_03_beamng_rev_3000rpm_fuel_full.jpg" width="210" alt="BeamNG 3000 RPM stationary sweep" /> | <img src="docs/proof_media/photo_05_beamng_rev_5000rpm_fuel_full.jpg" width="210" alt="BeamNG 5000 RPM stationary sweep" /> | <img src="docs/proof_media/photo_07_beamng_driving_31kmh_mpg.jpg" width="210" alt="BeamNG 31 kmh driving with MPG and Fuel at Bar 5" /> |

<details>
<summary>View earlier standalone bench telltale & sensor test photos (8 shots)</summary>

| Full Telltale Matrix & Red Airbag CC | Speed, Tach, Fuel, MPG & Red `PARK` | Left & Right Signals | High Beam + Fog + `SERVICE` | `-15.0°C` Pot & Fuel `1/2` |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/proof_media/photo_02_beamng_rev_2000rpm_fuel_full.jpg" width="180" /> | <img src="docs/prototype_photos/IMG_20261218_003740.jpg" width="180" /> | <img src="docs/prototype_photos/IMG_20261218_003751.jpg" width="180" /> | <img src="docs/prototype_photos/IMG_20261218_003757.jpg" width="180" /> | <img src="docs/prototype_photos/cluster_lcd_temp_minus15c.jpg" width="180" /> |

</details>

---

## What's New & Fixed in v2.0

### Major Bug Fixes
1. **Complete 5-Bar Fuel Tank Calibration (`0`, `1/4`, `1/2`, `3/4`, `1`) Across SimHub, Studio & EEPROM:**
   - **Root cause fixed:** Previous `KWP 0x30 0x22` max (`2038`) and `CAN 0x349` LUT (`5750`) stopped at **Bar 4 (`3/4`)** instead of **Bar 5 (`1` Full)**. Probing `KWP 0x21 0x0A` proved the cluster tracks tank liters in `1/128 L` units (`8000 = 62.50 L` full).
   - **Exact calibrated v2 LUT (`<=0.11%` error):**
     - `0%` (Bar 1 / `0`): `CAN 0x349 = 500` (`0.00 L`) | `KWP = 0`
     - `25%` (Bar 2 / `1/4`): `CAN 0x349 = 2100` (`15.66 L`) | `KWP = 680`
     - `50%` (Bar 3 / `1/2`): `CAN 0x349 = 3530` (`31.24 L`) | `KWP = 1359`
     - `75%` (Bar 4 / `3/4`): `CAN 0x349 = 5420` (`46.95 L`) | `KWP = 2038`
     - `100%` (Bar 5 / `1`): `CAN 0x349 = 9800` (`62.50 L`) | `KWP = 2718`
   - Bumped firmware EEPROM to **`CAL_EEPROM_VERSION 2`** (auto-upgrades legacy v1 EEPROM on boot) and added a **1.8 s paced KWP `0x30 0x22` keepalive** in `canTick()` so the needle never drops back after KOMBI's 5 s diagnostic timeout.
2. **Eliminated Intermittent Steering Fault (`CC-ID 73` / DTC `0xA54B`):**
   - Added 100 ms `0x1FB` (`EPS_LCI_STEERING_KEEPALIVE`) TX for LCI EPS-equipped E90 clusters — zero unsolicited steering warnings even with `suppress 0`.
3. **Eliminated Mid-Drive CAN Freezes, Speedo Spikes & `RX_OVR` Buffer Stalls:**
   - Replaced bursty multi-frame slices with a **2.5 ms paced single-frame TX ring queue** (`TX_QUEUE_CAP=32`), interrupt-lockout guard (`SREG_I`) in `loop()`, `ensureCalSane()` bounds check, wheel-pulse spike clamp (`inc <= 450`), fixed `0x1A0` checksum/alive counter, and `$` line re-sync in `pollSerial()`.
   - Documented `mcp_can.cpp` 4 MHz SPI + `m_nDlc <= 8` hardening for noisy shields (`docs/KS0411_Shield_Notes.txt`).
4. **Universal BeamNG Vehicle Support & Silent `ESC Off` vs Active `DSC`:**
   - Separated static `ESC Off` mode (`CC-ID 673`, zero chimes) from active traction intervention (`CC-ID 215`).
   - Clamped negative stall/reverse OutGauge RPM (`>= 0`), prevented `$S;` + `$T;` back-to-back >64 B FIFO overflows, and auto-scaled high-RPM engines (`>7400 RPM`, F1/Supercars/EVs) onto the `0–7000 RPM` dial.
5. **KOMBI Studio & 3D Cluster Fixes:**
   - Fixed Cruise Control (`cc_id == 200`) km/h -> mph conversion in Page 9 & 3D renderer, added crisp 3D Check-Control icons (Cruise `200`, Overheat `39/257`, DSC OFF `673`, Doors/Hood/Boot `715/716/282/19`), raised Page 8 KWP fuel range (`0..3500`) with v1->v2 auto-migration, and rebuilt both **freshly compiled Windows executables**.

---

## How to Set Up & Use SimHub (BeamNG.drive — Step by Step)

Right now telemetry is built and verified specifically for **BeamNG.drive** across every vehicle type (petrol, diesel, hybrid, **EV battery SOC**, trucks, and mods).

> **Important Port Rule:** **Arduino COM port can only be owned by ONE program at a time.** Close **SimHub** before connecting inside `BMW E90 KOMBI Studio`, or disconnect inside `BMW E90 KOMBI Studio` before using **SimHub**.

### Step 1 — Wire & Flash Your Arduino Uno + KS0411
1. Wire the bench harness per the [Hardware & Wiring](#hardware--wiring) table (`+12 V` to Pin 9, `GND` to Pin 18, `CAN-H` to Pin 6, `CAN-L` to Pin 7).
2. Download the latest release or clone this repository, then run:
   ```powershell
   python install.py --flash
   ```
   *(This installs all Python libraries, `arduino:avr`, `mcp_can`, and flashes the idle-safe v2 firmware to your Arduino Uno.)*

### Step 2 — Install the Universal BeamNG Telemetry Mod & Enable UDP Ports
You can do this automatically in **one click**:
- **Via CLI:**
  ```powershell
  python tools/install_simhub_beamng.py
  ```
- **Or via Studio GUI:** Open `BMW_E90_KOMBI_Launcher.exe` -> go to **`9. SimHub / BeamNG Live`** -> click **`Install Universal BeamNG Mod (simhubextras.zip)`** and **`Enable BeamNG OutGauge UDP (:4444 + :9999)`**.
- *(Manual alternative)*: Copy [`simhub/beamng/simhubextras.zip`](simhub/beamng/simhubextras.zip) into `%LOCALAPPDATA%\BeamNG\BeamNG.drive\current\mods\` and enable **OutGauge (`127.0.0.1:4444`, 60 Hz)** + **Custom Protocols (`127.0.0.1:9999`, 60 Hz)** under BeamNG **Options -> Other -> Protocols**.

### Step 3 — Choose How You Want to Run BeamNG -> E90 Cluster

#### Option A — Using Official SimHub App (`SimHubWPF.exe`)
1. **Make sure `BMW_E90_KOMBI_Studio` is closed** (so your Arduino COM port is free).
2. Open **SimHub** -> go to **Settings -> Plugins** and ensure **Custom serial devices** is enabled *(enabled automatically if you ran `install_simhub_beamng.py` while SimHub was closed)*.
3. Open **Custom serial devices** on the left sidebar -> click **Import device** (or **Add new device -> Import**) and pick:
   - [`simhub/E90_KOMBI_SimHub_v2.shsds`](simhub/E90_KOMBI_SimHub_v2.shsds)
4. Select your Arduino Uno's **Serial Port** (verify `Baud rate = 115200`, `DTR = Off`, `RTS = Off`), toggle the device **ON / Enabled**, launch **BeamNG.drive**, and spawn any car!

#### Option B — Using `BMW_E90_KOMBI_Launcher.exe` (Real Cluster + Live 3D Simulator Together)
1. **Close SimHub** completely (check system tray too).
2. Launch **`BMW_E90_KOMBI_Launcher.exe`** (from [Releases](https://github.com/sylvestermind/E90-KOMBI-Bench-with-SimHub-support/releases/latest) or `python src/launcher.py`).
3. Pick your Arduino COM port at the top and click **CONNECT**.
4. Switch to **`9. SimHub / BeamNG Live`**, select **`BeamNG Direct (SimHubExtras :9999 + OutGauge :4444)`**, and click **`START LIVE BRIDGE`**.
5. Drive in **BeamNG.drive** — both your real E90 KOMBI and the 1:1 3D OpenGL simulator move together at zero lag!

#### Option C — Headless Python Bridge (No GUI)
```powershell
python tools/beamng_simhub_bridge.py --auto
```

---

## Diagnostic Studio Features (All 9 Pages)

| # | Page | Key Capabilities |
|---|---|---|
| **1** | **Main Dashboard** ([`page_test_deck.py`](src/page_test_deck.py)) | `IGN 0/1/2/3`, Startup Warning Suppressor, Sync PC Clock, Left/Right/Hazard blinkers (`500 ms` click), Low/High/Fog/Backlight, Handbrake, ABS/DSC/DTC/Airbag/Seatbelt/EPS, MIL/Emissions/Low Fuel/Service/Ice, live sliders, `RUN TEST EVERYTHING`, `ALL OFF / CLEAR`. |
| **2** | **Gauges, Date + CC** ([`page_gauges_date.py`](src/page_gauges_date.py)) | RPM (`0–8000`), Speed (`0–280 km/h`), Calibrated Fuel (`0–100%` w/ `KWP 0x30 0x22` toggle + `fuelraw`), MPG Econometer, `ANIMATE SINE SWEEP`, custom `0x39E` Date/Time, `0x200` Cruise Control, Quick `0x592` CC trigger. |
| **3** | **Check-Control Grid** ([`page_check_control.py`](src/page_check_control.py)) | Dynamic buttons for all `61` named CC-IDs + `209` Suite 4 discoveries with `Direct ON/OFF` & `alloff`. |
| **4** | **Live Events Translator** ([`page_live_events.py`](src/page_live_events.py)) | Real-time decoded RX feed (`0x1B4`, `0x1FB`, `0x2CA`, `0x2F8`, `0x336`, `0x338`, `0x205`, `0x5E0`), Pause/Resume, Changes Only filter, CSV export. |
| **5** | **Captured Frames + DB** ([`page_captured_frames.py`](src/page_captured_frames.py)) | Per-ID live bus monitor, SQLite session viewer (`10` sessions, `13,772` raw frames), CSV log browser. |
| **6** | **Verified Notebook** ([`page_notebook.py`](src/page_notebook.py)) | Offline searchable encyclopedia (`381` CAN IDs, `29` KWP services, `48` LIDs, `20` DIDs, `10` DTCs, wiring, CLI ref — double-click to execute live). |
| **7** | **Custom CAN / P2 / D2** ([`page_custom_can.py`](src/page_custom_can.py)) | Raw frame TX with 500 ms RX diff watch, periodic repeaters, ISO-TP KWP2000/UDS prober, byte fuzzer, raw serial CLI. |
| **8** | **Calibration Suite** ([`page_calibration.py`](src/page_calibration.py)) | Interactive 5-point Fuel LUT (`0..3500` KWP + `0x349`), Speedo, Tach & MPG scalers — auto-saves to JSON, CSV, C++ header & **ATmega328P EEPROM (`cal_save`)**. |
| **9** | **SimHub / BeamNG Live** ([`page_simhub_beamng.py`](src/page_simhub_beamng.py)) | BeamNG `:9999`+`:4444` & SimHub `:8888` bridge + built-in demo sweep + 1-click BeamNG/SimHub setup. |

---

## Hardware & Wiring

- **Cluster:** BMW E90/E91 LCI (`HW 25`, `SW 89.45.80`, RHD Manual Petrol), 18-pin rear connector `X11175`.
- **Controller:** Arduino Uno R3 (`115200` baud) + Keyestudio **KS0411** (`MCP2515 @ MCP_16MHZ`, `CS=D10`, `SD_CS=D9 HIGH`, polled `INT=D8`, `100 kbps` K-CAN).

| From | Pin | To | Pin | Notes |
|---|---|---|---|---|
| 12 V PSU (2–3 A fused) | `+12 V` | `X11175` | `Pin 9` | Constant `+12 V` *(isolated from Arduino pins)* |
| 12 V PSU | `GND (-)` | `X11175` | `Pin 18` | Common star ground with Arduino & KS0411 |
| KS0411 | `CAN-H / CAN-L` | `X11175` | `Pin 6 / Pin 7` | Remove KS0411 `121` (`120 Ω`) SMD resistor for clean bidirectional RX (`TEC=0, REC=0`) |
| `X11175` | `Pin 4` | `X11175` | `Pin 5` | Outside Temp `B50K` pot (`10 kΩ ≈ +10 °C`; `<= +3 °C` triggers snowflake + chime) |
| `X11175` | `Pin 16` | `X11175` | `Pin 18 (GND)` | BC Stalk ladder: `1 kΩ` = Enter, `2 kΩ` = Up, `3 kΩ` = Down |

---

> [!WARNING]
> **DISCLAIMER & RESET RECOVERY**
> - Independent open-source project in active development; use a fused regulated `12 V` bench PSU (`2–3 A`).
> - If the cluster ever stops responding after custom CAN fuzzing or uncalibrated raw writes, unplug Arduino USB and cycle `12 V` cluster power.
> - Close **SimHub** when using `BMW_E90_KOMBI_Launcher.exe` on the same COM port.

---

## Downloads & Repository Structure (100% Open Source)

Grab the freshly compiled **[v2.0 Portable Windows Bundle + `BMW_E90_KOMBI_Launcher.exe`](https://github.com/sylvestermind/E90-KOMBI-Bench-with-SimHub-support/releases/latest)** or build/run from source:

```powershell
git clone https://github.com/sylvestermind/E90-KOMBI-Bench-with-SimHub-support.git
cd E90-KOMBI-Bench-with-SimHub-support
python install.py --flash --simhub --launch
```

- **Databases & Multi-Format Exports:**
  - [`database/bmw_e90_kombi.db`](database/bmw_e90_kombi.db) — Full privacy-scrubbed SQLite database (`381` CAN IDs, `13,772` captured frames, `61` + `209` Check-Control IDs, `29` KWP2000 commands, `48` LIDs, `20` DIDs, `10` DTCs)
  - [`reference_tables/BMW_E90_KOMBI_OpenSource_Reference.html`](reference_tables/BMW_E90_KOMBI_OpenSource_Reference.html) — Standalone interactive HTML reference explorer
  - [`reference_tables/tables/`](reference_tables/tables/) — All 18 tables as `.csv` and `.json`
- **Sanitized Logs & Forensic Reports (`docs/logs/`):**
  - [`docs/logs/fuel_v2_calibration_verify.log`](docs/logs/fuel_v2_calibration_verify.log) — Verified 5-point Fuel v2 LUT + `6.2 s` KWP keepalive hardware log
  - [`docs/logs/big_live_drive_audit_report.md`](docs/logs/big_live_drive_audit_report.md) & [`docs/logs/beamng_e90_full_verify.log`](docs/logs/beamng_e90_full_verify.log) — `6m51s` multi-stream BeamNG drive forensic audit & 40 Hz stress log
  - [`docs/logs/suite1_kwp_2b_telltales.csv`](docs/logs/suite1_kwp_2b_telltales.csv) .. [`docs/logs/suite5_bus_chime.csv`](docs/logs/suite5_bus_chime.csv) — Suites 1–5 discovery sweeps & anomaly/ID summaries
- **Proof Media & Gallery (`docs/proof_media/`):**
  - [`docs/proof_media/index.html`](docs/proof_media/index.html) — Interactive photo & video proof viewer
- **Calibration, Firmware, SimHub & Source:**
  - [`calibration/`](calibration/) (`calibrated_constants.json`, `.csv`, `.h`), [`config/gauge_calibration.json`](config/gauge_calibration.json)
  - [`firmware/E90_Cluster_KS0411_MCP2515/`](firmware/E90_Cluster_KS0411_MCP2515/)
  - [`simhub/E90_KOMBI_SimHub_v2.shsds`](simhub/E90_KOMBI_SimHub_v2.shsds) & [`simhub/beamng/simhubextras.zip`](simhub/beamng/simhubextras.zip)
  - [`src/`](src/) & [`tools/`](tools/)
