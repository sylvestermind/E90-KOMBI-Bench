/*
 * ============================================================================
 * BMW E90/E91 Instrument Cluster (KOMBI) Controller
 * Target MCU:    Arduino Uno R3 (ATmega328P, 5 V, 2 KB SRAM)
 * CAN Shield:    Keyestudio KS0411 (MCP2515 + MCP2551 + MicroSD)
 * Target Car:    2010 BMW E90/E91 320i RHD Manual Petrol (SW 89.45.80)
 *
 * SHIELD PINOUT (KS0411):
 *   - D10 -> MCP2515 SPI CS
 *   - D9  -> MicroSD SPI CS (forced HIGH in setup() to prevent SPI contention)
 *   - D8  -> MCP2515 INT (polled in loop(); D2 interrupt NOT used)
 *   - D11 -> MOSI, D12 -> MISO, D13 -> SCK
 *
 * REQUIRED LIBRARY:
 *   - "mcp_can" by Cory J. Fowler (v1.5.1 via Arduino Library Manager)
 *
 * SAFETY:
 *   - Power KOMBI X11175 Pin 9 (+12 V) & Pin 18 (GND) from a 2-3 A fused
 *     regulated 12 V DC bench supply. Tie PSU GND, Pin 18, and Arduino GND.
 *   - NEVER connect 12 V to any Arduino/KS0411 pin.
 *   - Check MCP_CLOCK (MCP_8MHZ vs MCP_16MHZ) in config.h (10.0 us bit width).
 * ============================================================================
 */

#include <SPI.h>
#include <mcp_can.h>
#include "config.h"
#include "bmw_e90_can.h"

// Fixed-size serial line buffers (static, zero stack/heap fragmentation on 2 KB SRAM)
#define RX_BUF_LEN 96
static char    rxBuf[RX_BUF_LEN];
static char    cliLine[RX_BUF_LEN];
static uint8_t rxPos = 0;

// ============================================================================
// Serial CLI Command Dispatch
// ============================================================================

static void applyGearStr(const char* g) {
  if (!g || !g[0]) return;
  char gbuf[4] = {0};
  if (g[0] == 'P' || g[0] == 'p') { g_state.gear = 'P'; g_state.gearNum = 0; }
  else if (g[0] == 'R' || g[0] == 'r') { g_state.gear = 'R'; g_state.gearNum = 0; }
  else if (g[0] == 'N' || g[0] == 'n' || g[0] == '0') { g_state.gear = 'N'; g_state.gearNum = 0; }
  else if (g[0] == 'D' || g[0] == 'd') {
    g_state.gear = 'D';
    g_state.gearNum = (g[1] >= '1' && g[1] <= '8') ? (uint8_t)(g[1] - '0') : 0;
  } else if ((g[0] == 'M' || g[0] == 'm' || g[0] == 'S' || g[0] == 's') && g[1] >= '1' && g[1] <= '8') {
    g_state.gear = 'D';
    g_state.gearNum = (uint8_t)(g[1] - '0');
  } else {
    gbuf[0] = g[0]; gbuf[1] = g[1];
    int n = atoi(gbuf);
    if (n >= 1 && n <= 8) {
      g_state.gear = 'D';
      g_state.gearNum = (uint8_t)n;
    } else if (n < 0) {
      g_state.gear = 'R';
      g_state.gearNum = 0;
    }
  }
}

