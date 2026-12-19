# BMW E90/E91 KOMBI (`SW 89.45.80`) — Master Verified K-CAN Reference

- **Generated:** 2026-12-18 04:00:02
- **Target Cluster:** BMW E90/E91 2010 RHD 320i (`Johnson Controls [HW_ID_REDACTED]`, `ZB [HW_ID_REDACTED]` / KWP `ZB [HW_ID_REDACTED]`, `HW 25`, `SW 89.45.80`)
- **Shield:** Keyestudio KS0411 (`MCP2515` + `MCP2551`, `MCP_16MHZ`, `121` 120 Ω SMD **removed** -> full bidirectional `TEC=0, REC=0`)
- **Total Cataloged K-CAN IDs:** `381` (Bench-verified + Tier 1/Tier 2 RX + 162 Real Car Dump IDs + DBC)

## Status Legend
- `VERIFIED_ON_BENCH`: Directly proven active/working on your physical cluster (`First prototype/` photos + live `COMx` Tier 1/2).
- `VERIFIED_BIDIR_RX`: Live K-CAN frames received from KOMBI after `121` resistor removal (`TEC=0, REC=0`).
- `VERIFIED_BIDIR_TX`: Bidirectional diagnostic tester request (`0x6F1`).
- `FIRMWARE_TX_CODED`: Implemented and transmitted by Uno firmware; requires cluster coding or visual test.
- `DBC_MAPPED` / `REAL_CAR_LOG_ONLY`: Mapped from E90 DBCs or real BMW E90 M3 (`veikkos`) / E64 (`peter_black`) K-CAN logs.

## Master K-CAN ID & Frame Table

