# BMW E90/E91 KOMBI + Arduino Uno + Keyestudio KS0411 — Wiring & Test Guide

## 1. Electrical Safety Checklist (Mandatory Before Power-On)

1. **Power OFF before wiring:** Disconnect USB from the Arduino Uno and turn OFF the 12 V bench supply before inserting or moving pins on `X11175` or measuring resistance (`Ω`).
2. **Regulated 12 V Supply Only:** Use a regulated **12.0 V DC** bench supply fused at **2–3 A** (verify voltage with a multimeter under no load; never exceed 13.5 V).
3. **Strict 12 V Isolation:** **NEVER** route +12 V to any Arduino or KS0411 pin, and never power the cluster through Arduino `VIN`/USB.
4. **Common Ground (Star GND):** Tie **12 V PSU Negative (`-`)**, **Cluster `X11175` Pin `18`**, and **KS0411 / Arduino `GND`** firmly together. Without a common ground, CAN signaling will fail.
5. **Termination Floor (≥ 60 Ω):** Many KS0411 shields ship with the **`121` (`120 Ω`)** SMD termination resistor near the 4-pin CAN header. Since the E90 KOMBI has no internal 120 Ω resistor (`~300 kΩ` across Pins `6 ↔ 7`), **do NOT add an external resistor** across `CAN-H` and `CAN-L` (and desoldering `121` enables full bidirectional `TEC=0 / REC=0` RX).

---

## 2. Complete Wiring Diagram & Pinout Table

### ASCII Interconnection Diagram

```text
  +----------------------+          +----------------------------------+
  |   12V Regulated PSU  |          |   BMW E90 KOMBI Rear (X11175)    |
  |   (2-3 A Fuse)       |          |   18-Pin Connector (Back View)   |
  |                      |          |                                  |
  |   +12 V (Red) -------+--------->| Pin 9  : +12 V (Terminal 30)     |
  |                      |          | Pin 6  : K-CAN H  <---+          |
  |   GND (Black) -------+----+---->| Pin 18 : GND          |          |
  +----------------------+    |     | Pin 7  : K-CAN L  <---+----+     |
                              |     |                       |    |     |
                              |     | (Optional)            |    |     |
                              |     | Pin 4 <-> Pin 5:      |    |     |
                              |     |   6.2k - 10k Ohm      |    |     |
                              |     |   (clears -40C chime) |    |     |
                              |     +-----------------------+----+-----+
                              |                             |    |
                              |     +-----------------------+----+-----+
                              |     | Keyestudio KS0411 (Stacked on   |
                              |     | Arduino Uno R3)                  |
                              |     |                                  |
                              |     | 4-Pin Header:                    |
                              +---->|   GND                            |
                                    |   CAN-H -------------------------+
                                    |   CAN-L -------------------------+
                                    |   5V  (NC - powered by Uno 5V)   |
                                    |                                  |
                                    | Shield <-> Uno Pins:             |
                                    |   D10 = MCP2515 CS               |
                                    |   D9  = MicroSD CS (forced HIGH) |
                                    |   D8  = MCP2515 INT (polled)     |
                                    |   D11 = MOSI, D12 = MISO, D13=SCK|
                                    |   [121] SMD 120 Ohm INSTALLED    |
                                    +----------------------------------+
                                                   | USB
                                                   v
                                            PC (115200 baud)
```

### Pin-to-Pin Mapping Table

| From | Pin | To | Pin | Signal / Notes |
|---|---|---|---|---|
| **12 V PSU** | `+12 V` (fused 2–3 A) | **KOMBI `X11175`** | **Pin `9`** | Terminal 30 constant +12 V |
| **12 V PSU** | `GND (-)` | **KOMBI `X11175`** | **Pin `18`** | Main power ground |
| **12 V PSU / Pin 18** | `GND` | **KS0411 4-pin header** | **`GND`** | Common CAN reference ground |
| **KS0411 4-pin header** | **`CAN-H`** | **KOMBI `X11175`** | **Pin `6`** | K-CAN High (twist with `CAN-L`) |
| **KS0411 4-pin header** | **`CAN-L`** | **KOMBI `X11175`** | **Pin `7`** | K-CAN Low (twist with `CAN-H`) |
| **KOMBI `X11175`** | **Pin `4`** | **KOMBI `X11175`** | **Pin `5`** | *Optional:* `6.2 kΩ`–`10 kΩ` resistor (shows `~10–18 °C`, clears `-40 °C` freeze chime) |
| **Arduino Uno** | `D10` | **KS0411** | `D10` | MCP2515 SPI Chip Select (`CAN_CS_PIN`) |
| **Arduino Uno** | `D9` | **KS0411** | `D9` | MicroSD CS (held `OUTPUT HIGH` in `setup()`) |
| **Arduino Uno** | `D8` | **KS0411** | `D8` | MCP2515 `INT` (polled in `loop()`, NOT `D2`) |
| **Arduino Uno** | `D11 / D12 / D13` | **KS0411** | `D11 / D12 / D13` | Hardware SPI (`MOSI / MISO / SCK`) |