// Parse compact SimHub / Game Telemetry frames in static buffer (zero heap allocation):
//   $S;spdX10;rpm;fuelX10;waterC;oilC;rateUl;ign;ind;lightsMask;gear;ccOn;ccKmh;warn16;tpms4;door6;HH;MM;SS;DD;MO;YYYY;kwpFuel
//   or legacy 19-field: $spd;rpm;oil;fuelX10;gear;water;ign;engRun;ind;hb;abs;tc;consLph;YYYY;MO;DD;HH;MM;SS
static void handleSimHubPacket(char* payload) {
  char* f[24];
  uint8_t n = 0;
  char* p = payload;
  while (n < 24 && p != nullptr) {
    f[n++] = p;
    char* sep = strchr(p, ';');
    if (sep) {
      *sep = '\0';
      p = sep + 1;
    } else {
      break;
    }
  }
  if (n == 0) return;

  // Separate compact RTC time/date frame: $T;HH;MM;SS;DD;MO;YYYY
  if (strcmp(f[0], "T") == 0 && n >= 7) {
    g_state.hour   = (uint8_t)constrain(atoi(f[1]), 0, 23);
    g_state.minute = (uint8_t)constrain(atoi(f[2]), 0, 59);
    g_state.second = (uint8_t)constrain(atoi(f[3]), 0, 59);
    g_state.day    = (uint8_t)constrain(atoi(f[4]), 1, 31);
    g_state.month  = (uint8_t)constrain(atoi(f[5]), 1, 12);
    g_state.year   = (uint16_t)constrain(atoi(f[6]), 2000, 2099);
    return;
  }

  // Extended v2/v2.1 format starts with "S":
  //   v2.1 compact (<55 B, fits AVR 64 B RX FIFO): $S;spdX10;rpm;fuelX10;wt;ot;rate;ign;ind;lHex;gear;ccOn;ccSpd;wHex;tHex;dHex;kwp;hb
  //   v2 full (23 fields):                         $S;...;lDec;gear;ccOn;ccSpd;w;tpms;door;HH;MM;SS;DD;MO;YYYY;kwp
  if (strcmp(f[0], "S") == 0) {
    if (n < 12) return;
    int maskBase = (n >= 22) ? 10 : 16;
    g_state.fuelRawOverride = false;
    g_state.speedKmhX10 = (uint16_t)constrain(atoi(f[1]), 0, 3200);
    g_state.rpm         = (uint16_t)constrain(atoi(f[2]), 0, 8000);
    g_state.fuelTargetX10 = (uint16_t)constrain(atoi(f[3]), 0, 1000);
    g_state.waterTempC  = (int16_t)constrain(atoi(f[4]), -40, 150);
    g_state.oilTempC    = (int16_t)constrain(atoi(f[5]), -40, 160);
    g_state.fuelRateUlSec = (uint16_t)constrain(atol(f[6]), 0L, 30000L);
    g_state.ignition    = (IgnitionMode)constrain(atoi(f[7]), 0, 3);
    g_state.indicators  = (IndicatorState)constrain(atoi(f[8]), 0, 3);

    uint8_t lm = (uint8_t)strtoul(f[9], nullptr, maskBase);
    g_state.lowBeam     = (lm & 0x01) != 0;
    g_state.highBeam    = (lm & 0x02) != 0;
    g_state.frontFog    = (lm & 0x04) != 0;
    g_state.rearFog     = (lm & 0x08) != 0;
    g_state.backlightOn = (lm & 0x10) != 0;
    g_state.brakeLight  = (lm & 0x20) != 0;
    g_state.handbrake   = (lm & 0x40) != 0;
    g_state.shiftArrow  = (lm & 0x80) != 0;

    applyGearStr(f[10]);
    g_state.cruiseActive = (atoi(f[11]) != 0);
    if (n > 12) g_state.cruiseSpeed = (uint8_t)constrain(atoi(f[12]), 0, 250);

    uint16_t wMask = (n > 13) ? (uint16_t)strtoul(f[13], nullptr, maskBase) : 0;
    uint8_t  tMask = (n > 14) ? (uint8_t)strtoul(f[14], nullptr, maskBase) : 0;
    uint8_t  dMask = (n > 15) ? (uint8_t)strtoul(f[15], nullptr, maskBase) : 0;

    bool kwpFuel = true;
    if (n >= 22) {
      g_state.hour   = (uint8_t)constrain(atoi(f[16]), 0, 23);
      g_state.minute = (uint8_t)constrain(atoi(f[17]), 0, 59);
      g_state.second = (uint8_t)constrain(atoi(f[18]), 0, 59);
      g_state.day    = (uint8_t)constrain(atoi(f[19]), 1, 31);
      g_state.month  = (uint8_t)constrain(atoi(f[20]), 1, 12);
      g_state.year   = (uint16_t)constrain(atoi(f[21]), 2000, 2099);
      kwpFuel = (n > 22) ? (atoi(f[22]) != 0) : true;
    } else if (n > 16) {
      kwpFuel = (atoi(f[16]) != 0);
    }
    simHubTouch(kwpFuel);
    simHubApplyWarnings(wMask, tMask, dMask);
    return;
  }

  // Legacy 19-field fallback: $spd;rpm;oil;fuelX10;gear;water;ign;engRun;ind;hb;abs;tc;consLph;YYYY;MO;DD;HH;MM;SS
  g_state.fuelRawOverride = false;
  if (n > 0) g_state.speedKmhX10 = (uint16_t)constrain(atoi(f[0]), 0, 300) * 10U;
  if (n > 1) g_state.rpm          = (uint16_t)constrain(atoi(f[1]), 0, 8000);
  if (n > 2) g_state.oilTempC     = (int16_t)constrain(atoi(f[2]), -40, 160);
  if (n > 3) g_state.fuelTargetX10 = (uint16_t)constrain(atoi(f[3]), 0, 1000);
  if (n > 4) applyGearStr(f[4]);
  if (n > 5) g_state.waterTempC   = (int16_t)constrain(atoi(f[5]), -40, 150);
  if (n > 6) {
    uint8_t ig = (uint8_t)constrain(atoi(f[6]), 0, 3);
    g_state.ignition    = (IgnitionMode)ig;
    g_state.lowBeam     = (ig >= 2);
    g_state.backlightOn = (ig >= 2);
  }
  if (n > 8)  g_state.indicators   = (IndicatorState)constrain(atoi(f[8]), 0, 3);
  if (n > 9)  g_state.handbrake    = (atoi(f[9]) != 0);
  uint16_t wMask = 0;
  if (n > 10 && atoi(f[10]) != 0) wMask |= (1U << 0); // ABS
  if (n > 11 && atoi(f[11]) != 0) wMask |= (1U << 1); // DSC/TC
  if (n > 12) g_state.fuelRateUlSec = (uint16_t)constrain(atol(f[12]) * 28L, 0L, 30000L);
  if (n > 18) {
    g_state.year   = (uint16_t)constrain(atoi(f[13]), 2000, 2099);
    g_state.month  = (uint8_t)constrain(atoi(f[14]), 1, 12);
    g_state.day    = (uint8_t)constrain(atoi(f[15]), 1, 31);
    g_state.hour   = (uint8_t)constrain(atoi(f[16]), 0, 23);
    g_state.minute = (uint8_t)constrain(atoi(f[17]), 0, 59);
    g_state.second = (uint8_t)constrain(atoi(f[18]), 0, 59);
  }
  simHubTouch(true);
  simHubApplyWarnings(wMask, 0, 0);
}

