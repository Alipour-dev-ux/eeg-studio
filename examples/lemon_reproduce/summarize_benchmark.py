"""Turn the run_report.json of an EEG Studio run into a small benchmark table (Markdown and CSV).

    python examples/lemon_reproduce/summarize_benchmark.py D:/lemon_run

Everything is read from the manifest that the run itself wrote, so the numbers can be quoted together with
the platform, the software version and the settings fingerprint.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from typing import Dict, List, Tuple


def load_manifest(out_dir: str) -> Dict:
    path = os.path.join(out_dir, "run_report.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{path} not found: run the pipeline first")
    with open(path, encoding="utf-8") as fh:
        rep = json.load(fh)
    man = rep.get("manifest")
    if not isinstance(man, dict) or "error" in man:
        raise ValueError("the report has no usable manifest (" + str((man or {}).get("error", "missing")) + ")")
    return man


def rows(man: Dict) -> List[Tuple[str, str]]:
    sw, pl, tm = man.get("software", {}), man.get("platform", {}), man.get("timing", {})
    def g(d, k, unit=""):
        v = d.get(k)
        return "n/a" if v is None else f"{v}{unit}"
    return [
        ("Software", f"{sw.get('name', 'EEG Studio')} {sw.get('version', '?')}"),
        ("Platform", f"{pl.get('system', '?')} {pl.get('release', '')} ({pl.get('machine', '?')}), {pl.get('cpu_count', '?')} logical CPUs"),
        ("Worker processes", g(tm, "workers")),
        ("Recordings computed in this run", g(tm, "recordings_computed")),
        ("Wall time of the run", g(tm, "total_seconds", " s")),
        ("Time per recording, mean", g(tm, "per_recording_mean", " s")),
        ("Time per recording, median", g(tm, "per_recording_median", " s")),
        ("Time per recording, maximum", g(tm, "per_recording_max", " s")),
        ("Recordings per hour", g(tm, "recordings_per_hour")),
        ("Peak memory, main process", g(man, "peak_memory_mb_main_process", " MB")),
        ("Settings fingerprint", g(man, "settings_fingerprint")),
    ]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    out = argv[0]
    try:
        man = load_manifest(out)
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    table = rows(man)
    md = ["| Item | Value |", "|---|---|"] + [f"| {a} | {b} |" for a, b in table]
    with open(os.path.join(out, "benchmark.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    with open(os.path.join(out, "benchmark.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "value"])
        w.writerows(table)
    print("\n".join(md))
    print(f"\nSaved {os.path.join(out, 'benchmark.md')} and benchmark.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
