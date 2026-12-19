# BMW E90/E91 KOMBI Bench Discovery Suite (`SW 89.45.80`)

Modular Python bench discovery suite talking to the Arduino Uno R3 (`COMx`, `115200` baud) + Keyestudio KS0411 (`MCP2515` @ `MCP_16MHZ`, `100 kbps` K-CAN).

## Modules
- `kombi_bench_core.py` — Shared paced `COMx` transport, `0x130` keepalive, ISO-TP `0x6F1 -> 0x660` client, reset detection (`0x328`), KWP SID safety guard, and donor VIN redaction (`mask_vin`).
- `tagging_and_output.py` — Simultaneous CSV + JSONL writer, interactive prompt, standalone CLI tagger, and formatted summary tables.
- `suite1_kwp_2b_telltales.py` — KWP2000 `0x30/0x2B` telltale bitmask sweep (`60 05 30 2B 06 <MASK> 00 00` + optional multi-byte probe, auto `0x30 0x2B 0x00` release).
- `suite2_kwp_30_targets.py` — Unnamed `0x30` target probe (`0x26, 0x27, 0x29, 0x2A, 0x2C, 0x31, 0x32`) with uptime reset guard & unexpected-NRC halt.
- `suite3_21a_lighting_matrix.py` — `0x21A` (`b0`/`b1`/`b2` including `0xF7` vs `0xFB`) + `0x202` dimmer matrix sweep.
- `suite4_cc_592_triage.py` — Batched `0x592` Check-Control auto-triage (`HIGH_INTEREST` / `ACK_ONLY` / `NO_RESPONSE`), presets, and `--review-high` interactive inspection.
- `suite5_bus_chime_inputs.py` — `0x1F6` click toggle, `0x1D2` / `0x2F3` coding-gate checks, and passive `txmode=1` Pin 16 / Pins 4–5 chime & ASCII listener.

## Exact Commands (Run `--verify` First)

```powershell
# Suite 1: KWP2000 0x30/0x2B Telltale Bitmask Sweep
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite1_kwp_2b_telltales.py" --port COMx --verify
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite1_kwp_2b_telltales.py" --port COMx
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite1_kwp_2b_telltales.py" --port COMx --probe-multibyte

# Suite 2: Unnamed 0x30 Targets (0x26, 0x27, 0x29, 0x2A, 0x2C, 0x31, 0x32)
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite2_kwp_30_targets.py" --port COMx --verify
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite2_kwp_30_targets.py" --port COMx

# Suite 3: 0x21A Exterior Lighting & Backlight Matrix
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite3_21a_lighting_matrix.py" --port COMx --verify
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite3_21a_lighting_matrix.py" --port COMx

# Suite 4: Smart Batched 0x592 Check-Control Auto-Triage & Review
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite4_cc_592_triage.py" --port COMx --verify
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite4_cc_592_triage.py" --port COMx --preset all_care --review-high
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite4_cc_592_triage.py" --port COMx --only-unverified-acked --batch-size 30 --review-high

# Suite 5: 0x1F6 / 0x1D2 / 0x2F3 & Passive Pin 16 / Pins 4-5 Listener
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite5_bus_chime_inputs.py" --port COMx --verify
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite5_bus_chime_inputs.py" --port COMx --test all
python "Projects/BMW E90 Cluster/tools/discovery_suite/suite5_bus_chime_inputs.py" --port COMx --test listen --duration 90

# Standalone Tagging & Summary Helper
python "Projects/BMW E90 Cluster/tools/discovery_suite/tagging_and_output.py" --csv "Projects/BMW E90 Cluster/logs/<file>.csv" --step cc_34 --lamp-name "Check Engine" --color amber --location upper-LCD --chime-seen yes --photo-file IMG_1234.jpg
```
