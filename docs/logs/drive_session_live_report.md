# BMW E90 KOMBI Live BeamNG + SimHub + OutGauge + K-CAN Drive Session Report

- **Generated:** `2026-12-27T21:23:22`
- **Session Folder:** `<WORKSPACE> server for siglent\Projects\BMW E90 Cluster\logs\drive_session_live`
- **Database:** `session.db`

## 1. Capture Totals Across All 4 Streams
| Stream / Table | Rows Captured | File |
|---|---:|---|
| `can_frames` | 3467 | [`can_frames.csv`](can_frames.csv) |
| `button_events` | 3262 | [`button_events.csv`](button_events.csv) |
| `simhub_frames` | 4132 | [`simhub_frames.csv`](simhub_frames.csv) |
| `outgauge_frames` | 15560 | [`outgauge_frames.csv`](outgauge_frames.csv) |
| `tx_frames` | 8238 | [`tx_frames.csv`](tx_frames.csv) |
| `anomalies` | 94 | [`anomalies.csv`](anomalies.csv) |

## 2. Telemetry Summary & Range Observed
- **SimHub Frames:** `4132` | **Max Speed:** `117.5 km/h` | **Max RPM:** `8193.3046875` | **Min Fuel:** `95.4%` | **Max Coolant:** `92.4 C`
- **Cluster Speed Echo (`0x1B4`) Frames:** `787`

## 3. Observed BMW E90 K-CAN RX IDs
| CAN ID | Signal Name | Count | First (s) | Last (s) | Sample Decoded |
|---|---|---:|---:|---:|---|
| `FW_MSG` | ArduinoMsg | 1038 | 0.88 | 259.31 | `================================================` |
| `0x660` | KWP2000_KOMBI_DIAG_RESP | 927 | 1.99 | 79.38 | `KWP2000 Diag RX: F1 02 70 22 00 00 00 00` |
| `0x1B4` | KOMBI_DISPLAY_SPEED_HB_ECHO | 787 | 1.97 | 80.73 | `SpeedEcho=0.0 mph (0 km/h) | Handbrake=OFF` |
| `0x2CA` | KOMBI_OUTSIDE_AIR_TEMP | 96 | 1.97 | 79.94 | `OutsideTemp=+6.0 °C (raw 0x5C)` |
| `0x2F8` | KOMBI_TIME_DATE_BROADCAST | 89 | 1.95 | 79.95 | `KOMBI RTC=21:18:43 27.12.2026` |
| `0x328` | Relativzeit_UptimeSec | 85 | 1.95 | 80.05 | `Uptime=31928s | DaysSince2000=65535` |
| `0x4E0` | KOMBI_OSEK_NM_ALIVE_0x60 | 78 | 1.94 | 79.94 | `KOMBI OSEK NM Alive node=0x60 state=0x04` |
| `0x338` | Control_display_check_control_message | 60 | 2.11 | 80.52 | `CC=207 state=ACK` |
| `0x5E0` | ServicesKOMBI | 55 | 1.94 | 76.86 | `Pin16/Menu Event: b2=0x80 b3=0xFF` |
| `0x205` | Acoustic_request_Kombi | 32 | 19.59 | 80.80 | `0xF0 (Chime OFF / Quiet)` |
| `0x367` | Control_display_of_demand_oriented_service | 29 | 3.84 | 65.91 | `Raw [7] 16 01 00 C0 00 70 E1` |
| `0x336` | Display_check_control_message_role | 27 | 3.42 | 79.31 | `ActiveCC Page 0x00 -> [207]` |
| `0x366` | Display_Kombination_external_display | 23 | 6.95 | 76.95 | `ExtDisplayTemp=+6.0 °C | status=0x90` |
| `0x202` | IHKA_KOMBI_BACKLIGHT_DIMMER | 19 | 16.17 | 77.48 | `Backlight Echo Dimmer=126 (0x7E)` |
| `0x35E` | Onboard_computer_data_trip_data | 19 | 1.95 | 79.47 | `Raw [8] 00 F0 12 01 00 91 E8 FF` |
| `0x362` | Data_onboard_computer_average_values | 19 | 1.95 | 76.97 | `Raw [7] 93 F0 04 93 F0 04 EA` |
| `0x2BA` | Stopwatch | 16 | 1.94 | 76.05 | `Stopwatch 00m:00s` |
| `0x35C` | Status_onboard_computer | 15 | 6.94 | 76.94 | `Raw [4] DF F0 FF 50` |
| `0x360` | Data_onboard_computer_start_of_journey | 15 | 6.95 | 76.95 | `Raw [7] FD FD FF FD DF FD FF` |
| `0x2C0` | KOMBI_AMBIENT_LIGHT_SENSOR | 12 | 1.94 | 77.55 | `Ambient Photodiode b0=0x1F b1=0x81 b2=0x04` |
| `0x330` | Range_Mileage_KOMBI | 9 | 3.72 | 74.70 | `Odo=16777215 km | Range=608 km` |
| `0x394` | RDA_request_data_storage | 6 | 2.05 | 3.41 | `Raw [8] 44 00 FF FF FF FF FF FF` |
| `0x2F7` | Units_KOMBI | 4 | 2.61 | 2.98 | `Raw [4] 02 D6 BA F9` |
| `0x312` | Service_Call_Teleservice | 4 | 16.16 | 77.38 | `Raw [2] F8 FF` |
| `0x364` | Data_onboard_computer_arrival | 2 | 56.95 | 61.95 | `Raw [7] FD FD FF FD DF FD FF` |
| `0x033` | CAN_0x033 | 1 | 79.52 | 79.52 | `Raw [8] 19 01 02 F0 00 FE FE FE` |

