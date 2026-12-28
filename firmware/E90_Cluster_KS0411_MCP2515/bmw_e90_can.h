#pragma once

#include <Arduino.h>
#include <stdint.h>
#include "config.h"

enum OperatingMode : uint8_t {
  OP_BENCH_SWEEP = MODE_BENCH_SWEEP,
  OP_SERIAL_CLI  = MODE_SERIAL_CLI
};

enum IndicatorState : uint8_t {
  IND_OFF    = 0,
  IND_LEFT   = 1,
  IND_RIGHT  = 2,
  IND_HAZARD = 3
};

enum IgnitionMode : uint8_t {
  IGN_OFF = 0,
  IGN_ACC = 1,
  IGN_ON  = 2,
  IGN_RUN = 3
};

enum SniffLevel : uint8_t {
  SNIFF_OFF     = 0,
  SNIFF_DECODED = 1,
  SNIFF_RAW_ALL = 2
};

enum TxMode : uint8_t {
  TX_SILENT_LISTEN = 0,  // Zero periodic CAN TX (listen-only)
  TX_WAKE_ONLY     = 1,  // Only 0x130 Terminal 15 keepalive
  TX_NORMAL_ALL    = 2   // All scheduled K-CAN frames
};

// Maximum simultaneously active Check-Control IDs refreshed on 0x592
#define MAX_CC_SLOTS 14

struct ClusterState {
  OperatingMode mode;
  SniffLevel    sniff;
  TxMode        txMode;

  IgnitionMode  ignition;
  uint16_t      rpm;             // 0..8000 RPM
  uint16_t      speedKmhX10;     // km/h * 10 (e.g. 1200 = 120.0 km/h)
  int16_t       waterTempC;      // Coolant temp (-40..150 C)
  int16_t       oilTempC;        // Oil temp (-40..160 C)
  uint16_t      fuelTargetX10;   // 0..1000 (0.0% .. 100.0%)
  uint16_t      fuelCurX10;      // Slewed fuel 0..1000
  bool          fuelRawOverride;
  bool          kwpFuelSync;     // Instant KWP 0x30 0x22 stepper sync + 0x349
  uint16_t      fuelRawL;
  uint16_t      fuelRawR;
  uint16_t      fuelRateUlSec;   // Instantaneous fuel rate (uL/s) for MPG gauge

  IndicatorState indicators;
  bool           lowBeam;        // 0x21A bit 0 + bit 2 (sidelight + backlight)
  bool           highBeam;       // 0x21A bit 1
  bool           frontFog;       // 0x21A bit 5
  bool           rearFog;        // 0x21A bit 6
  bool           brakeLight;     // 0x21A bit 7
  bool           backlightOn;    // 0x21A bit 2 independent override
  int16_t        dimmerLevel;    // 0..253 for 0x202 (-1 = don't transmit 0x202)

  bool           handbrake;      // 0x34F
  bool           shiftArrow;     // 0x2F3 manual up-arrow (if coded)
  bool           gearboxTx;      // Enable 0x1D2 gearbox + 0x2F3 shift frames when desired
  char           gear;           // 'P', 'R', 'N', 'D', or 'M'
  uint8_t        gearNum;        // 0..8 (1..8 for M1..M8)

  bool           cruiseActive;
  uint8_t        cruiseSpeed;
  bool           cruiseUse0x200;

  uint8_t        hour;
  uint8_t        minute;
  uint8_t        second;
  uint8_t        day;
  uint8_t        month;
  uint16_t       year;

  // Startup warning suppressors & Check-Control slots
  bool           suppressWarnings; // Suppresses 281 (service), 73 (EPS), 299 (SOS), etc.
  uint16_t       ccActive[MAX_CC_SLOTS];
  uint8_t        ccCount;

  // SimHub / BeamNG active telemetry failsafe tracker
  bool           simHubActive;
  uint32_t       lastSimHubMs;
};

struct FuzzState {
  bool     active;
  uint16_t canId;
  uint8_t  dlc;
  uint8_t  byteIdx;
  uint8_t  curVal;
  uint8_t  endVal;
  uint16_t intervalMs;
  uint32_t lastStepMs;
  uint8_t  baseData[8];
};

struct CcScanState {
  bool     active;
  uint16_t curId;
  uint16_t endId;
  uint16_t intervalMs;
  uint32_t lastStepMs;
};

struct DtcClearState {
  bool     active;
  uint8_t  phase;      // 0=fault mem (0x14), 1=shadow mem (0x31 0x06)
  uint8_t  moduleIdx;  // 0x00..0x8B
  uint32_t lastStepMs;
};

struct KwpSweepState {
  bool     active;
  uint8_t  step;
  uint32_t nextStepMs;
};

extern ClusterState  g_state;
extern FuzzState     g_fuzz;
extern CcScanState   g_ccScan;
extern DtcClearState g_dtcClear;
extern KwpSweepState g_kwpSweep;

// Persistent gauge calibration stored in ATmega328P EEPROM
struct GaugeCalConfig {
  uint32_t magic;              // 0x45393043 ('E90C')
  uint8_t  version;            // 2 (2010 RHD E90 62.5L 5-bar calibrated fuel LUT)
  uint16_t rpmScalePermille;   // 1000 = 1.000x (range 700..1300)
  uint16_t speedScalePermille; // 1000 = 1.000x (range 700..1300)
  uint16_t speedPulseCal;      // default SPEED_CALIBRATION (44)
  uint16_t mpgScalePermille;   // 1000 = 1.000x (range 500..1500)
  uint16_t fuelKwpPts[5];      // 0%, 25%, 50%, 75%, 100% KWP 0x30 0x22 raw steps
  uint16_t fuelCanPts[5];      // 0%, 25%, 50%, 75%, 100% CAN 0x349 raw values
  uint16_t checksum;
};

extern GaugeCalConfig g_cal;

void calLoadDefaults();
void calLoadEeprom();
void calSaveEeprom();
void calPrint();

// Core CAN lifecycle
bool canInitBus();
void canSetOneShot(bool enable);
void canTick();
void canPollRx();
void canCheckHealth();
void canPrintErrors();
bool canRunLoopbackTest();

// Direct CAN actions & Check-Control helpers
bool canSendRaw(uint16_t id, uint8_t dlc, const uint8_t* data);
void sendCheckControl(uint16_t ccId, bool on);
bool setCheckControlSlot(uint16_t ccId, bool on);
void clearAllCheckControl();
void canReleaseKwpFuel();
void canSyncKwpFuel(bool force);
bool setWarnByName(const char* name, bool on);
void printWarnNames();
void simHubTouch(bool syncKwpFuel);
void simHubApplyWarnings(uint16_t warnMask, uint8_t tpmsMask, uint8_t doorMask);
void simHubResetState();

// Diagnostic & Reverse-Engineering workflows (non-blocking)
void startFuzz(uint16_t id, uint8_t byteIdx, uint8_t startVal, uint8_t endVal, uint16_t intervalMs);
void stopFuzz();
void startCcScan(uint16_t startId, uint16_t endId, uint16_t intervalMs);
void stopCcScan();
void startDtcClear();
void startKwpSweep();

// Mode 1 standalone bench sweep tick
void benchSweepTick();

// Yield hook into serial RX parser (defined in .ino) to prevent UART FIFO overrun
void pollSerial();
