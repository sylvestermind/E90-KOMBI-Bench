# BMW E90 / E91 KOMBI Bench Controller & 3D Diagnostic Studio

**Open-source Arduino Uno + Keyestudio KS0411 (`MCP2515`) controller, real-time 1:1 3D OpenGL simulator, K-CAN / KWP2000 reverse-engineering suite, and full multi-format protocol database for BMW E90/E91 instrument clusters (`100 kbps` K-CAN).**

[![Download Release](https://img.shields.io/badge/Release-v1.0_Launcher-1c69d4?style=for-the-badge)](https://github.com/sylvestermind/E90-KOMBI-Bench/releases/latest)
[![Platform](https://img.shields.io/badge/Hardware-Arduino_Uno_%2B_KS0411-ff7a00?style=for-the-badge)](#hardware--wiring)
[![CAN Bus](https://img.shields.io/badge/K--CAN-100_kbps_Bidirectional-2ea043?style=for-the-badge)](#bidirectional-k-can--rx-decoding)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)](LICENSE)

> **Independent Project Notice:** This is an independent, unofficial open-source bench research project and is not affiliated with, endorsed by, or associated with BMW AG. All unit-specific VINs, serial/part numbers, dealer dates, and PC paths are stripped from public files.

---

## Real Bench Cluster Gallery

Every photo below is an actual photograph of the target BMW E90/E91 LCI KOMBI running live on the Arduino Uno + KS0411 bench harness:

| Full Telltale Matrix & Red Airbag CC | Speed, Tach, Fuel, MPG & Red `PARK` Popup |
| :---: | :---: |
| <img src="docs/prototype_photos/cluster_full_telltales_airbag.jpg" width="420" alt="Full telltales, blinkers, gauges, and red Airbag Check-Control popup" /> | <img src="docs/prototype_photos/IMG_20261218_003740.jpg" width="320" alt="Live speedometer, tachometer, front fog indicator, and PARK ((P)) Check-Control popup" /> |
| **Left Turn Signal & Needle Sweep** | **Right Turn Signal (`~106 mph / ~4350 RPM`)** |
| <img src="docs/prototype_photos/IMG_20261218_003746.jpg" width="320" alt="Left turn indicator arrow illuminated with needles sweeping" /> | <img src="docs/prototype_photos/IMG_20261218_003751.jpg" width="320" alt="Right turn indicator arrow illuminated at 106 mph and 4350 RPM" /> |
| **High Beam + Fog + Amber `SERVICE`** | **Half-Tank (`1/2`) Fuel Dial & EPS Popup** |
| <img src="docs/prototype_photos/IMG_20261218_003757.jpg" width="320" alt="Blue high beam, green front fog light, and amber SERVICE icon" /> | <img src="docs/prototype_photos/cluster_fuel_half_calibration.jpg" width="320" alt="Close-up fuel dial calibrated at 1/2 tank with EPS warning popup" /> |
| **Negative Temp Alert (`-15.0°C`) & `B50K` Pot** | **Initial Wake-Up (`0x130`) Baseline** |
| <img src="docs/prototype_photos/cluster_lcd_temp_minus15c.jpg" width="320" alt="Outside temperature at -15.0 C driven by B50K potentiometer on Pins 4-5" /> | <img src="docs/prototype_photos/cluster_wakeup_initial_service.jpg" width="360" alt="Initial cluster wake-up state before keepalive suppression" /> |

---

## Diagnostic Studio Desktop App (`BMW E90 KOMBI Studio`)

Launch **`BMW_E90_KOMBI_Launcher.exe`** (from [Releases](https://github.com/sylvestermind/E90-KOMBI-Bench/releases/latest)) or run `python src/launcher.py` to open the PySide6 + PyOpenGL desktop diagnostic suite:

### Top Master Control Bar & 1:1 3D OpenGL Simulator
- **Safe COM Connection & Master Bus Bar:** Auto-scans USB serial ports (`AUTO` / `115200` baud), includes `Reload DB + CSVs`, `Cluster` profile selector (`profiles/`), **`STOP ALL CAN TX` (`txmode 0`)**, **`WAKE ONLY (0x130)` (`txmode 1`)**, and normal active TX (`txmode 2`).
- **Real-Time 1:1 3D OpenGL Virtual Cluster ([`src/kombi_3d.py`](src/kombi_3d.py)):**
  - `2048 × 1024` dynamic texture atlas mapped onto 3D geometry (hooded binnacle shroud, satin-chrome trim rings, trip reset pin, smoked glass glaze, interactive mouse drag orbit).
  - Exact 2010 RHD LCI dials: `0–160 mph` / `0–260 km/h` Speedometer, `0–1/2–1` Fuel sub-gauge, `0–7 (×1000)` Tachometer with redline arc, and descending `50–30–20–16 mpg` Econometer.
  - True dead-front stealth center matrix (`13` upper telltales + `L/R` chevrons + `DTC`), full-square solid Amber/Red Check-Control icon blocks, and segmented amber odometer/clock/temperature LCD.
  - **Dark Off Sync:** When Ignition is OFF or `txmode 0`, dial backlighting, telltales, and LCDs turn completely off and all 4 needles park at `0`.

### All 8 Diagnostic Pages
| # | Page | Implemented Features |
|---|---|---|
| **1** | **Main Dashboard** ([`page_test_deck.py`](src/page_test_deck.py)) | Ignition selector (`0=OFF`, `1=ACC`, `2=ON`, `3=RUN`), suppress startup faults, sync PC clock, Lighting & Signals (`Left Blink`, `Right Blink`, `Hazards` with 500 ms flash sync, `Low/High Beam`, `Front/Rear Fog`, `Backlight`), Safety & Braking (`Handbrake`, `ABS`, `DSC`, `DTC`, `Airbag/MRS`, `Seatbelt`, `EPS Steering`), Engine & Core (`MIL`, `Emissions`, `Low Fuel`, `Service Lift`, `Cold/Ice`), live gauge sliders, `RUN TEST EVERYTHING` automated sequence, and `ALL OFF / CLEAR`. |
| **2** | **Gauges, Date & Cruise** ([`page_gauges_date.py`](src/page_gauges_date.py)) | Live synchronized RPM, Speed (`0–260 km/h`), Fuel (`%`), Coolant/Oil Temp, and Fuel Rate sliders; **`ANIMATE SINE SWEEP (RPM + SPEED + FUEL + MPG)`**; `Instant Fuel (KWP 0x30 0x22)` + direct `fuelraw` Left/Right sender testing; custom **`0x39E` Date & Time** (`APPLY CUSTOM DATE & TIME` + `SYNC PC CLOCK NOW`); **`0x200` Cruise Control** speed/activation; quick `0x592` CC-ID trigger. |
| **3** | **Check-Control Grid** ([`page_check_control.py`](src/page_check_control.py)) | Searchable grid built dynamically from `database/bmw_e90_kombi.db` (`61` named CC-IDs) and `Suite 4` discoveries (`209` verified ACKs + `HIGH_INTEREST` triage), with `Direct ON`, `Direct OFF`, and `CLEAR ALL CC (alloff)`. |
| **4** | **Live Events Translator** ([`page_live_events.py`](src/page_live_events.py)) | Streaming real-time K-CAN RX decoder (`0x1B4` speed/HB echo, `0x2CA`/`0x366` temp, `0x2F8` RTC, `0x336`/`0x338` CC text/rolls, `0x205` chimes, `0x5E0` services), `PAUSE/RESUME`, `Changes Only` filter, text search, and `Export CSV`. |
| **5** | **Captured Frames & DB** ([`page_captured_frames.py`](src/page_captured_frames.py)) | Per-ID live RX table (count, DLC, raw hex, decoded signal), historical capture loader across `10` SQLite sessions, and standalone CSV capture browser. |
| **6** | **Verified Notebook** ([`page_notebook.py`](src/page_notebook.py)) | Searchable offline encyclopedia covering `381` CAN IDs, `29` KWP2000 services (`0x1A` with VIN redacted, `0x21` 48 local IDs, `0x22` 20 DIDs, `0x30` IO targets), DTCs, wiring, and CLI commands — **double-click KWP/CLI rows to execute live**. |
| **7** | **Custom CAN / P2 / D2** ([`page_custom_can.py`](src/page_custom_can.py)) | Raw CAN frame sender (`SEND ONCE & CHECK RESPONSE` with 500 ms bus diff highlight), periodic TX repeater (`REPEAT PERIODICALLY`), ISO-TP **`0x6F1 -> 0x660` / `0x7E0->0x7E8` / `0x720->0x728` P2/D2/UDS prober**, byte fuzzer (`fuzz`), and raw serial CLI terminal. |
| **8** | **Calibration Suite** ([`page_calibration.py`](src/page_calibration.py)) | Per-gauge calibration for **Fuel Tank** (5-point `0/25/50/75/100%` KWP `0x30 0x22` + CAN `0x349` LUT with live `Test Needle`), **Tachometer** (`rpm_scale_permille`), **Speedometer** (`speed_scale_permille` + `speed_pulse_cal` + live `0x1B4` echo comparison), and **MPG Econometer**. Saves atomically to JSON, CSV, C header, and **Arduino EEPROM (`cal_save`)**. |

---

## Hardware & Wiring

- **Target Cluster:** BMW E90/E91 KOMBI (`HW 25`, `SW 89.45.80`, `2010 RHD Manual Petrol`), 18-pin rear connector **`X11175`**.
- **Controller:** Arduino Uno R3 (`ATmega328P`, `115200` baud) + Keyestudio **KS0411** (`MCP2515` @ **`MCP_16MHZ`**, `CS=D10`, **`SD_CS=D9` driven `OUTPUT HIGH`**, polled `INT=D8`, `100 kbps` K-CAN).

| From | Pin | To | Pin | Notes |
|---|---|---|---|---|
| 12 V Regulated PSU (2–3 A fused) | `+12 V` | KOMBI `X11175` | `Pin 9` | Terminal 30 constant `+12 V` *(strictly isolated from Arduino pins)* |
| 12 V PSU | `GND (-)` | KOMBI `X11175` | `Pin 18` | Star ground |
| PSU / Pin 18 | `GND` | KS0411 4-pin | `GND` | Mandatory common CAN ground |
| KS0411 4-pin | `CAN-H` | KOMBI `X11175` | `Pin 6` | K-CAN High |
| KS0411 4-pin | `CAN-L` | KOMBI `X11175` | `Pin 7` | K-CAN Low |
| KOMBI `X11175` | `Pin 4` | KOMBI `X11175` | `Pin 5` | Outside Temp NTC / `B50K` pot (`-20..+50 °C`; `10 kΩ = +10 °C`; `≤ +3 °C` triggers `CC 79` + chime) |
| KOMBI `X11175` | `Pin 16` | KOMBI `X11175` | `Pin 18 (GND)` | Stalk button ladder: **`1 kΩ`** = BC/Enter (`0x21 07=0x80`), **`2 kΩ`** = Up (`0x10`), **`3 kΩ`** = Down (`0x20`) |

---

## Communication Architecture & Bidirectional K-CAN

1. **Bidirectional `100 kbps` RX (`TEC=0, REC=0`):** The E90 KOMBI uses a fault-tolerant K-CAN transceiver (`ISO 11898-3`, `~300 kΩ` internal, no `120 Ω` termination). Removing the KS0411 `121` (`120 Ω`) SMD resistor allows clean bidirectional ACK/RX of live frames (`0x1B4` displayed speed echo, `0x2CA`/`0x366` ambient temp, `0x336`/`0x338` Check-Control text, `0x205` chimes, `0x2F8` RTC, `0x330` range, `0x5E0` services, and `0x660` KWP2000 responses).
2. **Staggered Non-Burst TX Scheduler ([`bmw_e90_can.cpp`](firmware/E90_Cluster_KS0411_MCP2515/bmw_e90_can.cpp)):** Splits `50 ms`, `100 ms`, `200 ms`, `500 ms`, `1000 ms`, `2000 ms`, and `5000 ms` frames across staggered offsets with `canPollRx()` between slices so <=3 frames ever enter `MCP2515` TX buffers at once—preventing `CAN_SENDMSGTIMEOUT` and `RX_OVR`. `AUTO_ONESHOT_ON_NO_ACK` activates only when `CAN.errorCountTX() >= 96`, and all RX buffers guard `DLC <= 8`.
3. **Newline-Buffered Serial Protocol ([`can_worker.py`](src/can_worker.py)):** Accumulates complete `\n`-terminated frames before parsing and verifies hardware handshake (`PONG` / `[MODE]`) before reporting connection state.
4. **Idle Boot Default:** On power-up without the desktop app, Arduino boots into `MODE_SERIAL_CLI` (`txmode 1`, `ign 0`) sending only the `0x130` keepalive with all needles at `0` and all lamps off.

---

> [!WARNING]
> **IMPORTANT DISCLAIMER & KNOWN ISSUES (READ BEFORE STARTING)**
> - **Early Development:** This version is still in active development; bugs, errors, or crashes may occur.
> - **Biggest Known Issue (Fuel Gauge):** KWP/CAN fuel control works cleanly with calibrated LUTs, but mismatched/uncalibrated senders can hang the cluster or CAN communication—reset by unplugging Arduino USB and disconnecting `+12 V` cluster power.
> - **Double-Click Controls:** Double-click function buttons when testing toggles on Page 1 to ensure state activation on the cluster.
> - **Roadmap:** SimHub integration is intentionally omitted in `v1.0` and planned for a future update.

---

## Quick Start & Auto-Installer

### Option 1 — Download Pre-Built Launcher (`v1.0`)
1. Download **`BMW_E90_KOMBI_Launcher.exe`** from the **[v1.0 Release](https://github.com/sylvestermind/E90-KOMBI-Bench/releases/latest)** and place it in your cloned repo root.
2. Run **`python install.py`** (verifies dependencies and Arduino toolchain) and double-click `BMW_E90_KOMBI_Launcher.exe`.

### Option 2 — Install From Source
```powershell
git clone https://github.com/sylvestermind/E90-KOMBI-Bench.git
cd E90-KOMBI-Bench
python install.py
# Or compile, flash Arduino Uno on your detected COM port, and launch Studio:
python install.py --flash --launch
```

### Manual Firmware Upload & CLI
- Requires Arduino library **`mcp_can`** by Cory J. Fowler (`v1.5.1`).
```powershell
arduino-cli compile -b arduino:avr:uno firmware/E90_Cluster_KS0411_MCP2515
arduino-cli upload -p <YOUR_COM_PORT> -b arduino:avr:uno firmware/E90_Cluster_KS0411_MCP2515
```
- Standalone raw & decoded CAN logger:
```powershell
python tools/e90_can_logger.py --live --port <YOUR_COM_PORT> --duration 10 --name bench_run
```

---

## Exposed Open-Source Reference Data & Repository Map

All reverse-engineered protocol tables, captured frames, DTCs, Check-Control IDs, and calibration constants are exported in human- and tool-readable open formats under [`reference_tables/`](reference_tables/):

- **Interactive HTML Explorer:** [`reference_tables/BMW_E90_KOMBI_OpenSource_Reference.html`](reference_tables/BMW_E90_KOMBI_OpenSource_Reference.html)
- **Per-Table CSVs & JSONs:** [`reference_tables/tables/`](reference_tables/tables/) — **18** tables covering `13,772` captured frames (`can_frames_raw.csv`), `381` CAN IDs (`can_ids.csv`), `61` Check-Control definitions, `209` Suite 4 CC-ID discoveries, `29` KWP2000 services, `48` local IDs, `20` DIDs, `14` ECU ident specs, `10` DTCs, `22` bench verification milestones, `10` sessions, `11` pinouts, and `14` calibration constants.
- **Bundles & Dumps:** `reference_tables/E90_KOMBI_Full_OpenSource_Bundle.json`, `.md`, `.txt`, and `E90_KOMBI_CAN_Master_Reference.*`.
- **SQLite Database:** [`database/bmw_e90_kombi.db`](database/bmw_e90_kombi.db)
- **Calibration Constants:** [`calibration/`](calibration/) (`calibrated_constants.json`, `.csv`, `.h`) and [`config/gauge_calibration.json`](config/gauge_calibration.json)
- **Firmware & Tools:** [`firmware/E90_Cluster_KS0411_MCP2515/`](firmware/E90_Cluster_KS0411_MCP2515/), [`tools/`](tools/) (`discovery_suite/` Suites 1–5, `e90_can_logger.py`, `e90_kwp2000_scanner.py`, `export_open_reference.py`), and [`docs/`](docs/) (`WIRING_AND_TEST_GUIDE.md`, `RESEARCH_SUMMARY.md`, `dbc_sources/`, `prototype_photos/`).