## 4. Button / Control Events Observed (First 150)
| Elapsed (s) | Source | Control / Key | Old -> New |
|---:|---|---|---|
| 0.875 | OutGauge | `showLights` | `None` -> `0x0200` |
| 16.000 | SimHub_HTTP | `LowBeamActive` | `1` -> `0` |
| 16.000 | SimHub_HTTP | `HeadlightsActive` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `ignitionLevel` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `lights_state` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `lights` | `1` -> `0.262144` |
| 16.047 | BeamNG_MCP | `lowbeam` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `lowhighbeam` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `fog` | `1` -> `0` |
| 16.047 | BeamNG_MCP | `foglight_filament` | `1` -> `0.53949013659507` |
| 16.156 | BeamNG_MCP | `lights` | `0.262144` -> `0.014411518807586` |
| 16.156 | BeamNG_MCP | `foglight_filament` | `0.53949013659507` -> `0.16659077050944` |
| 16.297 | BeamNG_MCP | `lights` | `0.014411518807586` -> `0.00040564819207303` |
| 16.297 | BeamNG_MCP | `foglight_filament` | `0.16659077050944` -> `0.046647266604018` |
| 16.422 | BeamNG_MCP | `lights` | `0.00040564819207303` -> `9.1343852333181e-06` |
| 16.422 | BeamNG_MCP | `foglight_filament` | `0.046647266604018` -> `0.013144980772749` |
| 16.531 | BeamNG_MCP | `lights` | `9.1343852333181e-06` -> `2.5711008708144e-07` |
| 16.531 | BeamNG_MCP | `foglight_filament` | `0.013144980772749` -> `0.0042498404837562` |
| 16.641 | BeamNG_MCP | `lights` | `2.5711008708144e-07` -> `5.7896044618658e-09` |
| 16.641 | BeamNG_MCP | `foglight_filament` | `0.0042498404837562` -> `0.0013143921577608` |
| 16.750 | BeamNG_MCP | `lights` | `5.7896044618658e-09` -> `2.5462949704181e-10` |
| 16.750 | BeamNG_MCP | `foglight_filament` | `0.0013143921577608` -> `0.00050266424981241` |
| 16.860 | BeamNG_MCP | `lights` | `2.5462949704181e-10` -> `1.1198723710889e-11` |
| 16.860 | BeamNG_MCP | `foglight_filament` | `0.00050266424981241` -> `0.00019313266133366` |
| 16.969 | BeamNG_MCP | `lights` | `1.1198723710889e-11` -> `4.9252507745493e-13` |
| 16.969 | BeamNG_MCP | `foglight_filament` | `0.00019313266133366` -> `7.3516373848852e-05` |
| 17.094 | BeamNG_MCP | `lights` | `4.9252507745493e-13` -> `1.3863348470604e-14` |
| 17.094 | BeamNG_MCP | `foglight_filament` | `7.3516373848852e-05` -> `2.467142568875e-05` |
| 17.219 | BeamNG_MCP | `lights` | `1.3863348470604e-14` -> `3.121748550316e-16` |
| 17.219 | BeamNG_MCP | `foglight_filament` | `2.467142568875e-05` -> `7.8470095560703e-06` |
| 17.344 | BeamNG_MCP | `lights` | `3.121748550316e-16` -> `7.0295528039737e-18` |
| 17.344 | BeamNG_MCP | `foglight_filament` | `7.8470095560703e-06` -> `2.3820877947495e-06` |
| 17.469 | BeamNG_MCP | `lights` | `7.0295528039737e-18` -> `1.5829145694279e-19` |
| 17.469 | BeamNG_MCP | `foglight_filament` | `2.3820877947495e-06` -> `6.966638034395e-07` |
| 17.578 | BeamNG_MCP | `lights` | `1.5829145694279e-19` -> `3.5644067325173e-21` |
| 17.578 | BeamNG_MCP | `foglight_filament` | `6.966638034395e-07` -> `2.0952095025022e-07` |
| 17.688 | BeamNG_MCP | `lights` | `3.5644067325173e-21` -> `1.5676426594104e-22` |
| 17.688 | BeamNG_MCP | `foglight_filament` | `2.0952095025022e-07` -> `7.6477489948114e-08` |
| 17.797 | BeamNG_MCP | `lights` | `1.5676426594104e-22` -> `6.8945653288775e-24` |
| 17.797 | BeamNG_MCP | `foglight_filament` | `7.6477489948114e-08` -> `2.7528625400903e-08` |
| 17.906 | BeamNG_MCP | `lights` | `6.8945653288775e-24` -> `1.9406476153759e-25` |
| 17.906 | BeamNG_MCP | `foglight_filament` | `2.7528625400903e-08` -> `8.8587513773327e-09` |
| 18.016 | BeamNG_MCP | `lights` | `1.9406476153759e-25` -> `8.5350584740862e-27` |
| 18.016 | BeamNG_MCP | `foglight_filament` | `8.8587513773327e-09` -> `3.3564190624184e-09` |
| 18.141 | BeamNG_MCP | `lights` | `8.5350584740862e-27` -> `2.4024053852175e-28` |
| 18.141 | BeamNG_MCP | `foglight_filament` | `3.3564190624184e-09` -> `1.0953129611049e-09` |
| 18.250 | BeamNG_MCP | `lights` | `2.4024053852175e-28` -> `5.4097359988292e-30` |
| 18.250 | BeamNG_MCP | `foglight_filament` | `1.0953129611049e-09` -> `3.2333527175637e-10` |
| 18.375 | BeamNG_MCP | `lights` | `5.4097359988292e-30` -> `1.9033816428516e-31` |
| 18.375 | BeamNG_MCP | `foglight_filament` | `3.2333527175637e-10` -> `1.1030237673356e-10` |
| 18.500 | BeamNG_MCP | `lights` | `1.9033816428516e-31` -> `5.3575430359313e-33` |
| 18.500 | BeamNG_MCP | `foglight_filament` | `1.1030237673356e-10` -> `3.4357285206038e-11` |
| 18.625 | BeamNG_MCP | `lights` | `5.3575430359313e-33` -> `1.2064114410121e-34` |
| 18.625 | BeamNG_MCP | `foglight_filament` | `3.4357285206038e-11` -> `9.9550705970178e-12` |
| 18.735 | BeamNG_MCP | `lights` | `1.2064114410121e-34` -> `3.3957463226235e-36` |
| 18.735 | BeamNG_MCP | `foglight_filament` | `9.9550705970178e-12` -> `3.1590628816952e-12` |
| 18.860 | BeamNG_MCP | `lights` | `3.3957463226235e-36` -> `1.4934650266808e-37` |
| 18.860 | BeamNG_MCP | `foglight_filament` | `3.1590628816952e-12` -> `1.137127522714e-12` |
| 18.969 | BeamNG_MCP | `lights` | `1.4934650266808e-37` -> `3.3629842688253e-39` |
| 18.969 | BeamNG_MCP | `foglight_filament` | `1.137127522714e-12` -> `3.2492924441855e-13` |
| 19.063 | BeamNG_MCP | `lights` | `3.3629842688253e-39` -> `1.4790561230405e-40` |
| 19.063 | BeamNG_MCP | `foglight_filament` | `3.2492924441855e-13` -> `1.1805372078732e-13` |
| 19.172 | BeamNG_MCP | `lights` | `1.4790561230405e-40` -> `6.5049576216653e-42` |
| 19.172 | BeamNG_MCP | `foglight_filament` | `1.1805372078732e-13` -> `4.3902029546599e-14` |
| 19.297 | BeamNG_MCP | `lights` | `6.5049576216653e-42` -> `2.8609106172844e-43` |
| 19.297 | BeamNG_MCP | `foglight_filament` | `4.3902029546599e-14` -> `1.6174845536033e-14` |
| 19.422 | BeamNG_MCP | `lights` | `2.8609106172844e-43` -> `8.052747493714e-45` |
| 19.422 | BeamNG_MCP | `foglight_filament` | `1.6174845536033e-14` -> `4.9916431291029e-15` |
| 19.531 | BeamNG_MCP | `lights` | `8.052747493714e-45` -> `1.8133175306e-46` |
| 19.531 | BeamNG_MCP | `foglight_filament` | `4.9916431291029e-15` -> `1.3936274762465e-15` |
| 19.656 | BeamNG_MCP | `lights` | `1.8133175306e-46` -> `7.9750548389789e-48` |
| 19.656 | BeamNG_MCP | `foglight_filament` | `1.3936274762465e-15` -> `5.063345691052e-16` |
| 19.766 | BeamNG_MCP | `lights` | `7.9750548389789e-48` -> `1.7958227000542e-49` |
| 19.766 | BeamNG_MCP | `foglight_filament` | `5.063345691052e-16` -> `1.5157134373787e-16` |
| 19.860 | BeamNG_MCP | `lights` | `1.7958227000542e-49` -> `7.8981117605348e-51` |
| 19.860 | BeamNG_MCP | `foglight_filament` | `1.5157134373787e-16` -> `5.6630018799176e-17` |
| 19.985 | BeamNG_MCP | `lights` | `7.8981117605348e-51` -> `3.473626287273e-52` |
| 19.985 | BeamNG_MCP | `foglight_filament` | `5.6630018799176e-17` -> `2.0670590164388e-17` |
| 20.110 | BeamNG_MCP | `lights` | `3.473626287273e-52` -> `9.7773887831168e-54` |
| 20.110 | BeamNG_MCP | `foglight_filament` | `2.0670590164388e-17` -> `6.4686184151869e-18` |
| 20.219 | BeamNG_MCP | `lights` | `9.7773887831168e-54` -> `2.7520902800188e-55` |
| 20.219 | BeamNG_MCP | `foglight_filament` | `6.4686184151869e-18` -> `1.9962499545993e-18` |
| 20.328 | BeamNG_MCP | `lights` | `2.7520902800188e-55` -> `1.210382105428e-56` |
| 20.328 | BeamNG_MCP | `foglight_filament` | `1.9962499545993e-18` -> `7.3205848153449e-19` |
| 20.453 | BeamNG_MCP | `lights` | `1.210382105428e-56` -> `3.4069227493634e-58` |
| 20.453 | BeamNG_MCP | `foglight_filament` | `7.3205848153449e-19` -> `2.3557747570531e-19` |
| 20.563 | BeamNG_MCP | `lights` | `3.4069227493634e-58` -> `7.6717080122566e-60` |
| 20.563 | BeamNG_MCP | `foglight_filament` | `2.3557747570531e-19` -> `7.1513386798592e-20` |
| 20.688 | BeamNG_MCP | `lights` | `7.6717080122566e-60` -> `3.3740528657514e-61` |
| 20.688 | BeamNG_MCP | `foglight_filament` | `7.1513386798592e-20` -> `2.6103750638145e-20` |
| 20.781 | BeamNG_MCP | `lights` | `3.3740528657514e-61` -> `9.4971145180789e-63` |
| 20.781 | BeamNG_MCP | `foglight_filament` | `2.6103750638145e-20` -> `7.8345588874321e-21` |
| 20.906 | BeamNG_MCP | `lights` | `9.4971145180789e-63` -> `5.221093921474e-64` |
| 20.906 | BeamNG_MCP | `foglight_filament` | `7.8345588874321e-21` -> `2.8674755599266e-21` |
| 21.016 | BeamNG_MCP | `lights` | `5.221093921474e-64` -> `1.469607289951e-65` |
| 21.016 | BeamNG_MCP | `foglight_filament` | `2.8674755599266e-21` -> `8.2931010128846e-22` |
| 21.141 | BeamNG_MCP | `lights` | `1.469607289951e-65` -> `6.4634012142622e-67` |
| 21.141 | BeamNG_MCP | `foglight_filament` | `8.2931010128846e-22` -> `2.91669755768e-22` |
| 21.250 | BeamNG_MCP | `lights` | `6.4634012142622e-67` -> `1.4554285650049e-68` |
| 21.250 | BeamNG_MCP | `foglight_filament` | `2.91669755768e-22` -> `8.5698293139539e-23` |
| 21.391 | BeamNG_MCP | `lights` | `1.4554285650049e-68` -> `6.4010425224807e-70` |
| 21.391 | BeamNG_MCP | `foglight_filament` | `8.5698293139539e-23` -> `3.2168178056918e-23` |
| 21.500 | BeamNG_MCP | `lights` | `6.4010425224807e-70` -> `1.4413866359513e-71` |
| 21.500 | BeamNG_MCP | `foglight_filament` | `3.2168178056918e-23` -> `9.3211770843148e-24` |
| 21.610 | BeamNG_MCP | `lights` | `1.4413866359513e-71` -> `5.0714283723182e-73` |
| 21.610 | BeamNG_MCP | `foglight_filament` | `9.3211770843148e-24` -> `3.0354385439969e-24` |
| 21.719 | BeamNG_MCP | `lights` | `5.0714283723182e-73` -> `2.2304377859188e-74` |
| 21.719 | BeamNG_MCP | `foglight_filament` | `3.0354385439969e-24` -> `1.0145735389109e-24` |
| 21.844 | BeamNG_MCP | `lights` | `2.2304377859188e-74` -> `2.9936429207137e-75` |
| 21.844 | BeamNG_MCP | `foglight_filament` | `1.0145735389109e-24` -> `4.7152270040713e-25` |
| 21.969 | BeamNG_MCP | `lights` | `2.9936429207137e-75` -> `8.4263557138791e-77` |
| 21.969 | BeamNG_MCP | `foglight_filament` | `4.7152270040713e-25` -> `1.0309202825937e-25` |
| 22.078 | BeamNG_MCP | `lights` | `8.4263557138791e-77` -> `1.8974466226559e-78` |
| 22.078 | BeamNG_MCP | `foglight_filament` | `1.0309202825937e-25` -> `2.5293876079467e-26` |
| 22.188 | BeamNG_MCP | `lights` | `1.8974466226559e-78` -> `1.0431323123472e-79` |
| 22.188 | BeamNG_MCP | `foglight_filament` | `2.5293876079467e-26` -> `9.6522570206287e-27` |
| 22.281 | BeamNG_MCP | `lights` | `1.0431323123472e-79` -> `5.7346805336731e-81` |
| 22.281 | BeamNG_MCP | `foglight_filament` | `9.6522570206287e-27` -> `3.717688107718e-27` |
| 22.406 | BeamNG_MCP | `lights` | `5.7346805336731e-81` -> `3.9408424552214e-82` |
| 22.406 | BeamNG_MCP | `foglight_filament` | `3.717688107718e-27` -> `1.5250880177219e-27` |
| 22.531 | BeamNG_MCP | `lights` | `3.9408424552214e-82` -> `1.1092485383038e-83` |
| 22.531 | BeamNG_MCP | `foglight_filament` | `1.5250880177219e-27` -> `4.6631255399592e-28` |
| 22.641 | BeamNG_MCP | `lights` | `1.1092485383038e-83` -> `3.122257064854e-85` |
| 22.641 | BeamNG_MCP | `foglight_filament` | `4.6631255399592e-28` -> `1.459270369168e-28` |
| 22.750 | BeamNG_MCP | `lights` | `3.122257064854e-85` -> `1.3731831790851e-86` |
| 22.750 | BeamNG_MCP | `foglight_filament` | `1.459270369168e-28` -> `4.9226675670978e-29` |
| 22.875 | BeamNG_MCP | `lights` | `1.3731831790851e-86` -> `7.5491543623523e-88` |
| 22.875 | BeamNG_MCP | `foglight_filament` | `4.9226675670978e-29` -> `1.7605800206176e-29` |
| 22.985 | BeamNG_MCP | `lights` | `7.5491543623523e-88` -> `2.6561225604103e-89` |
| 22.985 | BeamNG_MCP | `foglight_filament` | `1.7605800206176e-29` -> `5.3735034585852e-30` |
| 23.078 | BeamNG_MCP | `lights` | `2.6561225604103e-89` -> `1.4602188199846e-90` |
| 23.078 | BeamNG_MCP | `foglight_filament` | `5.3735034585852e-30` -> `1.9942485027659e-30` |
| 23.188 | BeamNG_MCP | `lights` | `1.4602188199846e-90` -> `6.4221102866819e-92` |
| 23.188 | BeamNG_MCP | `foglight_filament` | `1.9942485027659e-30` -> `7.0464278416422e-31` |
| 23.297 | BeamNG_MCP | `lights` | `6.4221102866819e-92` -> `2.8244739740266e-93` |
| 23.297 | BeamNG_MCP | `foglight_filament` | `7.0464278416422e-31` -> `2.560117438656e-31` |
| 23.422 | BeamNG_MCP | `lights` | `2.8244739740266e-93` -> `1.2422167907172e-94` |
| 23.422 | BeamNG_MCP | `foglight_filament` | `2.560117438656e-31` -> `9.0458550038272e-32` |
| 23.547 | BeamNG_MCP | `lights` | `1.2422167907172e-94` -> `3.4965294223671e-96` |
| 23.547 | BeamNG_MCP | `foglight_filament` | `9.0458550038272e-32` -> `2.7402604485966e-32` |
| 23.656 | BeamNG_MCP | `lights` | `3.4965294223671e-96` -> `9.841855377289e-98` |
| 23.656 | BeamNG_MCP | `foglight_filament` | `2.7402604485966e-32` -> `8.2243858934431e-33` |
| 23.766 | BeamNG_MCP | `lights` | `9.841855377289e-98` -> `5.4106172131095e-99` |
| 23.766 | BeamNG_MCP | `foglight_filament` | `8.2243858934431e-33` -> `3.0807453706185e-33` |
| 23.875 | BeamNG_MCP | `lights` | `5.4106172131095e-99` -> `2.9745182696294e-100` |
| 23.875 | BeamNG_MCP | `foglight_filament` | `3.0807453706185e-33` -> `1.0570240942415e-33` |
| 23.985 | BeamNG_MCP | `lights` | `2.9745182696294e-100` -> `1.6352587122448e-101` |
| 23.985 | BeamNG_MCP | `foglight_filament` | `1.0570240942415e-33` -> `3.7980034383005e-34` |
| 24.078 | BeamNG_MCP | `lights` | `1.6352587122448e-101` -> `8.9899298426761e-103` |
| 24.078 | BeamNG_MCP | `foglight_filament` | `3.7980034383005e-34` -> `1.2219603832797e-34` |