// ============================================================================
// Interactive Serial CLI
// ============================================================================

static void printHelp() {
  Serial.println(F("\n=== BMW E90 KOMBI CLI (115200 baud, Newline) ==="));
  Serial.println(F("  mode <1|2|sweep|cli>  status  err  loopback"));
  Serial.println(F("  ign <0=off|1=acc|2=on|3=run>   rpm <0..8000>   speed <kmh>"));
  Serial.println(F("  fuel <0..100>   fuelraw <L> <R>   temp <C>   oil <C>"));
  Serial.println(F("  fuelrate <uL/s>   gear <P|R|N|D|1..8>   shift <0|1>"));
  Serial.println(F("  left <0|1>  right <0|1>  hazard <0|1>  ind <off|left|right|hazard>"));
  Serial.println(F("  low <0|1>   high <0|1>   fog <0|1>     rfog <0|1>   bl <0|1>   hb <0|1>"));
  Serial.println(F("  backlight <0..253|-1>   cruise <0|1> [spd]   cruisealt <0|1>"));
  Serial.println(F("  time <HH> <MM> [SS]     date <DD> <MM> <YYYY>"));
  Serial.println(F("  cc <id> <0|1>   w <name> <0|1>   warns   alloff   suppress <0|1>"));
  Serial.println(F("  ccscan <from> <to> [ms] | ccscan 0"));
  Serial.println(F("  tx <hexID> <b0> [b1..b7]"));
  Serial.println(F("  fuzz <hexID> <byteIdx> <startHex> <endHex> [ms] | fuzz 0"));
  Serial.println(F("  sniff <0|1|2>   txmode <0=off|1=wake|2=all>   oneshot <0|1>"));
  Serial.println(F("  kwpsweep   dtcclear"));
}

