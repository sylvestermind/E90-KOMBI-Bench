#pragma once

// ============================================================================
// BMW E90/E91 (2010 320i, SW 89.45.80) + Keyestudio KS0411 (MCP2515) Config
// ============================================================================
//
// HARDWARE SAFETY CHECKLIST (READ BEFORE POWERING ON):
//   1. Supply: Regulated +12 V DC bench supply fused at 2-3 A -> X11175 Pin 9.
//   2. Common Ground: Tie 12 V supply (-), X11175 Pin 18, Arduino GND, and
//      KS0411 GND together. Keep +12 V strictly isolated from Arduino pins.
//   3. Power OFF before wiring pins or measuring bus resistance (Ohms).
//   4. Termination: Many CAN shields include a '121' (120 Ohm) SMD resistor.
//      Cluster internal resistance is ~300 kOhm (no internal 120 Ohm).
//      Do NOT add another termination resistor below 60 Ohm total bus load.
// ============================================================================

// --- Keyestudio KS0411 Shield Pinout (Arduino Uno R3) ---
#define CAN_CS_PIN           10   // MCP2515 SPI Chip Select (D10)
#define CAN_INT_PIN           8   // MCP2515 INT pin on KS0411 (D8, polled in loop)
#define SD_CS_PIN             9   // MicroSD CS pin (D9) - MUST stay OUTPUT+HIGH

// --- MCP2515 Crystal Frequency (CRITICAL - VERIFY ON OSCILLOSCOPE!) ---
// Most Keyestudio KS0411 boards use an 8 MHz crystal (MCP_8MHZ), though some
// batches ship with 16 MHz (MCP_16MHZ).
// Verify on oscilloscope at 100 kbps:
//   - 10.0 us minimum bit width -> CORRECT (100 kbps)
//   - 20.0 us bit width         -> Wrong MCP_16MHZ on an 8 MHz crystal (50 kbps)
//   -  5.0 us bit width         -> Wrong MCP_8MHZ on a 16 MHz crystal (200 kbps)
#define MCP_CLOCK            MCP_16MHZ   // Verified 16 MHz crystal on KS0411 shield

// --- Operating Modes ---
// Mode 1: MODE_BENCH_SWEEP - Optional standalone sweep (only via CLI "mode 1")
// Mode 2: MODE_SERIAL_CLI  - Default idle/Serial CLI (wake-up 0x130 only, all outputs 0)
#define MODE_BENCH_SWEEP     1
#define MODE_SERIAL_CLI      2

// Default startup mode: Idle wake-up call ONLY (no autorun sweep until commanded)
#define DEFAULT_MODE         MODE_SERIAL_CLI

// --- Serial Configuration ---
#define SERIAL_BAUD          115200

// --- BMW E90 Cluster Calibration & Behavior ---
// Speedometer padding compensation:
//   0  = factory calibration (odometer exact, needle reads ~6% high)
//   44 = tuned 1:1 on 2010 RHD E90 320i SW 89.45.80 (verified against 0x1B4)
#define SPEED_CALIBRATION    44

// Fuel gauge slew rate:
// E90 KOMBI filters abrupt jumps unless fast bench mode is active; set 1 for fast
// 0x349 K-CAN bench slider tracking without hammering KWP2000 0x6F1.
#define FAST_FUEL_BENCH_MODE 1

// Cruise control CAN ID:
//   0 = 0x193 (some LCI clusters)
//   1 = 0x200 (verified on 2010 320i SW 89.45.80 -> clears CC-ID 26!)
#define CRUISE_USE_0X200     1

// Cruise control unit flag in 0x193 byte[2]:
//   1 = 0xF5 (MPH - matches UK/RHD 320i dial)
//   0 = 0xF4 (km/h)
#define CRUISE_UNIT_MPH      1

// Number of forward gears for M1..M8 / shift indicator (320i manual = 6)
#define MAX_GEARS            6

// Optional automatic gearbox (0x1D2) & shift-up arrow (0x2F3) frames.
// Set 0 for manual petrol E90 clusters where 0x1D2 is coding-gated, or 1 for auto/coded clusters.
#define ENABLE_GEARBOX_TX    0

// SimHub / game bridge failsafe timeout (ms): if no telemetry packet arrives while
// SimHub streaming is active, safely return cluster to idle wake-only (ign=0).
#define SIMHUB_TIMEOUT_MS    8000UL

// One-Shot TX fallback:
// E90 KOMBI uses a fault-tolerant K-CAN transceiver (TJA1054) whose weak ACK
// driver can fail to register on MCP2551 when a 120 Ohm ('121') termination
// resistor is populated. Without One-Shot TX, MCP2515 retries 0x130 forever and
// blocks RPM/Speed/Fuel frames. Auto-enabling One-Shot when un-ACKed lets all
// gauges work even with the '121' resistor installed! (Remove '121' for RX/ACK.)
#define AUTO_ONESHOT_ON_NO_ACK 1

// Default CAN RX sniffer verbosity on boot (0=off, 1=decoded changes, 2=all raw)
#define DEFAULT_SNIFF_LEVEL  1