## 5. Detected Abnormalities / Warnings (94 total)
| Elapsed (s) | Source | Severity | Summary | Detail |
|---:|---|---|---|---|
| 0.875 | Arduino_CAN | ERROR | CAN ERR EFLG=0x45 TEC=96 REC=0 | `EWARN RX_OVR` |
| 0.891 | Arduino_FW | ERROR | Unknown command. Type 'help' | `Unknown command. Type 'help'` |
| 0.891 | Arduino_CAN | WARN | CAN ERR EFLG=0x40 TEC=32 REC=0 | `RX_OVR` |
| 5.875 | Arduino_FW | ERROR | Unknown command. Type 'help' | `Unknown command. Type 'help'` |
| 15.891 | Arduino_FW | ERROR | Unknown command. Type 'help' | `Unknown command. Type 'help'` |
| 82.766 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=82.766s` |
| 83.797 | Arduino_FW | ERROR | Unknown command. Type 'help' | `Unknown command. Type 'help'` |
| 84.797 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=84.797s` |
| 86.828 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=86.828s` |
| 88.860 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=88.86s` |
| 90.875 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=90.875s` |
| 92.906 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=92.906s` |
| 94.938 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=94.938s` |
| 97.000 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=96.985s` |
| 99.000 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=99.0s` |
| 101.016 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=101.016s` |
| 103.031 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=103.031s` |
| 105.063 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=105.063s` |
| 107.078 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=107.078s` |
| 109.094 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=109.094s` |
| 111.125 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=111.125s` |
| 113.156 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=113.156s` |
| 115.188 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=115.188s` |
| 117.219 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=117.219s` |
| 119.235 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=119.235s` |
| 121.250 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=121.25s` |
| 123.281 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=123.281s` |
| 125.313 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=125.313s` |
| 127.344 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=127.344s` |
| 129.360 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=129.36s` |
| 131.391 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=131.391s` |
| 133.422 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=133.422s` |
| 135.453 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=135.453s` |
| 137.485 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=137.485s` |
| 139.516 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=139.516s` |
| 141.547 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=141.547s` |
| 143.578 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=143.578s` |
| 145.610 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=145.61s` |
| 147.625 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=147.625s` |
| 149.641 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=149.641s` |
| 151.672 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=151.672s` |
| 153.703 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=153.703s` |
| 155.735 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=155.735s` |
| 157.766 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=157.766s` |
| 159.781 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=159.781s` |
| 161.813 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=161.813s` |
| 163.844 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=163.844s` |
| 165.860 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=165.86s` |
| 167.875 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=167.875s` |
| 169.906 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=169.906s` |
| 171.938 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=171.938s` |
| 173.969 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=173.969s` |
| 176.000 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=176.0s` |
| 178.031 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=178.031s` |
| 180.063 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=180.063s` |
| 182.078 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=182.078s` |
| 184.110 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=184.11s` |
| 186.141 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=186.141s` |
| 188.172 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=188.172s` |
| 190.203 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=190.203s` |
| 192.235 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=192.235s` |
| 194.266 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=194.266s` |
| 196.297 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=196.297s` |
| 198.328 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=198.328s` |
| 200.360 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=200.36s` |
| 202.391 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=202.391s` |
| 204.422 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=204.422s` |
| 206.453 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=206.453s` |
| 208.485 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=208.485s` |
| 210.516 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=210.516s` |
| 212.547 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=212.547s` |
| 214.578 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=214.578s` |
| 216.610 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=216.61s` |
| 218.641 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=218.641s` |
| 220.672 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=220.672s` |
| 222.703 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=222.703s` |
| 224.735 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=224.735s` |
| 226.766 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=226.766s` |
| 228.797 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=228.797s` |
| 230.828 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=230.828s` |
| 232.860 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=232.86s` |
| 234.875 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=234.875s` |
| 236.906 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=236.906s` |
| 238.938 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=238.938s` |
| 240.969 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=240.969s` |
| 243.000 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=243.0s` |
| 245.031 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=245.031s` |
| 247.063 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=247.063s` |
| 249.094 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=249.094s` |
| 251.125 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=251.125s` |
| 254.125 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=254.125s` |
| 256.156 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=256.156s` |
| 258.188 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=258.188s` |
| 260.219 | Cluster_0x1B4 | WARN | No 0x1B4 cluster echo >2.0s while IGN>=2 | `elapsed=260.219s` |

## 6. Root Causes Found, Fixes Applied & Post-Fix Hardware Verification

### Root Causes Identified in Live Drive (`session.db`)
1. **Reentrant `pollSerial()` Buffer/Stack Corruption & Mid-Drive Uno Reboot (`t = 83.75s`):** `pollSerial()` called `handleCliLine(rxBuf)` before resetting `rxPos = 0` and without a reentrancy lock, while `canSendRaw()` invoked `pollSerial()` inside `handleCliLine()` (e.g., on `0x592` door alerts `715`/`716` at `181.8..213.3s` and `0x6F1` KWP fuel calls). Concurrent serial bytes corrupted `rxBuf` (`Unknown command. Type 'help'` x4) and rebooted the ATmega328P at `83.75s`.
2. **64-Byte AVR Serial RX FIFO Overflows:** Both `live_full_telemetry_logger.py` (`$S` + `$T` + `status` in the same loop iteration = up to `79 B > 64 B`) and `E90_KOMBI_SimHub_v2.shsds` (`Message[0]` + `Message[1]` `$T` firing together = `> 64 B`) exceeded ATmega328P's `64 B` `HardwareSerial` RX buffer.
3. **`canReleaseKwpFuel()` 32-40 Hz CAN Flood (`0x6F1 -> 0x660`):** `simHubTouch()` called `canReleaseKwpFuel()` unconditionally on every incoming `$S` packet whenever `ignition < 2` (`0..15s`, `54..77s`, `253..254s`), generating `954` `0x660`/`[KWP 0x660]` responses during `ign < 2` buckets (`32 frames/s`) across the `1050` total `0x660` events (`927` parsed before the `83.75s` reboot) and starving MCP2515 TX buffers.
4. **Sticky One-Shot TX Mode (`g_oneShotActive`):** When cluster sleep caused `TEC >= 96`, `canSendRaw()` enabled `enOneShotTX()`, but `canCheckHealth()` / `canSendRaw()` never called `disOneShotTX()` once bus ACKs resumed (`TEC == 0`). Post-drive `dtr=False` stayed stuck (`Disp=0 mph`) until an Arduino reboot + `oneshot 0` reset RAM & MCP2515 state.
5. **Unstaggered `0x592` & `t100A` TX Bursts:** `txCheckControlCycle()` could queue up to 9 `0x592` frames back-to-back while `t100A` sent `0x130` + `0x1A6` + `0x1A0` together.
6. **BeamNG `foglight_filament` Cooling Tail Latch:** `ev.foglight_filament` decays asymptotically (`0.539 -> 7.6e-8` in `session.db`) and never reaches `0.0`, leaving Front Fog latched `ON` across all `8238` logged `tx_frames` (`_pos()` / `bval()`).
7. **Sniff-Mode Tracker Mismatch in Logger:** After the `83.75s` reboot reset `sniff` from `2` back to `1` (`[KOMBI 0x1B4] Disp=...`), `live_full_telemetry_logger.py` only checked `RX 0x1B4`, emitting `88` false-positive `Cluster_0x1B4` warnings.

### Fixes Applied & Verified
- **`E90_Cluster_KS0411_MCP2515.ino`:** Made `pollSerial()` strictly non-reentrant (`s_inCli` guard, line copied and `rxPos = 0` cleared before `handleCliLine()`).
- **`bmw_e90_can.cpp`:** Added `s_fuelKwpControlled` guard on `canReleaseKwpFuel()` (0 flood frames at `ign < 2`); auto-disabled `g_oneShotActive` when `TEC == 0 && ign >= 2`; added `g_txTimeoutStreak >= 20` MCP2515 recovery; staggered `t100A` (`0x130`) vs `t100C` (`0x1A6`/`0x1A0`); capped `txCheckControlCycle()` to 1 active refresh + 1 suppress per cycle; increased `canPollRx()` cap from `16` to `32`.
- **`simhubextras.lua` & `live_full_telemetry_logger.py`:** Fixed `foglight_filament` threshold (`> 0.5`); paced logger serial writes (`>= 22 ms` slot spacing, single command per tick, auto-rearm `sniff 2` on unexpected reboot, track both `RX 0x1B4` and `[KOMBI 0x1B4]`).
- **`E90_KOMBI_SimHub_v2.shsds` (`v2.2`):** Folded 1/min `$T;` clock sync into `UpdateMessages[0]` on a single skipped `$S;` tick (zero dual-timer collision, `<= 54 B`), set `MaximumFrequency: 30`, added `oneshot 0` to `OnConnectMessage`.

### Post-Fix Hardware Verification (`<COM_PORT>`, Compiled `25836 B` Flash / `1064 B` SRAM)
- **Test Result (`task-3140`, 16s live run on 2010 E90 320i KOMBI):** `kwp_ign1=0` (0 KWP flood frames at `ign=1` vs 32/s before), `unknown=0`, `reboots=0`, `oneshot_auto_off=True` (`[CAN] One-Shot TX DISABLED (auto-retransmit active)` verified), `cc_acks=3`, `1b4_events=34`.
- **Door Cycle + Post-Door Speed (`95 km/h`, `5000 RPM`):** Cluster tracked `Disp = 0 -> 19 -> 31 -> 40 -> 46 -> 50 -> 53 -> 55 -> 57 -> 58 -> 59 -> 60 mph` with `[CAN ERR] EFLG=0x00 TEC=0 REC=0`.
