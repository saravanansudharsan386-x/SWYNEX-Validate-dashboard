"""Simulated energy monitoring: sensor file -> validate -> SQLite -> HTML dashboard.
Standard library only. Usage: python src/pipeline.py INPUT.csv OUTPUT_DIR
"""
import csv, html, json, re, sqlite3, sys
from datetime import datetime
from pathlib import Path

FIELDS = ["timestamp", "sensor_id", "watts", "voltage", "status"]
STATUSES = {"open", "pending", "closed"}
LIMITS = {"watts": (0, 500), "voltage": (0, 12)}   # assumed limits, see README


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("input file is empty")
        if reader.fieldnames != FIELDS:
            raise ValueError(f"unexpected header: {reader.fieldnames}")
        rows = list(reader)
    if not rows:
        raise ValueError("input file has a header but no records")
    return rows


def check(row, seen):
    """Return a list of reasons for rejection (empty list = valid)."""
    if None in row:
        return ["extra columns"]
    missing = [k for k in FIELDS if not (row[k] or "").strip()]
    if missing:
        return [f"missing {k}" for k in missing]
    errors = []
    try:
        datetime.strptime(row["timestamp"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        errors.append("bad timestamp")
    if not re.fullmatch(r"SENSOR-\d{3}", row["sensor_id"]):
        errors.append("bad sensor_id")
    for name, (low, high) in LIMITS.items():
        try:
            if not low <= float(row[name]) <= high:
                errors.append(f"{name} outside {low}-{high}")
        except ValueError:
            errors.append(f"{name} not a number")
    if row["status"] not in STATUSES:
        errors.append("unknown status")
    if (row["timestamp"], row["sensor_id"]) in seen:
        errors.append("duplicate timestamp+sensor_id")
    return errors


def store(rows, db_path):
    good, bad, seen = [], [], set()
    for line, row in enumerate(rows, start=2):
        errors = check(row, seen)
        if errors:
            bad.append((line, "; ".join(errors), json.dumps(row)))
        else:
            seen.add((row["timestamp"], row["sensor_id"]))
            good.append((row["timestamp"], row["sensor_id"], float(row["watts"]),
                         float(row["voltage"]), row["status"]))
    db = sqlite3.connect(db_path)
    db.executescript("""
      DROP TABLE IF EXISTS readings; DROP TABLE IF EXISTS rejects;
      CREATE TABLE readings(timestamp TEXT, sensor_id TEXT, watts REAL, voltage REAL,
                            status TEXT, PRIMARY KEY(timestamp, sensor_id));
      CREATE TABLE rejects(line INTEGER, reason TEXT, raw TEXT);""")
    db.executemany("INSERT INTO readings VALUES(?,?,?,?,?)", good)
    db.executemany("INSERT INTO rejects VALUES(?,?,?)", bad)
    db.commit()
    return db


def table(headers, rows):
    cells = lambda tag, r: "".join(f"<{tag}>{html.escape(str(v))}</{tag}>" for v in r)
    return ("<table><tr>" + cells("th", headers) + "</tr>"
            + "".join("<tr>" + cells("td", r) + "</tr>" for r in rows) + "</table>")


def display(db, path):
    total, avg, peak = db.execute(
        "SELECT COUNT(*), ROUND(AVG(watts),1), MAX(watts) FROM readings").fetchone()
    rejected = db.execute("SELECT COUNT(*) FROM rejects").fetchone()[0]
    per_sensor = db.execute("""SELECT sensor_id, COUNT(*), ROUND(AVG(watts),1), MIN(watts),
        MAX(watts) FROM readings GROUP BY sensor_id ORDER BY sensor_id""").fetchall()
    bars = "".join(
        f'<div class="row"><span>{r[0]}</span><i style="width:{r[2]}px"></i>{r[2]} W</div>'
        for r in per_sensor)
    latest = db.execute("SELECT * FROM readings ORDER BY timestamp DESC LIMIT 10").fetchall()
    rejects = db.execute("SELECT line, reason FROM rejects ORDER BY line").fetchall()
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Energy dashboard</title>
<style>body{{font-family:sans-serif;margin:24px;max-width:760px}}td,th{{border:1px solid #ccc;padding:4px 10px}}
table{{border-collapse:collapse}}.row{{display:flex;gap:8px;align-items:center;margin:4px 0}}
.row span{{width:100px}}i{{height:14px;background:#2563eb;display:block}}</style></head><body>
<h1>Energy monitoring (SIMULATED data)</h1>
<p><b>Accepted:</b> {total} &nbsp; <b>Rejected:</b> {rejected} &nbsp; <b>Average:</b> {avg} W &nbsp; <b>Peak:</b> {peak} W</p>
<h2>Average watts per sensor</h2>{bars}
<h2>Per sensor</h2>{table(["Sensor","Readings","Avg W","Min W","Max W"], per_sensor)}
<h2>Latest 10 readings</h2>{table(FIELDS, latest)}
<h2>Rejected rows</h2>{table(["Line","Reason"], rejects) if rejects else "<p>None</p>"}
</body></html>"""
    Path(path).write_text(page, encoding="utf-8")
    return total, rejected, avg, peak


def main(source, outdir):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    try:
        rows = read_rows(source)
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    db = store(rows, out / "energy.db")
    total, rejected, avg, peak = display(db, out / "dashboard.html")
    for line, reason in db.execute("SELECT line, reason FROM rejects ORDER BY line"):
        print(f"REJECT line {line}: {reason}")
    print(f"read={len(rows)} accepted={total} rejected={rejected} avg_watts={avg} peak_watts={peak}")
    db.close()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
