#include "bmw_e90_can.h"
#include <EEPROM.h>
#include <SPI.h>
#include <mcp_can.h>
#include <avr/pgmspace.h>

static MCP_CAN CAN(CAN_CS_PIN);

ClusterState g_state = {
  /* mode */            (OperatingMode)DEFAULT_MODE,
  /* sniff */           (SniffLevel)DEFAULT_SNIFF_LEVEL,
  /* txMode */          TX_WAKE_ONLY,
  /* ignition */        IGN_OFF,
  /* rpm */             0,
  /* speedKmhX10 */     0,
  /* waterTempC */      0,
  /* oilTempC */        0,
  /* fuelTargetX10 */   0,
  /* fuelCurX10 */      0,
  /* fuelRawOverride */ false,
  /* kwpFuelSync */     false,
  /* fuelRawL */        500,
  /* fuelRawR */        500,
  /* fuelRateUlSec */   0,
  /* indicators */      IND_OFF,
  /* lowBeam */         false,
  /* highBeam */        false,
  /* frontFog */        false,
  /* rearFog */         false,
  /* brakeLight */      false,
  /* backlightOn */     false,
  /* dimmerLevel */     -1,
  /* handbrake */       false,
  /* shiftArrow */      false,
  /* gearboxTx */       (ENABLE_GEARBOX_TX != 0),
  /* gear */            'N',
  /* gearNum */         0,
  /* cruiseActive */    false,
  /* cruiseSpeed */     0,
  /* cruiseUse0x200 */  (CRUISE_USE_0X200 != 0),
  /* hour */            12,
  /* minute */          0,
  /* second */          0,
  /* day */             1,
  /* month */           1,
  /* year */            2010,
  /* suppressWarnings*/ false,
  /* ccActive */        {0},
  /* ccCount */         0,
  /* simHubActive */    false,
  /* lastSimHubMs */    0
};

FuzzState     g_fuzz     = {};
CcScanState   g_ccScan   = {};
DtcClearState g_dtcClear = {};
KwpSweepState g_kwpSweep = {};
GaugeCalConfig g_cal     = {};

static uint16_t calChecksum(const GaugeCalConfig& c) {
  const uint8_t* p = (const uint8_t*)&c;
  uint16_t sum = 0x5A3C;
  for (size_t i = 0; i < sizeof(GaugeCalConfig) - sizeof(uint16_t); i++) {
    sum = (uint16_t)((sum * 33U) ^ p[i]);
  }
  return sum;
}

#define CAL_EEPROM_VERSION 2

void calLoadDefaults() {
  g_cal.magic = 0x45393043UL;
  g_cal.version = CAL_EEPROM_VERSION;
  g_cal.rpmScalePermille   = 1000;
  g_cal.speedScalePermille = 1000;
  g_cal.speedPulseCal      = SPEED_CALIBRATION;
  g_cal.mpgScalePermille   = 1000;
  // Verified 5-bar E90 RHD fuel dial (0, 1/4, 1/2, 3/4, 1) against physical ticks & KWP 0x30 0x22
  g_cal.fuelKwpPts[0] = 0;    // 0%   (Bar 1: 0)
  g_cal.fuelKwpPts[1] = 680;  // 25%  (Bar 2: 1/4)
  g_cal.fuelKwpPts[2] = 1359; // 50%  (Bar 3: 1/2)
  g_cal.fuelKwpPts[3] = 2038; // 75%  (Bar 4: 3/4)
  g_cal.fuelKwpPts[4] = 2718; // 100% (Bar 5: 1 Full)
  // Verified 0x349 dual-sender curve against KWP 0x21 0x0A (8000 / 128 = 62.50 L full)
  g_cal.fuelCanPts[0] = 500;  // 0.00%   (0.00 L)
  g_cal.fuelCanPts[1] = 2100; // 25.06%  (15.66 L)
  g_cal.fuelCanPts[2] = 3530; // 49.99%  (31.24 L)
  g_cal.fuelCanPts[3] = 5420; // 75.11%  (46.95 L)
  g_cal.fuelCanPts[4] = 9800; // 100.00% (62.50 L, 0x330 b3 = 62 L)
  g_cal.checksum = calChecksum(g_cal);
}

void calLoadEeprom() {
  GaugeCalConfig tmp;
  EEPROM.get(0, tmp);
  if (tmp.magic == 0x45393043UL && tmp.version == CAL_EEPROM_VERSION && tmp.checksum == calChecksum(tmp)) {
    g_cal = tmp;
  } else {
    calLoadDefaults();
    // Auto-upgrade legacy v1 EEPROM cleanly to v2 5-bar calibrated defaults
    calSaveEeprom();
  }
}

void calSaveEeprom() {
  g_cal.magic = 0x45393043UL;
  g_cal.version = CAL_EEPROM_VERSION;
  g_cal.checksum = calChecksum(g_cal);
  EEPROM.put(0, g_cal);
}

void calPrint() {
  Serial.print(F("[CAL] rpm="));   Serial.print(g_cal.rpmScalePermille);
  Serial.print(F(" spd="));        Serial.print(g_cal.speedScalePermille);
  Serial.print(F(" spdpulse="));   Serial.print(g_cal.speedPulseCal);
  Serial.print(F(" mpg="));        Serial.print(g_cal.mpgScalePermille);
  Serial.print(F(" fkwp="));
  for (uint8_t i = 0; i < 5; i++) {
    if (i) Serial.print(',');
    Serial.print(g_cal.fuelKwpPts[i]);
  }
  Serial.print(F(" fcan="));
  for (uint8_t i = 0; i < 5; i++) {
    if (i) Serial.print(',');
    Serial.print(g_cal.fuelCanPts[i]);
  }
  Serial.println();
}

// ============================================================================
// PROGMEM Lookup Tables (Zero SRAM cost)
// ============================================================================

struct FuelPoint {
  uint16_t pctX10;
  uint16_t leftRaw;
  uint16_t rightRaw;
};

// Calibrated on 2010 RHD E90 320i (SW 89.45.80) against KWP 0x21 0A (1/128 L units: 8000 = 62.50 L full)
static const FuelPoint FUEL_TABLE[6] PROGMEM = {
  { 1000, 9800, 9800 },
  {  750, 5420, 5420 },
  {  500, 3530, 3530 },
  {  250, 2100, 2100 },
  {  100, 1280, 1280 },
  {    0,  500,  500 }
};

struct WarnEntry {
  char     name[12];
  uint16_t ccId;
};

static const WarnEntry WARNS[] PROGMEM = {
  {"checkeng",    34},
  {"emissions",   31},
  {"overheat_y", 257},
  {"overheat_r",  39},
  {"coolant",    166},
  {"oillow",      28},
  {"oilred",     212},
  {"abs",         42},
  {"dsc",        215},
  {"dscoff",     673},
  {"brakered",   308},
  {"brakehot",   353},
  {"tire_y",      50},
  {"tire_r",      63},
  {"tire_all",   147},
  {"battery_y",  161},
  {"battery_r",  213},
  {"steering",    73},
  {"gearbox",    288},
  {"cruise",      69},
  {"triangle_y",  37},
  {"triangle_r",  41},
  {"service",    281},
  {"fuel",       275},
  {"cold",        79},
  {"sos",        299},
  {"boot",        19},
  {"door_l",     715},
  {"door_r",     716},
  {"alarm",      508},
  {"flag",       446}
};
static const uint8_t WARN_COUNT = sizeof(WARNS) / sizeof(WARNS[0]);

// ============================================================================
// Helper: Raw CAN Transmit with Bus Health Guard
// ============================================================================

