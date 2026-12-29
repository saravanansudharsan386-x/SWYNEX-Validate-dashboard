"""Run validation cases, save logs and write evidence/validation-results.csv."""
import csv, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
I = "tests/inputs/"
results = []
(ROOT / "evidence").mkdir(exist_ok=True)


def run(cmd):
    r = subprocess.run([sys.executable, *cmd], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip(), f"$ python {' '.join(cmd)}"


def case(tid, name, steps, code, texts):
    """Run the steps in order; judge the exit code and output of the last one."""
    log, seen, got = [], "", None
    for step in steps:
        if callable(step):
            log.append(step())
            continue
        got, seen, shown = run(step)
        log.append(f"{shown}\n{seen}\nexit code: {got}")
    ok = got == code and all(t in seen for t in texts)
    path = f"evidence/{tid}.log"
    (ROOT / path).write_text("\n".join(log) + "\n")
    results.append([tid, name, f"exit {code}; " + " | ".join(texts),
                    f"exit {got}; " + " | ".join(seen.splitlines()), "PASS" if ok else "FAIL", path])


def dash(source, out, *extra):
    return ["src/dashboard.py", source, "--out", out, *extra]


def qa(source, out):
    return ["src/qa.py", source, f"{out}/dashboard.html", "--out", out]


def tamper():
    """Deliberately change one displayed value in a copy of the dashboard."""
    good = (ROOT / "output/dashboard.html").read_text(encoding="utf-8")
    target = ROOT / "output/tests/T05/dashboard.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(good.replace("<b>Peak:</b> 497.0 W", "<b>Peak:</b> 479.0 W"), encoding="utf-8")
    return "Test setup: changed displayed peak from 497.0 to 479.0 in a copy of the dashboard."


practice = "data/practice-data.csv"
case("T01", "Displayed values match source", [dash(practice, "output"), qa(practice, "output")], 0, ["mismatch=0"])
for tid, name, file in (("T02", "Missing value", "synthetic_missing_value.csv"),
                        ("T03", "Watts outside limit", "synthetic_violation.csv")):
    out = f"output/tests/{tid}"
    case(tid, name, [dash(I + file, out), qa(I + file, out)], 0, ["mismatch=0"])
case("T02b", "Empty input file", [dash(I + "synthetic_empty.csv", "output/tests/T02b")], 1, ["ERROR: input file is empty"])
case("T04", "No stale sensor at latest data time", [dash(practice, "output/tests/T04")], 0, ["not_fresh=0"])
case("T05", "QA catches a wrong displayed value", [tamper, qa(practice, "output/tests/T05")], 2,
     ["MISMATCH Peak W", "mismatch=1"])
case("T06", "Age exactly 8 hours is still fresh",
     [dash(I + "synthetic_stale.csv", "output/tests/T06", "--as-of", "2026-02-01T08:00:00Z")], 0, ["not_fresh=0"])
case("T07", "Age over 8 hours is stale",
     [dash(I + "synthetic_stale.csv", "output/tests/T07", "--as-of", "2026-02-01T08:00:01Z")], 0,
     ["not_fresh=1 SENSOR-001=STALE"])
case("T08", "All sensors stale one day later",
     [dash(practice, "output/stale-demo", "--as-of", "2026-01-08T23:00:00Z")], 0, ["not_fresh=8"])
case("T09", "Sensor with only invalid rows",
     [dash(I + "synthetic_violation.csv", "output/tests/T09")], 0, ["SENSOR-001=NO VALID DATA"])

with open(ROOT / "evidence/validation-results.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"])
    w.writerows(results)
for r in results:
    print(r[0], r[1], r[4])
