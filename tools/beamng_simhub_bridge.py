#!/usr/bin/env python3
"""
Standalone BeamNG.drive -> BMW E90 KOMBI Live Bridge (No GUI Required).

Listens simultaneously on:
  - UDP :9999 (Enhanced Universal SimHubExtras mod: EV, ICE, doors, cruise, fog, TPMS, consumption)
  - UDP :4444 (Stock BeamNG OutGauge fallback)

Usage:
  python tools/beamng_simhub_bridge.py --port <YOUR_COM_PORT>
  python tools/beamng_simhub_bridge.py --auto --no-rpm-scale
"""

from __future__ import annotations

import argparse
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

_STUDIO_SRC = Path(__file__).resolve().parent.parent / "BMW_KOMBI_Studio" / "src"
if not _STUDIO_SRC.exists():
    _STUDIO_SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(_STUDIO_SRC))

import serial
import serial.tools.list_ports

from game_telemetry import GameTelemetryWorker


def auto_detect_port() -> str:
    for p in serial.tools.list_ports.comports():
        d = (p.description or "").lower()
        if any(k in d for k in ("arduino", "ch340", "usb", "cp210", "ftdi")):
            return p.device
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        raise RuntimeError("No USB serial ports detected.")
    return ports[0].device


def main() -> None:
    ap = argparse.ArgumentParser(description="BeamNG -> BMW E90 KOMBI CLI Bridge")
    ap.add_argument("--port", default="", help="Arduino COM port (e.g. COM3)")
    ap.add_argument("--auto", action="store_true", help="Auto-detect Arduino COM port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--outgauge-port", type=int, default=4444)
    ap.add_argument("--extras-port", type=int, default=9999)
    ap.add_argument("--hz", type=float, default=40.0)
    ap.add_argument("--no-rpm-scale", action="store_true", help="Disable auto-scaling >7400 RPM cars")
    ap.add_argument("--no-kwp-fuel", action="store_true", help="Use CAN 0x349 only instead of KWP 0x30 0x22")
    args = ap.parse_args()

    port = args.port or auto_detect_port()
    print(f"Connecting to {port} @ {args.baud}...")
    ser = serial.Serial(port, args.baud, timeout=0.05)
    time.sleep(2.2)
    ser.read(ser.in_waiting or 4096)
    for cmd in ("mode 2", "sniff 0", "txmode 2", "suppress 1", "oneshot 0"):
        ser.write((cmd + "\n").encode("ascii"))
        time.sleep(0.03)

    parser = GameTelemetryWorker()
    parser.configure(
        mode="beamng_udp",
        auto_scale_rpm=not args.no_rpm_scale,
        enable_warnings=True,
        outgauge_port=args.outgauge_port,
        extras_port=args.extras_port,
    )

    sock_og = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock_ex = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock_og.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock_ex.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock_og.bind(("127.0.0.1", args.outgauge_port))
    sock_ex.bind(("127.0.0.1", args.extras_port))
    sock_og.setblocking(False)
    sock_ex.setblocking(False)

    print(f"Listening BeamNG UDP :{args.extras_port} (SimHubExtras) + :{args.outgauge_port} (OutGauge) -> {port}")
    interval = 1.0 / max(10.0, args.hz)
    last_send = 0.0
    last_clk = 0.0
    last_ex_ts = 0.0
    hb = 0
    latest = None
    try:
        while True:
            got_ex = False
            while True:
                try:
                    raw, _ = sock_ex.recvfrom(2048)
                    st = parser._parse_extras_pkt(raw)
                    if st:
                        latest = st
                        last_ex_ts = time.monotonic()
                        got_ex = True
                except BlockingIOError:
                    break
            while True:
                try:
                    raw, _ = sock_og.recvfrom(256)
                    if not got_ex and (time.monotonic() - last_ex_ts) > 1.0:
                        st = parser._parse_outgauge_pkt(raw)
                        if st:
                            latest = st
                except BlockingIOError:
                    break

            now = time.monotonic()
            if latest and (now - last_send) >= interval:
                if (now - last_clk) >= 5.0:
                    last_clk = now
                    dt = datetime.now()
                    ser.write(f"$T;{dt.hour};{dt.minute};{dt.second};{dt.day};{dt.month};{dt.year}\n".encode("ascii"))
                else:
                    hb ^= 1
                    line = latest.to_firmware_line(kwp_fuel=not args.no_kwp_fuel, sync_clock=False, hb=hb) + "\n"
                    ser.write(line.encode("ascii"))
                sys.stdout.write(
                    f"\r[{latest.source}] {latest.vehicle_name[:18]:<18} | {latest.speed_kmh:5.1f} km/h | {latest.rpm:4d} RPM | Fuel {latest.fuel_pct:5.1f}% | Gear {latest.gear_str:<2} | CC {sorted(latest.active_cc)}   "
                )
                sys.stdout.flush()
                last_send = now
            time.sleep(0.008)
    except KeyboardInterrupt:
        print("\nStopping bridge cleanly...")
    finally:
        try:
            ser.write(b"simstop\nsniff 1\n")
            time.sleep(0.05)
            ser.close()
        except Exception:
            pass
        sock_og.close()
        sock_ex.close()


if __name__ == "__main__":
    main()