static uint8_t g_txFailStreak = 0;
static uint8_t g_txTimeoutStreak = 0;
static bool    g_oneShotActive = false;

void canSetOneShot(bool enable) {
  if (enable && !g_oneShotActive) {
    if (CAN.enOneShotTX() == CAN_OK) {
      g_oneShotActive = true;
      Serial.println(F("[CAN] One-Shot TX ENABLED (prevents TX buffer stall without ACK)"));
    }
  } else if (!enable && g_oneShotActive) {
    if (CAN.disOneShotTX() == CAN_OK) {
      g_oneShotActive = false;
      Serial.println(F("[CAN] One-Shot TX DISABLED (auto-retransmit active)"));
    }
  }
}

bool canSendRaw(uint16_t id, uint8_t dlc, const uint8_t* data) {
  pollSerial();
  if (dlc > 8) dlc = 8;
  uint8_t rc = CAN.sendMsgBuf((INT32U)id, 0, dlc, (INT8U*)data);
  pollSerial();
  if (rc == CAN_OK) {
    g_txFailStreak = 0;
    g_txTimeoutStreak = 0;
#if AUTO_ONESHOT_ON_NO_ACK
    if (g_oneShotActive && g_state.ignition >= IGN_ON && CAN.errorCountTX() == 0) {
      canSetOneShot(false);
    }
#endif
    return true;
  }
  if (CAN.errorCountTX() == 0 && g_txTimeoutStreak < 255) {
    g_txTimeoutStreak++;
  }
#if AUTO_ONESHOT_ON_NO_ACK
  // Only engage One-Shot TX if the bus actually lacks ACKs (TEC >= 96),
  // never on transient TX buffer congestion while KOMBI is ACKing cleanly.
  if (!g_oneShotActive && CAN.errorCountTX() >= 96) {
    if (g_txFailStreak < 255) g_txFailStreak++;
    if (g_txFailStreak >= 3) {
      canSetOneShot(true);
    }
  } else {
    g_txFailStreak = 0;
  }
#endif
  return false;
}

// ============================================================================
// Initialization & Self-Test
// ============================================================================

bool canInitBus() {
  // Prevent MicroSD slot on KS0411 (D9) from floating and corrupting SPI bus
  pinMode(SD_CS_PIN, OUTPUT);
  digitalWrite(SD_CS_PIN, HIGH);
  pinMode(CAN_INT_PIN, INPUT_PULLUP);

  if (CAN.begin(MCP_ANY, CAN_100KBPS, MCP_CLOCK) != CAN_OK) {
    return false;
  }
  if (CAN.setMode(MCP_NORMAL) != CAN_OK) {
    return false;
  }
  g_txFailStreak = 0;
  g_oneShotActive = false;
  return true;
}

bool canRunLoopbackTest() {
  Serial.println(F("[CAN] Switching to LOOPBACK mode..."));
  if (CAN.setMode(MCP_LOOPBACK) != CAN_OK) {
    Serial.println(F("[CAN] Loopback mode failed"));
    return false;
  }
  delay(5);

  uint8_t tx[8] = {0xAA, 0x55, 0x13, 0x00, 0xE9, 0x01, 0x23, 0x45};
  uint8_t rc = CAN.sendMsgBuf(0x123, 0, 8, tx);
  if (rc != CAN_OK) {
    Serial.print(F("[CAN] Loopback TX fail rc="));
    Serial.println(rc);
    CAN.setMode(MCP_NORMAL);
    return false;
  }

  bool ok = false;
  uint32_t t0 = millis();
  while (millis() - t0 < 60 && !ok) {
    if (CAN.checkReceive() == CAN_MSGAVAIL) {
      INT32U rxId = 0;
      INT8U rxLen = 0;
      INT8U rxBuf[16] = {0};
      CAN.readMsgBuf(&rxId, &rxLen, rxBuf);
      if (rxLen > 8) rxLen = 8;
      if ((rxId & 0x7FF) == 0x123 && rxLen == 8 && memcmp(tx, rxBuf, 8) == 0) {
        ok = true;
      }
    }
  }

  CAN.setMode(MCP_NORMAL);
  Serial.println(ok ? F("[CAN] Loopback PASS (SPI + MCP2515 OK)")
                    : F("[CAN] Loopback FAIL (check CS=D10 / SD=D9 / SPI)"));
  return ok;
}

void canPrintErrors() {
  uint8_t eflg = CAN.getError();
  uint8_t tec  = CAN.errorCountTX();
  uint8_t rec  = CAN.errorCountRX();
  Serial.print(F("[CAN ERR] EFLG=0x"));
  if (eflg < 0x10) Serial.print('0');
  Serial.print(eflg, HEX);
  Serial.print(F(" TEC="));
  Serial.print(tec);
  Serial.print(F(" REC="));
  Serial.print(rec);
  if (eflg & MCP_EFLG_TXBO)  Serial.print(F(" BUS_OFF"));
  if (eflg & MCP_EFLG_TXEP)  Serial.print(F(" TX_EPASSIVE"));
  if (eflg & MCP_EFLG_RXEP)  Serial.print(F(" RX_EPASSIVE"));
  if (eflg & MCP_EFLG_EWARN) Serial.print(F(" EWARN"));
  if (eflg & (MCP_EFLG_RX0OVR | MCP_EFLG_RX1OVR)) Serial.print(F(" RX_OVR"));
  Serial.println();
}

void canCheckHealth() {
  uint8_t eflg = CAN.getError();
  uint8_t tec  = CAN.errorCountTX();
  if (eflg & MCP_EFLG_TXBO) {
    Serial.println(F("[CAN] Bus-Off detected! Reinitializing MCP2515..."));
    canPrintErrors();
    if (canInitBus()) {
      Serial.println(F("[CAN] Bus recovered to NORMAL"));
    }
  } else if (g_txTimeoutStreak >= 20 && !g_oneShotActive) {
    Serial.println(F("[CAN] TX buffer stall detected! Resetting MCP2515..."));
    CAN.abortTX();
    g_txTimeoutStreak = 0;
    if (canInitBus()) {
      Serial.println(F("[CAN] MCP2515 TX recovered"));
    }
  } else if (g_oneShotActive && tec == 0 && (eflg & MCP_EFLG_TXEP) == 0 && g_state.ignition >= IGN_ON) {
    canSetOneShot(false);
  }
}

// Runtime self-healing guard: prevents any corrupted calibration factor from zeroing RPM/Speed/MPG
static void ensureCalSane() {
  if (g_cal.magic != 0x45393043UL ||
      g_cal.rpmScalePermille < 700U || g_cal.rpmScalePermille > 1300U ||
      g_cal.speedScalePermille < 700U || g_cal.speedScalePermille > 1300U ||
      g_cal.speedPulseCal > 200U ||
      g_cal.mpgScalePermille < 500U || g_cal.mpgScalePermille > 1500U) {
    calLoadEeprom();
  }
}

// ============================================================================
// BMW E90 K-CAN Frame Senders
// ============================================================================

// 0x130 - Ignition / Terminal 15 Keepalive (100 ms, DLC 5)
static void txIgnition() {
  static uint8_t cnt = 0xE2;
  uint8_t b0 = 0x00;
  switch (g_state.ignition) {
    case IGN_RUN: b0 = 0x45; break;
    case IGN_ON:  b0 = 0x55; break;
    case IGN_ACC: b0 = 0x41; break;
    case IGN_OFF:
    default:      b0 = 0x00; break;
  }
  uint8_t d[5] = { b0, 0x42, 0x69, 0x8F, cnt++ };
  canSendRaw(0x130, 5, d);
}

