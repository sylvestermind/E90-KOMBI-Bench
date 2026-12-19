# BMW E90/E91 Instrument Cluster (`KOMBI`) & Keyestudio KS0411 — Research Summary & Protocol Reconciliation

**Target Cluster:** BMW 3 Series E90/E91 (2010 RHD Manual Petrol 320i)  
**Part Identification & Hardware Profile:**  
- Manufacturer: Johnson Controls `[HW_ID_REDACTED]`
- BMW ZB-NR.: `[HW_ID_REDACTED]` (`[HW_ID_REDACTED]`)
- Hardware / Software: `HW 25`, `SW 89.45.80`, `COD 08`, `DIAG 08D0`, `AI 02`, dated `[DATE_REDACTED]`
- Dial Layout: Primary `0–160 mph` speedometer (inner `0–260 km/h` scale) + bottom fuel gauge (`0 / 1/2 / 1`), center monochrome LCD, `0–7000 RPM` tachometer + bottom **instantaneous fuel consumption (`mpg`)** needle (no analog oil-temp needle on 320i).

---

## 1. Project Sources Inspected

| Source Folder / File | MCU / CAN Hardware | CAN Library | Primary Purpose & Notes |
|---|---|---|---|
| `BMW E90 Cluster specifications.txt` | Arduino Uno / ESP32 reference | — | Verified `X11175` pinout, electrical resistance/voltage baseline, `10.0 µs` bit width check |
| `KS0411 keyestudio CAN-BUS Shield` notes | Arduino Uno + KS0411 (`MCP2515` + `MCP2551` + `CD4050BCM`) | — | Pinout (`CS=D10`, `SD_CS=D9`, `INT=D8`, `SPI=D11/12/13`), `121` (120 Ω) SMD pad, 4-pin `5V/GND/CAN-H/CAN-L` header |
| `Sources/e90-can-cluster-main` (`veikkos`) | Uno / Nano / Pro Micro / Teensy / ESP32 | `mcp_can` (Cory J. Fowler) / TWAI / FlexCAN | **Most complete & accurate reference**; includes real M3 K-CAN dumps (`e90_m3_dump_veikkos.txt`, `extra1`, `extra2`), E64 trace (`e64_dump_peter_black.trc`), and `E92 checkcontrol symbols.pdf` |
| `Sources/BMW-E9x-cluster-BeamNG.drive-main` | Arduino Uno + MCP2515 | `mcp_can` (Cory J. Fowler) | Clean CLI + BeamNG OutGauge Python bridge (`beamng_bridge.py`); derives from `veikkos` + adds `0x202` backlight dimmer and `PROGMEM` CC-ID table |
| `Reference/E90-CAN-Bridge` | Arduino Uno + MCP2515 (`8 MHz`) | `mcp_can` (Cory J. Fowler) | Reference CAN-bus test notes on `0x592` Check-Control byte layout |
| `Reference/E90-CAN-Protocol` | Arduino + MCP2515 | `mcp_can` | Multi-sender fuel table, `0x1D0` fuel-rate notes, `MCP_NORMAL` fix |
| `Reference/veikkos-e90-cluster` | Arduino + MCP2515 (`veikkos`) | `mcp_can` | Reference lookup curve for `0x349` dual fuel senders |
| `Reference/CAN_Cluster-master` (`Adam-Sidor`) | Arduino Uno + MCP2515 / ESP32 | `CAN-0.3.1` (`sandeepmistry`) | Tested on US manual petrol E90; `0x1D0` µl/s fuel rate, `0x200` cruise control, `0x338` CC RX watch; **uses `IRQ_PIN 2` (`D2`)** |
| `Sources/open-can-controller-main` | ATmega328P / STM32 | `mcp_can` | **KWP2000 over K-CAN** (`0x6F1` → `0x612`): needle sweep (`SID 0x30`), DTC/shadow clear (`SID 0x14` / `0x31`), `0x1D6` MFL buttons, bus-off recovery |
| `Sources/E90ClusterOLED-main` | ESP32 + SSD1306 OLED | `ESP32CAN` | Aux OLED boost/temp/M-logo display demo (`100 kbps` K-CAN) |
| `Sources/KLineKWP1281Lib-main` | Arduino / ESP32 | K-Line | VAG KWP1281 library (not applicable to BMW E90 K-CAN) |
| `knowledge_base/automotive_can_db/` | SQLite / CSV / MD | — | `automotive_universal.db` (`other_car_can_refs` BMW refs: `node-bmw-ref`, `E65-CANBUS`, `ms4x`, `iDrive`) |

