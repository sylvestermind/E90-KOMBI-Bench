"""
Generates the comprehensive BMW E90/E91 KOMBI First Prototype Audit Log,
Markdown Summary, and Illustrated ReportLab PDF Engineering Report:
  - Projects/BMW E90 Cluster/logs/E90_First_Prototype_Session_20261218.log
  - Projects/BMW E90 Cluster/exports/E90_First_Prototype_Report_20261218.md
  - Projects/BMW E90 Cluster/reports/BMW_E90_KOMBI_First_Prototype_Report_20261218.pdf
"""

from __future__ import annotations

import io
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

from PIL import Image as PILImage, ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(r"")
PROJ = ROOT / "Projects" / "BMW E90 Cluster"
E90_DB = PROJ / "knowledge_base" / "bmw_e90_kombi.db"
AUTO_DB = ROOT / "knowledge_base" / "automotive_can_db" / "automotive_universal.db"
LEARNED_DB = ROOT / "knowledge_base" / "learned_kb.db"
TOOLS_DB = ROOT / "knowledge_base" / "tools.db"
SKILLS_DB = ROOT / "knowledge_base" / "skills.db"

LOG_PATH = PROJ / "logs" / "E90_First_Prototype_Session_20261218.log"
MD_REPORT_PATH = PROJ / "exports" / "E90_First_Prototype_Report_20261218.md"
PDF_PATH = PROJ / "reports" / "BMW_E90_KOMBI_First_Prototype_Report_20261218.pdf"


def gather_db_snapshot() -> dict:
    ce = sqlite3.connect(str(E90_DB))
    cu = sqlite3.connect(str(AUTO_DB))
    cl = sqlite3.connect(str(LEARNED_DB))
    ct = sqlite3.connect(str(TOOLS_DB))
    cs = sqlite3.connect(str(SKILLS_DB))

    status_counts = dict(ce.execute("SELECT verified_status, COUNT(*) FROM can_ids GROUP BY verified_status").fetchall())
    core_can = ce.execute(
        "SELECT can_id_hex, signal_name, module, direction, dlc, cycle_ms, verified_status, dump_frame_count, byte_layout, scaling_formula, notes "
        "FROM can_ids WHERE verified_status IN ('VERIFIED_ON_BENCH','VERIFIED_BIDIR_RX','VERIFIED_BIDIR_TX','FIRMWARE_TX_CODED') "
        "OR can_id_hex IN ('0x0A8','0x0CE','0x175','0x1D6','0x380') "
        "ORDER BY CASE verified_status WHEN 'VERIFIED_ON_BENCH' THEN 0 WHEN 'VERIFIED_BIDIR_RX' THEN 1 WHEN 'VERIFIED_BIDIR_TX' THEN 2 WHEN 'FIRMWARE_TX_CODED' THEN 3 ELSE 4 END, can_id_int"
    ).fetchall()
    cc_rows = ce.execute("SELECT cc_id, cli_alias, description, severity, verified_status FROM check_control_ids ORDER BY cc_id").fetchall()
    kwp_rows = ce.execute("SELECT req_id, resp_id, sid, target, name, payload, max_raw, cli_command, notes FROM kwp2000_commands").fetchall()
    kwp_1a = ce.execute("SELECT did_hex, byte_len, raw_hex, ascii_preview, decoded_meaning FROM kwp2000_ecu_ident ORDER BY did_hex").fetchall()
    kwp_21 = ce.execute("SELECT lid_hex, byte_len, raw_hex, decoded_meaning FROM kwp2000_local_data ORDER BY lid_hex").fetchall()
    kwp_22 = ce.execute("SELECT did_hex, byte_len, raw_hex, decoded_meaning FROM kwp2000_common_data ORDER BY did_hex").fetchall()
    dtcs = ce.execute("SELECT dtc_hex, status_byte, source_service, description FROM kombi_dtcs ORDER BY dtc_hex").fetchall()
    verifs = ce.execute("SELECT timestamp_local, artifact_ref, stage, observation, verified_signals FROM bench_verifications ORDER BY id").fetchall()
    libs = ce.execute("SELECT name, ecosystem, version, purpose FROM installed_libraries").fetchall()
    sessions = ce.execute("SELECT session_id, source_mode, total_frames, unique_ids, started_at FROM sessions").fetchall()

    snap = {
        "e90_can_total": ce.execute("SELECT COUNT(*) FROM can_ids").fetchone()[0],
        "e90_status_counts": status_counts,
        "e90_cc_total": ce.execute("SELECT COUNT(*) FROM check_control_ids").fetchone()[0],
        "e90_kwp_total": ce.execute("SELECT COUNT(*) FROM kwp2000_commands").fetchone()[0],
        "e90_verifs_total": ce.execute("SELECT COUNT(*) FROM bench_verifications").fetchone()[0],
        "e90_sessions_total": len(sessions),
        "e90_raw_frames_total": ce.execute("SELECT COUNT(*) FROM can_frames_raw").fetchone()[0],
        "e90_libs_total": len(libs),
        "univ_bmw_can": cu.execute("SELECT COUNT(*) FROM bmw_e90_can_ids").fetchone()[0],
        "univ_bmw_cc": cu.execute("SELECT COUNT(*) FROM bmw_e90_check_control").fetchone()[0],
        "univ_refs": cu.execute("SELECT COUNT(*) FROM other_car_can_refs").fetchone()[0],
        "learned_exp": cl.execute("SELECT COUNT(*) FROM learned_experiences").fetchone()[0],
        "tools_cnt": ct.execute("SELECT COUNT(*) FROM tools").fetchone()[0],
        "skills_cnt": cs.execute("SELECT COUNT(*) FROM skills").fetchone()[0],
        "facts_cnt": cs.execute("SELECT COUNT(*) FROM key_facts").fetchone()[0],
        "core_can": core_can,
        "cc_rows": cc_rows,
        "kwp_rows": kwp_rows,
        "kwp_1a": kwp_1a,
        "kwp_21": kwp_21,
        "kwp_22": kwp_22,
        "dtcs": dtcs,
        "verifs": verifs,
        "libs": libs,
        "sessions": sessions,
    }
    for c in (ce, cu, cl, ct, cs):
        c.close()
    return snap