// 0x12F - DME Status (100 ms, DLC 8) - required for MPG gauge
static void txDmeStatus() {
  static const uint8_t d[8] = { 0x3F, 0x00, 0x00, 0x00, 0x00, 0x40, 0x01, 0x00 };
  canSendRaw(0x12F, 8, d);
}

// 0x0AA - Engine RPM (50 ms, DLC 8)
static void txRpm() {
  ensureCalSane();
  uint32_t scaled = ((uint32_t)g_state.rpm * 4UL * (uint32_t)g_cal.rpmScalePermille + 500UL) / 1000UL;
  uint16_t v = (scaled > 36000UL) ? 36000U : (uint16_t)scaled;
  uint8_t d[8] = {
    0x5F, 0x59, 0xFF, 0x00,
    (uint8_t)(v & 0xFF),
    (uint8_t)(v >> 8),
    0x80, 0x99
  };
  canSendRaw(0x0AA, 8, d);
}

// 0x1A6 - Wheel Speed Cumulative Pulse Counters (100 ms, DLC 8)
static void txWheelSpeed() {
  static uint32_t acc = 0;
  static uint16_t speedCnt = 0;
  static uint16_t tickCnt  = 0;

  ensureCalSane();
  uint32_t kmh10 = ((uint32_t)g_state.speedKmhX10 * (uint32_t)g_cal.speedScalePermille + 500UL) / 1000UL;
  if (kmh10 > 3200UL) kmh10 = 3200UL;
  uint32_t pulseFactor = (g_cal.speedPulseCal <= 200U) ? (1360UL - g_cal.speedPulseCal) : 1316UL;
  acc += kmh10 * pulseFactor;
  uint16_t inc = (uint16_t)(acc / 10000UL);
  acc %= 10000UL;
  if (inc > 450U) inc = 450U; // physical sanity bound (~340 km/h max per 100 ms tick)

  speedCnt += inc;
  tickCnt  += 400;

  uint8_t lo = (uint8_t)(speedCnt & 0xFF);
  uint8_t hi = (uint8_t)(speedCnt >> 8);

  uint8_t d[8] = {
    lo, hi,
    lo, hi,
    lo, hi,
    (uint8_t)(tickCnt & 0xFF),
    (uint8_t)(0xF0 | ((tickCnt >> 8) & 0x0F))
  };
  canSendRaw(0x1A6, 8, d);
}

// 0x1A0 - Vehicle Dynamics Speed + Checksum (100 ms, DLC 8)
static void txVehicleDynamics() {
  static uint8_t alive = 0;
  ensureCalSane();
  uint32_t scaled = ((uint32_t)g_state.speedKmhX10 * (uint32_t)g_cal.speedScalePermille + 500UL) / 1000UL;
  uint16_t vRaw = (scaled > 0x0FFFUL) ? 0x0FFFU : (uint16_t)scaled;

  uint8_t dir = (vRaw >= 10) ? 0x10 : 0x00;
  alive = (alive + 1) & 0x0F;

  uint8_t d[8] = {
    (uint8_t)(vRaw & 0xFF),
    (uint8_t)(0x80 | dir | ((vRaw >> 8) & 0x0F)),
    0x00, 0x00, 0x00, 0x00,
    (uint8_t)(alive << 4),
    0x00
  };

  // BMW 8-bit carry-folded checksum seeded with (0x1A0 & 0xFF) + (0x1A0 >> 8) = 0xA1
  uint16_t sum = 0x00A1;
  for (uint8_t i = 0; i < 7; i++) sum += d[i];
  sum = (sum & 0xFFU) + (sum >> 8);
  d[7] = (uint8_t)((sum & 0xFFU) + (sum >> 8));

  canSendRaw(0x1A0, 8, d);
}

// 0x1D0 - Engine Coolant/Oil Temps & Instant Fuel Injection Counter (100 ms, DLC 8)
static void txEngineData() {
  static uint8_t  alive = 0;
  static uint16_t injTotal = 0;
  static uint32_t fuelRem = 0;
  static uint32_t lastMs = 0;

  uint32_t now = millis();
  uint32_t dt = now - lastMs;
  if (lastMs == 0 || dt > 500) dt = 100;
  lastMs = now;

  alive = (alive + 1) % 15; // opendbc Counter_464 [0..14]
  uint8_t runBits = (g_state.ignition >= IGN_RUN ||
                     (g_state.ignition >= IGN_ON && (g_state.rpm > 0 || g_state.fuelRateUlSec > 0)))
                    ? 0x20
                    : (g_state.ignition == IGN_ON ? 0x10 : 0x00);

  int16_t w = constrain(g_state.waterTempC + 48, 0, 255);
  int16_t o = constrain(g_state.oilTempC + 48, 0, 255);

  ensureCalSane();
  uint32_t scaledRate = ((uint32_t)g_state.fuelRateUlSec * (uint32_t)g_cal.mpgScalePermille + 500UL) / 1000UL;
  fuelRem += scaledRate * dt;
  injTotal += (uint16_t)(fuelRem / 1000UL);
  fuelRem %= 1000UL;

  uint8_t d[8] = {
    (uint8_t)w,
    (uint8_t)o,
    (uint8_t)(runBits | alive),
    0xCD,
    (uint8_t)(injTotal & 0xFF),
    (uint8_t)(injTotal >> 8),
    0xCD,
    0xA8
  };
  canSendRaw(0x1D0, 8, d);
}

// Piecewise-linear 5-point interpolation across 0%, 25%, 50%, 75%, 100% (pctX10 = 0..1000)
static uint16_t interp5Pts(uint16_t pctX10, const uint16_t pts[5]) {
  if (pctX10 >= 1000U) return pts[4];
  uint8_t idx = (uint8_t)(pctX10 / 250U);
  if (idx >= 4U) idx = 3U;
  uint16_t pLo = (uint16_t)idx * 250U;
  uint16_t vLo = pts[idx];
  uint16_t vHi = pts[idx + 1];
  int32_t diff = (int32_t)vHi - (int32_t)vLo;
  int32_t num  = (int32_t)(pctX10 - pLo) * diff;
  int32_t res  = (int32_t)vLo + (num / 250L);
  return (res < 0) ? 0U : (uint16_t)res;
}

static uint16_t interpFuel(uint16_t pctX10, bool isLeft) {
  (void)isLeft;
  return interp5Pts(pctX10, g_cal.fuelCanPts);
}

// 0x349 - Dual Fuel Tank Senders (200 ms, DLC 5)
static void txFuel() {
  uint16_t L, R;
  if (g_state.fuelRawOverride) {
    L = g_state.fuelRawL;
    R = g_state.fuelRawR;
  } else {
    uint16_t target = (g_state.fuelTargetX10 > 1000) ? 1000 : g_state.fuelTargetX10;
#if FAST_FUEL_BENCH_MODE
    g_state.fuelCurX10 = target;
#else
    // Slew limit (~20%/sec = 40 units of x10 per 200 ms) so 0x349 tracks sliders smoothly without anti-slosh fault
    const uint16_t maxStep = 40;
    if (g_state.fuelCurX10 < target) {
      g_state.fuelCurX10 = (target - g_state.fuelCurX10 > maxStep)
                           ? (g_state.fuelCurX10 + maxStep) : target;
    } else if (g_state.fuelCurX10 > target) {
      g_state.fuelCurX10 = (g_state.fuelCurX10 - target > maxStep)
                           ? (g_state.fuelCurX10 - maxStep) : target;
    }
#endif
    L = interpFuel(g_state.fuelCurX10, true);
    R = interpFuel(g_state.fuelCurX10, false);
  }
  uint8_t d[5] = {
    (uint8_t)(L & 0xFF), (uint8_t)(L >> 8),
    (uint8_t)(R & 0xFF), (uint8_t)(R >> 8),
    0x00
  };
  canSendRaw(0x349, 5, d);
}