> **Tip (`X11175` Orientation):** Look closely at the molded pin numbers inside the `X11175` shroud. Looking into the rear socket with the latch tab on the left: the left column is Pins `1` (top) through `9` (bottom), and the right column is Pins `10` (top) through `18` (bottom).

---

## 3. Pre-Power Resistance & Powered Voltage Baseline

With **all power OFF**, verify across `X11175`:
- `CAN-H (Pin 6) ↔ CAN-L (Pin 7)` **disconnected from KS0411**: `~300 kΩ`
- `CAN-H (Pin 6) ↔ CAN-L (Pin 7)` **connected to KS0411 (with `121` installed)**: **`~120 Ω`**
- `Pin 9 (+12 V) ↔ Pin 18 (GND)`: No dead short.

With **12 V ON** (before CAN wake-up vs awake):
- **Sleep mode:** `CAN-L` pulls up toward `~10.6 V` (K-CAN fault-tolerant sleep behavior).
- **Awake / Active `0x130`:** `CAN-H ≈ 1.47 V`, `CAN-L ≈ 3.7 V` (DC average to Pin 18 GND).

---

## 4. Crystal Verification on Siglent SDS1202X-E (`MCP_8MHZ` vs `MCP_16MHZ`)

The firmware defaults to `#define MCP_CLOCK MCP_8MHZ` in `E90_Cluster_KS0411_MCP2515/config.h` (the most common KS0411 crystal). Before blaming cluster wiring, verify the actual bit period on your **Siglent SDS1202X-E**:

1. Connect Probe CH1 to `CAN-H` (Pin 6), ground clip to `GND` (Pin 18).
2. Configure scope: `1.0 V/div` (or `2.0 V/div`), `10.0 µs/div` timebase, falling/rising edge trigger around `2.5 V`.
3. Power Arduino via USB (with `MODE_BENCH_SWEEP` or `MODE_SERIAL_CLI` running — `0x130` transmits every `100 ms`).
4. Measure the **shortest single-bit pulse width** (`T_bit`):
   - **`10.0 µs`** → **`100 kbps` CORRECT!** Keep `#define MCP_CLOCK MCP_8MHZ` (or whatever is active).
   - **`20.0 µs`** → `50 kbps` (half speed): your board has an **8 MHz** crystal while code used `MCP_16MHZ`. Set `#define MCP_CLOCK MCP_8MHZ`.
   - **`5.0 µs`** → `200 kbps` (double speed): your board has a **16 MHz** crystal while code used `MCP_8MHZ`. Change `#define MCP_CLOCK MCP_16MHZ` in `config.h` and re-upload.

---

## 5. Required Library & Flashing Steps

- **Required Library:** `mcp_can` by **Cory J. Fowler** (verified with **`v1.5.1`**; do NOT use the legacy Keyestudio `Canbus.h` library).
- **Board:** Arduino Uno (`arduino:avr:uno`).
- **Sketch:** `Projects\BMW E90 Cluster\E90_Cluster_KS0411_MCP2515\E90_Cluster_KS0411_MCP2515.ino`

After flashing:
1. Open Serial Monitor at **`115200` baud**, line ending **`Newline`** (`\n`).
2. Confirm startup prints:
   - `[CAN] MCP2515 initialized at 100 kbps (NORMAL mode)`
   - `[CAN] Loopback PASS (SPI + MCP2515 OK)`
3. By default (`DEFAULT_MODE = MODE_BENCH_SWEEP`), once +12 V is applied to Pin 9, the cluster wakes up and smoothly sweeps RPM, Speed, Fuel, MPG, and cycles Turn Signals / High Beam / Handbrake.

---

## 6. First-Power-On Interactive CLI Commands (`115200` baud, Newline)

Sending any gauge command switches from `MODE_BENCH_SWEEP` to `MODE_SERIAL_CLI`:

```text
status                  -> Print current state + MCP2515 EFLG / TEC / REC counters
err                     -> Print MCP2515 error flags, TEC, REC
loopback                -> Run internal MCP2515 SPI + TX/RX loopback test

ign 3                   -> Engine running keepalive (0=off, 1=acc, 2=on, 3=run)
rpm 3500                -> Set tachometer to 3500 RPM
speed 120               -> Set speedometer to 120 km/h (~75 mph on UK dial)
fuel 75                 -> Set fuel gauge to 75%
temp 90                 -> Set coolant temp to 90 C (hidden OBC menu #07)
fuelrate 1200           -> Drive instant MPG needle (requires speed > 0)

left 1 / right 1 / hazard 1 / ind off
low 1 / high 1 / fog 1 / rfog 1 / brake 1
backlight 200           -> Set orange dimmer brightness (0..253)
time 14 35 00           -> Set clock to 14:35:00
date 17 12 2026         -> Set date

warns                   -> List named Check-Control warnings
w checkeng 1            -> Turn Check Engine icon ON (0 = OFF)
cc 281 0                -> Clear Service warning (CC-ID 281)
alloff                  -> Clear all active warnings

sniff 1                 -> Decode KOMBI RX frames (0x1B4 speed/HB, 0x2CA temp, 0x338 CC-ACK)
sniff 2                 -> Dump all raw RX CAN frames
txmode <0|1|2>          -> 0=silent listen, 1=0x130 wakeup only, 2=full TX frames
tx 130 45 42 69 8F E2   -> Transmit raw hex CAN frame
fuzz 1D0 4 00 FF 150    -> Sweep byte[4] of 0x1D0 from 0x00..0xFF every 150 ms (fuzz 0 stops)
ccscan 1 100 2000       -> Step through Check-Control IDs 1..100 every 2s (ccscan 0 stops)
kwpsweep                -> Trigger KWP2000 (0x6F1) factory stepper needle sweep
dtcclear                -> Clear cluster fault & shadow DTC memory (0x6F1)
```