---

## 2. KS0411 Shield Hardware Reconciliation

From the KS0411 shield schematic and bench pinout verification:
- **Controller:** `MCP2515` on hardware SPI (`D11` MOSI, `D12` MISO, `D13` SCK).
- **Transceiver:** `MCP2551` (5 V CAN transceiver).
- **SPI Chip Select:** `D10` (`CAN_CS_PIN`).
- **MicroSD Card CS:** `D9` (`SD_CS_PIN`) via `CD4050BCM` 5 V → 3.3 V level shifter. **Must be driven `OUTPUT` + `HIGH` in `setup()`** to prevent SPI bus contention even when no SD card is inserted (the legacy Keyestudio `Canbus.h` demo fails or locks if SD init is attempted without a card).
- **MCP2515 Interrupt (`INT`):** Connected to **`D8`** on KS0411 (NOT `D2` as used by Seeed/SparkFun and `CAN_Cluster.ino`). Firmware uses **non-blocking polling** (`CAN.checkReceive()`) in `loop()` rather than `attachInterrupt(0, ...)`.
- **Crystal Frequency (`MCP_CLOCK`):** KS0411 production batches ship with either **`8 MHz`** (most common on KS0411/Inland shields) or **`16 MHz`**. `config.h` exposes `#define MCP_CLOCK MCP_8MHZ` as a single-line toggle. Verified on Siglent SDS1202X-E at `CAN_100KBPS`:
  - `10.0 µs` minimum bit width = **correct** (`100 kbps`)
  - `20.0 µs` bit width = wrong `MCP_16MHZ` setting on an `8 MHz` crystal (`50 kbps`)
  - `5.0 µs` bit width = wrong `MCP_8MHZ` setting on a `16 MHz` crystal (`200 kbps`)
- **Termination (`121` = 120 Ω):** Your board may ship with the `121` SMD resistor installed near the 4-pin header. Because the E90 KOMBI has **no internal 120 Ω termination** (`~300 kΩ` measured across `CAN_H ↔ CAN_L`), removing `121` enables clean bidirectional RX (`TEC=0, REC=0`), while `AUTO_ONESHOT_ON_NO_ACK` handles shields where `121` remains fitted. Do **not** attach an external 120 Ω resistor across the 4-pin header.

---

## 3. Source-by-Source CAN Protocol Comparison Matrix

