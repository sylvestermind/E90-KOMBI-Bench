"""
Non-blocking QThread Serial & K-CAN / KWP2000 / P2-D2 Worker for BMW E90 KOMBI.

Safety & Hardware Rules:
- Opens COM port with dtr=False, rts=False BEFORE open() so Arduino Uno never resets.
- Reuses verified E90 K-CAN decoding + KS0411 CLI commands + ISO-TP 0x6F1 -> 0x660.
- Supports txmode 0 (Stop ALL CAN TX), txmode 1 (Wake Keepalive 0x130 only), txmode 2 (Full Normal TX).
- Supports configurable Custom CAN TX/Repeater and generic P2/D2/UDS ISO-TP request/response pairs.
"""

from __future__ import annotations

import logging
import queue
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import serial
import serial.tools.list_ports
from PySide6.QtCore import QThread, Signal

log = logging.getLogger("kombi_studio.worker")


RX_LINE_RE = re.compile(
    r"^(?:\[RX\]\s+(\d+)\s+|RX\s+)0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$"
)
KWPTAG_LINE_RE = re.compile(r"^\[KWP\s+0x([0-9A-Fa-f]+)\]\s*(.*)$")


@dataclass
class CanFrameEvent:
    ts: float
    bus_ms: int
    can_id: int
    can_id_hex: str
    dlc: int
    data: List[int]
    raw_hex: str
    signal_name: str
    decoded: str
    category: str = "RX"


def decode_e90_rx_frame(can_id: int, data: List[int], can_map: Dict[int, Dict[str, Any]]) -> Tuple[str, str]:
    """Decode live E90 KOMBI TX/RX frames into human-readable translations."""
    hx = " ".join(f"{b:02X}" for b in data)
    meta = can_map.get(can_id, {})
    name = meta.get("signal_name") or f"CAN_0x{can_id:03X}"

    if can_id == 0x1B4 and len(data) >= 6:
        raw_spd = ((data[1] & 0x0F) << 8) | data[0]
        mph = raw_spd / 16.0
        kmh = mph * 1.60934
        hb = bool(data[5] & 0x02)
        return name, f"SpeedEcho={mph:.1f} mph ({kmh:.0f} km/h) | Handbrake={'ON' if hb else 'OFF'}"
    if can_id == 0x205 and len(data) >= 1:
        b0 = data[0]
        meanings = {
            0xF0: "Chime OFF / Quiet",
            0xF1: "Acoustic Chime ON (3s freeze / alert)",
            0xF3: "Alert Chime Trigger (0xF3)",
            0xF4: "Alert Active Hold (0xF4)",
        }
        return name, f"0x{b0:02X} ({meanings.get(b0, 'Acoustic State')})"
    if can_id == 0x2CA and len(data) >= 1:
        if data[0] == 0xFF:
            return name, "OutsideTemp=OPEN/UNPLUGGED (0xFF)"
        return name, f"OutsideTemp={(data[0] / 2.0) - 40.0:+.1f} °C (raw 0x{data[0]:02X})"
    if can_id == 0x366 and len(data) >= 4:
        t = (data[0] / 2.0) - 40.0
        return name, f"ExtDisplayTemp={t:+.1f} °C | status=0x{data[1]:02X}"
    if can_id == 0x2F8 and len(data) >= 7:
        hh, mm, ss, dd = data[0], data[1], data[2], data[3]
        mo = (data[4] >> 4) & 0x0F
        yr = data[5] | (data[6] << 8)
        return name, f"KOMBI RTC={hh:02d}:{mm:02d}:{ss:02d} {dd:02d}.{mo:02d}.{yr}"
    if can_id == 0x1FB and len(data) >= 2:
        return name, f"EPS LCI Keepalive alive={data[0] & 0x0F} b0=0x{data[0]:02X} b1=0x{data[1]:02X}"
    if can_id == 0x202 and len(data) >= 1:
        return name, f"Backlight Echo Dimmer={data[0]} (0x{data[0]:02X})"
    if can_id == 0x328 and len(data) >= 4:
        up = data[0] | (data[1] << 8) | (data[2] << 16) | (data[3] << 24)
        days = (data[4] | (data[5] << 8)) if len(data) >= 6 else 0
        return name, f"Uptime={up}s | DaysSince2000={days}"
    if can_id == 0x330 and len(data) >= 8:
        odo = data[0] | (data[1] << 8) | (data[2] << 16)
        rng = (data[6] | (data[7] << 8)) / 16.0
        return name, f"Odo={odo} km | Range={rng:.0f} km"
    if can_id == 0x336 and len(data) >= 7:
        slots = []
        for idx in (1, 3, 5):
            cc = data[idx] | (data[idx + 1] << 8)
            if cc not in (0xFEFF, 0xFFFE, 0xFEFE, 0xFFFF, 0x0000):
                slots.append(str(cc))
        return name, f"ActiveCC Page 0x{data[0]:02X} -> [{', '.join(slots) or 'empty'}]"
    if can_id == 0x338 and len(data) >= 4:
        cc = data[0] | (data[1] << 8)
        st = data[2]
        st_name = {0x01: "ACK", 0x02: "ACTIVE_POPUP", 0x04: "CHECK_VIEW", 0x08: "BLINK", 0x10: "POPUP", 0x20: "HOLD", 0x22: "BG_ACTIVE", 0x28: "BLINK2"}.get(st, f"0x{st:02X}")
        chars = "".join(chr(b) for b in data[5:] if 32 <= b < 127)
        txt = f" text='{chars}'" if chars else ""
        return name, f"CC={cc} state={st_name}{txt}"
    if can_id == 0x5E0 and len(data) >= 4:
        if data[0] == 0x01 and data[1] == 0x03:
            return name, f"Pin16/Menu Event: b2=0x{data[2]:02X} b3=0x{data[3]:02X}"
        if data[0] == 0x11:
            return name, f"ServicesKeepalive seq={data[3]}"
        return name, f"ServicesStatus {hx}"
    if can_id == 0x2BA and len(data) >= 3:
        return name, f"Stopwatch {data[1]:02d}m:{data[2]:02d}s"
    if can_id == 0x2C0 and len(data) >= 3:
        return name, f"Ambient Photodiode b0=0x{data[0]:02X} b1=0x{data[1]:02X} b2=0x{data[2]:02X}"
    if can_id == 0x4E0 and len(data) >= 2:
        return name, f"KOMBI OSEK NM Alive node=0x{data[0]:02X} state=0x{data[1]:02X}"
    if can_id == 0x660:
        return name, f"KWP2000 Diag RX: {hx}"
    return name, f"Raw [{len(data)}] {hx}"