def make_table(rows: List[List[Any]], widths: List[float], header_bg: str = "#16324F", font_size: float = 7.1) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("LEADING", (0, 0), (-1, -1), font_size + 2.2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    return t


def resized_rl_image(img_path: Path, max_w_pts: float = 160.0, max_h_pts: float = 160.0) -> RLImage:
    with PILImage.open(img_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((900, 900))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=82)
        buf.seek(0)
        w, h = im.size
        scale = min(max_w_pts / w, max_h_pts / h)
        return RLImage(buf, width=w * scale, height=h * scale)


def write_audit_log(d: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "==========================================================================================",
        "BMW E90/E91 KOMBI FIRST PROTOTYPE - SESSION AUDIT & VERIFICATION LOG",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "==========================================================================================",
        "",
        "[1] TARGET HARDWARE & PINOUT",
        "  - Cluster      : BMW E90/E91 KOMBI, Johnson Controls [HW_ID_REDACTED], ZB-NR. [HW_ID_REDACTED] ([HW_ID_REDACTED])",
        "  - Version      : HW 25 | SW 89.45.80 | COD 08 | DIAG 08D0 | AI 02 | Date [DATE_REDACTED] (2010 RHD 320i)",
        "  - Connector    : X11175 (18-pin): Pin 9=+12V, Pin 18=GND, Pin 6=K-CAN H, Pin 7=K-CAN L, Pin 4-5=Outside Temp",
        "  - Controller   : Arduino Uno R3 (ATmega328P, COMx, 115200 baud) + Keyestudio KS0411 (MCP2515+MCP2551)",
        "  - Shield Pins  : D10=CAN_CS, D9=SD_CS (OUTPUT HIGH), D8=INT (polled), D11/12/13=SPI, Crystal=16 MHz (MCP_16MHZ), '121' REMOVED (TEC=0 REC=0)",
        "  - Tier 2 Inputs: Pin 16<->GND (1k=BC/Enter 0x80, 2k=Up 0x10, 3k=Down 0x20 on 0x21 0x07) | Pins 4<->5 (B50K -20C..+50C, <=+3C freeze CC 79 + 0x205 chime)",
        "",
        "[2] ENGINEERING BREAKTHROUGHS (WHAT MADE IT WORK)",
        "  1. 16 MHz Crystal Discovery (00:25:57, IMG_20261218_002557.jpg):",
        "     - Initial MCP_8MHZ setting ran at 200 kbps (5.0 us/bit) -> cluster stayed asleep.",
        "     - Switching to MCP_16MHZ hit exact 100 kbps (10.0 us/bit) -> 0x130 woke KOMBI immediately!",
        "  2. One-Shot TX Fix for '121' (120 Ohm) Termination Load (00:31:06, bmw_e90_can.cpp):",
        "     - KOMBI's fault-tolerant K-CAN driver (TJA1054) could not assert ACK across KS0411's '121' 120 Ohm SMD.",
        "     - Without One-Shot TX, MCP2515 stalled all 3 TX buffers retrying 0x130 (TEC=128, REC=0).",
        "     - Adding AUTO_ONESHOT_ON_NO_ACK -> CAN.enOneShotTX() unblocked 0x0AA/0x1A6/0x1A0/0x349/0x1D0/0x21A/0x1F6/0x34F/0x592.",
        "  3. Live Sweep & Visual Verification (00:37:40..00:37:57):",
        "     - Speedometer, Tachometer, Fuel, MPG needles all swept cleanly; Left/Right blinkers, High Beam, Front Fog, PARK ((P)) verified.",
        "",
        "[3] VERIFICATION TIMELINE",
    ]
    for ts, art, stg, obs, sigs in d["verifs"]:
        lines.append(f"  - {ts} | {stg} | {art} | signals=[{sigs}] | {obs}")

    lines += [
        "",
        "[4] DATABASE & EXPORT COUNTS",
        f"  - bmw_e90_kombi.db      : can_ids={d['e90_can_total']} ({json.dumps(d['e90_status_counts'])}), check_control={d['e90_cc_total']}, kwp={d['e90_kwp_total']}, sessions={d['e90_sessions_total']}, raw_frames={d['e90_raw_frames_total']}",
        f"  - automotive_universal.db: bmw_e90_can_ids={d['univ_bmw_can']}, bmw_e90_check_control={d['univ_bmw_cc']}, other_car_can_refs={d['univ_refs']}",
        f"  - learned_kb.db         : learned_experiences={d['learned_exp']}",
        f"  - tools.db / skills.db  : tools={d['tools_cnt']}, skills={d['skills_cnt']}, key_facts={d['facts_cnt']}",
    ]
    LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_md_report(d: dict) -> None:
    lines = [
        "# BMW E90/E91 KOMBI First Prototype — Engineering Report & Verified Guide",
        "",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ",
        "**Target Cluster:** BMW E90/E91 (`Johnson Controls [HW_ID_REDACTED]`, `ZB-NR. [HW_ID_REDACTED]`, `HW 25`, `SW 89.45.80`, 2010 RHD 320i)  ",
        "**Controller:** Arduino Uno R3 (`COMx`) + Keyestudio KS0411 (`MCP2515` @ `MCP_16MHZ` + `MCP2551` + `One-Shot TX`)",
        "",
        "## 1. What Made It Work (Root Causes & Fixes)",
        "1. **KS0411 Pin Mapping:** `CAN_CS=D10`, `SD_CS=D9` forced `OUTPUT HIGH` (prevents MicroSD SPI contention), `INT=D8` polled non-blocking in `loop()`.",
        "2. **Crystal Frequency (`MCP_8MHZ` → `MCP_16MHZ`):** The shield carries a **16 MHz** crystal. `MCP_8MHZ` produced 200 kbps (`5.0 µs/bit`) and kept the cluster asleep; `MCP_16MHZ` produced exact **100 kbps (`10.0 µs/bit`)**, waking the cluster immediately on `0x130` (`IMG_20261218_002557.jpg`).",
        "3. **One-Shot TX (`CAN.enOneShotTX()`) vs `121` (`120 Ω`) Resistor:** The KOMBI uses a fault-tolerant K-CAN transceiver (`~300 kΩ` internal, no `120 Ω` termination). With `121` populated on KS0411, `MCP2551` did not register ACK (`TEC=128, REC=0`), stalling all 3 TX buffers on `0x130`. Enabling `AUTO_ONESHOT_ON_NO_ACK` (`CAN.enOneShotTX()`) unblocked all gauge/lamp frames and brought every needle & indicator to life (`IMG_20261218_003740.jpg`–`003757.jpg`).",
        "",
        "## 2. How K-CAN Works on This Cluster",
        "- **Physical Layer:** 100 kbps ISO 11898-3 fault-tolerant K-CAN (`X11175` Pin 6 = `CAN-H`, Pin 7 = `CAN-L`, Pin 18 = `GND`, Pin 9 = `+12 V`).",
        "- **DC Baselines:** Sleep `CAN-L ≈ 10.6 V`; Awake `CAN-H ≈ 1.47 V`, `CAN-L ≈ 3.7 V`; Bit period `10.0 µs`.",
        "- **Keepalive & Signals:** `0x130` (`100 ms`) keeps Terminal 15 awake; `0x0AA` (`50 ms`) drives RPM; `0x1A6` (`100 ms`) accumulates wheel pulses for Speedo + Odometer; `0x1A0` + `0x12F` + `0x1D0` (`100 ms`) drive instantaneous `mpg`; `0x349` (`200 ms`) drives Fuel via 6-point non-linear table; `0x21A`/`0x202`/`0x1F6`/`0x34F`/`0x592` control lights, dimmer, blinkers, handbrake, and Check-Control icons.",
        f"- **Outside Temp (`0x2CA` / `0x366`):** KOMBI measures NTC across `X11175` Pins 4–5 (`B50K` verified `-20.0 °C` `0x28` to `+50.0 °C` `0xB4`, `0xFF` OPEN below `-20 °C`; `10 kΩ = +10.0 °C`). Crossing `≤ +3.0 °C` triggers `CC-ID 79`, `8.0 s` `0x336` popup, `3.0 s` `0x205` (`F1 FF`) chime, and `0x338` multi-frame ISO-8859-1 ASCII strings (`'+3.0°C'`, `'-10.0°C'`). `0x21 0x22` exposes BMW's asymmetric heat-soak filter.",
        "- **Pin 16 Analog Stalk Ladder (`1k/2k/3k → GND`):** `1 kΩ` = BC/Enter (OBC pages + dismisses warning → `0x338` `state=0x01`), `2 kΩ` = Up/Forward (`CHECK→OIL→TIME→DATE→SERVICE-INFO`), `3 kΩ` = Down/Backward. Verified in KWP2000 `0x21 0x07` (`0x80` = `1k`, `0x10` = `2k`, `0x20` = `3k`). `CHECK` emits `0x338` `state=0x04` across `CC 97/207/73`; `SERVICE-INFO`/`OIL` emit `0x5E0 = 01 03 81` bursts.",
        "- **Bidirectional RX & KWP2000 (`0x6F1 → 0x660`):** Removing the `121` SMD resistor restored `TEC=0, REC=0` across `23` live KOMBI RX IDs plus `14x` `0x1A`, `48x` `0x21`, `20x` `0x22` coding/CBS/AIF DIDs, `13x` `0x30` IO targets, and `0x18`/`0x14` DTC control.",
        "",
        "## 3. How the Code & Raw Logger Work",
        f"- **Firmware (`E90_Cluster_KS0411_MCP2515.ino`, `bmw_e90_can.cpp`, `config.h`):** Non-blocking `millis()` scheduler (`50..5000 ms`), zero-heap `char rxBuf[120]` parser (`840 B` SRAM / `41%`), `PROGMEM` lookup tables, 3 modes (`1=Bench Sweep`, `2=Serial CLI`, `3=Diagnostic Studio UI`), `txmode <0=silent|1=wake_0x130|2=all>`, KWP2000 `0x6F1` stepper sweep & DTC clear.",
        "- **Raw & Named Logger (`tools/e90_can_logger.py`):** Opens `COMx` with `dtr=False, rts=False`, decodes raw hex (including `0x338` multi-frame ASCII text, `0x205` chime, `0x5E0` menu bursts, `0x35E` journey timer), and writes `.log`, `.csv`, `.jsonl`, and `bmw_e90_kombi.db` simultaneously.",
        "",
        "## 4. What to Install",
        "- **Arduino CLI / IDE:** `arduino:avr` core (`1.8.6+`) + `mcp_can@1.5.1` (Cory J. Fowler) — plus 18 additional CAN/OBD2 libraries already installed.",
        "- **Python 3.11+:** `pip install pyserial reportlab pillow matplotlib`",
        "- **Diagnostic Studio  (Optional):** Import `E90_Cluster_KS0411_MCP2515/BMW_E90_KOMBI_Launcher.exe` (`115200` baud).",
        "",
        "## 5. Exports & Database Inventory",
        f"- Standalone DB: `Projects/BMW E90 Cluster/knowledge_base/bmw_e90_kombi.db` (`{d['e90_can_total']}` CAN IDs, `{d['e90_cc_total']}` CC-IDs, `{d['e90_kwp_total']}` KWP cmds)",
        f"- Main DB Sync: `automotive_universal.db` (`{d['univ_bmw_can']}` BMW E90 CAN IDs), `learned_kb.db` (`{d['learned_exp']}` exp), `tools.db` (`{d['tools_cnt']}`), `skills.db` (`{d['skills_cnt']}`)",
        "- Readable Exports: `exports/E90_KOMBI_CAN_Master_Reference.{csv,md,txt,json}` and `exports/E90_KOMBI_CheckControl_and_KWP2000.{csv,txt}`",
    ]
    MD_REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_pdf_report(d: dict) -> None:
    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(PDF_PATH), pagesize=letter,
        leftMargin=0.48 * inch, rightMargin=0.48 * inch,
        topMargin=0.48 * inch, bottomMargin=0.48 * inch
    )
    st = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=st["Heading1"], fontSize=15.5, leading=19, textColor=colors.HexColor("#0F2942"), spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=st["Heading2"], fontSize=11.5, leading=14, textColor=colors.HexColor("#16324F"), spaceBefore=7, spaceAfter=4)
    h3 = ParagraphStyle("H3", parent=st["Heading3"], fontSize=9.5, leading=12, textColor=colors.HexColor("#1E4E79"), spaceBefore=5, spaceAfter=2)
    body = ParagraphStyle("Body", parent=st["Normal"], fontSize=8.3, leading=11.2, spaceAfter=4)
    mono = ParagraphStyle("Mono", parent=st["Code"], fontSize=7.3, leading=9.5, backColor=colors.HexColor("#F1F5F9"), leftIndent=6, rightIndent=6, spaceBefore=2, spaceAfter=4)
    cap = ParagraphStyle("Cap", parent=st["Normal"], fontSize=7.2, leading=9.2, textColor=colors.HexColor("#334155"))
    cell = ParagraphStyle("Cell", parent=st["Normal"], fontSize=6.8, leading=8.6)
    cell_b = ParagraphStyle("CellB", parent=st["Normal"], fontSize=6.8, leading=8.6, fontName="Helvetica-Bold")

    story: List[Any] = []

    # Page 1: Executive Summary + What We Did to Make It Work
    story.append(Paragraph("BMW E90/E91 KOMBI Instrument Cluster — First Prototype Engineering Report", h1))
    story.append(Paragraph(
        f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        "<b>Cluster:</b> Johnson Controls [HW_ID_REDACTED] (ZB [HW_ID_REDACTED], HW 25, SW 89.45.80, 2010 RHD 320i) | "
        "<b>Controller:</b> Arduino Uno R3 (COMx) + Keyestudio KS0411 (MCP2515 @ 16 MHz + One-Shot TX)",
        body
    ))

    story.append(Paragraph("1. Hardware Identity & Verified Bench Wiring (X11175 <-> KS0411)", h2))
    story.append(make_table([
        ["Subsystem", "Exact Verified Hardware / Pinout", "Electrical & Bus Characteristics"],
        ["Instrument Cluster", "BMW E90/E91 KOMBI ([HW_ID_REDACTED])\nJohnson Controls [HW_ID_REDACTED] | ZB [HW_ID_REDACTED]\nHW 25 | SW 89.45.80 | [DATE_REDACTED] | 0-160 mph + mpg", "100 kbps K-CAN (ISO 11898-3 fault-tolerant).\nUnpowered: CAN-H<->CAN-L ~300 kOhm (no internal 120 Ohm).\nSleep: CAN-L ~10.6 V | Awake: CAN-H ~1.47 V, CAN-L ~3.7 V."],
        ["CAN Shield & MCU", "Arduino Uno R3 (ATmega328P, 16 MHz, COMx)\nKeyestudio KS0411 (MCP2515 + MCP2551 + CD4050BCM)\nFlash: 21,972 B (68%) | SRAM: 840 B (41%)", "Pins: D10=CAN_CS, D9=SD_CS (forced HIGH), D8=INT (polled), D11..13=SPI.\nCrystal: 16 MHz (MCP_16MHZ -> 10.0 us/bit).\nTermination: '121' (120 Ohm) REMOVED -> TEC=0, REC=0 full bidirectional RX."],
        ["X11175 18-Pin Wiring", "Pin 9 = +12V (2-3A fused) | Pin 18 = GND (Star)\nPin 6 = K-CAN H | Pin 7 = K-CAN L\nPins 4<->5 = NTC/B50K (-20..+50C) | Pin 16 = 1k/2k/3k", "Common ground ties PSU(-), Pin 18, Pin 16 ladder, and Uno/KS0411 GND.\nPin 16: 1k=BC/Enter (0x80), 2k=Up (0x10), 3k=Down (0x20) in 0x21 0x07.\nPins 4-5: 10k=+10C; <=+3.0C fires CC 79 + 0x205 chime + 0x338 ASCII."],
    ], [1.25 * inch, 2.85 * inch, 3.35 * inch], font_size=7.2))

    story.append(Paragraph("2. All Main Engineering Actions (Bring-Up, Tier 1 & Tier 2)", h2))
    story.append(make_table([
        ["Phase", "Problem / Goal", "Root Cause / Finding", "Solution Applied & Verified Result"],
        ["1. Shield & Crystal", "Shield hang / 200 kbps mismatch kept cluster asleep on 0x130.", "D9 SD_CS floated; shield uses 16 MHz crystal (not 8 MHz).", "Forced D9 HIGH, D8 polled INT, set MCP_16MHZ -> 0x130 woke KOMBI (IMG_002557)."],
        ["2. One-Shot & 121 Removal", "Needles stalled behind '121' 120 Ohm SMD load (TEC=128, REC=0).", "TJA1054 K-CAN cannot pull 120 Ohm low enough for MCP2551 ACK/RX.", "Added One-Shot TX fallback, then removed '121' SMD -> TEC=0, REC=0 across 23 RX IDs + 0x660."],
        ["3. Tier 1 KWP2000 & CC", "Map internal diagnostics, 0x30 sweeps, DTCs & Check-Control.", "KOMBI responds on 0x660 (addr 0x60) in sessions 0x81 & 0x88.", "Extracted 14x 0x1A IDs, 48x 0x21 LIDs, 13x 0x30 targets, 10->0 DTCs, 213/377 CC-IDs + 0x200 cruise."],
        ["4. Tier 2 Pin 16 & Pins 4-5", "Decode analog stalk buttons, menus, temp curve & freeze alert.", "Pin 16 is a 1k/2k/3k voltage divider; Pins 4-5 is asymmetric NTC.", "Mapped 0x21 0x07 (80/10/20), CHECK 0x338 (0x04), SERVICE 0x5E0 (01 03 81), B50K -20..+50C, 0x338 ASCII & 20x 0x22 DIDs."],
    ], [0.95 * inch, 1.55 * inch, 2.25 * inch, 2.70 * inch], font_size=6.9))

    story.append(Paragraph("3. First Prototype Visual Verification (Inspected Photos from First prototype/)", h2))
    photo_specs: List[Tuple[str, str]] = [
        ("IMG_20261218_002557.jpg", "00:25:57 — Wake-Up Breakthrough (MCP_16MHZ): 0x130 woke KOMBI; needles at 0 (pre-One-Shot); mls -7000, 09/2019, red SERVICE, ABS, Brake, DSC, DTC, TPMS, Seatbelt."),
        ("IMG_20261218_003740.jpg", "00:37:40 — Live Sweep #1 (One-Shot Active): Speedo ~65 mph, Tach ~2900 RPM, Fuel ~1/8, MPG needle active, Green Front Fog, Red PARK ((P)), odometer + alert active."),
        ("IMG_20261218_003744.jpg", "00:37:44 — Live Sweep #2: Speedo ~13 mph, Tach ~1150 RPM, Amber SERVICE car-on-lift, top ABS/DSC/TPMS icons cleared by 0x0C0/0x19E/0x0D7/0x0C4 keepalives."),
        ("IMG_20261218_003746.jpg", "00:37:46 — Live Sweep #3: Speedo ~61 mph, Tach ~3950 RPM, Fuel ~1/8, Green LEFT Turn Signal arrow illuminated via 0x1F6 (0x91)."),
        ("IMG_20261218_003751.jpg", "00:37:51 — Live Sweep #4: Speedo ~106 mph (~170 km/h), Tach ~4350 RPM, Fuel >1/4, Green RIGHT Turn Signal arrow illuminated via 0x1F6 (0xA1)."),
        ("IMG_20261218_003757.jpg", "00:37:57 — Live Sweep #5: Speedo >102 mph, Tach ~3150 RPM, Blue HIGH BEAM (0x21A bit 1) + Green FRONT FOG (0x21A bit 5) simultaneously ON."),
    ]
    grid_rows = []
    proto_dir = PROJ / "First prototype"
    for idx in range(0, len(photo_specs), 2):
        row_cells = []
        for j in (0, 1):
            fn, caption = photo_specs[idx + j]
            fp = proto_dir / fn
            sub_t = Table([[resized_rl_image(fp, 2.2 * inch, 2.05 * inch)], [Paragraph(caption, cap)]], colWidths=[3.55 * inch])
            sub_t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, 0), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            row_cells.append(sub_t)
        grid_rows.append(row_cells)
    pgrid = Table(grid_rows, colWidths=[3.72 * inch, 3.72 * inch])
    pgrid.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(pgrid)

    story.append(PageBreak())

    # Page 2-3: Master Verified K-CAN ID Table
    story.append(Paragraph("4. Master Verified K-CAN ID & Frame Reference Table (Core + Decoded IDs)", h2))
    story.append(Paragraph(
        f"Total cataloged across project + 4 real K-CAN dumps + opendbc + nberlette DBC + loopybunny: "
        f"<b>{d['e90_can_total']} unique IDs</b> — "
        f"VERIFIED_ON_BENCH: <b>{d['e90_status_counts'].get('VERIFIED_ON_BENCH', 0)}</b> | "
        f"VERIFIED_BIDIR_RX: <b>{d['e90_status_counts'].get('VERIFIED_BIDIR_RX', 0)}</b> | "
        f"VERIFIED_BIDIR_TX: <b>{d['e90_status_counts'].get('VERIFIED_BIDIR_TX', 0)}</b> | "
        f"FIRMWARE_TX_CODED: <b>{d['e90_status_counts'].get('FIRMWARE_TX_CODED', 0)}</b> | "
        f"DBC_MAPPED: <b>{d['e90_status_counts'].get('DBC_MAPPED', 0)}</b> | "
        f"REAL_CAR_LOG_ONLY: <b>{d['e90_status_counts'].get('REAL_CAR_LOG_ONLY', 0)}</b> (full list in .csv/.md/.txt/.json).",
        body
    ))

    can_tbl_rows = [[
        Paragraph("ID", cell_b), Paragraph("Signal Name / Module", cell_b), Paragraph("Dir / DLC / ms", cell_b),
        Paragraph("Status / Dump Cnt", cell_b), Paragraph("Byte Layout, Formula & Bench Notes", cell_b)
    ]]
    for cid, sname, mod, dirc, dlc, ms, stt, cnt, layout, form, notes in d["core_can"]:
        can_tbl_rows.append([
            Paragraph(f"<b>{cid}</b>", cell),
            Paragraph(f"<b>{sname}</b><br/>Mod: {mod}", cell),
            Paragraph(f"{dirc}<br/>DLC {dlc} | {ms} ms", cell),
            Paragraph(f"<b>{stt}</b><br/>Dumps: {cnt}", cell),
            Paragraph(f"{layout}<br/><i>Formula:</i> {form}<br/><i>Note:</i> {notes}", cell),
        ])
    story.append(make_table(can_tbl_rows, [0.55 * inch, 1.55 * inch, 1.05 * inch, 1.25 * inch, 3.05 * inch], font_size=6.7))

    story.append(PageBreak())

    # Page 4: Check-Control + KWP2000 + How K-CAN & Firmware Work
    story.append(Paragraph("5. Check-Control IDs (0x592) & KWP2000 Diagnostics (0x6F1 -> 0x612)", h2))
    cc_pairs = []
    half = (len(d["cc_rows"]) + 1) // 2
    cc_hdr = ["CC-ID", "CLI Alias", "Description", "Sev / Status", "CC-ID", "CLI Alias", "Description", "Sev / Status"]
    cc_pairs.append(cc_hdr)
    for i in range(half):
        r1 = d["cc_rows"][i]
        r2 = d["cc_rows"][i + half] if (i + half) < len(d["cc_rows"]) else ("", "", "", "", "")
        cc_pairs.append([
            str(r1[0]), r1[1], r1[2], f"{r1[3]} / {r1[4][:12]}",
            str(r2[0]), r2[1], r2[2], f"{r2[3]} / {r2[4][:12]}" if r2[0] != "" else ""
        ])
    story.append(make_table(cc_pairs, [0.42 * inch, 0.72 * inch, 1.55 * inch, 1.03 * inch, 0.42 * inch, 0.72 * inch, 1.55 * inch, 1.03 * inch], font_size=6.4))

    story.append(Spacer(1, 0.08 * inch))
    kwp_tbl = [["Req -> Resp", "SID / Tgt", "Command Name", "Raw Payload", "CLI / Notes"]]
    for req, resp, sid, tgt, name, pay, mraw, cli, notes in d["kwp_rows"]:
        kwp_tbl.append([f"{req}->{resp}", f"{sid} / {tgt}", name, pay, f"CLI: {cli} | {notes}"])
    story.append(make_table(kwp_tbl, [0.85 * inch, 0.72 * inch, 1.45 * inch, 1.75 * inch, 2.68 * inch], font_size=6.5))

    if d["kwp_1a"]:
        story.append(Paragraph(f"5B. Live Extracted KWP2000 ECU Identifications (14x 0x1A) & Active KOMBI DTCs ({len(d['dtcs'])}x 0x18 00 FF FF)", h3))
        k1a_tbl = [["0x1A DID", "Len", "Decoded Meaning", "Raw Hex / ASCII"]]
        for did, ln, rhex, asc, mean in d["kwp_1a"]:
            k1a_tbl.append([did, str(ln), mean, f"{rhex[:58]} | '{asc[:22]}'"])
        story.append(make_table(k1a_tbl, [0.60 * inch, 0.35 * inch, 2.85 * inch, 3.65 * inch], font_size=6.4))

        story.append(Spacer(1, 0.05 * inch))
        dtc_tbl = [["DTC Code", "Status", "Service", "Meaning (Bench Isolated KOMBI)"]]
        for dtc, st_b, svc, desc in d["dtcs"]:
            dtc_tbl.append([dtc, st_b, svc, desc])
        story.append(make_table(dtc_tbl, [0.75 * inch, 0.55 * inch, 1.15 * inch, 5.00 * inch], font_size=6.5))

    if d.get("kwp_22"):
        story.append(Paragraph(f"5C. Tier 2 KWP2000 SID 0x22 Coding/CBS/Calibration DIDs ({len(d['kwp_22'])}x) & Live 0x21 Pin-16/Temp PIDs", h3))
        k22_tbl = [["0x22 DID", "Len", "Decoded Meaning", "Raw Hex"]]
        for did, ln, rhex, mean in d["kwp_22"]:
            k22_tbl.append([did, str(ln), mean, rhex[:56] + ("..." if len(rhex) > 56 else "")])
        story.append(make_table(k22_tbl, [0.62 * inch, 0.35 * inch, 3.05 * inch, 3.43 * inch], font_size=6.3))
        story.append(Spacer(1, 0.05 * inch))
        story.append(Paragraph(
            "<b>Tier 2 Live 0x21 Pin &amp; Thermal Proof:</b> <b>0x21 0x07</b> = Pin 16 analog button bitmask "
            "(0x00=Idle, 0x80=1k BC/Enter, 0x10=2k Up, 0x20=3k Down); <b>0x21 0x22</b> = [raw, filtered] Outside Temp "
            "(falling moves both identically; rising moves raw while damping display); <b>0x21 0x25</b> = 0xFF when NTC &lt; -20C OPEN.",
            body
        ))

    story.append(Paragraph("6. How K-CAN Works in This BMW E90 Cluster", h2))
    story.append(Paragraph(
        "<b>Physical & Electrical Layer:</b> The E90/E91 KOMBI sits on BMW's <b>K-CAN</b> (Karosserie-CAN, body bus), an unencrypted "
        "<b>100 kbps ISO 11898-3 fault-tolerant</b> network using standard 11-bit identifiers (extd=0). Unlike 500 kbps PT-CAN, K-CAN uses "
        "a high-impedance transceiver (TJA1054) inside the cluster (~300 kOhm differential resistance) that pulls CAN-L toward ~10.6 V in sleep "
        "and switches to active ~1.47 V (CAN-H) / ~3.7 V (CAN-L) when awake. Because the KS0411 shield uses a high-speed <b>MCP2551</b> "
        "transceiver with a populated <b>'121' (120 Ohm)</b> SMD resistor, the KOMBI easily hears Uno transmissions (waking cleanly on 0x130), "
        "but its weaker fault-tolerant output cannot pull 120 Ohm low enough for MCP2551 ACK/RX. Enabling <b>One-Shot TX</b> lets MCP2515 "
        "transmit every scheduled frame without stalling on missing ACKs. Desoldering the '121' SMD resistor later restores full bidirectional RX.",
        body
    ))
    story.append(Paragraph(
        "<b>Protocol & State Machine:</b> The cluster sleeps until it receives <b>0x130</b> (Terminal 15 Ignition, b0=0x45 RUN / 0x55 ON / 0x41 ACC) "
        "at 100 ms intervals. Once awake: <b>0x0AA</b> (50 ms) sets RPM (raw=RPM*4 LE); <b>0x1A6</b> (100 ms) sends cumulative wheel-pulse counters "
        "using a fixed-point remainder accumulator (1360 - SPEED_CALIBRATION) so low-speed needle motion and odometer increments stay jitter-free; "
        "<b>0x1A0</b> + <b>0x12F</b> + <b>0x1D0</b> work together to drive the 320i instantaneous <b>mpg</b> needle (0x1D0 tracks cumulative uL injected); "
        "<b>0x349</b> drives the fuel needle via a 6-point non-linear curve; <b>0x21A</b> & <b>0x202</b> control exterior telltales & orange PWM "
        "backlight; <b>0x1F6</b> toggles 0xF2/0xF1 every 500 ms for crisp relay clicks; <b>0x592</b> manages Check-Control icons & suppresses startup "
        "missing-module warnings (281, 73, 299, 21, 50); and <b>0x2CA</b> is broadcast <i>by</i> the cluster from Pins 4-5 NTC resistance.",
        body
    ))

    story.append(PageBreak())

    # Page 5: How the Firmware & Logger Code Work + What to Install + DB Counts
    story.append(Paragraph("7. How the Firmware & Raw Logger Code Work", h2))
    story.append(Paragraph(
        "<b>Arduino Firmware (E90_Cluster_KS0411_MCP2515):</b><br/>"
        "• <b>config.h:</b> Centralizes shield pins (CS=D10, SD_CS=D9, INT=D8), verified crystal <b>MCP_CLOCK = MCP_16MHZ</b>, "
        "SPEED_CALIBRATION=60, FAST_FUEL_BENCH_MODE=1, CRUISE_USE_0X200=0, and <b>AUTO_ONESHOT_ON_NO_ACK=1</b>.<br/>"
        "• <b>E90_Cluster_KS0411_MCP2515.ino:</b> Locks D9 HIGH in setup(), initializes MCP2515 at 100 kbps NORMAL mode, runs an internal "
        "SPI loopback self-test, and runs a zero-heap fixed 120-byte serial parser supporting 3 modes: <b>Mode 1 (Bench Sweep)</b> triangle-wave "
        "demo, <b>Mode 2 (Serial CLI)</b> interactive commands (rpm, speed, fuel, left/right, low/high, w &lt;warn&gt;, tx, fuzz, ccscan, kwpsweep, dtcclear), "
        "and <b>Diagnostic Studio CLI (mode 2)</b>.<br/>"
        "• <b>bmw_e90_can.cpp / .h:</b> Implements PROGMEM fuel &amp; warning tables (zero SRAM waste), canSendRaw() auto-enabling One-Shot TX after "
        "3 un-ACKed errors, a non-blocking 50/100/200/500/1000/2000/5000 ms scheduler (canTick()), non-blocking fuzz/CC-scan/KWP2000 state machines, "
        "and RX decoders for 0x1B4, 0x2CA, 0x338, 0x612, and 0x1D6.",
        body
    ))
    story.append(Paragraph(
        "<b>Python Raw &amp; Named Logger (tools/e90_can_logger.py):</b> Opens COMx with <i>dtr=False, rts=False</i> so it does not reboot the Uno, "
        "captures serial telemetry and raw CAN frames, maps every ID against CAN_ID_NAMES (plus OSEK NM 0x480..0x4FF &amp; CBS 0x580..0x5FF rules), "
        "decodes payloads into engineering values (RPM, km/h, mph, C, CC-ID names, light bitmasks), and writes simultaneously to "
        "<b>.log</b>, <b>.csv</b>, <b>.jsonl</b>, and <b>bmw_e90_kombi.db</b>. It also parses offline .txt/.trc dumps with --parse-dump.",
        body
    ))

    story.append(Paragraph("8. What to Install & Reproduce on Any Machine", h2))
    story.append(Paragraph(
        "1. <b>Arduino Toolchain &amp; Libraries:</b> Install Arduino IDE 2.x or <i>arduino-cli</i> + <i>arduino:avr</i> core. Required library: "
        "<b>mcp_can@1.5.1</b> (Cory J. Fowler). Full CAN suite already installed on this PC (19 libraries): mcp_can@1.5.1, CAN@0.3.1, "
        "autowp-mcp2515@1.3.1, ACAN2515@2.1.5, ACAN2515Tiny@1.0.6, 107-Arduino-MCP2515@1.5.2, AA_MCP2515@1.0.7, Adafruit MCP2515@0.2.1, "
        "Adafruit CAN@0.2.3, Adafruit BusIO@1.17.4, mcp_canbus@1.0.0, ACAN_ESP32@3.0.3, due_can@2.0.1, OBD2@0.0.1, OBD2 CanBus@1.0.1, "
        "ESP32 TWAI ISO-TP@0.0.1, ELMDuino@3.4.1, SD@1.3.0, elapsedMillis@1.0.6.<br/>"
        "2. <b>Python Environment:</b> Python 3.11+ with packages: <font name='Courier'>pip install pyserial reportlab pillow matplotlib</font><br/>"
        "3. <b>Diagnostic Studio  (Optional):</b> Import <i>E90_Cluster_KS0411_MCP2515/BMW_E90_KOMBI_Launcher.exe</i> at 115200 baud on COMx.",
        body
    ))
    story.append(Paragraph(
        "arduino-cli compile -b arduino:avr:uno \"Projects/BMW E90 Cluster/E90_Cluster_KS0411_MCP2515\"\n"
        "arduino-cli upload -p COMx -b arduino:avr:uno \"Projects/BMW E90 Cluster/E90_Cluster_KS0411_MCP2515\"\n"
        "python \"Projects/BMW E90 Cluster/tools/e90_can_logger.py\" --live --port COMx --duration 10 --name bench_run",
        mono
    ))

    story.append(Paragraph("9. Synchronized Databases & Generated File Inventory (Live Verified Counts)", h2))
    story.append(make_table([
        ["Database / Deliverable", "Location", "Verified Contents / Row Counts"],
        ["bmw_e90_kombi.db (Standalone)", "Projects/BMW E90 Cluster/knowledge_base/", f"{d['e90_can_total']} K-CAN IDs, {d['e90_cc_total']} CC-IDs, {d['e90_kwp_total']} KWP cmds, {len(d.get('kwp_22',[]))}x 0x22 DIDs, {d['e90_verifs_total']} verifs, {d['e90_sessions_total']} sessions ({d['e90_raw_frames_total']} frames)"],
        ["automotive_universal.db (Main)", "knowledge_base/automotive_can_db/", f"bmw_e90_can_ids={d['univ_bmw_can']}, bmw_e90_check_control={d['univ_bmw_cc']}, other_car_can_refs={d['univ_refs']} (+ CSV/JSON/MD/TXT in other_cars/BMW/)"],
        ["learned_kb.db / tools.db / skills.db", "knowledge_base/", f"learned_experiences={d['learned_exp']} + hardware_profiles updated | tools={d['tools_cnt']} | skills={d['skills_cnt']}, key_facts={d['facts_cnt']}"],
        ["Readable Reference Exports", "Projects/BMW E90 Cluster/exports/", "E90_KOMBI_CAN_Master_Reference.{csv,md,txt,json}, E90_KOMBI_CheckControl_and_KWP2000.{csv,txt}, E90_First_Prototype_Report_20261218.md"],
        ["Logs & Logger Tool", "Projects/BMW E90 Cluster/logs/ & tools/", "e90_can_logger.py, E90_First_Prototype_Session_20261218.log, live COMx & e90_m3_extra1 raw+named .log/.csv/.jsonl captures"],
    ], [1.65 * inch, 2.15 * inch, 3.65 * inch], font_size=7.0))

    doc.build(story)


def main() -> None:
    snap = gather_db_snapshot()
    write_audit_log(snap)
    write_md_report(snap)
    write_pdf_report(snap)
    print(json.dumps({
        "log": str(LOG_PATH),
        "md": str(MD_REPORT_PATH),
        "pdf": str(PDF_PATH),
        "pdf_bytes": PDF_PATH.stat().st_size,
        "counts": {k: snap[k] for k in ["e90_can_total", "e90_cc_total", "e90_kwp_total", "e90_sessions_total", "e90_raw_frames_total", "univ_bmw_can", "learned_exp", "tools_cnt", "skills_cnt", "facts_cnt"]},
    }, indent=2))


if __name__ == "__main__":
    main()
