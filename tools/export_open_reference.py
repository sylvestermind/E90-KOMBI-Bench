"""
BMW E90/E91 KOMBI Open-Source Multi-Format Exporter
===================================================
Reads the public sanitized SQLite database (`database/bmw_e90_kombi.db`)
and saved gauge calibration constants (`calibration/calibrated_constants.json`)
and exposes EVERY table and parameter in open, tool-independent formats:
  - Per-table CSVs          (`reference_tables/tables/*.csv`)
  - Per-table JSONs         (`reference_tables/tables/*.json`)
  - Full JSON Bundle        (`reference_tables/E90_KOMBI_Full_OpenSource_Bundle.json`)
  - Full Markdown Reference (`reference_tables/E90_KOMBI_Full_OpenSource_Reference.md`)
  - Full Plain-Text Dump    (`reference_tables/E90_KOMBI_Full_OpenSource_Reference.txt`)
  - Interactive HTML Viewer (`reference_tables/BMW_E90_KOMBI_OpenSource_Reference.html`)
"""

from __future__ import annotations

import csv
import html
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _cal_rows_from_json(cal_data: Dict[str, Any]) -> Tuple[List[str], List[Tuple[Any, ...]]]:
    cols = ["parameter", "value", "meaning"]
    rows: List[Tuple[Any, ...]] = [
        ("rpm_scale_permille", cal_data.get("rpm_scale_permille", 1000), "1000 = 1.000x RPM multiplier applied in 0x0AA"),
        ("speed_scale_permille", cal_data.get("speed_scale_permille", 1000), "1000 = 1.000x speed multiplier applied in 0x1A6/0x1A0"),
        ("speed_pulse_cal", cal_data.get("speed_pulse_cal", 44), "SPEED_CALIBRATION offset used in 0x1A6 wheel pulse integrator"),
        ("mpg_scale_permille", cal_data.get("mpg_scale_permille", 1000), "1000 = 1.000x instantaneous fuel-flow scale in 0x1D0"),
    ]
    fk = cal_data.get("fuel_kwp_pts", [0, 510, 1019, 1529, 2038])
    fc = cal_data.get("fuel_can_pts", [950, 1800, 2840, 4040, 5750])
    for pct, kv, cv in zip((0, 25, 50, 75, 100), fk, fc):
        rows.append((f"fuel_kwp_{pct}pct", kv, f"KWP2000 0x30 0x22 stepper steps at {pct}% fuel"))
        rows.append((f"fuel_can_{pct}pct", cv, f"K-CAN 0x349 dual-sender raw value at {pct}% fuel"))
    return cols, rows


def _md_escape(val: Any) -> str:
    s = "" if val is None else str(val)
    return s.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ")