| Function | CAN ID | DLC | `veikkos` (`e90-can-cluster`) | `bmw_e9x_cluster` (BeamNG) | `BMW_E90_Cluster_v2` | `CAN_Cluster` (`Adam-Sidor`) | `SHCustomProtocol` | Real Log Dumps (`e90_m3` / `e64`) |
|---|---|---|---|---|---|---|---|---|
| **Ignition / Wake-Up** | `0x130` | 5 or 8 | DLC 8: `b0 42 69 8F cnt++ 0 0 0` (`b0=45/55/41/00`), 100 ms | DLC 5: `b0 42 69 8F cnt++` (`45/55`), 100 ms | DLC 8: `45 42 69 8F cnt++ 0 0 0`, 100 ms | DLC 5: `45 40 69 8F E2` (**static counter!**), 100 ms | DLC 5: `45/00 42/00 69/C0 8F/0F cnt++`, 10 ms | `e90_m3`: `41 41 A1 0F E4/F5/06`; `extra1`: `45 42 69 8F 2C/2D/2E 00 00 00` |
| **CAS Ign Status** | `0x26E` | 8 | Logged @ 2000 ms (not TX) | Not TX | `40 40 7F 50 FF FF FF FF`, 200 ms | `40 40 7F 50 FF FF FF FF`, 200 ms | Not TX | `e90_m3`: `00 40 7F 00 FF FF FF FF` |
| **RPM (Tachometer)** | `0x0AA` | 8 | `b4..5 = rpm * 4` (LE), 100 ms | `b4..5 = rpm * 4` (LE), 100 ms | `b4..5 = rpm * 4` (LE), 50 ms | `b4..5 = rpm * 4.15` (LE), 100 ms | `b4..5 = rpm * 4` (LE), 10 ms | `e90_m3`: `D7 A2 06 00 00 00 84 00` |
| **Wheel Speed Pulses** | `0x1A6` | 8 | `acc += kmh_x10*(1360-60)`, 3× LE counters, `tk+=400`, `b7=0xF0\|hi`, 100 ms | Same fixed-point accumulator, 100 ms | Same (`speed*136/100`), 100 ms | `dt/50 * spd/2 * 0.65`, `tk+=200`, 100 ms | `spd += c_speed`, `tk += dt*PI`, 10 ms | `e90_m3`: `00 00 00 00 00 00 B0 FD` / `40 FF` |
| **Vehicle Dynamics** | `0x1A0` | 8 | `0.1 km/h` LE `b0..1`, dir `b1`, alive `b6`, **BMW checksum `b7`**, 100 ms | Not TX | Not TX | Same (`veikkos` formula + checksum), 100 ms | Not TX | `e90_m3`: `00 80 00 80 FF 16 B0 69` |
| **KOMBI Echo (RX)** | `0x1B4` | 8 | **RX decoded**: `((b1-192)*256+b0)/16` mph, `b5&0x02` handbrake | Not RX | Not RX | Not RX | Not RX | `e90_m3`: `00 C0 E2 FD 00 32 FE 88` (`0xC0=192`, `0x32`=HB) |
| **Fuel Level** | `0x349` | 5 or 8 | DLC 8: 6-pt non-linear L/R lookup + `1.5%/s` slew rate, 200 ms | DLC 5: same 6-pt table + `0.3%/step` slew, 200 ms | DLC 8: same 6-pt table (instant), 200 ms | DLC 5: linear `0..8000` L=R, 200 ms | DLC 5: linear `min(100+fuel*8,8000)`, 500 ms | `e90_m3`: `61 18 CE 1C 00` (DLC 5) |
| **Temp & MPG Fuel Inj** | `0x1D0` | 8 | `b0=water+48`, `b1=oil+48`, `b2=(run<<4)\|alive`, `b3=0xCD`, `b4..5=inj_accum`, `CD A8`, 100 ms | Same (`water+48`, `oil+48`, `inj_accum`), 100 ms | `b0=water+48`, `b1=0xFF`, `b4..5=lph*28`, 100 ms | `b0=0x8B`, `b1=0x8A`, `b4..5=fuelRate(µl/s)`, 100 ms | `b4=counter2` (broken MPG), 10 ms | `e90_m3`: `73 5C 05 D3 00 00 0D 9C` |
| **DME Status** | `0x12F` | 8 | `3F 00 00 00 00 40 01 00`, 100 ms | Same, 100 ms | Same, 100 ms | Same, 100 ms | Not TX | Required for MPG gauge |
| **Turn Signals** | `0x1F6` | 2 or 8 | `80/91/A1/B1`, `F0`, 200 ms | `80/91/A1/B1`, `F0`, 200 ms | `80/91/A1/B1`, `F2`/`F1` toggle @ 500 ms | `80/91/A1/B1`, `F2` first then `F1` @ 650 ms | `80/91/A1/B1`, `F1`/`F0` @ 600 ms | `extra1`: `80 F0 00 00 00 00 00 00` |
| **Lights & Backlight** | `0x21A` | 3 or 8 | `b0`: `0x04` back, `0x02` high, `0x20` dip/fog, `0x40` rfog; `b2=0xF7/FB` | `b0`: `0x04` beam, `0x02` high, `0x60` fog | `b0`: `0x05` low+back, `0x02` high | `b0`: `0x05` low, `0x02` high, `0x20` ffog, `0x40` rfog; `b1=0x12`, `b2=0xF7` | `b0`: `0x35/26/00` (documented all bits) | `extra1`: `04 00 F7 00..`; `e90_m3`: `85 12 F7` |
| **Dimmer Brightness** | `0x202` | 2 | Logged @ 5000 ms (not TX) | `b0=bright (0..253)`, `b1=0xFF`, 1 s | Not TX | Not TX | Not TX | `e90_m3`: `FE FF` / `FD FF` |
| **Handbrake** | `0x34F` | 2 or 8 | `FE`/`FD` `FF`, 50 ms on change / 5 s | `FE`/`FD` `FF`, 200 ms | `FE`/`FD` `FF`, 200 ms | `FE`/`FD` `FF`, 200 ms | `FE`/`FD` `FF`, 500 ms | `e90_m3`: `FE FF` / `FD FF` |
| **Gear Indicator** | `0x1D2` | 6 or 8 | `b0=E1/D2/B4/78`, `b1=M1..M8`, `b3=(cnt<<4)\|0D/0C`, `b4=F0/F1/F2/F8` | Same (`P/R/N/D` + `M1..M8`), 200 ms | Same (`M1..M8`), 100 ms | Not TX (manual US cluster) | Hardcoded `78 0C 8B cnt F0` | `e90_m3`: `F0 00 9F 7C F0 00` |
| **Manual Shift Arrow** | `0x2F3` | 8 | `b0=(nextGear<<4)`, `b1=0x01/0x02`, 100 ms | Not TX | Not TX | Not TX | Not TX | Needs cluster coding (`SCHALT_PKT_BC`) |
| **Cruise Control** | `0x193` / `0x200` | 8 | `0x193` (default) or `0x200` (`CAN_CRUISE_ALT`), 200 ms | `0x193`, 200 ms | Not TX | `0x200` (`1/16 mph` + active `0x20`), 200 ms | `0x200` random | `e90_m3`: `200 8 2C 91 C0 F2 FF FF FF FF` |
| **ABS / Airbag / SZL / SOS** | `0x0C0`, `0x19E`, `0x0D7`, `0x0C4`, `0x0C1` | 2/7/8 | All 5 TX (`0x0C4` @ 200 ms, `0x0C1` @ 5 s) | All 5 TX | `0x0C0`, `0x19E`, `0x0D7`, `0x0C1` (no `0x0C4`) | `0x0C0`, `0x19E`, `0x0D7` (no `0x0C4`/`0x0C1`) | `0x0C0`, `0x19E`, `0x0D7` (no `0x0C4`/`0x0C1`) | Present in `e90_m3` & `e64` logs |
| **Check-Control (Warnings)** | `0x592` | 8 | `{0x40, lo, hi, 0x31/0x30, FF, FF, FF, FF}`, `E92` PDF IDs | Same (`PROGMEM` table, `E92` IDs) | **Wrong IDs** (`0x23/24/0A/35`) + `delay(3)` | Same (`E92` IDs + `0x338` RX watch) | `0x0022` battery test | `extra1`: `40 8F 00 30 FF FF FF FF` |
| **Time / Date** | `0x39E` | 8 | `{hh, mm, ss, dd, (mo<<4)\|0F, lo(yr), hi(yr), F2}`, 1 s | Same, 1 s | Hardcoded date, 1 s | Hardcoded date, 200 ms | Hardcoded date, 1 s | `extra1`: `0C 00 00 01 1F DA 07 F2` |
| **Outside Air Temp** | `0x2CA` | 2 | **RX from KOMBI**: `(b0/2.0)-40.0` °C; resistor on pins 4–5 | Not used | Not used | `6 kΩ` resistor across pins 4–5 (~18 °C) | Not used | `e90_m3`: `75 FF` (+18.5 °C); `extra1`: `81 FF` (+24.5 °C) |
| **KWP2000 Diagnostics** | `0x6F1` / `0x612` | 8 | Not used | Not used | Not used | Not used | Not used | `open-can-controller`: needle sweep (`0x30`), DTC clear (`0x14`/`0x31`) |

