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


def _from_report(rep: Dict) -> Dict:
    """Rebuild the timing part from the report itself, for runs whose manifest could not be built (the 1.14.0
    manifest bug). Platform, software version and peak memory were not recorded in that case."""
    import datetime as dt
    import statistics
    subs = rep.get("subjects") or {}
    sec = [float(r.get("seconds") or 0) for r in subs.values() if r.get("status") == "ok"]
    if not sec:
        raise ValueError("the report has neither a manifest nor finished recordings")
    try:
        wall = (dt.datetime.fromisoformat(rep["finished"]) - dt.datetime.fromisoformat(rep["started"])).total_seconds()
    except (KeyError, ValueError):
        wall = 0.0
    tm = {"workers": (rep.get("config") or {}).get("n_workers", "n/a"), "recordings_computed": len(sec),
          "per_recording_mean": round(statistics.fmean(sec), 1), "per_recording_median": round(statistics.median(sec), 1),
          "per_recording_max": round(max(sec), 1)}
    if wall > 0:
        tm["total_seconds"] = round(wall, 1)
        tm["recordings_per_hour"] = round(len(sec) / wall * 3600, 1)
    v = rep.get("versions") or {}
    return {"software": {"name": "EEG Studio", "version": "not recorded in this report"},
            "platform": {"system": "not recorded", "release": "", "machine": "?", "cpu_count": "?"},
            "settings_fingerprint": rep.get("fingerprint"), "timing": tm,
            "libraries": ", ".join(f"{k} {x}" for k, x in v.items()),
            "reconstructed_from_report": True}


def load_manifest(out_dir: str) -> Dict:
    path = os.path.join(out_dir, "run_report.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{path} not found: run the pipeline first")
    with open(path, encoding="utf-8") as fh:
        rep = json.load(fh)
    man = rep.get("manifest")
    if not isinstance(man, dict) or "error" in man:
        return _from_report(rep)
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
    ] + ([("Libraries", man["libraries"])] if man.get("libraries") else []) \
      + ([("Note", "Reconstructed from the per-recording times in run_report.json (the manifest was not available); platform, version and memory are not recorded.")]
         if man.get("reconstructed_from_report") else [])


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
