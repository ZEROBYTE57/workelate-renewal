"""Measure the entry against the baseline at both sizes and run the checker.  python bench.py"""
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from solve import ScanTable, Table, load, read

TRACK, HERE = "shuttle", Path(__file__).resolve().parent
NAMES = {"1000": "pilot.jsonl", "10000": "rollout.jsonl"}


def after_update(folder, table):
    """Seconds to store one changed record and answer the same question again."""
    records = load(folder, table)
    q = next(q for q in read(folder, "questions") if q["text"].startswith("I"))
    sheet = records.answer(q)["decision"]["sheet"]
    row = next(r for r in read(folder, "dispatch") if r["id"] == sheet)
    times = []
    for turn in range(5):
        changed = dict(row, gate=20 + turn)
        start = time.perf_counter()
        records.apply("dispatch", changed)
        records.answer(q)
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def main():
    print("| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |")
    print("| ---: | --- | ---: | ---: | ---: | ---: |")
    for size, name in NAMES.items():
        folder = HERE / "data" / size / TRACK
        for label, extra, table in (("Baseline", ["--baseline"], ScanTable), ("Entry", [], Table)):
            with tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / name if extra else HERE / name
                runs = []
                while len(runs) < 5 and (not runs or runs[0]["total_s"] < 10):  # slow runs are timed once
                    run = subprocess.run([sys.executable, HERE / "solve.py", folder, "--out", out, "--stats", *extra],
                                         capture_output=True, text=True, check=True)
                    runs.append(json.loads(run.stderr))
                stats = {key: statistics.median(r[key] for r in runs) for key in ("total_s", "peak_mib")}
                check = subprocess.run([sys.executable, HERE / "check.py", TRACK, size, out], capture_output=True, text=True)
            points = check.stdout.split(" | ")[-1].split("/20")[0]
            print("| %s | %s | %.2f | %.1f | %.3f ms | %s/20 |" % (
                "{:,}".format(int(size)), label, stats["total_s"], stats["peak_mib"], after_update(folder, table) * 1000, points), flush=True)


if __name__ == "__main__":
    main()