---

## 4. Critical Conflict Resolutions for 2010 E90/E91 320i (`SW 89.45.80`)

1. **Outside Air Temperature (`0x2CA`) & Low-Temp Chime:**
   - **Finding:** KOMBI **measures** the analog NTC thermistor wired to `X11175` **Pins 4 & 5** and **transmits** `0x2CA` onto K-CAN. Broadcasting `0x2CA` *to* the cluster does **not** clear the `-40.0 °C` / snowflake chime!
   - **Fix:** Place a **`6.2 kΩ` – `10 kΩ`** resistor across `X11175` Pins 4 & 5 (`~6 kΩ` ≈ `18 °C`; `10 kΩ` ≈ `10 °C`, both safely above the `+3 °C` freeze chime threshold). Also keep `0x2CA` RX decoding active in the CLI sniffer so you can verify the exact reading live on Serial!

2. **Speedometer (`0x1A6` vs `0x1B4` vs `0x1A0`):**
   - `0x1A6` drives the needle and odometer via cumulative wheel pulses. `veikkos`'s integer remainder accumulator (`1360 - SPEED_CALIBRATION`, `SPEED_CALIBRATION = 60` default for ~6% factory padding correction) prevents low-speed jitter and rounding drift.
   - `0x1A0` (with valid BMW checksum in `byte[7]`) provides vehicle speed to the OBC/MPG calculation.
   - `0x1B4` is **transmitted by KOMBI** (`data[1] - 192`, i.e., `0xC0` offset proven in `e90_m3_dump_veikkos.txt`, NOT `0x0C`). Our CLI decodes `0x1B4` RX frames so you can verify what the cluster thinks its speed and handbrake status are.