def list_serial_ports() -> List[Tuple[str, str]]:
    ports = []
    for p in sorted(serial.tools.list_ports.comports(), key=lambda x: x.device):
        ports.append((p.device, p.description or "Serial Port"))
    return ports


class CanSerialWorker(QThread):
    """Dedicated background serial + protocol worker thread."""

    connection_changed = Signal(bool, str)
    frames_batch = Signal(list)               # List[CanFrameEvent]
    serial_line = Signal(str)
    stats_updated = Signal(dict)              # summary map of live telemetry & rx counts
    diag_result = Signal(dict)                # KWP / P2 / D2 transaction response
    custom_diff_result = Signal(dict)         # Response diff watch for custom TX probes
    sequence_status = Signal(bool, int, str)  # running, pct, step_label

    def __init__(self, can_map: Optional[Dict[int, Dict[str, Any]]] = None, parent=None):
        super().__init__(parent)
        self.can_map: Dict[int, Dict[str, Any]] = can_map or {}
        self._port = ""
        self._baud = 115200
        self._ser: Optional[serial.Serial] = None
        self._rx_buf = bytearray()
        self._cmd_q: queue.Queue[Tuple[str, Any]] = queue.Queue()
        self._stop_req = False
        self._connected = False
        self._want_connected = False
        self._desired_txmode = 2
        self._sniff_level = 2
        self._last_rx_ts = 0.0
        self._last_ping_ts = 0.0
        self._ping_miss_count = 0
        self._next_reconnect_ts = 0.0
        self._last_cmd_ts = 0.0

        self._rx_counts: Dict[int, int] = defaultdict(int)
        self._last_frames: Dict[int, CanFrameEvent] = {}
        self._repeaters: Dict[str, Dict[str, Any]] = {}
        self._live_telemetry: Dict[str, Any] = {
            "speed_echo_kmh": 0.0,
            "handbrake": False,
            "outside_temp_c": None,
            "chime_state": "-",
            "uptime_s": None,
            "rtc_text": "--:-- --.--.----",
            "active_cc": [],
            "odo_km": None,
            "range_km": None,
            "rx_total": 0,
            "tx_total": 0,
            "txmode": 2,
        }

        # Test Everything async sequence
        self._seq_steps: List[Tuple[str, int, Callable[[], None]]] = []
        self._seq_idx = 0
        self._seq_total = 0
        self._seq_next_ts = 0.0
        self._seq_active = False

    def set_can_map(self, can_map: Dict[int, Dict[str, Any]]) -> None:
        self.can_map = can_map

    def is_connected(self) -> bool:
        return bool(self._connected and self._ser is not None and self._ser.is_open)

    def connect_port(self, port: str, baud: int = 115200) -> None:
        self._want_connected = True
        self._cmd_q.put(("CONNECT", (port, baud)))

    def disconnect_port(self) -> None:
        self._want_connected = False
        self._cmd_q.put(("DISCONNECT", None))

    def send_cli(self, cmd: str) -> None:
        c = cmd.strip()
        if not self._connected and c:
            self.serial_line.emit(f"[OFFLINE] Connect COM port before sending: {c}")
            return
        self._cmd_q.put(("CLI", c))

    def send_simhub_frame(self, line: str) -> None:
        """Queue latest $S;... frame; older queued frames are coalesced away automatically."""
        if self._connected and line:
            self._cmd_q.put(("SIMHUB", line.strip()))

    def send_raw_can(self, can_id: int, data: List[int], watch_diff_ms: int = 0) -> None:
        if not self._connected:
            msg = f"Not connected — connect {self._port} first"
            self.serial_line.emit(f"[OFFLINE] {msg}")
            if watch_diff_ms > 0:
                self.custom_diff_result.emit({"tx": f"0x{can_id:03X}", "diffs": [f"[OFFLINE] {msg}"]})
            return
        self._cmd_q.put(("RAW_CAN", (can_id, list(data[:8]), watch_diff_ms)))

    def set_repeater(self, key: str, enabled: bool, can_id: int = 0, data: Optional[List[int]] = None, period_ms: int = 200) -> None:
        self._cmd_q.put(("REPEATER", (key, enabled, can_id, list(data or []), max(20, period_ms))))

    def clear_repeaters(self) -> None:
        self._cmd_q.put(("CLEAR_REPEATERS", None))

    def send_isotp_diag(
        self,
        req_id: int,
        resp_id: int,
        payload: List[int],
        target_prefix: Optional[int] = 0x60,
        timeout_s: float = 0.55,
        label: str = "DIAG",
    ) -> None:
        self._cmd_q.put(("DIAG", (req_id, resp_id, list(payload), target_prefix, timeout_s, label)))

    def start_sequence(self, steps: List[Tuple[str, int, List[str]]]) -> None:
        """steps: list of (label, dwell_ms, list_of_cli_or_kwp_strings)."""
        self._cmd_q.put(("START_SEQ", steps))

    def stop_sequence(self) -> None:
        self._cmd_q.put(("STOP_SEQ", None))

    def shutdown(self) -> None:
        self._stop_req = True
        self._cmd_q.put(("SHUTDOWN", None))
        self.wait(1500)

    def _wait_handshake(self, ser: serial.Serial, timeout_s: float = 2.8) -> bool:
        """Read complete newline-delimited handshake lines until Arduino responds."""
        buf = bytearray()
        t0 = time.monotonic()
        ping1 = False
        ping2 = False
        while time.monotonic() - t0 < timeout_s:
            elapsed = time.monotonic() - t0
            waiting = ser.in_waiting
            if waiting > 0:
                chunk = ser.read(min(waiting, 2048))
            else:
                chunk = ser.read(1)
            if chunk:
                buf.extend(chunk)
                while True:
                    nl = buf.find(b"\n")
                    if nl < 0:
                        break
                    ln = bytes(buf[:nl]).decode("ascii", errors="replace").strip()
                    del buf[:nl + 1]
                    if (
                        "[MODE] Startup" in ln
                        or ln == "PONG"
                        or ln.startswith("RX ")
                        or "[STATUS]" in ln
                        or "[KOMBI " in ln
                        or "[CAN ERR]" in ln
                    ):
                        return True
            elif not ping1 and elapsed > 0.15:
                try:
                    ser.write(b"ping\n")
                    ping1 = True
                except Exception:
                    pass
            elif not ping2 and elapsed > 2.05:
                try:
                    ser.write(b"ping\n")
                    ping2 = True
                except Exception:
                    pass
        return False

    def _open_serial(self, port: str, baud: int, is_reconnect: bool = False) -> None:
        self._close_serial(emit_signal=False)
        self._rx_buf.clear()
        log.info("Opening serial %s @ %s (reconnect=%s)", port, baud, is_reconnect)
        ser: Optional[serial.Serial] = None
        try:
            ser = serial.Serial()
            ser.port = port
            ser.baudrate = baud
            ser.timeout = 0.020
            ser.write_timeout = 0.35
            ser.dtr = False
            ser.rts = False
            ser.open()

            ready = self._wait_handshake(ser, timeout_s=2.8)
            if not ready and is_reconnect:
                # Auto-reconnect recovery: pulse DTR once to revive a stalled ATmega328P
                log.warning("Arduino unresponsive on reconnect (%s) — pulsing DTR reset once", port)
                try:
                    ser.dtr = True
                    time.sleep(0.06)
                    ser.dtr = False
                    ser.reset_input_buffer()
                    ready = self._wait_handshake(ser, timeout_s=2.8)
                except Exception:
                    ready = False

            if not ready:
                try:
                    ser.close()
                except Exception:
                    pass
                self._ser = None
                self._connected = False
                msg = f"No response from Arduino on {port} @ {baud}"
                log.warning(msg)
                if is_reconnect:
                    self._next_reconnect_ts = time.monotonic() + 3.0
                else:
                    self._want_connected = False
                    self.connection_changed.emit(False, msg)
                return

            ser.reset_input_buffer()
            self._rx_buf.clear()

            self._ser = ser
            self._port = port
            self._baud = baud
            self._connected = True
            self._last_rx_ts = time.monotonic()
            self._last_ping_ts = self._last_rx_ts
            self._ping_miss_count = 0
            if not is_reconnect:
                self._rx_counts.clear()
                self._last_frames.clear()
                self._live_telemetry["rx_total"] = 0

            # Put firmware cleanly into Serial CLI + Raw CAN Sniff (spaced to fit 64B AVR UART RX)
            for cmd in ("mode 2", "sniff 2", f"txmode {self._desired_txmode}", "suppress 1", "oneshot 0", "status", "err"):
                self._write_line(cmd)
                time.sleep(0.025)
            self._sniff_level = 2
            self._live_telemetry["txmode"] = self._desired_txmode
            tag = "Reconnected" if is_reconnect else "Connected"
            msg = f"{tag} {port} @ {baud} (sniff=2)"
            log.info(msg)
            self.connection_changed.emit(True, msg)
        except Exception as exc:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            self._ser = None
            self._connected = False
            log.warning("Connect failed (%s): %s", port, exc)
            if is_reconnect:
                self._next_reconnect_ts = time.monotonic() + 2.5
            else:
                self._want_connected = False
                self.connection_changed.emit(False, f"Connect failed ({port}): {exc}")

    def _close_serial(self, emit_signal: bool = True, graceful_zero: bool = True) -> None:
        self._repeaters.clear()
        self._seq_active = False
        if self._ser is not None:
            if graceful_zero:
                try:
                    if self._ser.is_open:
                        # Compact 20-byte reset fits easily inside Arduino's 64-byte UART RX buffer
                        self._ser.write(b"alloff\nign 0\ntxmode 1\n")
                        self._ser.flush()
                        time.sleep(0.03)
                except Exception:
                    pass
            try:
                if self._ser.is_open:
                    self._ser.close()
            except Exception:
                pass
        self._ser = None
        self._rx_buf.clear()
        if self._connected:
            self._connected = False
            log.info("Serial disconnected (%s)", self._port)
            if emit_signal:
                self.connection_changed.emit(False, "Disconnected")

    def _write_line(self, line: str) -> bool:
        if self._ser is None or not self._ser.is_open:
            return False
        s_cmd = line.strip()
        gap = time.monotonic() - self._last_cmd_ts
        if gap < 0.010:
            time.sleep(0.010 - gap)
        try:
            payload = (s_cmd + "\n").encode("ascii", errors="ignore")
            self._ser.write(payload)
            self._last_cmd_ts = time.monotonic()
            if not s_cmd.startswith(("ping", "err", "status")):
                self._live_telemetry["tx_total"] += 1
            if s_cmd.startswith("txmode "):
                try:
                    m = int(s_cmd.split()[1])
                    self._desired_txmode = m
                    self._live_telemetry["txmode"] = m
                except Exception:
                    pass
            elif s_cmd.startswith("sniff "):
                try:
                    self._sniff_level = int(s_cmd.split()[1])
                except Exception:
                    pass
            return True
        except Exception as exc:
            msg = f"[SERIAL WRITE ERR] {exc}"
            log.error(msg)
            self.serial_line.emit(msg)
            self._close_serial(graceful_zero=False)
            if self._want_connected:
                self._next_reconnect_ts = time.monotonic() + 1.0
            return False

    def _send_can_wire(self, can_id: int, data: List[int]) -> bool:
        hx = " ".join(f"{b & 0xFF:02X}" for b in data[:8])
        return self._write_line(f"tx {can_id:03X} {hx}".strip())

    def _pump_rx(self, max_ms: int = 25, max_lines: int = 120) -> List[CanFrameEvent]:
        if self._ser is None or not self._ser.is_open:
            return []
        events: List[CanFrameEvent] = []
        t_end = time.monotonic() + (max_ms / 1000.0)
        lines_read = 0
        try:
            in_w = self._ser.in_waiting
            if in_w > 24576:
                self._ser.reset_input_buffer()
                self._rx_buf.clear()
                wmsg = f"[SERIAL OVERFLOW] Dropped {in_w}B stale RX backlog to prevent stall"
                log.warning(wmsg)
                self.serial_line.emit(wmsg)
        except Exception:
            pass

        while time.monotonic() < t_end and lines_read < max_lines:
            try:
                if b"\n" not in self._rx_buf:
                    in_w = self._ser.in_waiting
                    if in_w > 0:
                        chunk = self._ser.read(min(in_w, 4096))
                    elif lines_read > 0:
                        break
                    else:
                        chunk = self._ser.read(1)
                        if chunk:
                            w2 = self._ser.in_waiting
                            if w2 > 0:
                                chunk += self._ser.read(min(w2, 4096))
                    if chunk:
                        self._rx_buf.extend(chunk)
                        if len(self._rx_buf) > 16384:
                            self._rx_buf.clear()
                nl = self._rx_buf.find(b"\n")
                if nl < 0:
                    break
                raw = bytes(self._rx_buf[:nl])
                del self._rx_buf[:nl + 1]
            except (serial.SerialException, OSError) as exc:
                msg = f"[SERIAL LOST] {exc}"
                log.error(msg)
                self.serial_line.emit(msg)
                self._close_serial(graceful_zero=False)
                if self._want_connected:
                    self._next_reconnect_ts = time.monotonic() + 1.0
                break
            except Exception as exc:
                log.warning("Unexpected RX read error: %s", exc)
                break
            lines_read += 1
            self._last_rx_ts = time.monotonic()
            self._ping_miss_count = 0
            line = raw.decode("ascii", errors="replace").strip()
            if not line:
                continue
            if "[MODE] Startup" in line or "MCP_CLOCK:" in line:
                wmsg = f"[WATCHDOG] Arduino reset detected mid-session — restoring mode=2 / sniff={self._sniff_level}"
                log.warning(wmsg)
                self.serial_line.emit(wmsg)
                for rcmd in ("mode 2", f"sniff {self._sniff_level}", f"txmode {self._desired_txmode}", "suppress 1", "oneshot 0"):
                    self._write_line(rcmd)
                    time.sleep(0.020)
            m = RX_LINE_RE.match(line)
            if m:
                bus_ms = int(m.group(1)) if m.group(1) else int((time.monotonic() * 1000) % 1_000_000_000)
                cid = int(m.group(2), 16)
                dlc = int(m.group(3))
                bts = [int(x, 16) for x in m.group(4).split()[:8]]
            else:
                mk = KWPTAG_LINE_RE.match(line)
                if mk:
                    bus_ms = int((time.monotonic() * 1000) % 1_000_000_000)
                    cid = int(mk.group(1), 16)
                    bts = [int(x, 16) for x in mk.group(2).split()[:8]]
                    dlc = len(bts)
                else:
                    if line != "PONG":
                        if "ERR" in line or "FAIL" in line or "One-Shot" in line or "WATCHDOG" in line:
                            log.warning("FW: %s", line)
                        self.serial_line.emit(line)
                    continue

            if True:
                raw_hex = " ".join(f"{b:02X}" for b in bts)
                sig_name, dec = decode_e90_rx_frame(cid, bts, self.can_map)
                ev = CanFrameEvent(
                    ts=time.time(),
                    bus_ms=bus_ms,
                    can_id=cid,
                    can_id_hex=f"0x{cid:03X}",
                    dlc=dlc,
                    data=bts,
                    raw_hex=raw_hex,
                    signal_name=sig_name,
                    decoded=dec,
                )
                self._rx_counts[cid] += 1
                self._last_frames[cid] = ev
                self._live_telemetry["rx_total"] += 1
                self._update_live_telemetry(ev)
                events.append(ev)
        return events

    def _update_live_telemetry(self, ev: CanFrameEvent) -> None:
        cid, d = ev.can_id, ev.data
        if cid == 0x1B4 and len(d) >= 6:
            mph = (((d[1] & 0x0F) << 8) | d[0]) / 16.0
            self._live_telemetry["speed_echo_kmh"] = mph * 1.60934
            self._live_telemetry["speed_echo_mph"] = mph
            self._live_telemetry["handbrake"] = bool(d[5] & 0x02)
        elif cid == 0x2CA and len(d) >= 1:
            self._live_telemetry["outside_temp_c"] = None if d[0] == 0xFF else (d[0] / 2.0) - 40.0
        elif cid == 0x205 and len(d) >= 1:
            self._live_telemetry["chime_state"] = f"0x{d[0]:02X}"
        elif cid == 0x328 and len(d) >= 4:
            self._live_telemetry["uptime_s"] = d[0] | (d[1] << 8) | (d[2] << 16) | (d[3] << 24)
        elif cid == 0x2F8 and len(d) >= 7:
            mo = (d[4] >> 4) & 0x0F
            yr = d[5] | (d[6] << 8)
            self._live_telemetry["rtc_text"] = f"{d[0]:02d}:{d[1]:02d}:{d[2]:02d}  {d[3]:02d}.{mo:02d}.{yr}"
        elif cid == 0x330 and len(d) >= 8:
            self._live_telemetry["odo_km"] = d[0] | (d[1] << 8) | (d[2] << 16)
            self._live_telemetry["range_km"] = (d[6] | (d[7] << 8)) / 16.0
        elif cid == 0x336 and len(d) >= 7:
            slots = []
            for idx in (1, 3, 5):
                cc = d[idx] | (d[idx + 1] << 8)
                if cc not in (0xFEFF, 0xFFFE, 0xFEFE, 0xFFFF, 0x0000):
                    slots.append(cc)
            self._live_telemetry["active_cc"] = slots

    def _exec_isotp_diag(
        self,
        req_id: int,
        resp_id: int,
        payload: List[int],
        target_prefix: Optional[int],
        timeout_s: float,
        label: str,
    ) -> None:
        if not self._connected:
            self.diag_result.emit({"label": label, "status": "NOT_CONNECTED", "req_hex": "", "resp_hex": "", "decoded": "Connect serial first"})
            return

        prefix = [] if target_prefix is None else [target_prefix & 0xFF]
        if len(payload) <= 6:
            frame = prefix + [len(payload) & 0x0F] + payload
            while len(frame) < 8:
                frame.append(0x00)
            self._send_can_wire(req_id, frame)
            req_hex = " ".join(f"{b:02X}" for b in frame)
        else:
            # First frame with target prefix (BMW 0x60) or raw ISO-TP
            total_len = len(payload)
            if target_prefix is not None:
                ff = [target_prefix & 0xFF, 0x10 | ((total_len >> 8) & 0x0F), total_len & 0xFF] + payload[:5]
                rem = payload[5:]
                chunk = 6
            else:
                ff = [0x10 | ((total_len >> 8) & 0x0F), total_len & 0xFF] + payload[:6]
                rem = payload[6:]
                chunk = 7
            self._send_can_wire(req_id, ff)
            req_hex = " ".join(f"{b:02X}" for b in ff) + f" (+{len(rem)}B CF)"
            seq = 1
            while rem:
                time.sleep(0.025)
                cf = (prefix + [0x20 | (seq & 0x0F)] + rem[:chunk])
                while len(cf) < 8:
                    cf.append(0x00)
                self._send_can_wire(req_id, cf)
                rem = rem[chunk:]
                seq += 1

        # Collect response
        collected: List[int] = []
        expected_len: Optional[int] = None
        fc_sent = False
        sideband: List[CanFrameEvent] = []
        t_end = time.monotonic() + max(0.25, timeout_s)
        raw_resp_frames: List[str] = []

        while time.monotonic() < t_end:
            evs = self._pump_rx(20)
            if evs:
                self.frames_batch.emit(evs)
            for ev in evs:
                if ev.can_id != resp_id:
                    sideband.append(ev)
                    continue
                raw_resp_frames.append(ev.raw_hex)
                d = ev.data
                # Handle both BMW addressed (b0=0xF1, PCI=b1) and raw ISO-TP (PCI=b0)
                has_tgt = (target_prefix is not None) or (len(d) >= 3 and d[0] == 0xF1 and (d[1] & 0xF0) in (0x00, 0x10, 0x20))
                pci_idx = 1 if (has_tgt and len(d) >= 2) else 0
                pci = d[pci_idx]
                ftype = pci & 0xF0
                if ftype == 0x00:
                    ln = pci & 0x0F
                    collected = d[pci_idx + 1 : pci_idx + 1 + ln]
                    expected_len = ln
                    break
                elif ftype == 0x10 and len(d) >= pci_idx + 2:
                    expected_len = ((pci & 0x0F) << 8) | d[pci_idx + 1]
                    collected = list(d[pci_idx + 2 :])
                    if not fc_sent:
                        fc = (prefix + [0x30, 0x00, 0x00])
                        while len(fc) < 8:
                            fc.append(0x00)
                        self._send_can_wire(req_id, fc)
                        fc_sent = True
                elif ftype == 0x20:
                    collected.extend(d[pci_idx + 1 :])
            if expected_len is not None and len(collected) >= expected_len:
                collected = collected[:expected_len]
                break
            time.sleep(0.005)

        if not collected:
            status = "NO_RESPONSE"
            dec = f"No reply on 0x{resp_id:03X}"
        elif collected[0] == 0x7F and len(collected) >= 3:
            nrc = collected[2]
            nrc_names = {
                0x10: "generalReject",
                0x11: "serviceNotSupported",
                0x12: "subFunctionNotSupported_invalidFormat",
                0x22: "conditionsNotCorrect",
                0x31: "requestOutOfRange",
                0x33: "securityAccessDenied",
                0x78: "responsePending",
            }
            status = f"NRC_0x{nrc:02X}"
            dec = f"NRC 0x{nrc:02X} ({nrc_names.get(nrc, 'Unknown')}) for SID 0x{collected[1]:02X}"
        else:
            status = "OK"
            ascii_txt = "".join(chr(b) if 32 <= b < 127 else "." for b in collected)
            dec = f"Positive ({len(collected)}B) ASCII='{ascii_txt}'"

        self.diag_result.emit({
            "label": label,
            "req_id": f"0x{req_id:03X}",
            "resp_id": f"0x{resp_id:03X}",
            "req_hex": req_hex,
            "status": status,
            "resp_hex": " ".join(f"{b:02X}" for b in collected),
            "raw_frames": raw_resp_frames,
            "decoded": dec,
            "sideband_count": len(sideband),
        })

    def _exec_raw_with_watch(self, can_id: int, data: List[int], watch_ms: int) -> None:
        snap = {cid: ev.raw_hex for cid, ev in self._last_frames.items()}
        self._send_can_wire(can_id, data)
        if watch_ms <= 0:
            return
        t_end = time.monotonic() + (watch_ms / 1000.0)
        diffs: List[str] = []
        seen_diff = set()
        while time.monotonic() < t_end:
            evs = self._pump_rx(20)
            if evs:
                self.frames_batch.emit(evs)
            for ev in evs:
                prev = snap.get(ev.can_id)
                if prev != ev.raw_hex and (ev.can_id, ev.raw_hex) not in seen_diff:
                    seen_diff.add((ev.can_id, ev.raw_hex))
                    tag = "NEW_ID" if prev is None else "CHANGED"
                    diffs.append(f"[{tag}] {ev.can_id_hex}: {ev.raw_hex} ({ev.decoded})")
            time.sleep(0.005)
        self.custom_diff_result.emit({
            "tx": f"0x{can_id:03X} [{ ' '.join(f'{b:02X}' for b in data) }]",
            "diffs": diffs,
        })

    def run(self) -> None:
        last_stats = 0.0
        while not self._stop_req:
            try:
                # 1. Drain queued UI actions (coalescing continuous sliders & rapid duplicate toggles)
                pending_coalesced: Dict[str, str] = {}
                pending_simhub: Optional[str] = None
                other_cmds: List[Tuple[str, Any]] = []
                coalesce_prefixes = (
                    "rpm ", "speed ", "fuel ", "temp ", "oil ", "fuelrate ", "backlight ",
                    "ign ", "ind ", "low ", "high ", "fog ", "rfog ", "bl ", "hb ",
                    "cruise ", "cruisealt ", "kwpfuel ", "gearboxtx ", "suppress ", "txmode ",
                )
                while True:
                    try:
                        kind, arg = self._cmd_q.get_nowait()
                    except queue.Empty:
                        break
                    if kind == "SIMHUB":
                        pending_simhub = arg
                    elif kind == "CLI":
                        s_arg = arg.strip()
                        toks = s_arg.split()
                        if toks and any(s_arg.startswith(pfx) for pfx in coalesce_prefixes):
                            pending_coalesced[toks[0]] = s_arg
                        elif len(toks) == 3 and toks[0] == "cc":
                            pending_coalesced[f"cc_{toks[1]}"] = s_arg
                        else:
                            other_cmds.append((kind, arg))
                    else:
                        other_cmds.append((kind, arg))
                if pending_simhub is not None:
                    other_cmds.append(("SIMHUB", pending_simhub))
                for k_c in pending_coalesced.values():
                    other_cmds.append(("CLI", k_c))

                for kind, arg in other_cmds:
                    if kind == "SHUTDOWN":
                        self._want_connected = False
                        self._close_serial(graceful_zero=True)
                        return
                    elif kind == "CONNECT":
                        self._open_serial(arg[0], arg[1])
                    elif kind == "DISCONNECT":
                        self._want_connected = False
                        self._close_serial(graceful_zero=True)
                    elif kind in ("CLI", "SIMHUB"):
                        self._write_line(arg)
                    elif kind == "RAW_CAN":
                        self._exec_raw_with_watch(arg[0], arg[1], arg[2])
                    elif kind == "REPEATER":
                        key, en, cid, data, p_ms = arg
                        if en:
                            self._repeaters[key] = {"id": cid, "data": data, "period": p_ms / 1000.0, "next": 0.0}
                        else:
                            self._repeaters.pop(key, None)
                    elif kind == "CLEAR_REPEATERS":
                        self._repeaters.clear()
                    elif kind == "DIAG":
                        self._exec_isotp_diag(*arg)
                    elif kind == "START_SEQ":
                        self._seq_steps = []
                        for lbl, dwell_ms, cmds in arg:
                            def _make_fn(cmd_list=cmds):
                                def _fn():
                                    for c in cmd_list:
                                        if c.startswith("KWP:"):
                                            bs = [int(x, 16) for x in c[4:].split()]
                                            self._exec_isotp_diag(0x6F1, 0x660, bs, 0x60, 0.35, "AUTO_TEST")
                                        else:
                                            self._write_line(c)
                                        time.sleep(0.015)
                                return _fn
                            self._seq_steps.append((lbl, dwell_ms, _make_fn()))
                        self._seq_idx = 0
                        self._seq_total = len(self._seq_steps)
                        self._seq_next_ts = 0.0
                        self._seq_active = bool(self._seq_total)
                    elif kind == "STOP_SEQ":
                        self._seq_active = False
                        self.sequence_status.emit(False, 0, "Stopped")

                now = time.monotonic()

                # 1b. Auto-reconnect if unexpectedly dropped while user wanted connection
                if self._want_connected and not self._connected and now >= self._next_reconnect_ts:
                    self._open_serial(self._port, self._baud, is_reconnect=True)
                    now = time.monotonic()

                # 2. Periodic custom repeaters
                if self._connected and self._repeaters:
                    for key, rp in list(self._repeaters.items()):
                        if now >= rp["next"]:
                            self._send_can_wire(rp["id"], rp["data"])
                            rp["next"] = now + rp["period"]

                # 3. Run active Test Everything step machine
                if self._seq_active and self._connected and now >= self._seq_next_ts:
                    if self._seq_idx < self._seq_total:
                        lbl, dwell_ms, fn = self._seq_steps[self._seq_idx]
                        pct = int(((self._seq_idx + 1) / self._seq_total) * 100)
                        self.sequence_status.emit(True, pct, lbl)
                        fn()
                        self._seq_idx += 1
                        self._seq_next_ts = time.monotonic() + (dwell_ms / 1000.0)
                    else:
                        self._seq_active = False
                        self.sequence_status.emit(False, 100, "Complete")

                # 4. Pump serial RX & Link Watchdog
                if self._connected:
                    evs = self._pump_rx(20)
                    if evs:
                        self.frames_batch.emit(evs)
                    now = time.monotonic()
                    if (now - self._last_rx_ts) >= 3.5 and (now - self._last_ping_ts) >= 2.0:
                        self._last_ping_ts = now
                        self._ping_miss_count += 1
                        if self._sniff_level == 0:
                            self._write_line("ping")
                        else:
                            self._write_line("ping" if (self._ping_miss_count % 2) else "err")
                        if self._ping_miss_count >= 3:
                            wmsg = "[WATCHDOG] COM port unresponsive >7.5s — reconnecting serial..."
                            log.error(wmsg)
                            self.serial_line.emit(wmsg)
                            self._close_serial(graceful_zero=False)
                            self._next_reconnect_ts = time.monotonic() + 1.0
                else:
                    time.sleep(0.03)

                # 5. Periodic telemetry summary emit (~12.5 Hz for responsive 3D sync)
                if now - last_stats >= 0.08:
                    last_stats = now
                    snap = dict(self._live_telemetry)
                    snap["rx_unique_ids"] = len(self._rx_counts)
                    snap["rx_table"] = [
                        {
                            "can_id": ev.can_id,
                            "can_id_hex": ev.can_id_hex,
                            "count": self._rx_counts[cid],
                            "dlc": ev.dlc,
                            "raw_hex": ev.raw_hex,
                            "signal_name": ev.signal_name,
                            "decoded": ev.decoded,
                        }
                        for cid, ev in sorted(self._last_frames.items())
                    ]
                    self.stats_updated.emit(snap)
            except Exception as exc:
                log.exception("Worker loop error: %s", exc)
                self.serial_line.emit(f"[WORKER ERR] {exc}")
                time.sleep(0.25)