// 0x21A - Exterior Lights & Cluster Backlight (200 ms, DLC 3)
static void txLights() {
  uint8_t b0 = 0x00;
  if (g_state.ignition >= IGN_ON) {
    if (g_state.backlightOn || g_state.lowBeam || g_state.highBeam) b0 |= 0x04;
    if (g_state.lowBeam)    b0 |= 0x01;
    if (g_state.highBeam)   b0 |= 0x02;
    if (g_state.frontFog)   b0 |= 0x20;
    if (g_state.rearFog)    b0 |= 0x40;
    if (g_state.brakeLight) b0 |= 0x80;
  }
  uint8_t d[3] = { b0, 0x00, 0xF7 };
  canSendRaw(0x21A, 3, d);
}

// 0x202 - Instrument Cluster Backlight Dimmer (1000 ms, DLC 2)
static void txDimmer() {
  if (g_state.dimmerLevel < 0) return;
  uint8_t lvl = (g_state.dimmerLevel > 253) ? 253 : (uint8_t)g_state.dimmerLevel;
  uint8_t d[2] = { lvl, 0xFF };
  canSendRaw(0x202, 2, d);
}

// 0x1F6 - Turn Signals & Hazards (200 ms, DLC 2; b1=0xF0 triggers cluster's native 500ms flash + click)
static void txIndicators() {
  uint8_t b0 = 0x80;
  if (g_state.indicators == IND_LEFT)   b0 = 0x91;
  if (g_state.indicators == IND_RIGHT)  b0 = 0xA1;
  if (g_state.indicators == IND_HAZARD) b0 = 0xB1;

  uint8_t d[2] = { b0, 0xF0 };
  canSendRaw(0x1F6, 2, d);
}

// 0x34F - Handbrake (200 ms, DLC 2)
static void txHandbrake() {
  uint8_t d[2] = { (uint8_t)(g_state.handbrake ? 0xFE : 0xFD), 0xFF };
  canSendRaw(0x34F, 2, d);
}

// 0x1D2 - Gearbox Display (200 ms, DLC 8)
static void txGearbox() {
  static uint8_t cntHi = 0;
  uint8_t b0 = 0xB4;
  uint8_t b1 = 0x0F;
  uint8_t b3 = 0x0D;
  uint8_t b4 = 0xF0;

  if (g_state.gear == 'P') {
    b0 = 0xE1;
    b3 = (uint8_t)((cntHi << 4) | 0x0C);
    cntHi = (cntHi + 1) & 0x0F;
  } else if (g_state.gear == 'R') {
    b0 = 0xD2;
    b3 = (uint8_t)((cntHi << 4) | 0x0C);
    cntHi = (cntHi + 1) & 0x0F;
  } else if (g_state.gear == 'N') {
    b0 = 0xB4;
    b3 = (uint8_t)((cntHi << 4) | 0x0D);
    cntHi = (cntHi + 1) % 15;
  } else {
    b0 = 0x78; // D / M
    if (g_state.gearNum >= 1 && g_state.gearNum <= 8) {
      b1 = (uint8_t)((g_state.gearNum + 4) << 4);
      b4 = 0xF2;
    }
    b3 = (uint8_t)((cntHi << 4) | 0x0D);
    cntHi = (cntHi + 1) % 15;
  }

  uint8_t d[8] = { b0, b1, 0xFF, b3, b4, 0xFF, 0xFF, 0xFF };
  canSendRaw(0x1D2, 8, d);
}

// 0x2F3 - Manual Shift-Up Arrow (200 ms, DLC 8, requires cluster coding)
static void txShiftIndicator() {
  uint8_t d[8] = { 0 };
  if (g_state.shiftArrow && g_state.gearNum >= 1 && g_state.gearNum < MAX_GEARS) {
    d[0] = (uint8_t)((g_state.gearNum + 1) << 4);
    d[1] = 0x02;
  }
  canSendRaw(0x2F3, 8, d);
}

// 0x193 / 0x200 - Cruise Control Status (200 ms, DLC 8) - clears CC-ID 26
static void txCruiseControl() {
  if (g_state.cruiseUse0x200) {
    static uint8_t frac = 0;
    frac ^= 1;
    uint16_t setSpd = g_state.cruiseActive ? ((uint16_t)g_state.cruiseSpeed * 16U + frac) : 0;
    uint8_t d[8] = {
      (uint8_t)(setSpd & 0xFF),
      (uint8_t)((g_state.cruiseActive ? 0x20 : 0x10) | ((setSpd >> 8) & 0x0F)),
      0, 0, 0, 0, 0, 0
    };
    canSendRaw(0x200, 8, d);
  } else {
    static uint8_t timer = 0;
    static uint8_t lastSpd = 0xFE;
    static bool    lastEn = false;
    timer += 17;
    uint8_t spd = g_state.cruiseActive ? min((uint8_t)250, g_state.cruiseSpeed) : 0xFE;
    uint8_t st  = g_state.cruiseActive ? (CRUISE_UNIT_MPH ? 0xF5 : 0xF4) : 0xF1;
    uint8_t flg = g_state.cruiseActive ? 0x58 : 0x50;
    uint8_t upd = (spd != lastSpd || g_state.cruiseActive != lastEn) ? 0x01 : 0x00;
    lastSpd = spd;
    lastEn  = g_state.cruiseActive;
    uint8_t d[8] = { timer, spd, st, 0x00, 0x00, flg, upd, 0x00 };
    canSendRaw(0x193, 8, d);
  }
}

// Individual Alive / Keepalive Senders (queued cleanly with >= 2.5 ms inter-frame gap)
static void txAbsCounter() {
  static uint8_t absCnt = 0xF0;
  uint8_t c0[2] = { absCnt, 0xFF };
  canSendRaw(0x0C0, 2, c0);
  absCnt = (absCnt == 0xFF) ? 0xF0 : (absCnt + 1);
}

static void txAbsStatus() {
  static uint8_t absStep = 0;
  uint8_t c1[8] = {
    0x00, 0xE0, (uint8_t)(((absStep % 3) << 4) | 0x03),
    0xFC, 0xCC, 0x00, 0x00, absStep
  };
  absStep++;
  canSendRaw(0x19E, 8, c1);
}

static void txAirbagCounter() {
  static uint8_t abgCnt = 0xC3;
  uint8_t c2[2] = { abgCnt++, 0xFF };
  canSendRaw(0x0D7, 2, c2);
}

static void txSteeringAngle() {
  static const uint8_t szl[7] = { 0x83, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xF1 };
  canSendRaw(0x0C4, 7, szl);
}

// 0x1FB - LCI Electric Power Steering (EPS) Status Keepalive (100 ms, DLC 2)
// Bench-verified on 2010 LCI 320i SW 89.45.80: clears active DTC 0xA54B & silences CC-ID 73!
static void txEpsKeepalive() {
  static uint8_t epsCnt = 0;
  uint8_t d[2] = { (uint8_t)(0xF0 | epsCnt), 0xFF };
  epsCnt = (epsCnt + 1) % 15;
  canSendRaw(0x1FB, 2, d);
}

static void txCasStatus() {
  static const uint8_t cas[8] = { 0x40, 0x40, 0x7F, 0x50, 0xFF, 0xFF, 0xFF, 0xFF };
  canSendRaw(0x26E, 8, cas);
}

