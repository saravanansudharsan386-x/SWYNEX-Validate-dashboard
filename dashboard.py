"""Task 1 dashboard plus a sensor freshness (stale reading) section.
Usage: python src/dashboard.py [INPUT.csv] [--as-of 2026-01-07T23:00:00Z] [--stale-hours 8] [--out output]
"""
import argparse, html, sys
from datetime import datetime
from pathlib import Path

import pipeline

ROOT = Path(__file__).resolve().parent.parent
FMT = "%Y-%m-%dT%H:%M:%SZ"


def build(source, out, as_of=None, stale_hours=8.0):
    if stale_hours <= 0:
        raise ValueError("stale-hours must be greater than 0")
    rows = pipeline.read_rows(source)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    db = pipeline.store(rows, out / "energy.db")
    path = out / "dashboard.html"
    pipeline.display(db, path)
    last = dict(db.execute("SELECT sensor_id, MAX(timestamp) FROM readings GROUP BY sensor_id"))
    db.close()
    if not last:
        raise ValueError("no valid readings to display")
    now = datetime.strptime(as_of or max(last.values()), FMT)
    # a sensor whose rows were all rejected must still be listed
    sensors = sorted({r["sensor_id"] for r in rows if (r["sensor_id"] or "").startswith("SENSOR-")})
    lines, stale = [], []
    for s in sensors:
        if s not in last:
            age, state = "-", "NO VALID DATA"
        else:
            hours = (now - datetime.strptime(last[s], FMT)).total_seconds() / 3600
            age = f"{hours:.2f}"
            state = "FUTURE TIMESTAMP" if hours < 0 else "STALE" if hours > stale_hours else "FRESH"
        if state != "FRESH":
            stale.append(f"{s}={state}")
        colour = "#dcfce7" if state == "FRESH" else "#fee2e2"
        lines.append(f'<tr style="background:{colour}"><td>{html.escape(s)}</td><td>{last.get(s, "-")}</td>'
                     f"<td>{age}</td><td>{state}</td></tr>")
    section = (f"<h2>Sensor freshness</h2><p>As of {now.strftime(FMT)}. Stale when older than {stale_hours:g} hours.</p>"
               "<table><tr><th>Sensor</th><th>Last reading</th><th>Age (hours)</th><th>State</th></tr>"
               + "".join(lines) + "</table>")
    page = path.read_text(encoding="utf-8").replace("<h2>Average watts per sensor</h2>",
                                                   section + "<h2>Average watts per sensor</h2>")
    path.write_text(page, encoding="utf-8")
    return path, stale


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", default=str(ROOT / "data/practice-data.csv"))
    p.add_argument("--as-of")
    p.add_argument("--stale-hours", type=float, default=8)
    p.add_argument("--out", default="output")
    a = p.parse_args(argv)
    try:
        path, stale = build(a.input, a.out, a.as_of, a.stale_hours)
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    print(f"dashboard={path.as_posix()} not_fresh={len(stale)} {' '.join(stale)}".strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