static void printStatus() {
  Serial.print(F("[STATUS] mode=")); Serial.print((uint8_t)g_state.mode);
  Serial.print(F(" ign="));         Serial.print((uint8_t)g_state.ignition);
  Serial.print(F(" rpm="));         Serial.print(g_state.rpm);
  Serial.print(F(" kmh="));         Serial.print(g_state.speedKmhX10 / 10);
  Serial.print(F(" fuel="));        Serial.print(g_state.fuelCurX10 / 10);
  Serial.print(F("% temp="));       Serial.print(g_state.waterTempC);
  Serial.print(F("C gear="));       Serial.print(g_state.gear);
  if (g_state.gearNum) Serial.print(g_state.gearNum);
  Serial.print(F(" ind="));         Serial.print((uint8_t)g_state.indicators);
  Serial.print(F(" hb="));          Serial.print(g_state.handbrake);
  Serial.print(F(" low="));         Serial.print(g_state.lowBeam);
  Serial.print(F(" high="));        Serial.print(g_state.highBeam);
  Serial.print(F(" sniff="));       Serial.println((uint8_t)g_state.sniff);
  canPrintErrors();
}

static void handleCliLine(char* line) {
  // Trim trailing whitespace
  size_t len = strlen(line);
  while (len > 0 && (line[len - 1] == ' ' || line[len - 1] == '\t')) {
    line[--len] = '\0';
  }
  if (len == 0) return;

  // Fast-path high-rate SimHub / game bridge streaming frames ($S;... or $legacy...)
  // If a dropped newline on USB-CDC merged two $S; frames, jump to the freshest '$'
  if (line[0] == '$') {
    char* lastDollar = strrchr(line, '$');
    if (lastDollar && lastDollar[1] != '\0') line = lastDollar;
    handleSimHubPacket(line + 1);
    return;
  }

  char* cmd = strtok(line, " ");
  if (!cmd) return;
  char* a1 = strtok(nullptr, " ");
  char* a2 = strtok(nullptr, " ");
  char* a3 = strtok(nullptr, " ");

  if (strcmp(cmd, "help") == 0 || strcmp(cmd, "?") == 0) { printHelp(); return; }
  if (strcmp(cmd, "status") == 0)   { printStatus(); return; }
  if (strcmp(cmd, "err") == 0)      { canPrintErrors(); return; }
  if (strcmp(cmd, "ping") == 0)     { Serial.println(F("PONG")); return; }
  if (strcmp(cmd, "loopback") == 0) { canRunLoopbackTest(); return; }
  if (strcmp(cmd, "warns") == 0)    { printWarnNames(); return; }
  if (strcmp(cmd, "alloff") == 0)   { clearAllCheckControl(); Serial.println(F("OK")); return; }
  if (strcmp(cmd, "simstop") == 0)  { simHubResetState(); Serial.println(F("OK")); return; }
  if (strcmp(cmd, "gearboxtx") == 0 && a1) { g_state.gearboxTx = (atoi(a1) != 0); Serial.println(F("OK")); return; }
  if (strcmp(cmd, "kwpsweep") == 0) { startKwpSweep(); return; }
  if (strcmp(cmd, "dtcclear") == 0) { startDtcClear(); return; }
  if (strcmp(cmd, "cal_get") == 0)  { calPrint(); return; }
  if (strcmp(cmd, "cal_save") == 0) { calSaveEeprom(); Serial.println(F("OK [CAL SAVED EEPROM]")); return; }
  if (strcmp(cmd, "cal_reset") == 0){ calLoadDefaults(); calSaveEeprom(); calPrint(); return; }
  if (strcmp(cmd, "cal_rpm") == 0 && a1) {
    g_cal.rpmScalePermille = (uint16_t)constrain(atoi(a1), 700, 1300);
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "cal_speed") == 0 && a1) {
    g_cal.speedScalePermille = (uint16_t)constrain(atoi(a1), 700, 1300);
    if (a2) g_cal.speedPulseCal = (uint16_t)constrain(atoi(a2), 0, 200);
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "cal_mpg") == 0 && a1) {
    g_cal.mpgScalePermille = (uint16_t)constrain(atoi(a1), 500, 1500);
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "cal_fuel_kwp") == 0 && a1 && a2 && a3) {
    char* a4 = strtok(nullptr, " ");
    char* a5 = strtok(nullptr, " ");
    if (a4 && a5) {
      g_cal.fuelKwpPts[0] = (uint16_t)constrain(atoi(a1), 0, 3500);
      g_cal.fuelKwpPts[1] = (uint16_t)constrain(atoi(a2), 0, 3500);
      g_cal.fuelKwpPts[2] = (uint16_t)constrain(atoi(a3), 0, 3500);
      g_cal.fuelKwpPts[3] = (uint16_t)constrain(atoi(a4), 0, 3500);
      g_cal.fuelKwpPts[4] = (uint16_t)constrain(atoi(a5), 0, 3500);
      if (g_state.kwpFuelSync) canSyncKwpFuel(true);
    }
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "cal_fuel_can") == 0 && a1 && a2 && a3) {
    char* a4 = strtok(nullptr, " ");
    char* a5 = strtok(nullptr, " ");
    if (a4 && a5) {
      g_cal.fuelCanPts[0] = (uint16_t)constrain(atoi(a1), 0, 12000);
      g_cal.fuelCanPts[1] = (uint16_t)constrain(atoi(a2), 0, 12000);
      g_cal.fuelCanPts[2] = (uint16_t)constrain(atoi(a3), 0, 12000);
      g_cal.fuelCanPts[3] = (uint16_t)constrain(atoi(a4), 0, 12000);
      g_cal.fuelCanPts[4] = (uint16_t)constrain(atoi(a5), 0, 12000);
    }
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "cal_step") == 0 && a1 && a2) {
    uint8_t tgt = (uint8_t)strtoul(a1, nullptr, 16);
    int val = atoi(a2);
    if (val < 0) {
      if (tgt == 0x22) {
        g_state.kwpFuelSync = false;
        canReleaseKwpFuel();
      } else {
        uint8_t d[8] = { 0x60, 0x03, 0x30, tgt, 0x00, 0x00, 0x00, 0x00 };
        canSendRaw(0x6F1, 8, d);
      }
    } else {
      if (tgt == 0x22) g_state.kwpFuelSync = false;
      uint16_t raw = (uint16_t)constrain(val, 0, 8000);
      uint8_t d[8] = { 0x60, 0x05, 0x30, tgt, 0x06, (uint8_t)(raw >> 8), (uint8_t)(raw & 0xFF), 0x00 };
      canSendRaw(0x6F1, 8, d);
    }
    Serial.println(F("OK"));
    return;
  }

  if (strcmp(cmd, "mode") == 0 && a1) {
    if (strcmp(a1, "1") == 0 || strcmp(a1, "sweep") == 0)       g_state.mode = OP_BENCH_SWEEP;
    else if (strcmp(a1, "2") == 0 || strcmp(a1, "cli") == 0)    g_state.mode = OP_SERIAL_CLI;
    Serial.print(F("Mode -> ")); Serial.println((uint8_t)g_state.mode);
    return;
  }
  if (strcmp(cmd, "sniff") == 0 && a1) {
    g_state.sniff = (SniffLevel)constrain(atoi(a1), 0, 2);
    Serial.print(F("Sniff -> ")); Serial.println((uint8_t)g_state.sniff);
    return;
  }
  if (strcmp(cmd, "txmode") == 0 && a1) {
    g_state.txMode = (TxMode)constrain(atoi(a1), 0, 2);
    Serial.print(F("TxMode -> ")); Serial.println((uint8_t)g_state.txMode);
    return;
  }
  if (strcmp(cmd, "oneshot") == 0 && a1) {
    canSetOneShot(atoi(a1) != 0);
    return;
  }
  if (strcmp(cmd, "suppress") == 0 && a1) {
    g_state.suppressWarnings = (atoi(a1) != 0);
    Serial.println(F("OK"));
    return;
  }
  if (strcmp(cmd, "tx") == 0 && a1) {
    uint16_t id = (uint16_t)strtoul(a1, nullptr, 16);
    uint8_t data[8] = {0};
    uint8_t dlc = 0;
    if (a2) data[dlc++] = (uint8_t)strtoul(a2, nullptr, 16);
    if (a3) data[dlc++] = (uint8_t)strtoul(a3, nullptr, 16);
    char* tok;
    while (dlc < 8 && (tok = strtok(nullptr, " ")) != nullptr) {
      data[dlc++] = (uint8_t)strtoul(tok, nullptr, 16);
    }
    bool ok = canSendRaw(id, dlc, data);
    Serial.println(ok ? F("TX OK") : F("TX FAIL"));
    return;
  }
  if (strcmp(cmd, "fuzz") == 0 && a1) {
    if (strcmp(a1, "0") == 0 && !a2) { stopFuzz(); return; }
    if (a2 && a3) {
      char* a4 = strtok(nullptr, " ");
      char* a5 = strtok(nullptr, " ");
      uint16_t id   = (uint16_t)strtoul(a1, nullptr, 16);
      uint8_t  bIdx = (uint8_t)atoi(a2);
      uint8_t  sVal = (uint8_t)strtoul(a3, nullptr, 16);
      uint8_t  eVal = a4 ? (uint8_t)strtoul(a4, nullptr, 16) : 0xFF;
      uint16_t ms   = a5 ? (uint16_t)atoi(a5) : 150;
      startFuzz(id, bIdx, sVal, eVal, ms);
    }
    return;
  }
  if (strcmp(cmd, "ccscan") == 0 && a1) {
    if (strcmp(a1, "0") == 0 && !a2) { stopCcScan(); return; }
    uint16_t s = (uint16_t)atoi(a1);
    uint16_t e = a2 ? (uint16_t)atoi(a2) : (s + 20);
    uint16_t ms = a3 ? (uint16_t)atoi(a3) : 2500;
    startCcScan(s, e, ms);
    return;
  }

  // Any manual control command exits standalone sweep into interactive CLI mode
  if (g_state.mode == OP_BENCH_SWEEP) {
    g_state.mode = OP_SERIAL_CLI;
  }

  if      (strcmp(cmd, "ign") == 0 && a1)       {
    g_state.ignition = (IgnitionMode)constrain(atoi(a1), 0, 3);
    if (g_state.ignition < IGN_ON) canReleaseKwpFuel();
  }
  else if (strcmp(cmd, "rpm") == 0 && a1)       g_state.rpm = (uint16_t)constrain(atoi(a1), 0, 8000);
  else if (strcmp(cmd, "speed") == 0 && a1)     g_state.speedKmhX10 = (uint16_t)constrain(atoi(a1), 0, 300) * 10U;
  else if (strcmp(cmd, "fuel") == 0 && a1)      {
    g_state.fuelRawOverride = false;
    g_state.fuelTargetX10 = (uint16_t)constrain(atoi(a1), 0, 100) * 10U;
    if (g_state.kwpFuelSync) canSyncKwpFuel(true);
  }
  else if (strcmp(cmd, "fuelsnap") == 0 && a1)  {
    g_state.fuelRawOverride = false;
    g_state.fuelTargetX10 = (uint16_t)constrain(atoi(a1), 0, 100) * 10U;
    if (g_state.kwpFuelSync) canSyncKwpFuel(true);
  }
  else if (strcmp(cmd, "kwpfuel") == 0 && a1)   {
    g_state.kwpFuelSync = (atoi(a1) != 0);
    if (g_state.kwpFuelSync) canSyncKwpFuel(true); else canReleaseKwpFuel();
  }
  else if (strcmp(cmd, "fuelraw") == 0 && a1 && a2) {
    g_state.fuelRawOverride = true;
    g_state.kwpFuelSync = false;
    canReleaseKwpFuel();
    g_state.fuelRawL = atoi(a1);
    g_state.fuelRawR = atoi(a2);
  }
  else if (strcmp(cmd, "temp") == 0 && a1)      g_state.waterTempC = (int16_t)constrain(atoi(a1), -40, 150);
  else if (strcmp(cmd, "oil") == 0 && a1)       g_state.oilTempC   = (int16_t)constrain(atoi(a1), -40, 160);
  else if (strcmp(cmd, "fuelrate") == 0 && a1)  g_state.fuelRateUlSec = (uint16_t)constrain(atoi(a1), 0, 30000);
  else if (strcmp(cmd, "cons") == 0 && a1)      g_state.fuelRateUlSec = (uint16_t)constrain(atoi(a1) * 28L, 0L, 30000L);
  else if (strcmp(cmd, "gear") == 0 && a1)      applyGearStr(a1);
  else if (strcmp(cmd, "shift") == 0 && a1)     g_state.shiftArrow = (atoi(a1) != 0);
  else if (strcmp(cmd, "left") == 0 && a1)      g_state.indicators = (atoi(a1) != 0) ? IND_LEFT   : IND_OFF;
  else if (strcmp(cmd, "right") == 0 && a1)     g_state.indicators = (atoi(a1) != 0) ? IND_RIGHT  : IND_OFF;
  else if (strcmp(cmd, "hazard") == 0 && a1)    g_state.indicators = (atoi(a1) != 0) ? IND_HAZARD : IND_OFF;
  else if (strcmp(cmd, "ind") == 0 && a1) {
    if      (strcmp(a1, "left") == 0)   g_state.indicators = IND_LEFT;
    else if (strcmp(a1, "right") == 0)  g_state.indicators = IND_RIGHT;
    else if (strcmp(a1, "hazard") == 0) g_state.indicators = IND_HAZARD;
    else                                g_state.indicators = IND_OFF;
  }
  else if (strcmp(cmd, "low") == 0 && a1)       g_state.lowBeam    = (atoi(a1) != 0);
  else if (strcmp(cmd, "bl") == 0 && a1)        g_state.backlightOn = (atoi(a1) != 0);
  else if (strcmp(cmd, "high") == 0 && a1)      g_state.highBeam   = (atoi(a1) != 0);
  else if (strcmp(cmd, "fog") == 0 && a1)       g_state.frontFog   = (atoi(a1) != 0);
  else if (strcmp(cmd, "rfog") == 0 && a1)      g_state.rearFog    = (atoi(a1) != 0);
  else if ((strcmp(cmd, "brake") == 0 || strcmp(cmd, "hb") == 0) && a1) g_state.handbrake = (atoi(a1) != 0);
  else if (strcmp(cmd, "backlight") == 0 && a1) g_state.dimmerLevel = constrain(atoi(a1), -1, 253);
  else if (strcmp(cmd, "cruise") == 0 && a1)    { g_state.cruiseActive = (atoi(a1) != 0); if (a2) g_state.cruiseSpeed = (uint8_t)constrain(atoi(a2), 0, 250); }
  else if (strcmp(cmd, "cruisealt") == 0 && a1) g_state.cruiseUse0x200 = (atoi(a1) != 0);
  else if (strcmp(cmd, "time") == 0 && a1 && a2) { g_state.hour = constrain(atoi(a1), 0, 23); g_state.minute = constrain(atoi(a2), 0, 59); if (a3) g_state.second = constrain(atoi(a3), 0, 59); }
  else if (strcmp(cmd, "date") == 0 && a1 && a2 && a3) { g_state.day = constrain(atoi(a1), 1, 31); g_state.month = constrain(atoi(a2), 1, 12); g_state.year = constrain(atoi(a3), 2000, 2099); }
  else if (strcmp(cmd, "cc") == 0 && a1 && a2)  setCheckControlSlot((uint16_t)atoi(a1), atoi(a2) != 0);
  else if (strcmp(cmd, "w") == 0 && a1 && a2) {
    if (!setWarnByName(a1, atoi(a2) != 0)) { Serial.println(F("Unknown warn; type 'warns'")); return; }
  }
  else {
    Serial.println(F("Unknown command. Type 'help'"));
    return;
  }
  Serial.println(F("OK"));
}