// 0x39E - Time & Date (1000 ms, DLC 8)
static void txTimeDate() {
  uint8_t d[8] = {
    g_state.hour,
    g_state.minute,
    g_state.second,
    g_state.day,
    (uint8_t)((g_state.month << 4) | 0x0F),
    (uint8_t)(g_state.year & 0xFF),
    (uint8_t)(g_state.year >> 8),
    0xF2
  };
  canSendRaw(0x39E, 8, d);
}

// 0x0C1 - SOS/TCU Keepalive (2000 ms, DLC 8)
static void txSosKeepalive() {
  static uint8_t f = 0xF0;
  uint8_t d[8] = { f, 0xFF, 0, 0, 0, 0, 0, 0 };
  f = ((f + 1) | 0xF0);
  canSendRaw(0x0C1, 8, d);
}

// 0x381 - Oil Level OK (5000 ms, DLC 8)
static void txOilLevel() {
  static const uint8_t d[8] = { 0x35, 0xF0, 0xFF, 0, 0, 0, 0, 0 };
  canSendRaw(0x381, 8, d);
}

// ============================================================================
// 0x592 - Check-Control Symbols & Suppression
// ============================================================================

void sendCheckControl(uint16_t ccId, bool on) {
  uint8_t d[8] = {
    0x40,
    (uint8_t)(ccId & 0xFF),
    (uint8_t)(ccId >> 8),
    (uint8_t)(on ? 0x31 : 0x30),
    0xFF, 0xFF, 0xFF, 0xFF
  };
  canSendRaw(0x592, 8, d);
}

bool setCheckControlSlot(uint16_t ccId, bool on) {
  if (ccId == 0) return false;
  for (uint8_t i = 0; i < g_state.ccCount; i++) {
    if (g_state.ccActive[i] == ccId) {
      if (!on) {
        g_state.ccActive[i] = g_state.ccActive[--g_state.ccCount];
        sendCheckControl(ccId, false);
      }
      return true;
    }
  }
  if (!on) {
    sendCheckControl(ccId, false);
    return true;
  }
  if (g_state.ccCount >= MAX_CC_SLOTS) {
    Serial.println(F("[CC] Max active slots reached (14)"));
    return false;
  }
  g_state.ccActive[g_state.ccCount++] = ccId;
  sendCheckControl(ccId, true);
  return true;
}

void clearAllCheckControl() {
  while (g_state.ccCount > 0) {
    uint16_t id = g_state.ccActive[--g_state.ccCount];
    sendCheckControl(id, false);
    pollSerial();
  }
}

bool setWarnByName(const char* name, bool on) {
  char buf[12];
  for (uint8_t i = 0; i < WARN_COUNT; i++) {
    strcpy_P(buf, WARNS[i].name);
    if (strcmp(buf, name) == 0) {
      return setCheckControlSlot(pgm_read_word(&WARNS[i].ccId), on);
    }
  }
  return false;
}

void printWarnNames() {
  char buf[12];
  Serial.println(F("[CC] Named warnings (use: w <name> 1/0):"));
  for (uint8_t i = 0; i < WARN_COUNT; i++) {
    strcpy_P(buf, WARNS[i].name);
    Serial.print(F("  "));
    Serial.print(buf);
    Serial.print(F(" ("));
    Serial.print(pgm_read_word(&WARNS[i].ccId));
    Serial.print(')');
    if (i % 4 == 3) Serial.println();
  }
  Serial.println();
}

static uint16_t s_prevSimWarn = 0;
static uint8_t  s_prevSimTpms = 0;
static uint8_t  s_prevSimDoor = 0;

void simHubTouch(bool syncKwpFuel) {
  g_state.mode = OP_SERIAL_CLI;
  g_state.txMode = TX_NORMAL_ALL;
  g_state.suppressWarnings = true;
  g_state.kwpFuelSync = syncKwpFuel;
  g_state.simHubActive = true;
  g_state.lastSimHubMs = millis();
  if (g_state.ignition < IGN_ON) {
    canReleaseKwpFuel();
  }
}

void simHubApplyWarnings(uint16_t warnMask, uint8_t tpmsMask, uint8_t doorMask) {
  static const uint16_t WARN_IDS[16] PROGMEM = {
    42,   // bit0:  ABS
    215,  // bit1:  DSC / TC active
    673,  // bit2:  DSC OFF
    34,   // bit3:  Check Engine / MIL
    212,  // bit4:  Oil Pressure / Critical engine
    213,  // bit5:  Battery / Alternator
    257,  // bit6:  Coolant Overheat Yellow
    39,   // bit7:  Coolant Overheat Red
    275,  // bit8:  Low Fuel
    50,   // bit9:  TPMS Yellow / Tire Warning
    308,  // bit10: Brake Fault Red
    73,   // bit11: EPS Steering
    288,  // bit12: Gearbox Fault
    79,   // bit13: Cold / Ice Warning
    19,   // bit14: Trunk / Boot Open
    37    // bit15: Yellow Triangle / Shift Redline Alert
  };
  static const uint16_t TPMS_IDS[4] PROGMEM = { 139, 143, 141, 140 }; // FL, FR, RL, RR
  static const uint16_t DOOR_IDS[6] PROGMEM = { 715, 716, 715, 716, 282, 19 }; // FL, FR, RL, RR, Hood, Trunk

  uint16_t wDiff = warnMask ^ s_prevSimWarn;
  if (wDiff) {
    for (uint8_t i = 0; i < 16; i++) {
      if (wDiff & (1U << i)) {
        setCheckControlSlot(pgm_read_word(&WARN_IDS[i]), (warnMask & (1U << i)) != 0);
      }
    }
    s_prevSimWarn = warnMask;
  }

  uint8_t tDiff = tpmsMask ^ s_prevSimTpms;
  if (tDiff) {
    for (uint8_t i = 0; i < 4; i++) {
      if (tDiff & (1U << i)) {
        setCheckControlSlot(pgm_read_word(&TPMS_IDS[i]), (tpmsMask & (1U << i)) != 0);
      }
    }
    s_prevSimTpms = tpmsMask;
  }

  uint8_t dDiff = (doorMask ^ s_prevSimDoor) & 0x3F;
  if (dDiff) {
    // Map left/right doors cleanly so FL/RL share 715 and FR/RR share 716 without clearing each other
    bool prevL = (s_prevSimDoor & 0x05) != 0;
    bool curL  = (doorMask & 0x05) != 0;
    if (prevL != curL) setCheckControlSlot(715, curL);

    bool prevR = (s_prevSimDoor & 0x0A) != 0;
    bool curR  = (doorMask & 0x0A) != 0;
    if (prevR != curR) setCheckControlSlot(716, curR);

    if ((dDiff & 0x10) != 0) setCheckControlSlot(pgm_read_word(&DOOR_IDS[4]), (doorMask & 0x10) != 0);
    if ((dDiff & 0x20) != 0 && !(warnMask & (1U << 14))) {
      setCheckControlSlot(pgm_read_word(&DOOR_IDS[5]), (doorMask & 0x20) != 0);
    }
    s_prevSimDoor = doorMask & 0x3F;
  }
}

void simHubResetState() {
  g_state.simHubActive = false;
  g_state.ignition = IGN_OFF;
  g_state.rpm = 0;
  g_state.speedKmhX10 = 0;
  g_state.fuelRateUlSec = 0;
  g_state.indicators = IND_OFF;
  g_state.lowBeam = false;
  g_state.highBeam = false;
  g_state.frontFog = false;
  g_state.rearFog = false;
  g_state.brakeLight = false;
  g_state.backlightOn = false;
  g_state.handbrake = false;
  g_state.shiftArrow = false;
  g_state.cruiseActive = false;
  canReleaseKwpFuel();
  clearAllCheckControl();
  s_prevSimWarn = 0;
  s_prevSimTpms = 0;
  s_prevSimDoor = 0;
  g_state.txMode = TX_WAKE_ONLY;
}

