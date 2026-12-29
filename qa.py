"""Compare the values shown in dashboard.html with an independent calculation from the source CSV.
Usage: python src/qa.py SOURCE.csv DASHBOARD.html [--out output]
Does not import pipeline.py on purpose, so that it is a second, separate calculation.
"""
import argparse, csv, re, sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path


class Page(HTMLParser):
    """Collects every table (by the heading above it) and all visible text."""
    def __init__(self):
        super().__init__()
        self.tables, self.text, self.tag, self.heading, self.row = {}, [], None, "", None

    def handle_starttag(self, tag, attrs):
        self.tag = tag
        if tag == "h2":
            self.heading = ""
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.row.append("")

    def handle_endtag(self, tag):
        if tag == "tr" and self.row is not None:
            self.tables.setdefault(self.heading, []).append(self.row)
            self.row = None
        self.tag = None

    def handle_data(self, data):
        self.text.append(data)
        if self.tag == "h2":
            self.heading += data
        elif self.tag in ("td", "th") and self.row:
            self.row[-1] += data


def valid_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("source file has no records")
    good, rejected, seen = [], [], set()
    for line, r in enumerate(rows, start=2):
        try:
            datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%SZ")
            w, v = float(r["watts"]), float(r["voltage"])
            ok = (re.fullmatch(r"SENSOR-\d{3}", r["sensor_id"]) and 0 <= w <= 500 and 0 <= v <= 12
                  and r["status"] in ("open", "pending", "closed")
                  and (r["timestamp"], r["sensor_id"]) not in seen)
        except (ValueError, TypeError):
            ok = False
        if ok:
            seen.add((r["timestamp"], r["sensor_id"]))
            good.append((r["timestamp"], r["sensor_id"], w, v, r["status"]))
        else:
            rejected.append(line)
    return good, rejected


def compare(source, dashboard):
    good, rejected = valid_rows(source)
    page = Page()
    page.feed(Path(dashboard).read_text(encoding="utf-8"))
    text = " ".join(page.text)
    checks = []

    def check(item, expected, shown, tolerance=None):
        try:
            ok = (abs(float(shown) - expected) <= tolerance + 1e-9) if tolerance is not None else str(expected) == str(shown)
        except (TypeError, ValueError):
            ok = False
        checks.append([item, expected, shown, "MATCH" if ok else "MISMATCH"])

    def summary(label):
        found = re.search(label + r":\s+([\d.]+)", text)
        return found.group(1) if found else None

    watts = [g[2] for g in good]
    check("Accepted", len(good), summary("Accepted"))
    check("Rejected", len(rejected), summary("Rejected"))
    check("Average W", sum(watts) / len(watts), summary("Average"), 0.05)   # shown with 1 decimal
    check("Peak W", max(watts), summary("Peak"), 0)

    shown = {r[0]: r for r in page.tables.get("Per sensor", [])[1:]}
    sensors = sorted({g[1] for g in good})
    check("Sensors listed", ",".join(sensors), ",".join(sorted(shown)))
    for s in sensors:
        w = [g[2] for g in good if g[1] == s]
        row = shown.get(s, [None] * 5)
        check(f"{s} readings", len(w), row[1])
        check(f"{s} avg W", sum(w) / len(w), row[2], 0.05)
        check(f"{s} min W", min(w), row[3], 0)
        check(f"{s} max W", max(w), row[4], 0)
        bar = re.search(s + r"\s+([\d.]+) W", text)
        check(f"{s} bar label", sum(w) / len(w), bar.group(1) if bar else None, 0.05)

    newest = sorted(good, key=lambda g: g[0], reverse=True)[:10]
    latest = page.tables.get("Latest 10 readings", [])[1:]
    check("Latest rows count", len(newest), len(latest))
    for i, (expected, row) in enumerate(zip(newest, latest), start=1):
        want = "|".join([expected[0], expected[1], str(expected[2]), str(expected[3]), expected[4]])
        check(f"Latest row {i}", want, "|".join(row))
    listed = [r[0] for r in page.tables.get("Rejected rows", [])[1:]]
    check("Rejected line numbers", ",".join(map(str, rejected)), ",".join(listed))
    return checks


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("dashboard")
    p.add_argument("--out", default="output")
    a = p.parse_args(argv)
    try:
        checks = compare(a.source, a.dashboard)
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "qa-comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item", "from_source", "on_dashboard", "result"])
        w.writerows(checks)
    bad = [c for c in checks if c[3] != "MATCH"]
    for item, expected, shown, _ in bad:
        print(f"MISMATCH {item}: source={expected} dashboard={shown}")
    print(f"checks={len(checks)} match={len(checks)-len(bad)} mismatch={len(bad)}")
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