| CAN ID | Signal Name | Module | Dir | DLC | Cycle (ms) | Status | Dump Cnt | Byte Layout & Formula | Notes |
|---|---|---|---|---|---:|---|---:|---|---|
| `0x0AA` | `DME_ENGINE_RPM_STATUS` | DME/DDE | TX_TO_KOMBI | 8 | 50 | **VERIFIED_ON_BENCH** | 1630 | b0=0x5F; b1=0x59; b2=0xFF; b3=0x00; b4..b5=RPM*4 (LE uint16); b6=0x80; b7=0x99 (`RPM = ((b5 << 8) | b4) / 4`) | Swept smoothly 750..6750 RPM across First prototype photos (950..4350 RPM seen). |
| `0x0C0` | `DSC_ABS_ALIVE_COUNTER` | DSC/ABS | TX_TO_KOMBI | 2/8 | 200 | **VERIFIED_ON_BENCH** | 805 | b0=0xF0..0xFF rolling; b1=0xFF (`cnt = (cnt==0xFF) ? 0xF0 : cnt+1`) | Keepalive preventing ABS timeout fault. |
| `0x0C1` | `TCU_SOS_KEEPALIVE` | TCU/ULF | TX_TO_KOMBI | 8 | 2000 | **VERIFIED_ON_BENCH** | 37 | b0=0xF0..0xFF; b1=0xFF; b2..b7=0x00 (`cnt = (cnt+1)|0xF0`) | Suppresses SOS telematics fault. |
| `0x0C4` | `SZL_STEERING_ANGLE` | SZL | TX_TO_KOMBI | 7/8 | 200 | **VERIFIED_ON_BENCH** | 815 | b0=0x83; b1..b4=0x00; b5=0xFF; b6=0xF1 (`Centered steering angle keepalive`) | Prevents steering angle / DSC fault. |
| `0x0D7` | `MRS_AIRBAG_ALIVE` | MRS/ACSM | TX_TO_KOMBI | 2/8 | 200 | **VERIFIED_ON_BENCH** | 588 | b0=rolling cnt++; b1=0xFF (`8-bit rolling alive counter`) | Keepalive preventing airbag/restraint fault. |
| `0x12F` | `DME_OPERATING_STATUS` | DME/DDE | TX_TO_KOMBI | 8 | 100 | **VERIFIED_ON_BENCH** | 21 | b0=0x3F; b1..b4=0x00; b5=0x40; b6=0x01; b7=0x00 (`Static engine-running gate flag`) | Required companion frame so KOMBI enables the instantaneous MPG sub-dial. |
| `0x130` | `CAS_TERMINAL_15_IGNITION` | CAS | TX_TO_KOMBI | 5/8 | 100 | **VERIFIED_ON_BENCH** | 1613 | b0=TermState(0x45 RUN,0x55 ON,0x41 ACC,0x00 OFF); b1=0x42; b2=0x69; b3=0x8F; b4=rolling cnt++ (`Wake-up & keepalive; b0=0x45 keeps KOMBI awake & needles active`) | First frame that woke KOMBI once MCP_16MHZ was set (IMG_002557). |
| `0x19E` | `DSC_ABS_STATUS_FRAME` | DSC/ABS | TX_TO_KOMBI | 8 | 200 | **VERIFIED_ON_BENCH** | 816 | b0=0x00; b1=0xE0; b2=((step%3)<<4)|0x03; b3=0xFC; b4=0xCC; b5..b6=0; b7=step++ (`DSC/ABS heartbeat frame`) | Keepalive suppressing DSC/DTC warning lock. |
| `0x1A0` | `DSC_VEHICLE_DYNAMICS_SPD` | DSC/ABS | TX_TO_KOMBI | 8 | 100 | **VERIFIED_ON_BENCH** | 1604 | b0..b1=0.1 km/h (12-bit LE) + dir bit 0x1000; b6=(alive<<4); b7=BMW checksum (`vRaw = kmh*10; sum=0xA0+sum(b0..b6); b7=(sum+(sum>>8)+1)&0xFF`) | Supplies OBC vehicle speed & enables MPG gauge movement alongside 0x12F+0x1D0. |
| `0x1A6` | `DSC_WHEEL_PULSE_SPEEDO` | DSC/ABS | TX_TO_KOMBI | 8 | 100 | **VERIFIED_ON_BENCH** | 1609 | b0..b1=FL, b2..b3=FR, b4..b5=RL cumulative wheel pulses (LE); b6..b7=0xF000 | 12-bit tick(+400) (`acc += kmh_x10*(1360 - SPEED_CAL); inc = acc/10000; speedCnt += inc`) | Drives speedometer needle & odometer (odometer increments continuously in km/mls). |
| `0x1D0` | `DME_TEMPS_AND_FUEL_INJ` | DME/DDE | TX_TO_KOMBI | 8 | 100 | **VERIFIED_ON_BENCH** | 1608 | b0=waterC+48; b1=oilC+48; b2=(runBits<<4)|alive; b3=0xCD; b4..b5=injTotal uL (LE); b6=0xCD; b7=0xA8 (`T_C = byte - 48; injTotal += fuelRate_uL_s * dt / 1000`) | Drives instantaneous MPG needle (verified moving in IMG_003740..003757) & hidden menu #07 temp. |
| `0x1F6` | `FRM_TURN_SIGNALS_HAZARD` | FRM | TX_TO_KOMBI | 2/8 | 200 | **VERIFIED_ON_BENCH** | 11 | b0: 0x80=Off, 0x91=Left, 0xA1=Right, 0xB1=Hazard; b1: 0xF0=Off, 0xF2/0xF1 toggle @500ms (`Toggle b1 between 0xF2 (relay click) & 0xF1 (hold) every 500 ms`) | Left arrow verified in IMG_003746; Right arrow verified in IMG_003751. |
| `0x200` | `DSC_CRUISE_PRELCI_ALT` | DSC/SZL | TX_TO_KOMBI | 8 | 200 | **VERIFIED_ON_BENCH** | 586 | b0..b1=12-bit (spd*16)|active(0x2000); b2..b7=0 (`Set speed = raw / 16`) | Verified on 2010 320i SW 89.45.80: cruisealt 1 (0x200) cleared CC-ID 26 in 0x336! Set CRUISE_USE_0X200=1. |
| `0x202` | `IHKA_KOMBI_BACKLIGHT_DIMMER` | IHKA/FRM | TX_TO_KOMBI | 2 | 1000 | **VERIFIED_ON_BENCH** | 28 | b0=brightness(0..253, 0xFE=off/auto); b1=0xFF (`PWM dimmer scale 0x00..0xFD`) | Orange dial illumination active at level 250 across sweep photos. |
| `0x21A` | `FRM_EXTERIOR_LIGHTS_STATUS` | FRM | TX_TO_KOMBI | 3/8 | 200 | **VERIFIED_ON_BENCH** | 83 | b0: 0x01=Low, 0x02=High, 0x04=Backlight, 0x20=FrontFog, 0x40=RearFog, 0x80=Brake; b1=0x00; b2=0xF7 (`Bitmask; b2=0xFB enables High-Beam Assist if coded`) | Orange backlight, Green Front Fog (IMG_003740/003757), Blue High Beam (IMG_003757) verified. |
| `0x26E` | `CAS_IGNITION_KEY_STATUS` | CAS | TX_TO_KOMBI | 8 | 200 | **VERIFIED_ON_BENCH** | 83 | 40 40 7F 50 FF FF FF FF (`Key-in-slot / terminal status`) | Accompanies 0x130 during ignition ON/RUN. |
| `0x349` | `JBE_DUAL_FUEL_SENDERS_RAW` | JBE/EKP | TX_TO_KOMBI | 5/8 | 200 | **VERIFIED_ON_BENCH** | 588 | b0..b1=Left sender (LE); b2..b3=Right sender (LE); b4=0x00 (`6-pt non-linear PROGMEM lookup (0%->625/950 to 100%->9700/8400)`) | Fuel needle verified sweeping from 0 past 1/4 in IMG_003740..003751. |
| `0x34F` | `JBE_HANDBRAKE_SWITCH` | JBE/CAS | TX_TO_KOMBI | 2/8 | 200 | **VERIFIED_ON_BENCH** | 33 | b0=0xFE(ON) / 0xFD(OFF); b1=0xFF (`Boolean state byte`) | Red PARK ((P)) LCD alert verified ON in IMG_003740. |
| `0x39E` | `CIC_TIME_DATE_SET` | CIC/CCC | TX_TO_KOMBI | 8 | 1000 | **VERIFIED_ON_BENCH** | 2 | b0=HH, b1=MM, b2=SS, b3=DD, b4=(Mo<<4)|0x0F, b5..b6=Year(LE), b7=0xF2 (`Sets KOMBI RTC clock/date`) | Verified live: time 14 35 10 + date 18 12 2026 echoed on 0x2F8 & 0x21 0x20! |
| `0x592` | `KOMBI_CHECK_CONTROL_MSG` | MULTI | TX_TO_KOMBI | 8 | 500 | **VERIFIED_ON_BENCH** | 57 | b0=0x40; b1..b2=CC-ID (LE uint16); b3=0x31(ON)/0x30(OFF); b4..b7=0xFF (`Refreshes active warnings & suppresses startup IDs (281,73,299,21,50)`) | Toggled ABS/DSC/TPMS/SERVICE icons cleanly between IMG_002557 & IMG_003744. |
| `0x1B4` | `KOMBI_DISPLAY_SPEED_HB_ECHO` | KOMBI | RX_FROM_KOMBI | 8 | 100 | **VERIFIED_BIDIR_RX** | 1359 | b0..b1=12-bit speed*16 (high nibble 0xC pre-LCI / 0xD LCI SW 89.45.80); b5&0x02=Handbrake (`mph = (((b1 & 0x0F) << 8) | b0) / 16.0; HB = (b5 & 0x02) != 0`) | Live verified after 121 removal: 0/50/100/160/234.5 km/h & HB ON/OFF match exactly. |
| `0x205` | `Acoustic_request_Kombi` | KOMBI | RX_FROM_KOMBI | 2 | 500 | **VERIFIED_BIDIR_RX** | 0 | b0=chime/status (0xF1=3s freeze chime ON, 0xF0=OFF, 0xF3/F4=HB warn); b1=0xFF (`KOMBI acoustic chime request (opendbc)`) | DBC: Acoustic_request_Kombi. Tier 2 proved 0xF1 FF fires 3.0s pulse on <= +3.0C crossing (+ F3/F4 with handbrake). |
| `0x2BA` | `Stopwatch` | KOMBI | RX_FROM_KOMBI | 5 | 5000 | **VERIFIED_BIDIR_RX** | 28 | 00 MM SS 00 00 (1s tick) + 00 00 00 00 10/20 (10s) (`KOMBI Stopwatch / 1s heartbeat (opendbc + loopybunny)`) | Verified incrementing 1s/tick (b1:b2) + 10s pulse. |
| `0x2C0` | `KOMBI_AMBIENT_LIGHT_SENSOR` | KOMBI | RX_FROM_KOMBI | 3/4 | 10000 | **VERIFIED_BIDIR_RX** | 16 | b0..b2=photodiode ambient light level (e.g. 1F 81 04 / 3F 81 0A) (`Cluster face ambient sensor`) | Live RX verified on bench: 0x2C0 [3] 1F 81 0A / 3F 81 0A. |
| `0x2CA` | `KOMBI_OUTSIDE_AIR_TEMP` | KOMBI | RX_FROM_KOMBI | 2 | 1000 | **VERIFIED_BIDIR_RX** | 170 | b0=raw temp (0x28=-20.0C .. 0x56=+3.0C .. 0x64=+10.0C .. 0xB4=+50.0C, 0xFF=open); b1=0xFF (`Temp_C = (b0 / 2.0) - 40.0 (0xFF = OPEN / < -20C limit)`) | Tier 2 B50K pot sweep verified full range -20.0C (0x28) to +50.0C (0xB4); triggers CC-ID 79 + 0x205 chime at <= +3.0C (0x56). |
| `0x2F7` | `Units_KOMBI` | KOMBI | RX_FROM_KOMBI | 4 | 100 | **VERIFIED_BIDIR_RX** | 0 | b0..b3=units & display settings (e.g. 02 D6 BA F9) (`Cluster unit settings (km/h vs mph, C vs F)`) | DBC: Units (Kombi). Live RX verified on bench. |
| `0x2F8` | `KOMBI_TIME_DATE_BROADCAST` | KOMBI | RX_FROM_KOMBI | 8 | 1000 | **VERIFIED_BIDIR_RX** | 19 | b0=HH, b1=MM, b2=SS, b3=DD, b4=(Mo<<4)|0F, b5..b6=Year(LE), b7=0xFD (`KOMBI RTC broadcast`) | Live RX verified via 0x39E AND Pin 16 SET TIME/DATE (04 4F DF 07 = 04.04.2015; SET TIME emits off-schedule :00 reset). |
| `0x311` | `Refill_quantity` | KOMBI | RX_FROM_KOMBI | 2 | 5000 | **VERIFIED_BIDIR_RX** | 10 | 00 F0 (`Fuel refill quantity (opendbc)`) | DBC: Refill_quantity. |
| `0x328` | `Relativzeit_UptimeSec` | KOMBI | RX_FROM_KOMBI | 6 | 1000 | **VERIFIED_BIDIR_RX** | 165 | b0..b3=seconds since power-on/reset (LE); b4..b5=days since 2000 (`Uptime_s = b0 | (b1 << 8) | (b2 << 16)`) | DBC: Relativzeit (Kombi). Live RX verified incrementing 1/sec. |
| `0x330` | `Range_Mileage_KOMBI` | KOMBI | RX_FROM_KOMBI | 8 | 10000 | **VERIFIED_BIDIR_RX** | 17 | b0..b2=odometer; b3=avgFuel; b4..b5=L/R; b6..b7=range*16 (LE) (`Range_km = ((b7<<8)|b6) / 16`) | DBC: Range_Mileage (Kombi) / loopybunny. Verified FF FF FF 29 0C 0D 1C 25 (594 km range / 355 mi on LCD). |
| `0x336` | `Display_check_control_message_role` | KOMBI | RX_FROM_KOMBI | 7 | 2000 | **VERIFIED_BIDIR_RX** | 10 | b0=ISO-TP idx(00/10/11); b1..b6=3x 16-bit LE CC-ID slots (0xFEFF pad) (`Active Check-Control message roll (opendbc)`) | Tier 2 verified: inserts CC-ID 79 (4F 00) for 8.0s popup on <= +3.0C crossing alongside [97, 286, 207, 73]. |
| `0x338` | `Control_display_check_control_message` | KOMBI | RX_FROM_KOMBI | 8 | 1000 | **VERIFIED_BIDIR_RX** | 3 | b0..b1=CC-ID(LE); b2=state(01=ACK,04=CHECK_VIEW,08/28=BLINK,10/12=POPUP,20=HOLD); b3=0xF0; b4=(cnt<<4)|idx; b5..b7=ISO-8859-1 text (0xFE pad) (`CC_ID = b0 | (b1 << 8); dynamic strings e.g. '+3.0°C' / '-10.0°C' in b5..b7`) | Tier 2 verified: Pin 16 1k dismiss emits state=0x01 + ~28s hold; CHECK menu emits state=0x04 across CC 97/207/73; CC 79 emits multi-frame ASCII temp. |
| `0x35C` | `Status_onboard_computer` | KOMBI | RX_FROM_KOMBI | 4 | 5000 | **VERIFIED_BIDIR_RX** | 27 | DF F0 FF 50 (`OBC status flags (opendbc)`) | DBC: Status_onboard_computer. |
| `0x35E` | `Onboard_computer_data_trip_data` | KOMBI | RX_FROM_KOMBI | 8 | 5000 | **VERIFIED_BIDIR_RX** | 32 | 00 F0 <JourneyMin> 05/24 00 91 E8 FF (`b2 increments +1 every 60.0s (out-of-cycle event)`) | Tier 2 proved b2 increments +1/min (0x04..0x28), firing ~520ms early at minute boundary. |
| `0x360` | `Data_onboard_computer_start_of_journey` | KOMBI | RX_FROM_KOMBI | 7 | 5000 | **VERIFIED_BIDIR_RX** | 27 | FD FD FF FD DF FD FF (`OBC journey start data (opendbc)`) | DBC: Data_onboard_computer_start_of_journey. |
| `0x362` | `Data_onboard_computer_average_values` | KOMBI | RX_FROM_KOMBI | 7 | 1000 | **VERIFIED_BIDIR_RX** | 29 | b0..b2 & b3..b5=OBC Average Speed & Average MPG; b6=0xEA (`OBC Average MPH/km/h & MPG (opendbc + loopybunny)`) | DBC: Data_onboard_computer_average_values. |
| `0x364` | `Data_onboard_computer_arrival` | KOMBI | RX_FROM_KOMBI | 7 | 5000 | **VERIFIED_BIDIR_RX** | 26 | FD FD FF FD DF FD FF (`OBC arrival / ETA data (opendbc)`) | DBC: Data_onboard_computer_arrival. |
| `0x366` | `Display_Kombination_external_display` | KOMBI | RX_FROM_KOMBI | 4 | 5000 | **VERIFIED_BIDIR_RX** | 31 | b0=ExtTemp((b0/2)-40C); b1=status(00/20/30/40/F0); b2=00..17; b3=0xFC (`Temp_C=(b0/2)-40; holds B4 (+50.0C) when 0x2CA=FF OPEN`) | Tier 2 B50K sweep verified -20.0C (0x28) to +50.0C (0xB4); clamps B4 F0 00 FC when 0x2CA hits FF FF. |
| `0x367` | `Control_display_of_demand_oriented_service` | KOMBI | RX_FROM_KOMBI | 7 | 2000 | **VERIFIED_BIDIR_RX** | 58 | 16 01 00 C0 00 70 E1 -> 36 06 00 C0 FF 7F E1 (`CBS service interval display (opendbc)`) | DBC: Control_display_of_demand_oriented_service. |
| `0x394` | `RDA_request_data_storage` | KOMBI | RX_FROM_KOMBI | 8 | 200 | **VERIFIED_BIDIR_RX** | 0 | b0..b7=hours/distance since last CBS service (e.g. 44 0E/00 FF..) (`Demand-oriented service data storage (opendbc + loopybunny)`) | DBC: RDA_request_data_storage. |
| `0x4E0` | `KOMBI_OSEK_NM_ALIVE_0x60` | KOMBI | RX_FROM_KOMBI | 8 | 1000 | **VERIFIED_BIDIR_RX** | 131 | b0=0x60(KOMBI node); b1=0x04; b2..b7=0xFF (`OSEK Network Management ring (0x480 + 0x60)`) | Live RX verified: 60 04 FF FF FF FF FF FF. |
| `0x5E0` | `ServicesKOMBI` | KOMBI | RX_FROM_KOMBI | 8 | 1000 | **VERIFIED_BIDIR_RX** | 82 | b0=11/8C/01; b1=FF/00/01/03; b2=81(menu event)/D5(init); b3=seq/temp (`KOMBI CBS & menu service broadcast (opendbc)`) | Tier 2 proved bursts of 01 03 81 FF FF FF FF FF (100ms x5) emit when navigating SERVICE-INFO/OIL/TIME/DATE menus! |
| `0x660` | `KWP2000_KOMBI_DIAG_RESP` | KOMBI | DIAG_RX | 8 | 0 | **VERIFIED_BIDIR_RX** | 0 | b0=0xF1(Tester); b1=ISO-TP PCI (0x0n SF / 0x10 FF / 0x2n CF); b2=SID+0x40 positive resp (`Response CAN ID = 0x600 + ECU_ADDR(0x60) = 0x660 (ISO-TP FC: 60 30 00 05 ...)`) | Live verified! Extracted 14x 0x1A IDs, 48x 0x21 IDs (incl 0x07 Pin16 mask & 0x22 thermal filter), 20x 0x22 DIDs, 13x 0x30 targets, and DTCs. |
| `0x6F1` | `KWP2000_TESTER_DIAG_REQ` | TESTER | DIAG_TX | 8 | 0 | **VERIFIED_BIDIR_TX** | 0 | b0=0x60(KOMBI); b1=len/PCI; b2=SID(0x10/0x1A/0x21/0x22/0x23/0x30/0x31/0x3E/0x14); b3=sub/tgt (`BMW KWP2000 extended addressing over K-CAN (target 0x60 -> resp 0x660)`) | Live verified 0x10(81/88), 0x1A(14 IDs), 0x21(48 LIDs incl 0x07/0x22), 0x22(20 DIDs), 0x30(13 targets), 0x18/0x14 DTCs. |
| `0x193` | `DSC_CRUISE_LCI_STATUS` | DSC/SZL | TX_TO_KOMBI | 8 | 200 | **FIRMWARE_TX_CODED** | 11 | b0=timer+=17; b1=spd(0xFE=off); b2=0xF5(mph)/0xF4(kmh)/0xF1(off); b5=0x58/0x50; b6=upd (`Set speed 1 km/h or mph per LSB; suppresses CC-ID 26`) | Default for 2009+ SW 89.45.80; toggleable to 0x200 via cruisealt 1. |
| `0x1D2` | `EGS_GEARBOX_PRNDM_DISPLAY` | EGS/DKG | TX_TO_KOMBI | 6/8 | 200 | **FIRMWARE_TX_CODED** | 833 | b0=E1(P)/D2(R)/B4(N)/78(D); b1=(gear+4)<<4; b3=(cnt<<4)|0D/0C; b4=F0/F2 (`Automatic/DCT PRND + M1..M8`) | TX active; manual-coded 320i SW 89.45.80 hides PRND unless coded. |
| `0x2F3` | `DME_MANUAL_SHIFT_ARROW` | DME | TX_TO_KOMBI | 8 | 200 | **FIRMWARE_TX_CODED** | 0 | b0=(nextGear<<4); b1=0x02(up)/0x01(down) (`Recommended gear shift arrow`) | Requires SCHALT_PKT_BC cluster coding to display. |
| `0x381` | `DME_CBS_OIL_LEVEL_STATUS` | DME | TX_TO_KOMBI | 2/8 | 5000 | **FIRMWARE_TX_CODED** | 15 | b0=0x35(mid); b1=0xF0(OK); b2=0xFF (`Oil level CBS status`) | Transmitted every 5000 ms. |
| `0x080` | `SYNC` | XXX | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 0 | State2(24|4@1+,1,0,); State1(16|8@1+,1,0,); Counter_128(28|4@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x085` | `Synchronization_SC_VDA` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0A5` | `LB_0x0A5` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | CD D5 EC C7 7E 34 0C F1 | 205 213 236 199 126 052 012 241 | Throttle and RPM |  | N | Y |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x0A9` | `Torque2` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | TORQ_AVL_SPAR_POS(52|12@1-,0.5,0,Nm); TORQ_AVL_SPAR_NEG(40|12@1-,0.5,0,Nm); TORQ_AVL_MAX(28|12@1-,0.5,0,Nm); TORQ_AVL_MIN(16|12@1-,0.5,0,Nm); ST_INFS(14|2@1+,1,0,); ST_SW_LEV_RPM(12|2@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0AC` | `WheelTorqueDrivetrain2` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0AD` | `Delay_request_ACC` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B1` | `Torque_request_steering` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B4` | `WheelTorqueDriveTrain1` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B5` | `Torque_request_EGS` | EGS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Checksum_Torque_request_EGS(0|8@1+,1,0,); Gearbox_temperature(56|8@1+,1,0,C) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B6` | `DynamicCruiseControlTorqueDemand` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | TORQ_TAR_DSC(12|12@1-,0.5,0,); Counter_182(8|4@1+,1,0,); Checksum_182(0|8@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B7` | `Torque_request_ACC` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0B8` | `DSC_0C0` | DSC | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | Counter1(0|4@1+,1,0,); Counter2(8|4@1+,1,0,); Checksum_184(0|8@1+,1,0,); Counter_184(8|4@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x0BA` | `TransmissionData` | EGS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Counter_186(48|4@1+,1,0,); Shifting(4|1@1+,1,0,); OutputShaftSpeed(24|16@1-,0.125,0,rpm); GearRatio(8|8@1+,0.05,0,); GearTar(0|4@1+,1,-4,); Checksum_186(40|8@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0BB` | `Target_torque_request` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0BC` | `Status_target_torque_conversion` | VGSG | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VGSG) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0BE` | `Alive_Counter` | ARS | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 217 | DBC opendbc_bmw_e9x_e8x_new.dbc (ARS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x0BF` | `RequestedWheelTorqueDriveTrain` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Checksum_191(0|8@1+,1,0,); Counter_191(8|4@1-,1,0,); TorqueReq(16|12@1-,0.5,350,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0C8` | `STEER_0C8` | SZL | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 792 | SteeringPosition(0|16@1-,0.0428317,0,deg); SteeringSpeed(24|16@1-,0.0428317,0,deg/s); SteeringPosition(0|16@1-,0.0428316886,0,degree); SteeringSpeed(24|16@1-,0.0428316886,0,degree/s); Counter_200(20|4@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0C9` | `SteeringWheelAngle_DSC` | SZL | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Counter_201(20|4@1+,1,0,); SteeringPositionComplementLow(24|11@1-,1,0,); SteeringPosition(0|16@1-,0.0428316886,0,deg) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0CD` | `Accelerometer2` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Counter_205(52|4@1+,1,0,); LateralAcceleration(32|16@1-,1,0,); YawRate(0|16@1-,1,0,); CRC8_205(16|16@1-,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0D1` | `ACCEL_0D1` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | LateralAcceleration(0|16@1-,1,0,); LongitudalAcceleration(32|16@1-,1,0,); Counter_209(52|4@1+,1,0,); Unknown(16|16@1-,1,0,); YawRate(0|16@1-,1,0,); PitchRate(32|16@1-,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x0D4` | `Unknown_d4` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | State1(40|8@1+,1,0,); Counter_212(52|4@1+,1,0,); Checksum_212(56|8@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0D5` | `Request_wheel_torque_brake` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0D8` | `CLU1_VDA` | VDA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0E1` | `Wheel_torque_brake` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0E2` | `DOOR_FL_0E2` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 56 | 8 | 81 FF E7 FC FF FF FF FF | 129 255 231 252 255 255 255 255 | Passenger door status Unlocked , Open |  | Y | Y | JBE (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0E3` | `CLU2_VDA` | VDA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0E6` | `DOOR_RL_0E6` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 54 | 8 | 81 FF E7 FC FF FF FF FF | 129 255 231 252 255 255 255 255 | Rear Passenger door status Unlocked , Open |  | Y | Y | JBE (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0EA` | `DOOR_FR_0EA` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 62 | 8 | 81 FF E7 FC FF FF FF FF | 129 255 231 252 255 255 255 255 | Driver door status Unlocked , Open |  | Y | Y | JBE (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0EE` | `DOOR_RR_0EE` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 54 | 8 | 81 FF E7 FC FF FF FF FF | 129 255 231 252 255 255 255 255 | Rear Driver door status Unlocked , Open |  | Y | Y |  (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0F2` | `BOOT_0F2` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 16 | 8 | F1 FF 87 C0 FF FF FF FF | 241 255 135 192 255 255 255 255 | Boot status Unlocked , release button , Open |  | Y | Y |  (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x0F4` | `CLU3_VDA` | VDA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0F7` | `lateral_dynamics_ARS_VDM` | ARS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ARS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0F9` | `Vertical_dynamics_VDM_ARS` | VDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x0FA` | `WIND_FL_0FA` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 0 | 3 | C0 00 FF | 192 000 255 | Electric Window controls (Driver controls) |  | Y |  |  (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x0FB` | `WIND_FR_0FB` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 0 | 3 | C7 FF FF | 199 255 255 | Electric Window controls (Front Passenger) | W | Y |  |  (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x0FC` | `Control_window_lifter_FATH` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 415 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x0FD` | `Control_window_lifter_BFTH` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 413 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x0FE` | `Voltage_level_sensors` | VDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x118` | `Exchange_AFS_DSC` | AFS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (AFS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x11E` | `Control_interventions_DSC_AFS` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x120` | `Status_partial_setpoints_AFS_DSC_2` | AFS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (AFS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x12A` | `Sensor_data_ROSE` | ASCM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ASCM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x12C` | `input_data_ROSE` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x135` | `FUEL_135` | EKP | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 10 | DBC nberlette_bmw_e90.dbc (EKP) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x140` | `Unknown140` | XXX | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | State(7|8@0+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x150` | `Request_1_ACC` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x153` | `Request_2_ACC` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x159` | `Object_data_ACC` | ACC_Sensor | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ACC_Sensor) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x15C` | `Status_ACC` | ACC_Sensor | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ACC_Sensor) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x15F` | `Requirement_angle_FFP` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x165` | `CLU_Status_VDA` | VDA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x172` | `Acknowledgment_request_Kombination` | CCC | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 2 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x190` | `display_ACC` | LDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (LDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x192` | `GearSelectorSwitch_1` | XXX | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 0 | Counter_402(24|4@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x194` | `CruiseControl` | SZL | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 0 | plus1mph_request(16|1@0+,1,0,); minus1mph_request(18|1@0+,1,0,); Cancel_request_up_stalk(23|1@0+,1,0,); Cancel_request_up_or_down_stalk(20|1@0+,1,0,); Resume_request(22|1@0+,1,0,); setMe_0xFC(31|8@0+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x195` | `Operation_push_button_MSA` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x198` | `GearSelectorSwitch` | GWS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | ParkButtonSecond(26|2@1+,1,0,); SideButton(28|2@1+,1,0,); SportButtonPressed(34|2@1+,1,0,); M3_button(36|2@1+,1,0,); SideButtonXOR11(30|2@1+,1,0,); param1XOR11(22|2@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1A1` | `LB_0x1A1` | E90_BUS | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 0 | 5 | BE DE 12 04 91 | 190 222 018 004 145 | Speed |  | N | Y |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x1A2` | `GEAR_1A2` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | ManualMode(50|1@0+,1,0,); Counter1(31|4@0+,1,0,); Counter2(63|4@0+,1,0,); ManualMode(50|1@0+,1,0,); Counter_418(28|4@1+,1,0,); Checksum_418(56|8@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x1A3` | `Raw_data_longitudinal_acceleration` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1A7` | `actuation_request_EMF` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1AA` | `Effect_ErgoCommander` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 1 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x1AC` | `Status_ARS_module` | ARS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ARS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1B5` | `IHKA_1B5` | IHKA | BUS_BROADCAST | 6,7 | 0 | **DBC_MAPPED** | 234 | DBC nberlette_bmw_e90.dbc (IHKA) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x1B6` | `DME_1B6` | DME | BUS_BROADCAST | 7,8 | 0 | **DBC_MAPPED** | 159 | DBC nberlette_bmw_e90.dbc (DME) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x1B8` | `Operation_ErgoCommander` | ZBE | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ZBE) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1C2` | `PDC_1C2` | PDC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 75 | PdcSensorRearLeft(0|8@1+,1,0,cm); PdcSensorRearLeftMid(8|8@1+,1,0,cm); PdcSensorRearRightMid(16|8@1+,1,0,cm); PdcSensorRearRight(24|8@1+,1,0,cm); PdcSensorFrontLeft(32|8@1+,1,0,cm); PdcSensorFrontLeftMid(40|8@1+,1,0,cm) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x1C3` | `Distance_message_2_PDC` | PDC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (PDC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1C6` | `Acoustic_message_PDC` | PDC | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 20 | DBC opendbc_bmw_e9x_e8x_new.dbc (PDC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x1D8` | `MFL_1D8` | SZL | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (SZL) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x1D9` | `Operation_pushbutton_MDrive` | SZL | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SZL) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1DA` | `Climate_control_remote_control` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1DC` | `Operation_stratification_seat_heating` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1DE` | `Air_conditioning_controls_rear` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1E0` | `Operation_air_conditioning_air_distribution_BF` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1E1` | `LB_0x1E1` | E90_BUS | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 0 | 6 | D4 F1 00 FF FF FF | 212 241 000 255 255 255 | Counter and Door Status (200mS intervals) |  | Y | Y |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x1E2` | `Operation_air_conditioning_front` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1E3` | `LIGHT_1E3` | FRM | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | InteriorLightSwitchStatus(0|1@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x1E7` | `Operation_seat_heating_seat_climate_FA` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1E8` | `Operation_seat_heating_seat_climate_BF` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1EA` | `Steering_column_adjustment_control` | IHKA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 43 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x1EB` | `Operation_active_seat_FA` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1EC` | `Operation_active_seat_BF` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1EE` | `Steering_column_switch_operation` | FRMFA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 159 | 2 | 00 FF | 000 255 | Indicator Stalk position |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x1F3` | `Operation_seat_memory_FA` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1F8` | `Operation_SHD_MDS` | FZD | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1FB` | `Status_EPS` | EPS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (EPS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1FC` | `Status_AFS` | AFS | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 215 | DBC opendbc_bmw_e9x_e8x_new.dbc (AFS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x1FD` | `Status_request_EMF_KCAN` | EMF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (EMF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x1FE` | `Crash` | ACSM | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 36 | DBC opendbc_bmw_e9x_e8x_new.dbc (ACSM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x201` | `Status_EMF_KCAN` | EMF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (EMF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x206` | `Control_Display_Shiftlights` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x20B` | `Memory_adjustment` | SM_FA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_FA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x20C` | `Steering_column_control` | SM_FA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_FA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x20D` | `Position_steering_column` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x210` | `Operation_HUD` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x211` | `Status_HUD` | HUD | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (HUD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x212` | `Height_levels_air_spring` | EHC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (EHC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x21C` | `Operation_NightVision` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x21E` | `Status_NightVision` | NVC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (NVC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x224` | `Operation_push_button_NSW` | FRMFA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FRMFA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x226` | `RLS_226` | SZL | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 14 | DBC nberlette_bmw_e90.dbc (SZL) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x228` | `Operation_special_function` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x22A` | `Status_BFS` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 10 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x22C` | `Operation_push_button_NSL` | FRMFA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FRMFA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x22E` | `Status_BFSH` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x232` | `Status_FAS` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 10 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x236` | `Status_FASH` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x23A` | `Status_radio_key` | CAS | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 5 | 4 | 00 30 00 60 | 000 048 000 096 | Remote Control Keyfob Actions |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x23B` | `Status_climate_front_extended` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x23D` | `Request_display_climate` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x23E` | `Status_Klima_Fond` | FKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x242` | `IHKA_242` | IHKA | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 21 | DBC nberlette_bmw_e90.dbc (IHKA) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x246` | `Status_air_conditioning_front_control_unit` | IHKA | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 140 | 5 | 3F F3 00 FC FF | 063 243 000 252 255 | Air Con, Demister Status |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x248` | `Status_rear_view_camera` | RFK | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RFK) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x249` | `Control_rear_view_camera` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x24A` | `Status_PDC` | PDC | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 60 | 2 | 06 FF | 006 255 | Reverse Status |  | Y |  |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x24B` | `Status_door_sensors` | FRMFA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 14 | 2 | 00 F8 | 000 248 | Door status, similar to 2FC |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x252` | `Wiper_status` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 2 | CE FF | 206 255 | Windscreen Wiper Status |  | Y |  | JBE (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x256` | `Challenge_Passive_Access` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x258` | `Status_Transmission_Passive_Access` | PGS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (PGS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x25C` | `Operation_of_climate_additional_programs` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x264` | `LB_0x264` | E90_BUS | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 0 | 6 | E1 FD 21 A2 7F 1E | 225 253 033 162 127 030 | iDrive Controller (Rotary Control) |  | Y |  | CON (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x267` | `LB_0x267` | E90_BUS | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 0 | 6 | E1 FD CC 01 DE 01 | 225 253 204 001 222 001 | iDrive Controller (Direction / Buttons) |  | Y | Y | CON (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x26D` | `Operation_blinds_MK` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x273` | `LB_0x273` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 3 | 8 | 1D E1 00 F0 FF 7F DE 04 | 029 225 000 240 255 127 222 004 | CCC / CIC Status |  | Y | N | CIC (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html + real K-CAN dumps. |
| `0x277` | `LB_0x277` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | E1 9D 04 FF | 225 157 004 255 | iDrive controller reply to 0x273 |  | Y | N | CON (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x27B` | `Status_Shiftlights` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x27D` | `Status_convertible_top_manual_convertible` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x27E` | `Status_convertible_top_convertible` | CTM | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 112 | DBC opendbc_bmw_e9x_e8x_new.dbc (CTM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x27F` | `Status_central_locking_convertible_top` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x282` | `Control_security_vehicle_2` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x284` | `Control_remote_start_safety_vehicle` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x286` | `Electrochromic_control` | FZD | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 197 | 2 | 00 FF | 000 255 | Rear View Mirror, Light sensor |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x28C` | `Pushbutton_vertical_dynamics` | GWS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (GWS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x28D` | `Operation_pushbutton_sport` | GWS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (GWS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x290` | `Control_response_hydrogen_vehicle` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x292` | `Control_high_beam_assistant` | FLA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 26 | DBC opendbc_bmw_e9x_e8x_new.dbc (FLA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x29E` | `Central_locking_control_for_security_vehicle` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x29F` | `Remote_control_FondCommander` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2A0` | `Central_locking_control` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 29 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2A2` | `Operation_of_climate_stand_functions` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2A4` | `Operation_personalization` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2A6` | `RLS_2A6` | SZL | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 158 | AutoWipers(0|1@1+,1,0,); AutoWipersOn(0|1@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x2B2` | `TPMS_2B2` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (DSC) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x2B3` | `ACCEL_2B3` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (DME) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x2B4` | `DWA_Alarm` | DWA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 2 | 00 F2 | 000 242 | Door locking (Via Remote Control) |  | Y |  |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2B6` | `Control_horn_DWA` | DWA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 85 | DBC opendbc_bmw_e9x_e8x_new.dbc (DWA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2B8` | `Operation_onboard_computer` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 6 | 31 00 F0 00 00 E3 | 049 000 240 000 000 227 | Reset Av Fuel / Speed |  | Y |  | Radio (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2B9` | `Operation_RSE` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2BD` | `Request_switching_display` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2BE` | `Switch_status_display` | VSW | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VSW) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2BF` | `Water_valve_control` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2C2` | `Temperatur_Ist_Fond` | FKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2C7` | `Display_Kombination_extended` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2CC` | `Control_monitor_rear` | RSE | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RSE) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2CE` | `Control_monitor` | CCC | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 6 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2CF` | `Status_of_auxiliary_water_pump` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 6 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D0` | `Status_Sensor_AUC` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 6 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D1` | `Status_fitting_window_V` | FZD | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 46 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D2` | `Status_pressure_refrigeration_circuit` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 15 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D3` | `Status_stratification_rear` | JBBF | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 6 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D5` | `Status_heating_rear_window` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 40 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2D6` | `Status_valve_air_conditioning_compressor` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 5 | 3 | FF FC FF | 255 252 255 | Air Conditioning Status |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2DA` | `Status_tailgate_lift` | HKL | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (HKL) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2DE` | `Switch_control_display` | VSW | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VSW) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2E2` | `Status_setting_video_night_vision` | NVC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (NVC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2E3` | `Status_setting_video_rear_view_camera` | RFK | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RFK) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2E4` | `Status_trailer` | AHM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (AHM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x2E6` | `Status_of_air_distribution_FA` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 66 | 8 | 64 00 00 FF 00 01 3F 34 | 100 000 000 255 000 001 063 052 | Climate control status ( Fan and Temp speed) |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2EA` | `Status_air_distribution_BF` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 17 | 8 | FF FF FF FF FF FF FF 34 | 255 255 255 255 255 255 255 52 | Climate control status (Passenger) |  | Y | Y |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2EE` | `Status_climate_additional_programs` | IHKA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 25 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2F0` | `Status_air_condition_functions` | IHKA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 65 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2F1` | `Status_driver_detection` | MRSZ | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 115 | DBC opendbc_bmw_e9x_e8x_new.dbc (MRSZ) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2F4` | `Air_conditioning_control_SH_ZH_auxiliary_water_pump` | IHKA | BUS_BROADCAST | 4 | 0 | **DBC_MAPPED** | 26 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x2F6` | `LIGHT_2F6` | FRM | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 28 | DBC nberlette_bmw_e90.dbc (FRM) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x2FA` | `ACSM_2FA` | ACSM | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 31 | NEW_SIGNAL_1(8|8@1+,1,0,); NEW_SIGNAL_2(0|8@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x2FC` | `DOOR_2FC` | CAS | BUS_BROADCAST | 7 | 0 | **DBC_MAPPED** | 34 | 7 | 81 01 00 FF FF FF FF | 129 001 000 255 255 255 255 | Door Status |  | Y | Y | CAS (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x300` | `Status_RSE` | RSE | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RSE) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x304` | `Status_Gang` | EGS | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 165 | DBC opendbc_bmw_e9x_e8x_new.dbc (EGS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x305` | `Operation_button_convertible_top` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x306` | `Vehicle_tilt` | FRMFA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 139 | DBC opendbc_bmw_e9x_e8x_new.dbc (FRMFA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x307` | `Operation_button_flap_convertible_top` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x308` | `Status_MSA` | DME | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 205 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x310` | `KOMBI_310` | KOMBI | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (KOMBI) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x312` | `Service_Call_Teleservice` | Kombi | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 1 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x313` | `Status_Service_Call_Teleservice` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x314` | `Status_driving_light` | FZD | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 56 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x315` | `Vehicle_mode` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 15 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x316` | `OperationPushButtonDTC` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | setMe_0x3FFF(2|14@1+,1,0,); DTC_pressed(0|1@1+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x317` | `Operation_button_parking_aids` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x318` | `Status_antennas_Passive_Access` | PGS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (PGS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x319` | `Operation_push_button_RDC` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x31A` | `Operation_button_HDC` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x31B` | `Operation_of_tailgate_interior_button` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x31C` | `Status_tire_pressure` | RDC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RDC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x31D` | `TPMS_31D` | DSC | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 30 | DBC nberlette_bmw_e90.dbc (DSC) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x321` | `Operation_button_camera_BF` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x322` | `Damper_current` | EDCK | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (EDCK) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x326` | `Status_damper_program` | VDM | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VDM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x32D` | `Display_HDC` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x32E` | `DATE_328` | KOMBI | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 139 | 8 | 00 FF 8F 63 6A 00 2E 0F | 00 255 143 099 106 000 046 015 | Internal Temp , Light and solar sensors |  | Y | Y |  (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x331` | `Programming_of_step_cruise_control` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x332` | `Driver_display_speed_range` | DME | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 13 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x335` | `FUEL_335` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (DME) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x337` | `FUEL_337` | EKP | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (EKP) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x339` | `Status_display_climate` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x33A` | `Status_Monitor_Front` | CID | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 16 | DBC opendbc_bmw_e9x_e8x_new.dbc (CID) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x33C` | `Status_Monitor_Fond_1` | CID | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CID) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x33E` | `Status_Monitor_Fond_2` | CID | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CID) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x34A` | `GPS_34A` | CCC | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 0 | 5 | 6F 15 13 FF 03 BE B5 24 | 111 021 019 255 003 190 181 036 | GPS Position |  | Y | Y | CCC (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x34B` | `Seat_back_lock_status_FA` | SM_FA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 135 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_FA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x34D` | `Status_seat_back_lock_BF` | SM_BF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 134 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_BF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x35A` | `Appointment_Condition_Based_Service` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x365` | `Status_terminal_request` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x36D` | `Setting_the_driving_dynamics_switch` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x374` | `WLTOL_374` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (DSC) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x376` | `Status_wear_lamella` | VGSG | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (VGSG) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x37D` | `Status_DKG` | DKG | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DKG) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x37E` | `Temperatur_Bremse` | DSC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DSC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x37F` | `Range_of_diesel_exhaust_gas_additive` | DDE1 | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DDE1) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x382` | `Electronic_engine_oil_dipstick_M` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x383` | `Motor_data_2` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x388` | `Vehicle_type` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x38B` | `Status_battery` | DME | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 3 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x38E` | `Start_speed` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x392` | `Status_System_AFS` | AFS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (AFS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x395` | `Coding_power_management` | CAS | BUS_BROADCAST | 5 | 0 | **DBC_MAPPED** | 2 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x398` | `Operation_chassis` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x399` | `Status_MDrive` | DME | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 16 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3A0` | `Vehicle_state` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3A3` | `Request_Remote_Services` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3A9` | `Status_motor_control_CKM` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (DME) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3AB` | `Status_Shiftlights_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3AC` | `POWER_3AC` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 12 | DBC nberlette_bmw_e90.dbc (JBBF) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x3B0` | `RGEAR_3B0` | KOMBI | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 0 | ReverseGear(6|1@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x3B1` | `GEAR_3B1` | DME | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | Counter_1(0|5@1+,1,0,); Counter_2(8|4@1+,1,0,); Checksum_946(0|8@1+,1,0,); Counter_945(8|4@1+,1,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x3B3` | `POWER_3B3` | JBBF | BUS_BROADCAST | 6 | 0 | **DBC_MAPPED** | 181 | DBC nberlette_bmw_e90.dbc (JBBF) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x3B4` | `POWER_3B4` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 102 | BatteryVoltage(7|24@0+,0.001,0,); BatteryVoltage(7|24@0+,0.001,0,) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x3B5` | `Status_water_valve` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 9 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3B6` | `Position_window_lifter_FAT` | FRMFA | BUS_BROADCAST | 2,3 | 0 | **DBC_MAPPED** | 6 | 3 | 00 FC F0 | 000 252 240 | Passenger Front Window status |  | Y | N |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3B7` | `Position_window_lifter_FATH` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 1 | 3 | 41 F5 F8 | 065 245 248 | Driver Rear Window status |  | Y | Y | JBE (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3B8` | `Position_window_regulator_BFT` | FRMFA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 3 | 3 | 00 FC F0 | 000 252 240 | Driver Front Window status |  | Y |  |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3B9` | `Position_window_regulator_BFTH` | JBBF | BUS_BROADCAST | 3 | 0 | **DBC_MAPPED** | 1 | 3 | 41 F5 F8 | 065 245 248 | Passenger Rear Window status |  | Y |  | JBE (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3BA` | `Position_SHD` | FZD | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3BC` | `Position_window_lifter_security_vehicle` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3BD` | `Status_consumer_shutdown` | FRMFA | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 31 | DBC opendbc_bmw_e9x_e8x_new.dbc (FRMFA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3BE` | `POWER_3BE` | JBBF | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 18 | DBC nberlette_bmw_e90.dbc (JBBF) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc + real K-CAN dumps. |
| `0x3BF` | `Position_window_rear_window` | CTM | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 1 | DBC opendbc_bmw_e9x_e8x_new.dbc (CTM) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3C0` | `Configuration_FAS` | SM_FA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_FA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3C1` | `Configuration_BFS` | SM_BF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_BF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3C4` | `Status_EDCK_CKM` | JBBF | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (JBBF) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3C7` | `Access_radio` | RAD1 | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RAD1) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3C8` | `Operation_push_button_radio` | RAD1 | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (RAD1) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3CE` | `Radio_audio_control_interface_display` | ACI | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ACI) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3CF` | `Acknowledgment_access_radio_audio_control_interface` | ACI | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (ACI) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D3` | `Status_solar_sensor` | FZD | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D4` | `Configuration_of_central_locking_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D5` | `Status_central_locking_CKM` | CAS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CAS) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D6` | `Configuration_DWA_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D7` | `Status_DWA_CKM` | FZD | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D8` | `Configuration_RLS_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3D9` | `Status_RLS_CKM` | FZD | BUS_BROADCAST | 2 | 0 | **DBC_MAPPED** | 3 | DBC opendbc_bmw_e9x_e8x_new.dbc (FZD) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x3DA` | `Configuration_of_memory_positions_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3DB` | `Status_memory_positions_CKM` | SM_FA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (SM_FA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3DC` | `Configuration_light_CKM` | Kombi | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (Kombi) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3DD` | `Status_light_CKM` | FRMFA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (FRMFA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3DE` | `Configuration_Climate_CKM` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3DF` | `Status_Klima_CKM` | IHKA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (IHKA) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3E2` | `Configuration_of_tailgate_CKM` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3E3` | `Status_tailgate_CKM` | HKL | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (HKL) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3E4` | `Configuration_rear_view_camera_CKM` | CCC | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (CCC) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x3EF` | `OBD_3EF` | DIA | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC nberlette_bmw_e90.dbc (DIA) (`DBC_SIGNALS`) | Imported from nberlette_bmw_e90.dbc. |
| `0x480` | `NetworkManagment1` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 129 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x492` | `NetworkManagment2` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x497` | `NetworkManagment3` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x498` | `NetworkManagment4` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x4A9` | `NetworkManagment5` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x4DE` | `GWS_ShiftLeverHeartbeat` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | IgnOff(12|1@0+,1,0,) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x580` | `ServicesKGM` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 50 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x581` | `LB_0x581` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 20 | 8 | 40 4D 00 28 FF FF FF FF | 064 077 000 040 255 255 255 255 | Seatbelt Status |  | Y |  |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html + real K-CAN dumps. |
| `0x598` | `ServicesDKG` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x5A9` | `ServicesDSC` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 17 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x5F2` | `ServicesKBM` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 31 | DBC opendbc_bmw_e9x_e8x_new.dbc (XXX) (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc + real K-CAN dumps. |
| `0x600` | `LB_0x600` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 09 | 241 016 031 090 128 000 000 009 | JBBF, Junction Box Module |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x601` | `LB_0x601` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 09 | 241 016 031 090 128 000 000 009 | MRS, Airbag |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x617` | `LB_0x617` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 09 | 241 016 031 090 128 000 000 009 | EKP, |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x629` | `Unknown_629` | XXX | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 09 | 241 016 031 090 128 000 000 009 | ABS, DSC |  (`DBC_SIGNALS`) | Imported from opendbc_bmw_e9x_e8x_new.dbc. |
| `0x640` | `LB_0x640` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | CAS. CAS ELV. car access sytem |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x641` | `LB_0x641` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | DWA, AntiTheft Alarm System. |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x650` | `LB_0x650` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | SINE, Siren And Tilt Sensor. |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x656` | `LB_0x656` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | FZD, functional roof sensor |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x664` | `LB_0x664` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | PDC, Rear Parking Sensors |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x672` | `LB_0x672` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | FRM, Footwell module |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x678` | `LB_0x678` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 0 | 8 | F1 10 1F 5A 80 00 00 06 | 241 016 031 090 128 000 000 006 | KLIMA, Climate control. |  (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html. |
| `0x7C3` | `LB_0x7C3` | E90_BUS | BUS_BROADCAST | 8 | 0 | **DBC_MAPPED** | 29 | 8 | xx xx xx xx xx xx xx xx | xxx xxx xxx xxx xxx xxx xxx xxx | Keyfob (security, comfort and CBS data) |  | Y |  | CAS (`DBC_SIGNALS`) | Imported from loopybunny_k_can.html + real K-CAN dumps. |
| `0x0A8` | `DME_TORQUE_CLUTCH` | DME/DDE | BUS_BROADCAST | 8 | 100 | **REAL_CAR_LOG_ONLY** | 1588 | b0..b7=engine torque, clutch & starter state (`DME drivetrain torque frame`) | Observed 1588 times across e90_m3 & e64 dumps. |
| `0x0CE` | `DSC_WHEEL_SPEEDS_4CH` | DSC/ABS | BUS_BROADCAST | 8 | 100 | **REAL_CAR_LOG_ONLY** | 1588 | 4x 16-bit individual wheel speeds (`Individual wheel velocity telemetry`) | Observed 1588 times across e90_m3 & e64 dumps. |
| `0x175` | `DSC_BRAKE_PRESSURE_STATUS` | DSC/ABS | BUS_BROADCAST | 3 | 100 | **REAL_CAR_LOG_ONLY** | 1154 | b0..b2=brake pressure / hill hold (`DSC hydraulic line status`) | Observed 1154 times in e90_m3 dump. |
| `0x1D6` | `MFL_STEERING_WHEEL_BUTTONS` | SZL/MFL | RX_FROM_KOMBI | 2 | 1000 | **REAL_CAR_LOG_ONLY** | 159 | b0=0xC0 idle, buttons in b0/b1; b1=0x0C idle (`Steering wheel button bitmask`) | Decoded in firmware & logger (sent by SZL/MFL on full car bus). |
| `0x2AE` | `KCAN_BUS_FRAME_0x2AE` | VEHICLE_BUS | BUS_BROADCAST | 2 | 0 | **REAL_CAR_LOG_ONLY** | 4 | See sample_payload from real E90/E64 K-CAN dump (`RAW_HEX`) | Captured in real BMW E90 M3 / E64 K-CAN logs. |
| `0x32A` | `KCAN_BUS_FRAME_0x32A` | VEHICLE_BUS | BUS_BROADCAST | 2 | 0 | **REAL_CAR_LOG_ONLY** | 19 | See sample_payload from real E90/E64 K-CAN dump (`RAW_HEX`) | Captured in real BMW E90 M3 / E64 K-CAN logs. |
| `0x356` | `KCAN_BUS_FRAME_0x356` | VEHICLE_BUS | BUS_BROADCAST | 2 | 0 | **REAL_CAR_LOG_ONLY** | 4 | See sample_payload from real E90/E64 K-CAN dump (`RAW_HEX`) | Captured in real BMW E90 M3 / E64 K-CAN logs. |
| `0x357` | `KCAN_BUS_FRAME_0x357` | VEHICLE_BUS | BUS_BROADCAST | 2 | 0 | **REAL_CAR_LOG_ONLY** | 4 | See sample_payload from real E90/E64 K-CAN dump (`RAW_HEX`) | Captured in real BMW E90 M3 / E64 K-CAN logs. |
| `0x358` | `KCAN_BUS_FRAME_0x358` | VEHICLE_BUS | BUS_BROADCAST | 2 | 0 | **REAL_CAR_LOG_ONLY** | 4 | See sample_payload from real E90/E64 K-CAN dump (`RAW_HEX`) | Captured in real BMW E90 M3 / E64 K-CAN logs. |
| `0x380` | `CAS_VIN_ASCII_BROADCAST` | CAS | BUS_BROADCAST | 7 | 10000 | **REAL_CAR_LOG_ONLY** | 4 | b0..b6=7 ASCII chars of VIN tail (`ASCII string`) | Sample in e90_m3: 'ABCDEFG' anonymized. |
| `0x481` | `OSEK_NM_ALIVE_NODE_0x481` | NM_0x01 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 94 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4A4` | `OSEK_NM_ALIVE_NODE_0x4A4` | NM_0x24 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 128 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4C0` | `OSEK_NM_ALIVE_NODE_0x4C0` | NM_0x40 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 129 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4C1` | `OSEK_NM_ALIVE_NODE_0x4C1` | NM_0x41 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 35 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4C3` | `OSEK_NM_ALIVE_NODE_0x4C3` | NM_0x43 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 35 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4D6` | `OSEK_NM_ALIVE_NODE_0x4D6` | NM_0x56 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 95 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4DF` | `OSEK_NM_ALIVE_NODE_0x4DF` | NM_0x5F | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 80 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4E2` | `OSEK_NM_ALIVE_NODE_0x4E2` | NM_0x62 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 128 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4E4` | `OSEK_NM_ALIVE_NODE_0x4E4` | NM_0x64 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 113 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4E5` | `OSEK_NM_ALIVE_NODE_0x4E5` | NM_0x65 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 34 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4E7` | `OSEK_NM_ALIVE_NODE_0x4E7` | NM_0x67 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 127 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4ED` | `OSEK_NM_ALIVE_NODE_0x4ED` | NM_0x6D | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 93 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4EE` | `OSEK_NM_ALIVE_NODE_0x4EE` | NM_0x6E | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 93 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4F0` | `OSEK_NM_ALIVE_NODE_0x4F0` | NM_0x70 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 35 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4F2` | `OSEK_NM_ALIVE_NODE_0x4F2` | NM_0x72 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 129 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4F3` | `OSEK_NM_ALIVE_NODE_0x4F3` | NM_0x73 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 36 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x4F8` | `OSEK_NM_ALIVE_NODE_0x4F8` | NM_0x78 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 129 | b0=ring_next; b1=nm_state(0x42/0x52); b2=0xFE/0xFF; b3=0x01; b4..b7=opt (`RAW_HEX`) | OSEK Network Management wake/sleep ring frame in real K-CAN dumps. |
| `0x596` | `CHECK_CONTROL_OR_CBS_0x596` | ECU_0x16 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 1 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5C0` | `CHECK_CONTROL_OR_CBS_0x5C0` | ECU_0x40 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 85 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5C1` | `CHECK_CONTROL_OR_CBS_0x5C1` | ECU_0x41 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 6 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5D6` | `CHECK_CONTROL_OR_CBS_0x5D6` | ECU_0x56 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 10 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5E2` | `CHECK_CONTROL_OR_CBS_0x5E2` | ECU_0x62 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 5 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5F0` | `CHECK_CONTROL_OR_CBS_0x5F0` | ECU_0x70 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 11 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5F3` | `CHECK_CONTROL_OR_CBS_0x5F3` | ECU_0x73 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 1 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x5F8` | `CHECK_CONTROL_OR_CBS_0x5F8` | ECU_0x78 | BUS_BROADCAST | 8 | 0 | **REAL_CAR_LOG_ONLY** | 41 | b0..b7=Check-Control / CBS / Service telemetry (`RAW_HEX`) | Service / Check-Control / CBS status frame observed in real K-CAN dumps. |
| `0x612` | `KWP2000_DME_DIAG_RESP` | DME | DIAG_RX | 8 | 0 | **REAL_CAR_LOG_ONLY** | 0 | b0=0xF1; b1=len; b2=SID+0x40 (`Response CAN ID = 0x600 + 0x12 (DME/DDE)`) | DME diag response ID (KOMBI responds on 0x660, not 0x612). |

## Check-Control IDs (`0x592`)

| CC-ID | CLI Alias | Description | Severity | Status |
|---:|---|---|---|---|
| 19 | `boot` | Boot / Tailgate Open | AMBER | FIRMWARE_NAMED |
| 21 | `-` | Fix Car / Workshop | AMBER | FIRMWARE_SUPPRESSED |
| 24 | `-` | Yellow General Warning | AMBER | SOURCE_REF |
| 26 | `-` | Cruise Control Fault | AMBER | SUPPRESSED_BY_0X193 |
| 28 | `oillow` | Engine Oil Level Low | AMBER | FIRMWARE_NAMED |
| 31 | `emissions` | Check Engine (Emissions) | AMBER | FIRMWARE_NAMED |
| 34 | `checkeng` | Check Engine (Half-Power/MIL) | AMBER | FIRMWARE_NAMED |
| 35 | `-` | DTC Triangle Double Excl | AMBER | SOURCE_REF |
| 36 | `-` | DSC Triangle Double | AMBER | SOURCE_REF |
| 37 | `triangle_y` | Yellow Warning Triangle | AMBER | FIRMWARE_NAMED |
| 39 | `overheat_r` | Engine Overheat Red | RED | FIRMWARE_NAMED |
| 40 | `-` | Press Foot Brake to Start | AMBER | SOURCE_REF |
| 41 | `triangle_r` | Red Warning Triangle | RED | FIRMWARE_NAMED |
| 42 | `abs` | ABS + DSC + Brake Triad | AMBER | VERIFIED_ON_BENCH |
| 43 | `-` | Suspension Warning | AMBER | SOURCE_REF |
| 49 | `-` | Diesel Particulate Filter | AMBER | SOURCE_REF |
| 50 | `tire_y` | Tire Pressure Low Yellow | AMBER | VERIFIED_ON_BENCH |
| 62 | `-` | Speed Limit Red | RED | SOURCE_REF |
| 63 | `tire_r` | Flat Tire Red | RED | FIRMWARE_NAMED |
| 69 | `cruise` | Cruise Control Warning | AMBER | FIRMWARE_NAMED |
| 73 | `steering` | Steering / EPS Fault | AMBER | VERIFIED_ON_BENCH |
| 78 | `-` | Speed Limit Yellow | AMBER | SOURCE_REF |
| 79 | `cold` | Cold Weather / Ice Warning | AMBER | VERIFIED_ON_BENCH |
| 97 | `mrs_airbag` | Multiple Restraint System (MRS/Airbag) | RED | VERIFIED_ON_BENCH |
| 104 | `-` | Gearbox Temp Yellow | AMBER | SOURCE_REF |
| 105 | `-` | Gearbox Temp Red | RED | SOURCE_REF |
| 139 | `-` | Tire FL Deflated | RED | SOURCE_REF |
| 140 | `-` | Tire RR Deflated | RED | SOURCE_REF |
| 141 | `-` | Tire RL Deflated | RED | SOURCE_REF |
| 143 | `-` | Tire FR Deflated | RED | SOURCE_REF |
| 147 | `tire_all` | All Tires Pressure Warning | RED | FIRMWARE_NAMED |
| 161 | `battery_y` | Battery / Charging Yellow | AMBER | FIRMWARE_NAMED |
| 162 | `-` | Alarm Exclamation | AMBER | SOURCE_REF |
| 166 | `coolant` | Coolant Level Low | AMBER | FIRMWARE_NAMED |
| 169 | `-` | Exclamation Mark Yellow | AMBER | SOURCE_REF |
| 184 | `-` | DTC Double Blinking | AMBER | SOURCE_REF |
| 207 | `ctrl_elec` | Central Electronics Failure (Car on Lift) | RED | VERIFIED_ON_BENCH |
| 212 | `oilred` | Oil Pressure Low Red | RED | FIRMWARE_NAMED |
| 213 | `battery_r` | Battery / Alternator Red | RED | FIRMWARE_NAMED |
| 215 | `dsc` | DSC Dynamic Stability | AMBER | VERIFIED_ON_BENCH |
| 244 | `-` | Foot on Brake Symbol | AMBER | SOURCE_REF |
| 257 | `overheat_y` | Engine Overheat Yellow | AMBER | FIRMWARE_NAMED |
| 275 | `fuel` | Low Fuel Reserve | AMBER | FIRMWARE_NAMED |
| 281 | `service` | Service Car on Lift | RED/AMBER | VERIFIED_ON_BENCH |
| 282 | `-` | ACC Car Ahead Yellow | AMBER | SOURCE_REF |
| 283 | `-` | ACC Car Ahead Red | RED | SOURCE_REF |
| 286 | `-` | KOMBI Init Alert (Bench Active) | AMBER | VERIFIED_ON_BENCH |
| 288 | `gearbox` | Gearbox Fault Yellow | AMBER | FIRMWARE_NAMED |
| 299 | `sos` | SOS Telematics Fault | AMBER | FIRMWARE_SUPPRESSED |
| 302 | `-` | Car Can Roll (No P) | RED | SOURCE_REF |
| 308 | `brakered` | Brake Fluid / System Red | RED | FIRMWARE_NAMED |
| 349 | `-` | Auto Gearbox Yellow | AMBER | SOURCE_REF |
| 353 | `brakehot` | Brakes Overheated | AMBER | FIRMWARE_NAMED |
| 357 | `-` | DTC Symbol Only | AMBER | VERIFIED_ON_BENCH |
| 446 | `flag` | Checkered Flag Icon | AMBER | FIRMWARE_NAMED |
| 508 | `alarm` | Alarm / Beacon Symbol | RED | FIRMWARE_NAMED |
| 640 | `-` | AdBlue Refill Red | RED | SOURCE_REF |
| 643 | `-` | AdBlue Refill Yellow | AMBER | SOURCE_REF |
| 673 | `dscoff` | DSC Disabled Symbol | AMBER | FIRMWARE_NAMED |
| 715 | `door_l` | Left Door Open | RED | FIRMWARE_NAMED |
| 716 | `door_r` | Right Door Open | RED | FIRMWARE_NAMED |