static bool isCcSlotActive(uint16_t id) {
  for (uint8_t i = 0; i < g_state.ccCount; i++) {
    if (g_state.ccActive[i] == id) return true;
  }
  return false;
}

static void txCheckControlActive() {
  static uint8_t ccIdx = 0;
  if (g_state.ccCount > 0) {
    if (ccIdx >= g_state.ccCount) ccIdx = 0;
    sendCheckControl(g_state.ccActive[ccIdx], true);
    ccIdx = (ccIdx + 1) % g_state.ccCount;
  }
}

static void txCheckControlSuppress() {
  static uint8_t supIdx = 0;
  static const uint16_t SUPPRESS_IDS[5] PROGMEM = { 281, 73, 299, 21, 50 };
  if (g_state.suppressWarnings && !g_ccScan.active) {
    uint16_t sid = pgm_read_word(&SUPPRESS_IDS[supIdx]);
    if (!isCcSlotActive(sid)) {
      sendCheckControl(sid, false);
    }
    supIdx = (supIdx + 1) % 5;
  }
}

// ============================================================================
// Non-Blocking Reverse Engineering & KWP2000 Diagnostics
// ============================================================================

static uint16_t s_lastFuelKwpPctX10 = 0xFFFF;
static uint32_t s_lastFuelKwpMs     = 0;
static bool     s_fuelKwpControlled = false;

void canReleaseKwpFuel() {
  if (!s_fuelKwpControlled && s_lastFuelKwpPctX10 == 0xFFFF) {
    return;
  }
  uint8_t d[8] = { 0x60, 0x03, 0x30, 0x22, 0x00, 0x00, 0x00, 0x00 };
  canSendRaw(0x6F1, 8, d);
  s_lastFuelKwpPctX10 = 0xFFFF;
  s_fuelKwpControlled = false;
}

// Empirically calibrated on 2010 RHD 320i SW 89.45.80 (2718 = Bar 5 / 1 Full, 2038 = Bar 4 / 3/4, 1359 = Bar 3 / 1/2)
#define KWP_FUEL_MAX_RAW 2718UL

static bool s_forceKwpFuel = false;

void canSyncKwpFuel(bool force) {
  if (g_state.txMode != TX_NORMAL_ALL || g_state.fuelRawOverride ||
      !g_state.kwpFuelSync || g_kwpSweep.active || g_dtcClear.active) {
    return;
  }
  if (g_state.ignition < IGN_ON) {
    s_lastFuelKwpPctX10 = 0xFFFF;
    return;
  }
  uint32_t now = millis();
  uint16_t pct = (g_state.fuelTargetX10 > 1000U) ? 1000U : g_state.fuelTargetX10;
  if (!force && !s_forceKwpFuel) {
    if (pct != s_lastFuelKwpPctX10) {
      if ((now - s_lastFuelKwpMs) < 65UL) return;
    } else {
      if ((now - s_lastFuelKwpMs) < 1800UL) return;
    }
  }
  uint16_t raw = interp5Pts(pct, g_cal.fuelKwpPts);
  uint8_t d[8] = { 0x60, 0x05, 0x30, 0x22, 0x06, (uint8_t)(raw >> 8), (uint8_t)(raw & 0xFF), 0x00 };
  if (canSendRaw(0x6F1, 8, d)) {
    s_lastFuelKwpPctX10 = pct;
    s_lastFuelKwpMs     = now;
    s_fuelKwpControlled = true;
    s_forceKwpFuel      = false;
  }
}

static void txKwpFuelTick() {
  canSyncKwpFuel(false);
}

void startFuzz(uint16_t id, uint8_t byteIdx, uint8_t startVal, uint8_t endVal, uint16_t intervalMs) {
  if (byteIdx > 7) byteIdx = 7;
  if (intervalMs < 50) intervalMs = 50;
  g_fuzz.active     = true;
  g_fuzz.canId      = id;
  g_fuzz.dlc        = 8;
  g_fuzz.byteIdx    = byteIdx;
  g_fuzz.curVal     = startVal;
  g_fuzz.endVal     = endVal;
  g_fuzz.intervalMs = intervalMs;
  g_fuzz.lastStepMs = millis() - intervalMs;
  memset(g_fuzz.baseData, 0, 8);
  Serial.print(F("[FUZZ] Start ID=0x"));
  Serial.print(id, HEX);
  Serial.print(F(" byte="));
  Serial.println(byteIdx);
}

void stopFuzz() {
  if (g_fuzz.active) {
    g_fuzz.active = false;
    Serial.println(F("[FUZZ] Stopped"));
  }
}

void startCcScan(uint16_t startId, uint16_t endId, uint16_t intervalMs) {
  if (intervalMs < 500) intervalMs = 500;
  g_ccScan.active     = true;
  g_ccScan.curId      = startId;
  g_ccScan.endId      = endId;
  g_ccScan.intervalMs = intervalMs;
  g_ccScan.lastStepMs = millis() - intervalMs;
  Serial.print(F("[CCSCAN] Range "));
  Serial.print(startId);
  Serial.print(F(".."));
  Serial.println(endId);
}

void stopCcScan() {
  if (g_ccScan.active) {
    sendCheckControl(g_ccScan.curId, false);
    g_ccScan.active = false;
    Serial.println(F("[CCSCAN] Stopped"));
  }
}

void startDtcClear() {
  if (g_dtcClear.active) return;
  g_dtcClear.active     = true;
  g_dtcClear.phase      = 0;
  g_dtcClear.moduleIdx  = 0;
  g_dtcClear.lastStepMs = millis();
  Serial.println(F("[KWP] Clearing fault + shadow DTC memory (0x6F1)..."));
}

void startKwpSweep() {
  if (g_kwpSweep.active) return;
  g_kwpSweep.active     = true;
  g_kwpSweep.step       = 0;
  g_kwpSweep.nextStepMs = millis();
  Serial.println(F("[KWP] Running 0x6F1 IO-Control stepper sweep..."));
}