def _render_html(bundle: Dict[str, Any]) -> str:
    tables = bundle["tables"]
    nav_buttons = []
    tab_panels = []
    html_row_limit = 1500
    for idx, (tname, tdata) in enumerate(tables.items()):
        cols: List[str] = tdata["columns"]
        rows: List[List[Any]] = tdata["rows"]
        active_cls = " active" if idx == 0 else ""
        nav_buttons.append(
            f'<button class="tab-btn{active_cls}" data-tab="{html.escape(tname)}" onclick="openTab(\'{html.escape(tname)}\')">'
            f'{html.escape(tname)} <span class="cnt">{len(rows)}</span></button>'
        )
        ths = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
        shown_rows = rows[:html_row_limit]
        trs = []
        for r in shown_rows:
            tds = "".join(f"<td>{html.escape('' if v is None else str(v))}</td>" for v in r)
            trs.append(f"<tr>{tds}</tr>")
        trunc_note = (
            f" (showing first {html_row_limit} — download CSV/JSON for all {len(rows)})"
            if len(rows) > html_row_limit
            else ""
        )
        tab_panels.append(
            f'<section id="tab-{html.escape(tname)}" class="tab-panel{active_cls}">'
            f'<div class="panel-head"><h2>{html.escape(tname)}</h2><span>{len(rows)} rows{trunc_note} &bull; '
            f'<a href="tables/{html.escape(tname)}.csv" download>CSV</a> &bull; '
            f'<a href="tables/{html.escape(tname)}.json" download>JSON</a></span></div>'
            f'<div class="tbl-wrap"><table><thead><tr>{ths}</tr></thead><tbody>'
            + "".join(trs)
            + "</tbody></table></div></section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>BMW E90/E91 KOMBI Open-Source Reference Explorer</title>
<style>
  :root {{
    --bg: #0b0e12; --card: #131820; --border: #252f3d; --accent: #ff7a00;
    --blue: #1c69d4; --text: #e6edf3; --muted: #8b98a8;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: var(--bg); color: var(--text); }}
  header {{ padding: 18px 24px; background: #10151c; border-bottom: 1px solid var(--border); display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }}
  h1 {{ margin: 0; font-size: 19px; letter-spacing: 0.4px; color: var(--accent); }}
  .sub {{ font-size: 12px; color: var(--muted); margin-top: 3px; }}
  input[type="search"] {{ padding: 9px 14px; width: 320px; max-width: 100%; border-radius: 8px; border: 1px solid var(--border); background: #0d1218; color: var(--text); font-size: 13px; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 6px; padding: 12px 24px; background: #0f131a; border-bottom: 1px solid var(--border); }}
  .tab-btn {{ background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 11px; cursor: pointer; font-size: 12px; }}
  .tab-btn.active {{ background: var(--blue); border-color: #4c95ff; color: #fff; font-weight: 600; }}
  .cnt {{ background: rgba(255,255,255,0.12); border-radius: 10px; padding: 1px 6px; font-size: 11px; margin-left: 4px; }}
  main {{ padding: 16px 24px 36px; }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .panel-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
  .panel-head h2 {{ margin: 0; font-size: 16px; color: #fff; }}
  .panel-head a {{ color: var(--accent); text-decoration: none; }}
  .tbl-wrap {{ overflow: auto; max-height: 75vh; border: 1px solid var(--border); border-radius: 8px; background: var(--card); }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
  th, td {{ padding: 7px 10px; border-bottom: 1px solid #1d2530; text-align: left; vertical-align: top; }}
  th {{ position: sticky; top: 0; background: #18202b; color: #ffb366; font-weight: 600; z-index: 2; }}
  tr:hover td {{ background: rgba(28, 105, 212, 0.12); }}
</style>
</head>
<body>
<header>
  <div>
    <h1>BMW E90 / E91 KOMBI Open-Source Database &amp; Calibration Reference</h1>
    <div class="sub">Hardware-agnostic, privacy-scrubbed public export &bull; All CAN IDs, Check-Control IDs, KWP2000 tables, DTCs, wiring &amp; calibration constants</div>
  </div>
  <input id="searchBox" type="search" placeholder="Filter active table rows..." oninput="filterRows()" />
</header>
<nav class="tabs">
  {"".join(nav_buttons)}
</nav>
<main>
  {"".join(tab_panels)}
</main>
<script>
function openTab(name) {{
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
  filterRows();
}}
function filterRows() {{
  const q = document.getElementById('searchBox').value.trim().toLowerCase();
  const panel = document.querySelector('.tab-panel.active');
  if (!panel) return;
  panel.querySelectorAll('tbody tr').forEach(tr => {{
    tr.style.display = !q || tr.textContent.toLowerCase().includes(q) ? '' : 'none';
  }});
}}
</script>
</body>
</html>
"""


def export_all(repo_root: Path) -> Dict[str, Any]:
    db_path = repo_root / "database" / "bmw_e90_kombi.db"
    ref_dir = repo_root / "reference_tables"
    tables_dir = ref_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = con.cursor()
    table_names = [
        r[0]
        for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]

    bundle: Dict[str, Any] = {"source_db": "database/bmw_e90_kombi.db", "tables": {}}

    for tname in table_names:
        cols = [d[0] for d in cur.execute(f'SELECT * FROM "{tname}" LIMIT 1').description] if False else [
            r[1] for r in cur.execute(f'PRAGMA table_info("{tname}")').fetchall()
        ]
        rows = cur.execute(f'SELECT * FROM "{tname}"').fetchall()
        bundle["tables"][tname] = {"columns": cols, "rows": [list(r) for r in rows]}

    con.close()

    cal_path = repo_root / "calibration" / "calibrated_constants.json"
    if not cal_path.exists():
        cal_path = repo_root / "config" / "gauge_calibration.json"
    if cal_path.exists():
        cal_data = json.loads(cal_path.read_text(encoding="utf-8"))
        ccols, crows = _cal_rows_from_json(cal_data)
        bundle["tables"]["calibration_constants"] = {"columns": ccols, "rows": [list(r) for r in crows]}

    # 1. Per-table CSV and JSON
    for tname, tdata in bundle["tables"].items():
        cols = tdata["columns"]
        rows = tdata["rows"]
        csv_file = tables_dir / f"{tname}.csv"
        with csv_file.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)

        json_rows = [dict(zip(cols, r)) for r in rows]
        (tables_dir / f"{tname}.json").write_text(json.dumps(json_rows, indent=2), encoding="utf-8")

    # 2. Combined JSON bundle
    (ref_dir / "E90_KOMBI_Full_OpenSource_Bundle.json").write_text(
        json.dumps(bundle, indent=2), encoding="utf-8"
    )

    # 3. Markdown & TXT full reference
    md_lines = [
        "# BMW E90 / E91 KOMBI Open-Source Full Reference",
        "",
        "Every table from `database/bmw_e90_kombi.db` plus `calibration/calibrated_constants.json`.",
        "",
    ]
    txt_lines = [
        "BMW E90 / E91 KOMBI OPEN-SOURCE FULL REFERENCE",
        "=" * 78,
        "",
    ]

    for tname, tdata in bundle["tables"].items():
        cols = tdata["columns"]
        rows = tdata["rows"]
        md_lines.append(f"## Table: `{tname}` ({len(rows)} rows)")
        md_lines.append("")
        if cols:
            md_lines.append("| " + " | ".join(_md_escape(c) for c in cols) + " |")
            md_lines.append("| " + " | ".join("---" for _ in cols) + " |")
            for r in rows:
                md_lines.append("| " + " | ".join(_md_escape(v) for v in r) + " |")
        md_lines.append("")

        txt_lines.append(f"[{tname}] ({len(rows)} rows)")
        txt_lines.append("-" * 78)
        txt_lines.append("\t".join(str(c) for c in cols))
        for r in rows:
            txt_lines.append("\t".join("" if v is None else str(v).replace("\n", " ") for v in r))
        txt_lines.append("")

    (ref_dir / "E90_KOMBI_Full_OpenSource_Reference.md").write_text("\n".join(md_lines), encoding="utf-8")
    (ref_dir / "E90_KOMBI_Full_OpenSource_Reference.txt").write_text("\n".join(txt_lines), encoding="utf-8")

    # 4. Interactive standalone HTML viewer
    (ref_dir / "BMW_E90_KOMBI_OpenSource_Reference.html").write_text(_render_html(bundle), encoding="utf-8")

    return {k: len(v["rows"]) for k, v in bundle["tables"].items()}


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    counts = export_all(root)
    print(f"Exported {len(counts)} tables to {root / 'reference_tables'}:")
    for k, n in counts.items():
        print(f"  - {k}: {n} rows")
