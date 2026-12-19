"""
Shared serial/CAN/KWP2000 transport and safety helpers for BMW E90/E91 KOMBI discovery.

Safety & reliability guarantees enforced here:
  1. Keeps 0x130 keepalive (100 ms) active via ign 3 + txmode 1 (wake_only) or txmode 2.
  2. Hard-blocks destructive or EEPROM/flash/memory KWP2000 SIDs (0x11, 0x23, 0x2E, 0x34..0x37, 0x3B).
  3. Paces serial CLI TX commands cleanly to avoid MCP2515 TX contention and COMx RX_OVR.
  4. Redacts donor VIN ASCII/hex tokens before writing public-facing exports or summaries.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import serial

TOOLS_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = TOOLS_DIR.parent
LOGS_DIR = PROJECT_DIR / "logs"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from e90_can_logger import CC_ID_NAMES, CAN_ID_NAMES, decode_frame as logger_decode_frame  # noqa: E402


VERIFIED_BASELINE_CC_IDS = frozenset({42, 50, 73, 79, 97, 207, 215, 281, 286, 357})

KNOWN_CC_NAMES: Dict[int, str] = dict(CC_ID_NAMES)

# Safety Rule 2: Never allow memory write/read-mem/coding-write/boot/reset services in automated sweeps
BLOCKED_KWP_SIDS = frozenset({0x11, 0x23, 0x2E, 0x34, 0x35, 0x36, 0x37, 0x3B})

NRC_NAMES: Dict[int, str] = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported_invalidFormat",
    0x13: "incorrectMessageLengthOrInvalidFormat",
    0x21: "busyRepeatRequest",
    0x22: "conditionsNotCorrect",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x78: "responsePending",
    0x80: "serviceNotSupportedInActiveSession",
}

RX_RE = re.compile(r"^RX\s+0x([0-9A-Fa-f]+)\s+\[(\d+)\]\s*(.*)$")
# Match typical BMW short 7-char donor VINs (e.g., letter + 6 hex/digits) inside public strings if present
VIN_ASCII_RE = re.compile(r"\b[VIN_REDACTED]\d?\b", re.IGNORECASE)


def mask_vin(text: str) -> str:
    """Redact known donor VIN strings from public-facing output/exports (Safety Rule 5)."""
    if not text:
        return text
    return VIN_ASCII_RE.sub("[REDACTED_VIN]", text)


def decode_can_frame(can_id: int, data: Sequence[int]) -> str:
    """Reuse e90_can_logger frame decoder and sanitize any VIN payload."""
    if can_id == 0x380:
        return "CAS_VIN=[REDACTED_VIN]"
    return mask_vin(logger_decode_frame(can_id, list(data)))


@dataclass
class RxFrame:
    ts: float
    can_id: int
    data: List[int]

    @property
    def can_id_hex(self) -> str:
        return f"0x{self.can_id:03X}"

    @property
    def raw_hex(self) -> str:
        return " ".join(f"{b:02X}" for b in self.data)

    @property
    def decoded(self) -> str:
        return decode_can_frame(self.can_id, self.data)


class KombiBenchClient:
    """Paced serial interface to Arduino Uno + KS0411 (COMx, 115200 baud)."""

    def __init__(self, port: str = "COMx", baud: int = 115200, tx_pace_s: float = 0.025):
        self.port = port
        self.baud = baud
        self.tx_pace_s = max(0.01, tx_pace_s)
        self._last_tx = 0.0
        self.ser = serial.Serial()
        self.ser.port = port
        self.ser.baudrate = baud
        self.ser.timeout = 0.04
        self.ser.dtr = False
        self.ser.rts = False
        self.ser.open()
        time.sleep(0.25)
        self.ser.read_all()

    def __enter__(self) -> "KombiBenchClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        if getattr(self, "ser", None) is not None and self.ser.is_open:
            try:
                self.send_cli("sniff 1", wait_s=0.05)
                self.send_cli("mode 2", wait_s=0.05)
                self.send_cli("txmode 1", wait_s=0.05)
            except Exception:
                pass
            self.ser.close()

    def _pace(self) -> None:
        elapsed = time.time() - self._last_tx
        if elapsed < self.tx_pace_s:
            time.sleep(self.tx_pace_s - elapsed)
        self._last_tx = time.time()

    def send_cli(self, cmd: str, wait_s: float = 0.06) -> List[str]:
        """Send one Arduino CLI command cleanly and return any immediate non-empty text lines."""
        self._pace()
        self.ser.write((cmd.strip() + "\n").encode("ascii"))
        if wait_s > 0:
            time.sleep(wait_s)
        raw = self.ser.read_all().decode("utf-8", errors="ignore")
        return [ln.strip() for ln in raw.splitlines() if ln.strip()]

    def drain(self) -> None:
        """Clear pending serial input buffer cleanly."""
        self.ser.read_all()

    def setup_wake(self, txmode: int = 1, sniff: int = 2, suppress: Optional[int] = None) -> List[str]:
        """
        Configure COMx for interactive discovery while keeping 0x130 wakeup alive.
          txmode=1 -> Arduino transmits ONLY 0x130 (100 ms); Python controls raw test frames cleanly.
          txmode=2 -> Arduino transmits full keepalive & state schedule (good for quiet CC testing).
        """
        out: List[str] = []
        for cmd in ("mode 2", "ign 3", f"txmode {txmode}", f"sniff {sniff}"):
            out.extend(self.send_cli(cmd, wait_s=0.09))
        if suppress is not None:
            out.extend(self.send_cli(f"suppress {1 if suppress else 0}", wait_s=0.07))
        time.sleep(0.15)
        self.drain()
        return out

    def tx_raw(self, can_id: int, data: Sequence[int]) -> None:
        """Transmit a raw K-CAN frame (paced via Arduino CLI `tx <HEXID> ...`)."""
        bs = [int(b) & 0xFF for b in list(data)[:8]]
        cmd = f"tx {can_id:03X} " + " ".join(f"{b:02X}" for b in bs)
        self._pace()
        self.ser.write((cmd + "\n").encode("ascii"))

    def read_rx_window(self, duration_s: float, filter_ids: Optional[Sequence[int]] = None) -> Tuple[List[RxFrame], List[str]]:
        """Collect RX CAN frames and any non-frame serial alerts/errors over `duration_s`."""
        wanted = set(filter_ids) if filter_ids is not None else None
        frames: List[RxFrame] = []
        notes: List[str] = []
        t_end = time.time() + max(0.02, duration_s)
        while time.time() < t_end:
            raw = self.ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw:
                continue
            m = RX_RE.match(raw)
            if m:
                cid = int(m.group(1), 16)
                dlc = int(m.group(2))
                bs = [int(x, 16) for x in m.group(3).split()[:dlc]]
                if wanted is None or cid in wanted:
                    frames.append(RxFrame(ts=time.time(), can_id=cid, data=bs))
            else:
                if "RX_OVR" in raw or "ERR" in raw or "FAIL" in raw:
                    notes.append(mask_vin(raw))
        return frames, notes

    def kwp_tx(
        self,
        data_bytes: Sequence[int],
        timeout: float = 0.22,
        target_addr: int = 0x60,
        resp_id: int = 0x660,
    ) -> Tuple[str, List[int], List[List[int]], List[RxFrame]]:
        """
        Send BMW extended-addressed KWP2000 request on 0x6F1 -> 0x660 with ISO-TP reassembly
        and sideband capture of any cluster RX status changes during the transaction.
        """
        if not data_bytes:
            raise ValueError("Empty KWP2000 request")
        sid = data_bytes[0] & 0xFF
        if sid in BLOCKED_KWP_SIDS:
            raise PermissionError(f"Blocked unsafe KWP2000 SID 0x{sid:02X} by safety policy")
        if len(data_bytes) > 6:
            raise ValueError("Single-frame KWP request supports <= 6 payload bytes with extended addr")

        payload = [target_addr & 0xFF, len(data_bytes)] + [int(b) & 0xFF for b in data_bytes]
        while len(payload) < 8:
            payload.append(0x00)

        self.drain()
        self.tx_raw(0x6F1, payload)

        t0 = time.time()
        iso_frames: List[List[int]] = []
        sideband: List[RxFrame] = []
        sent_fc = False
        cur_timeout = timeout

        while time.time() - t0 < cur_timeout:
            raw = self.ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw:
                continue
            m = RX_RE.match(raw)
            if not m:
                continue
            cid = int(m.group(1), 16)
            dlc = int(m.group(2))
            bs = [int(x, 16) for x in m.group(3).split()[:dlc]]
            if cid != resp_id:
                sideband.append(RxFrame(ts=time.time(), can_id=cid, data=bs))
                continue
            iso_frames.append(bs)
            if len(bs) >= 2:
                pci = bs[1]
                if (pci & 0xF0) == 0x10 and not sent_fc:
                    sent_fc = True
                    self.tx_raw(0x6F1, [target_addr & 0xFF, 0x30, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00])
                    t0 = time.time()
                    cur_timeout = max(cur_timeout, 0.45)
                elif (pci & 0xF0) == 0x00:
                    if len(bs) >= 5 and bs[2] == 0x7F and bs[4] == 0x78:
                        t0 = time.time()
                        cur_timeout = max(cur_timeout, 0.65)
                    else:
                        break
                elif (pci & 0xF0) == 0x20:
                    t0 = time.time()
                    cur_timeout = max(cur_timeout, 0.14)

        if not iso_frames:
            return ("NO_RESP", [], iso_frames, sideband)

        reasm: List[int] = []
        expected_len: Optional[int] = None
        for bs in iso_frames:
            if len(bs) < 2:
                continue
            pci = bs[1]
            if (pci & 0xF0) == 0x00:
                reasm = bs[2 : 2 + (pci & 0x0F)]
                break
            elif (pci & 0xF0) == 0x10:
                expected_len = ((pci & 0x0F) << 8) | bs[2]
                reasm.extend(bs[3:8])
            elif (pci & 0xF0) == 0x20:
                reasm.extend(bs[2:8])
        if expected_len is not None:
            reasm = reasm[:expected_len]

        if reasm and reasm[0] == 0x7F and len(reasm) >= 3:
            nrc = reasm[2]
            return (f"NRC_0x{nrc:02X}_{NRC_NAMES.get(nrc, 'unknown')}", reasm, iso_frames, sideband)
        if reasm and reasm[0] == ((sid + 0x40) & 0xFF):
            return ("OK", reasm, iso_frames, sideband)
        return ("OTHER", reasm, iso_frames, sideband)

    def read_kombi_uptime_s(self, timeout_s: float = 1.3) -> Optional[int]:
        """Read 0x328 KOMBI relative uptime counter (detects accidental cluster resets)."""
        frames, _ = self.read_rx_window(timeout_s, filter_ids=[0x328])
        if not frames:
            return None
        bs = frames[-1].data
        if len(bs) < 3:
            return None
        return bs[0] | (bs[1] << 8) | (bs[2] << 16)

    def send_592_cc(self, cc_id: int, on: bool) -> None:
        """Send Check-Control ON (0x31) or OFF (0x30) on 0x592."""
        lo, hi = cc_id & 0xFF, (cc_id >> 8) & 0xFF
        st = 0x31 if on else 0x30
        self.tx_raw(0x592, [0x40, lo, hi, st, 0xFF, 0xFF, 0xFF, 0xFF])

    def verify_bench(self, txmode: int = 1, check_kwp: bool = False) -> Dict[str, object]:
        """Run non-destructive communication & RX/KWP health check before starting a sweep."""
        self.setup_wake(txmode=txmode, sniff=2, suppress=1 if txmode == 2 else None)
        status_lines = self.send_cli("status", wait_s=0.15)
        err_lines = self.send_cli("err", wait_s=0.12)
        frames, notes = self.read_rx_window(1.2)
        rx_ids = sorted({f.can_id_hex for f in frames})

        kwp_ok = None
        kwp_resp = ""
        if check_kwp:
            st, r, _, _ = self.kwp_tx([0x10, 0x81], timeout=0.25)
            kwp_ok = st == "OK"
            kwp_resp = f"{st} ({' '.join(f'{b:02X}' for b in r)})"

        can_meta = CAN_ID_NAMES.get(0x130, {})
        ok = len(frames) > 0 and (not check_kwp or bool(kwp_ok))
        return {
            "ok": ok,
            "port": self.port,
            "txmode": txmode,
            "keepalive_id": f"0x130 ({can_meta.get('name', 'CAS_TERMINAL_15_IGNITION')})",
            "status_lines": [mask_vin(x) for x in status_lines if not x.startswith("RX ")],
            "err_lines": [mask_vin(x) for x in err_lines if not x.startswith("RX ")],
            "rx_frame_count_1_2s": len(frames),
            "rx_unique_ids": rx_ids,
            "rx_notes": notes,
            "kwp_0x10_81_ok": kwp_ok,
            "kwp_0x10_81_resp": kwp_resp,
        }