3. **Instant Fuel Economy (`mpg`) Needle (320i `[HW_ID_REDACTED]`):**
   - Your `320i` cluster photo (`9d8a744f...jpg`) confirms the right sub-dial is **`mpg`**, not oil temperature.
   - It requires **all three**: `0x1D0` (cumulative fuel injected `µl` in bytes 4–5 + engine run state `0x20` in byte 2), `0x12F` (DME status), and `0x1A0` (vehicle speed > 0). Note: when `speed == 0`, the real car pegs `mpg` to zero/rest or `∞` depending on LCI coding; when moving, `fuelRate` drives the needle proportionally.

4. **Check-Control IDs (`0x592`) & `0x338` Confirmation:**
   - Do **NOT** use the wrong CC-IDs from `BMW_E90_Cluster_v2.ino` (`0x23/0x24/0x0A/0x35`). Use the verified BMW IDs from `E92 checkcontrol symbols.pdf` / `veikkos`:
     - `31`/`34` Check Engine, `39` Overheat Red, `42` ABS+DSC+Brake, `50` Tire Pressure, `73` EPS Steering, `212` Oil Red, `213` Battery Red, `215`/`36`/`673` DSC, `275` Low Fuel, `281` Service (`!` on lift — suppressed every 500 ms), `299` SOS, `308` Red Brake, `715`/`716` Door Open.
   - Active CC messages must be refreshed every ~1 s or KOMBI clears them; clearing `0x592` (`0x30`) suppresses startup warnings (`281`, `73`, `299`, etc.). Our firmware also decodes `0x338` RX confirmations from the cluster.

5. **Lights (`0x21A`) & Dimmer (`0x202`):**
   - Verified against real logs (`extra1`: `04 00 F7`; `e90_m3`: `85 12 F7`):
     - `0x01`: Low beam / DRL / sidelight active
     - `0x02`: High beam (blue telltale)
     - `0x04`: Parking lights & **cluster backlight**
     - `0x20`: Front fog (green telltale)
     - `0x40`: Rear fog (amber telltale)
     - `0x80`: Brake light status
   - Sending `0x202` (`{brightness, 0xFF}`) controls orange backlight intensity (`0x00..0xFD`; `0xFE` = off/max auto).