void pollSerial() {
  static bool s_inCli = false;
  if (s_inCli) return;

  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (rxPos > 0) {
        memcpy(cliLine, rxBuf, rxPos);
        cliLine[rxPos] = '\0';
        rxPos = 0;
        s_inCli = true;
        handleCliLine(cliLine);
        s_inCli = false;
      }
    } else if (rxPos < RX_BUF_LEN - 1) {
      rxBuf[rxPos++] = c;
    } else {
      // Line overflow (e.g., missed newline): restart cleanly on fresh '$' framing
      if (c == '$') {
        rxBuf[0] = '$';
        rxPos = 1;
      }
    }
  }
}

// ============================================================================
// Arduino Entrypoints
// ============================================================================

void setup() {
  pinMode(SD_CS_PIN, OUTPUT);
  digitalWrite(SD_CS_PIN, HIGH);
  Serial.begin(SERIAL_BAUD);
  while (!Serial && millis() < 1500) {}

  calLoadEeprom();

  Serial.println(F("\n================================================"));
  Serial.println(F(" BMW E90/E91 KOMBI - Uno + KS0411 (MCP2515)"));
  Serial.println(F("================================================"));
  Serial.print(F("MCP_CLOCK: "));
  Serial.println((MCP_CLOCK == MCP_8MHZ) ? F("8 MHz (MCP_8MHZ)") : F("16 MHz (MCP_16MHZ)"));
  Serial.println(F("Bitrate:   100 kbps K-CAN (CS=D10, SD_CS=D9 HIGH, INT=D8)"));

  while (!canInitBus()) {
    Serial.println(F("[ERR] MCP2515 init failed! Retrying in 1s..."));
    Serial.println(F("      Check: 1) Shield seated on D10..D13  2) SD_CS=D9 HIGH"));
    Serial.println(F("             3) MCP_CLOCK in config.h (8 vs 16 MHz)"));
    delay(1000);
  }
  Serial.println(F("[CAN] MCP2515 initialized at 100 kbps (NORMAL mode)"));

  canRunLoopbackTest();

  Serial.print(F("[MODE] Startup mode="));
  Serial.println((uint8_t)g_state.mode);
  Serial.println(F("Type 'help' for CLI commands (115200 baud, Newline)."));
}

void loop() {
  // Guard against any accidental interrupt lockout freezing millis() or UART RX
  if (!(SREG & _BV(SREG_I))) {
    interrupts();
  }
  pollSerial();
  canTick();
}