static void tickDiagnostics() {
  uint32_t now = millis();

  if (g_fuzz.active && (now - g_fuzz.lastStepMs >= g_fuzz.intervalMs)) {
    g_fuzz.lastStepMs = now;
    g_fuzz.baseData[g_fuzz.byteIdx] = g_fuzz.curVal;
    canSendRaw(g_fuzz.canId, g_fuzz.dlc, g_fuzz.baseData);
    Serial.print(F("[FUZZ] 0x"));
    Serial.print(g_fuzz.canId, HEX);
    Serial.print(F(" b["));
    Serial.print(g_fuzz.byteIdx);
    Serial.print(F("]=0x"));
    if (g_fuzz.curVal < 0x10) Serial.print('0');
    Serial.println(g_fuzz.curVal, HEX);
    if (g_fuzz.curVal == g_fuzz.endVal) {
      g_fuzz.active = false;
      Serial.println(F("[FUZZ] Complete"));
    } else {
      g_fuzz.curVal++;
    }
  }

  if (g_ccScan.active && (now - g_ccScan.lastStepMs >= g_ccScan.intervalMs)) {
    g_ccScan.lastStepMs = now;
    if (g_ccScan.curId > 0) sendCheckControl(g_ccScan.curId - 1, false);
    if (g_ccScan.curId > g_ccScan.endId) {
      g_ccScan.active = false;
      Serial.println(F("[CCSCAN] Complete"));
    } else {
      sendCheckControl(g_ccScan.curId, true);
      Serial.print(F("[CCSCAN] Showing CC-ID "));
      Serial.println(g_ccScan.curId);
      g_ccScan.curId++;
    }
  }

  if (g_dtcClear.active && (now - g_dtcClear.lastStepMs >= 50)) {
    g_dtcClear.lastStepMs = now;
    uint8_t d[8];
    if (g_dtcClear.phase == 0) {
      // KWP2000 ClearDiagnosticInformation (0x14)
      uint8_t tmp[8] = { g_dtcClear.moduleIdx, 0x03, 0x14, 0xFF, 0xFF, 0, 0, 0 };
      memcpy(d, tmp, 8);
    } else {
      // KWP2000 RoutineControl Clear Info/Shadow (0x31 0x06)
      uint8_t tmp[8] = { g_dtcClear.moduleIdx, 0x03, 0x31, 0x06, 0x00, 0, 0, 0 };
      memcpy(d, tmp, 8);
    }
    canSendRaw(0x6F1, 8, d);
    g_dtcClear.moduleIdx++;
    if (g_dtcClear.moduleIdx >= 0x8C) {
      g_dtcClear.moduleIdx = 0;
      if (g_dtcClear.phase == 0) {
        g_dtcClear.phase = 1;
      } else {
        g_dtcClear.active = false;
        Serial.println(F("[KWP] DTC clear complete"));
      }
    }
  }

  if (g_kwpSweep.active && (long)(now - g_kwpSweep.nextStepMs) >= 0) {
    // Targets: 0x20=Speedo (4625), 0x21=Tacho (4625), 0x22=Fuel (2718 = Bar 5 Full), 0x23=MPG/Oil (1810)
    static const uint8_t  TARGETS[4] PROGMEM = { 0x20, 0x21, 0x22, 0x23 };
    static const uint16_t MAXVALS[4] PROGMEM = { 4625, 4625, 2718, 1810 };

    uint8_t phase = g_kwpSweep.step / 4; // 0=max, 1=min, 2=release
    uint8_t idx   = g_kwpSweep.step % 4;
    uint8_t tgt   = pgm_read_byte(&TARGETS[idx]);
    uint8_t d[8]  = { 0x60, 5, 0x30, tgt, 6, 0, 0, 0 };

    if (phase == 0) {
      uint16_t raw = pgm_read_word(&MAXVALS[idx]);
      d[5] = (uint8_t)(raw >> 8);
      d[6] = (uint8_t)(raw & 0xFF);
      canSendRaw(0x6F1, 8, d);
      g_kwpSweep.nextStepMs = now + (idx == 3 ? 1200 : 100);
    } else if (phase == 1) {
      canSendRaw(0x6F1, 8, d); // 0, 0
      g_kwpSweep.nextStepMs = now + (idx == 3 ? 900 : 100);
    } else {
      d[1] = 3;
      d[4] = 0; // release control back to KOMBI
      canSendRaw(0x6F1, 8, d);
      g_kwpSweep.nextStepMs = now + 100;
    }

    g_kwpSweep.step++;
    if (g_kwpSweep.step >= 12) {
      g_kwpSweep.active = false;
      Serial.println(F("[KWP] Stepper sweep complete"));
    }
  }
}

// ============================================================================
// Mode 1: Standalone Bench Sweep (Non-blocking)
// ============================================================================

void benchSweepTick() {
  static uint32_t lastStepMs = 0;
  static uint16_t tick = 0;
  uint32_t now = millis();
  if (now - lastStepMs < 40) return;
  lastStepMs = now;

  // Triangle wave across 0..7000 RPM & 0..240 km/h over ~12 seconds (300 ticks)
  uint16_t phase = tick % 300;
  uint16_t ramp  = (phase < 150) ? phase : (300 - phase); // 0..150

  g_state.ignition      = IGN_RUN;
  g_state.rpm           = (uint16_t)(750UL + ((uint32_t)ramp * 6000UL) / 150UL);
  g_state.speedKmhX10   = (uint16_t)(((uint32_t)ramp * 2400UL) / 150UL);
  g_state.fuelTargetX10 = (uint16_t)(((uint32_t)ramp * 1000UL) / 150UL);
  g_state.fuelRateUlSec = (uint16_t)(100 + ramp * 15);
  g_state.waterTempC    = 50 + (int16_t)((ramp * 50) / 150);
  g_state.lowBeam       = true;
  g_state.backlightOn   = true;

  // Cycle indicators & lamps cleanly across segments of the sweep
  uint8_t seg = (tick / 75) % 6;
  g_state.indicators = (seg == 1) ? IND_LEFT :
                       (seg == 2) ? IND_RIGHT :
                       (seg == 3) ? IND_HAZARD : IND_OFF;
  g_state.highBeam   = (seg == 4);
  g_state.handbrake  = (seg == 5);
  g_state.frontFog   = (seg == 4 || seg == 5);

  tick++;
}

// ============================================================================
// Non-Blocking Paced Single-Frame CAN TX Queue (Zero TX bursts, Zero RX_OVR)
// ============================================================================

typedef void (*CanTaskFn)();
#define TX_QUEUE_CAP 32
static CanTaskFn s_txQueue[TX_QUEUE_CAP];
static uint8_t   s_txHead = 0;
static uint8_t   s_txTail = 0;

static void txQueuePush(CanTaskFn fn) {
  uint8_t next = (uint8_t)((s_txTail + 1U) % TX_QUEUE_CAP);
  if (next != s_txHead) {
    s_txQueue[s_txTail] = fn;
    s_txTail = next;
  }
}

static CanTaskFn txQueuePop() {
  if (s_txHead == s_txTail) return nullptr;
  CanTaskFn fn = s_txQueue[s_txHead];
  s_txHead = (uint8_t)((s_txHead + 1U) % TX_QUEUE_CAP);
  return fn;
}