---

## 7. Quick Studio Launcher

1. **Close** Arduino IDE / Serial Monitor so your USB serial port is free.
2. Run `python install.py` once from the repository root to install all Python libraries (`PySide6`, `PyOpenGL`, `pyserial`, `numpy`, `Pillow`, `opencv-python`, `python-can`, `cantools`, `reportlab`, `matplotlib`).
3. Double-click **`BMW_E90_KOMBI_Launcher.exe`** (in the repository root) and click **CONNECT**.
4. Arduino boots silently (`mode 2`, `txmode 1` wake-up `0x130` only, all outputs `0`); Studio automatically activates active TX (`txmode 2`, `ign 2`) on connect and returns to idle (`txmode 1`, `ign 0`) on exit.

---

## 8. Troubleshooting Table

| Symptom | Likely Cause | Fix |
|---|---|---|
| `[ERR] MCP2515 init failed!` | Wrong CS pin, SD slot SPI conflict, or shield not seated | Verify `SD_CS_PIN` (`D9`) is `HIGH`, shield is seated on `D10..D13`, and run `loopback`. |
| `Loopback PASS`, cluster stays asleep (`CAN-L` stays `~10.6 V`), `TEC` climbs to `128`/`248` | Wrong `MCP_CLOCK` (`8 MHz` vs `16 MHz`), `CAN-H`/`CAN-L` swapped, or missing common GND | Check `10.0 µs` bit width on Siglent scope; swap `MCP_8MHZ` ↔ `MCP_16MHZ`; verify Pin 6 = `CAN-H`, Pin 7 = `CAN-L`, Pin 18 = `GND`. |
| Cluster wakes up, `0x1B4`/`0x2CA` seen in `sniff 1`, but warning chime / `-40 °C` snowflake | Missing outside air temp sensor on Pins `4–5` | Connect a `6.2 kΩ`–`10 kΩ` resistor across `X11175` Pins `4` and `5`; verify `[KOMBI 0x2CA]` reads `+10..+18 °C`. |
| Speedometer reads ~6% low or high vs game | Factory BMW speed padding (`60`) | Adjust `#define SPEED_CALIBRATION` in `config.h` (`0` = factory behavior, `60` = GPS-accurate). |
| Fuel needle ignores `fuel <pct>` jump | Slew-rate limiter enabled | Keep `#define FAST_FUEL_BENCH_MODE 1` for bench CLI, or wait ~30 s when set to `0`. |
| Cruise control error icon (`CC-ID 26`) stays on | `SW 89.45.80` expects `0x200` instead of `0x193` (or vice versa) | Type `cruisealt 1` in CLI (or set `#define CRUISE_USE_0X200 1` in `config.h`). |
| `RX_OVR` or dropped RX frames | `sniff 2` flooding 115200 Serial | Use `sniff 1` (decoded changes only) during normal operation. |

---

## 9. Tier 2 Verified Analog Inputs (`X11175` Pin 16 & Pins 4–5)
- **Pin 16 ↔ GND (BC / Menu Stalk Ladder):** `1 kΩ` = BC/Enter (OBC pages + dismisses warning → `0x338` `state=0x01`), `2 kΩ` = Forward/Up (`CHECK → OIL → TIME → DATE → SERVICE-INFO`), `3 kΩ` = Backward/Down. Readable live via KWP2000 `0x21 0x07` (`0x80=1k`, `0x10=2k`, `0x20=3k`).
- **Pins 4 ↔ 5 (`B50K` Potentiometer / NTC):** Full verified span `-20.0 °C` (`0x28`) to `+50.0 °C` (`0xB4`) on `0x2CA`/`0x366` (`0x2CA=FF FF` OPEN below `-20 °C`). Crossing `≤ +3.0 °C` triggers `CC-ID 79`, `8.0 s` `0x336` popup, `3.0 s` `0x205` (`F1 FF`) chime, and `0x338` multi-frame ISO-8859-1 ASCII strings (`'+3.0°C'`, `'-10.0°C'`). KWP2000 `0x21 0x22` exposes `[raw, filtered]` thermal damping.
