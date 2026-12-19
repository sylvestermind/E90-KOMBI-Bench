# BMW E90/E91 KOMBI First Prototype — Engineering Report & Verified Guide

**Generated:** 2026-12-18 04:00:39  
**Target Cluster:** BMW E90/E91 (`Johnson Controls [HW_ID_REDACTED]`, `ZB-NR. [HW_ID_REDACTED]`, `HW 25`, `SW 89.45.80`, 2010 RHD 320i)  
**Controller:** Arduino Uno R3 (`COMx`) + Keyestudio KS0411 (`MCP2515` @ `MCP_16MHZ` + `MCP2551` + `One-Shot TX`)

## 1. What Made It Work (Root Causes & Fixes)
1. **KS0411 Pin Mapping:** `CAN_CS=D10`, `SD_CS=D9` forced `OUTPUT HIGH` (prevents MicroSD SPI contention), `INT=D8` polled non-blocking in `loop()`.
2. **Crystal Frequency (`MCP_8MHZ` → `MCP_16MHZ`):** The shield carries a **16 MHz** crystal. `MCP_8MHZ` produced 200 kbps (`5.0 µs/bit`) and kept the cluster asleep; `MCP_16MHZ` produced exact **100 kbps (`10.0 µs/bit`)**, waking the cluster immediately on `0x130` (`IMG_20261218_002557.jpg`).
3. **One-Shot TX (`CAN.enOneShotTX()`) vs `121` (`120 Ω`) Resistor:** The KOMBI uses a fault-tolerant K-CAN transceiver (`~300 kΩ` internal, no `120 Ω` termination). With `121` populated on KS0411, `MCP2551` did not register ACK (`TEC=128, REC=0`), stalling all 3 TX buffers on `0x130`. Enabling `AUTO_ONESHOT_ON_NO_ACK` (`CAN.enOneShotTX()`) unblocked all gauge/lamp frames and brought every needle & indicator to life (`IMG_20261218_003740.jpg`–`003757.jpg`).

## 2. How K-CAN Works on This Cluster
- **Physical Layer:** 100 kbps ISO 11898-3 fault-tolerant K-CAN (`X11175` Pin 6 = `CAN-H`, Pin 7 = `CAN-L`, Pin 18 = `GND`, Pin 9 = `+12 V`).
- **DC Baselines:** Sleep `CAN-L ≈ 10.6 V`; Awake `CAN-H ≈ 1.47 V`, `CAN-L ≈ 3.7 V`; Bit period `10.0 µs`.
- **Keepalive & Signals:** `0x130` (`100 ms`) keeps Terminal 15 awake; `0x0AA` (`50 ms`) drives RPM; `0x1A6` (`100 ms`) accumulates wheel pulses for Speedo + Odometer; `0x1A0` + `0x12F` + `0x1D0` (`100 ms`) drive instantaneous `mpg`; `0x349` (`200 ms`) drives Fuel via 6-point non-linear table; `0x21A`/`0x202`/`0x1F6`/`0x34F`/`0x592` control lights, dimmer, blinkers, handbrake, and Check-Control icons.
- **Outside Temp (`0x2CA` / `0x366`):** KOMBI measures NTC across `X11175` Pins 4–5 (`B50K` verified `-20.0 °C` `0x28` to `+50.0 °C` `0xB4`, `0xFF` OPEN below `-20 °C`; `10 kΩ = +10.0 °C`). Crossing `≤ +3.0 °C` triggers `CC-ID 79`, `8.0 s` `0x336` popup, `3.0 s` `0x205` (`F1 FF`) chime, and `0x338` multi-frame ISO-8859-1 ASCII strings (`'+3.0°C'`, `'-10.0°C'`). `0x21 0x22` exposes BMW's asymmetric heat-soak filter.
- **Pin 16 Analog Stalk Ladder (`1k/2k/3k → GND`):** `1 kΩ` = BC/Enter (OBC pages + dismisses warning → `0x338` `state=0x01`), `2 kΩ` = Up/Forward (`CHECK→OIL→TIME→DATE→SERVICE-INFO`), `3 kΩ` = Down/Backward. Verified in KWP2000 `0x21 0x07` (`0x80` = `1k`, `0x10` = `2k`, `0x20` = `3k`). `CHECK` emits `0x338` `state=0x04` across `CC 97/207/73`; `SERVICE-INFO`/`OIL` emit `0x5E0 = 01 03 81` bursts.
- **Bidirectional RX & KWP2000 (`0x6F1 → 0x660`):** Removing the `121` SMD resistor restored `TEC=0, REC=0` across `23` live KOMBI RX IDs plus `14x` `0x1A`, `48x` `0x21`, `20x` `0x22` coding/CBS/AIF DIDs, `13x` `0x30` IO targets, and `0x18`/`0x14` DTC control.

## 3. How the Code & Raw Logger Work
- **Firmware (`E90_Cluster_KS0411_MCP2515.ino`, `bmw_e90_can.cpp`, `config.h`):** Non-blocking `millis()` scheduler (`50..5000 ms`), zero-heap `char rxBuf[120]` parser (`840 B` SRAM / `41%`), `PROGMEM` lookup tables, 3 modes (`1=Bench Sweep`, `2=Serial CLI`, `3=Diagnostic Studio UI`), `txmode <0=silent|1=wake_0x130|2=all>`, KWP2000 `0x6F1` stepper sweep & DTC clear.
- **Raw & Named Logger (`tools/e90_can_logger.py`):** Opens `COMx` with `dtr=False, rts=False`, decodes raw hex (including `0x338` multi-frame ASCII text, `0x205` chime, `0x5E0` menu bursts, `0x35E` journey timer), and writes `.log`, `.csv`, `.jsonl`, and `bmw_e90_kombi.db` simultaneously.

## 4. What to Install
- **Arduino CLI / IDE:** `arduino:avr` core (`1.8.6+`) + `mcp_can@1.5.1` (Cory J. Fowler) — plus 18 additional CAN/OBD2 libraries already installed.
- **Python 3.11+:** `pip install pyserial reportlab pillow matplotlib`
- **Diagnostic Studio  (Optional):** Import `E90_Cluster_KS0411_MCP2515/BMW_E90_KOMBI_Launcher.exe` (`115200` baud).

## 5. Exports & Database Inventory
- Standalone DB: `Projects/BMW E90 Cluster/knowledge_base/bmw_e90_kombi.db` (`381` CAN IDs, `61` CC-IDs, `29` KWP cmds)
- Main DB Sync: `automotive_universal.db` (`381` BMW E90 CAN IDs), `learned_kb.db` (`46` exp), `tools.db` (`67`), `skills.db` (`9`)
- Readable Exports: `exports/E90_KOMBI_CAN_Master_Reference.{csv,md,txt,json}` and `exports/E90_KOMBI_CheckControl_and_KWP2000.{csv,txt}`