void canTick() {
  static uint32_t t50       = 5;
  static uint32_t t100      = 0;
  static uint32_t t200A     = 25;
  static uint32_t t200B     = 125;
  static uint32_t t500      = 75;
  static uint32_t t1000     = 95;
  static uint32_t t2000     = 155;
  static uint32_t t5000     = 175;
  static uint32_t lastTxUs  = 0;

  uint32_t now = millis();

  if (g_state.mode == OP_BENCH_SWEEP && g_state.txMode == TX_NORMAL_ALL) {
    benchSweepTick();
  }

  // 50 ms: Tachometer RPM for smooth needle sweep
  if (now - t50 >= 50) {
    t50 = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txRpm);
    }
  }

  // 100 ms: Ignition, Speed, Vehicle Dynamics, DME, Engine Temp/MPG, LCI EPS (0x1FB)
  if (now - t100 >= 100) {
    t100 = now;
    if (g_state.txMode >= TX_WAKE_ONLY) {
      txQueuePush(txIgnition);
    }
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txWheelSpeed);
      txQueuePush(txVehicleDynamics);
      txQueuePush(txDmeStatus);
      txQueuePush(txEngineData);
      txQueuePush(txEpsKeepalive);
    }
  }

  // 200 ms Slice A: Fuel, Lights, Indicators, Handbrake, Cruise, optional Gearbox
  if (now - t200A >= 200) {
    t200A = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txFuel);
      txQueuePush(txLights);
      txQueuePush(txIndicators);
      txQueuePush(txHandbrake);
      txQueuePush(txCruiseControl);
      if (g_state.gearboxTx) {
        txQueuePush(txGearbox);
        txQueuePush(txShiftIndicator);
      }
    }
  }

  // 200 ms Slice B (+100 ms offset): ABS, Airbag, SZL, CAS keepalives
  if (now - t200B >= 200) {
    t200B = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txAbsCounter);
      txQueuePush(txAbsStatus);
      txQueuePush(txAirbagCounter);
      txQueuePush(txSteeringAngle);
      txQueuePush(txCasStatus);
    }
  }

  // 500 ms: Check-Control refresh / startup error suppression (queued individually for 2.5ms pacing)
  if (now - t500 >= 500) {
    t500 = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      if (g_state.ccCount > 0) txQueuePush(txCheckControlActive);
      if (g_state.suppressWarnings && !g_ccScan.active) txQueuePush(txCheckControlSuppress);
    }
  }

  // Paced KWP 0x30 0x22 fuel refresh (prevents 5-second KWP session drop in BOTH Studio & SimHub)
  if (g_state.kwpFuelSync && g_state.txMode == TX_NORMAL_ALL && g_state.ignition >= IGN_ON &&
      !g_state.fuelRawOverride && !g_kwpSweep.active && !g_dtcClear.active) {
    uint16_t tgtPct = (g_state.fuelTargetX10 > 1000U) ? 1000U : g_state.fuelTargetX10;
    bool due = s_forceKwpFuel ||
               (tgtPct != s_lastFuelKwpPctX10 && (now - s_lastFuelKwpMs) >= 65UL) ||
               ((now - s_lastFuelKwpMs) >= 1800UL);
    if (due) {
      static uint32_t s_lastQueueKwpMs = 0;
      if ((now - s_lastQueueKwpMs) >= 60UL) {
        s_lastQueueKwpMs = now;
        txQueuePush(txKwpFuelTick);
      }
    }
  }

  // 1000 ms: Time/Date & Bus-off health check
  if (now - t1000 >= 1000) {
    t1000 = now;
    if (++g_state.second >= 60) {
      g_state.second = 0;
      if (++g_state.minute >= 60) {
        g_state.minute = 0;
        g_state.hour = (g_state.hour + 1) % 24;
      }
    }
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txTimeDate);
    }
    canCheckHealth();
  }

  // 2000 ms: SOS keepalive
  if (now - t2000 >= 2000) {
    t2000 = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txSosKeepalive);
    }
  }

  // 5000 ms: Oil level OK
  if (now - t5000 >= 5000) {
    t5000 = now;
    if (g_state.txMode == TX_NORMAL_ALL) {
      txQueuePush(txOilLevel);
    }
  }

  // Paced dispatch: emit at most ONE CAN frame every 2.5 ms (100 kbps frame = 1.25 ms).
  // Guarantees a free MCP2515 TX buffer on every send, zero 2.5ms timeout spin-waits, and zero RX_OVR.
  uint32_t nowUs = micros();
  if ((uint32_t)(nowUs - lastTxUs) >= 2500UL) {
    CanTaskFn fn = txQueuePop();
    if (fn != nullptr) {
      lastTxUs = nowUs;
      fn();
    }
  }

  // SimHub telemetry stream failsafe: read fresh millis() after pollSerial() slices so signed delta never underflows
  uint32_t simNow = millis();
  if (g_state.simHubActive && (int32_t)(simNow - g_state.lastSimHubMs) >= (int32_t)SIMHUB_TIMEOUT_MS) {
    simHubResetState();
    Serial.println(F("[SIMHUB] Stream timeout — idle wake-only"));
  }

  tickDiagnostics();
  canPollRx();
  pollSerial();
}

// ============================================================================
// CAN RX Polling & Cluster Telemetry Decoder
// ============================================================================

void canPollRx() {
  uint8_t processed = 0;
  while (processed < 32 && CAN.checkReceive() == CAN_MSGAVAIL) {
    processed++;
    INT32U id = 0;
    INT8U  len = 0;
    INT8U  buf[16] = {0};
    if (CAN.readMsgBuf(&id, &len, buf) != CAN_OK) break;
    if (len > 8) len = 8;
    id &= 0x7FF;

    if (g_state.sniff == SNIFF_OFF) continue;

    if (g_state.sniff == SNIFF_RAW_ALL) {
      Serial.print(F("RX 0x"));
      Serial.print((uint16_t)id, HEX);
      Serial.print(F(" ["));
      Serial.print(len);
      Serial.print(F("]"));
      for (uint8_t i = 0; i < len; i++) {
        Serial.print(' ');
        if (buf[i] < 0x10) Serial.print('0');
        Serial.print(buf[i], HEX);
      }
      Serial.println();
      continue;
    }

    // SNIFF_DECODED: print meaningful changes from KOMBI without flooding
    static uint16_t last1B4Mph = 0xFFFF;
    static uint8_t  last1B4Hb  = 0xFF;
    static uint8_t  last2CARaw = 0xFF;
    static uint8_t  last338[4] = {0xFF, 0xFF, 0xFF, 0xFF};

    if (id == 0x1B4 && len >= 6) {
      // Lower 12 bits hold speed*16 (high nibble is 0xC on pre-LCI, 0xD on LCI SW 89.45.80)
      uint16_t rawSpd = (((uint16_t)(buf[1] & 0x0F)) << 8) | buf[0];
      uint16_t mph = rawSpd / 16;
      uint8_t  hb  = (buf[5] & 0x02) ? 1 : 0;
      if (mph != last1B4Mph || hb != last1B4Hb) {
        last1B4Mph = mph;
        last1B4Hb  = hb;
        Serial.print(F("[KOMBI 0x1B4] Disp="));
        Serial.print(mph);
        Serial.print(F(" mph HB="));
        Serial.println(hb ? F("ON") : F("OFF"));
      }
    } else if (id == 0x2CA && len >= 1) {
      if (buf[0] != last2CARaw) {
        last2CARaw = buf[0];
        if (buf[0] == 0xFF) {
          Serial.println(F("[KOMBI 0x2CA] OutsideTemp=OPEN (-40C / no resistor)"));
        } else {
          int16_t tempX2 = (int16_t)buf[0] - 80; // (buf[0]/2 - 40)*2
          Serial.print(F("[KOMBI 0x2CA] OutsideTemp="));
          if (tempX2 < 0) { Serial.print('-'); tempX2 = -tempX2; }
          Serial.print(tempX2 / 2);
          if (tempX2 & 1) Serial.print(F(".5"));
          Serial.println(F(" C"));
        }
      }
    } else if (id == 0x338 && len >= 4) {
      if (memcmp(buf, last338, 4) != 0) {
        memcpy(last338, buf, 4);
        Serial.print(F("[KOMBI 0x338] CC-ACK:"));
        for (uint8_t i = 0; i < len; i++) {
          Serial.print(' ');
          if (buf[i] < 0x10) Serial.print('0');
          Serial.print(buf[i], HEX);
        }
        Serial.println();
      }
    } else if ((id == 0x660 || id == 0x612) && len >= 2) {
      Serial.print(id == 0x660 ? F("[KWP 0x660]") : F("[KWP 0x612]"));
      for (uint8_t i = 0; i < len; i++) {
        Serial.print(' ');
        if (buf[i] < 0x10) Serial.print('0');
        Serial.print(buf[i], HEX);
      }
      Serial.println();
    } else if (id == 0x1D6 && len >= 2) {
      if (buf[0] != 0xC0 || buf[1] != 0x0C) {
        Serial.print(F("[MFL 0x1D6] 0x"));
        Serial.print(buf[0], HEX);
        Serial.print(F(" 0x"));
        Serial.println(buf[1], HEX);
      }
    }
  }
}