6. **Cruise Control Warning Suppression (`0x193` vs `0x200`):**
   - Sending `0x193` suppresses CC-ID `26` on newer LCI/2009+ clusters (`SW 89.45.80`), using `byte[2] = 0xF5` for MPH (RHD UK) or `0xF4` for km/h. `0x200` is also toggleable via `#define CRUISE_USE_0X200` or CLI (`cruisealt 1`) if `SW 89.45.80` expects `0x200` instead of `0x193`.

7. **Manual Gearbox (`SW 89.45.80`) & KWP2000 Diagnostics (`0x6F1` / `0x612`):**
   - A manual-coded 320i cluster normally ignores `0x1D2` (`P/R/N/D`) unless coded for automatic/SSG (`M1..M6` via `byte[4]=0xF2` can be tested via CLI `gear` command). `0x2F3` supports the manual shift-up arrow if coded.
   - KWP2000 (`0x6F1` → `0x612` from `open-can-controller`) works across E90 KOMBI variants for **direct stepper sweep** (`0x30 0x20..0x24`) and **clearing stored fault/shadow memory** (`0x14` / `0x31 0x06`) — included as non-blocking CLI commands (`kwpsweep`, `dtcclear`)!

8. **Turn Signals (`0x1F6`):**
   - Alternating `0xF2` (flash trigger / relay tick) and `0xF1` (hold) on a 500–600 ms timer (`0x91` Left, `0xA1` Right, `0xB1` Hazard, `0x80 0xF0` Off) produces crisp, audible relay clicking on the KOMBI buzzer/relay.

9. **RX Sniffing & Error Diagnostics (`INT = D8` polling & `'121'` Removal):**
   - With KS0411 `'121'` (120 Ω) removed (`TEC=0, REC=0`), the firmware polls `CAN.checkReceive()` in `loop()`, decodes `0x1B4` (speed/HB), `0x2CA` (outside temp), `0x2C0` (light sensor), `0x2F8` (cluster time), `0x330` (fuel/range), `0x338` (CC ACK + multi-frame ASCII), `0x1D6` (MFL buttons), `0x660` (KOMBI KWP2000 response), and exposes `txmode <0|1|2>`, `err`, and `sniff`.

10. **Tier 2 Hardware Inputs & Extended KWP2000 (`0x22` / `0x21 0x07` / `0x21 0x22`):**
   - **Pin 16 ↔ GND Analog Ladder:** `1 kΩ` (BC/Enter → `0x21 07 = 0x80`, dismisses active CC warning via `0x338` `state=0x01`), `2 kΩ` (Up → `0x10`), `3 kΩ` (Down → `0x20`). `CHECK` menu emits `0x338` `state=0x04` across `CC 97/207/73`; `SERVICE-INFO`/`OIL`/`TIME`/`DATE` emit `0x5E0 = 01 03 81` bursts and off-schedule `0x2F8` clock/date updates.
   - **Pins 4 ↔ 5 NTC Sweep (`B50K`):** Verified `-20.0 °C` (`0x28`) to `+50.0 °C` (`0xB4`) on `0x2CA`/`0x366`, asymmetric heat-soak filter in `0x21 0x22`, `0x21 0x25 = 0xFF` OPEN flag, and `≤ +3.0 °C` `CC-ID 79` + `8.0 s` `0x336` popup + `3.0 s` `0x205` (`F1 FF`) chime + `0x338` dynamic ASCII text.
   - **KWP2000 `SID 0x22` (`0x6F1 → 0x660`):** `20` readable DIDs (`0x1000–0x100A` CBS, `0x2500–0x2506` AIF `0631I40F130A`, `0x3000–0x3050` coding/lookup tables); `0x23` & `0x31` confirmed supported.
