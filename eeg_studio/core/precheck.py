"""`eeg-studio-cli --check` (1.15.0): validate a configuration and a data folder without running anything.

Reads the configuration and scans the folder; writes nothing (no output folder is created) and opens no recording.
The workload estimate uses the time per recording of an earlier run in the same output folder (run_report.json) when
there is one; otherwise it says so instead of guessing.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List

from .config import PipelineConfig
from .measure_specs import SINGLE_CHANNEL_BY_KEY
from .notes import config_notes

OK, WARN, ERROR = "ok", "warning", "error"


def _previous_seconds(out_dir: str):
    """(mean seconds per recording, workers) from an earlier run_report.json, or None."""
    try:
        with open(os.path.join(out_dir, "run_report.json"), encoding="utf-8") as fh:
            t = (json.load(fh).get("manifest") or {}).get("timing") or {}
        if t.get("per_recording_mean") is not None:
            return float(t["per_recording_mean"]), int(t.get("workers") or 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def _fmt_time(sec: float) -> str:
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h} h {m} min" if h else (f"{m} min {s} s" if m else f"{s} s")


def check(cfg: PipelineConfig) -> Dict:
    """Return {"ok": bool, "items": [{"level", "message"}], "recordings": n, "to_process": k, "estimate_seconds": x|None}."""
    items: List[Dict[str, str]] = []

    def add(level: str, msg: str) -> None:
        items.append({"level": level, "message": msg})

    for e in cfg.validate():
        add(ERROR, e)
    for note in config_notes(cfg):
        add(WARN, note)
    unknown = [k for k in cfg.enabled_single if k not in SINGLE_CHANNEL_BY_KEY]
    if unknown:
        add(ERROR, "Unknown single-channel measure(s): " + ", ".join(unknown))
    n_units = todo = 0
    est = None
    if cfg.data_path and os.path.isdir(cfg.data_path):
        from .dataset import detect_folder_structure, select_units, units_from_files
        structure = detect_folder_structure(cfg.data_path)
        if structure["total_subjects"] == 0:
            add(ERROR, "No subjects with supported EEG files were found in the data folder.")
        else:
            add(OK, f"Data folder: {structure['structure_type']}, {structure['total_subjects']} subject(s), "
                    f"{structure['total_files']} file(s).")
            if cfg.files:
                units, problems = units_from_files(structure, cfg.files)
            else:
                avail = structure["subjects"]
                if cfg.subjects:
                    subjects = [s for s in cfg.subjects if s in avail]
                    miss = [s for s in cfg.subjects if s not in avail]
                    if miss:
                        add(WARN, "Selected subjects not found: " + ", ".join(miss[:10]))
                else:
                    subjects = avail if cfg.max_subjects <= 0 else avail[:cfg.max_subjects]
                units, problems = select_units(structure["file_map"], subjects, cfg.conditions)
            n_units = len(units)
            for p in problems[:10]:
                add(WARN, f"{p['subject']}: {p['message']}")
            for u in units:
                if u.get("warning"):
                    add(WARN, u["warning"])
            for path, miss in structure["missing_companions"][:10]:
                add(WARN, f"{os.path.basename(path)}: companion file missing ({', '.join(miss)})")
            if not units:
                add(ERROR, "No recording matches the selected subjects and conditions.")
            else:
                add(OK, f"{n_units} recording(s) selected.")
            if cfg.output_dir and units:
                from . import results as R
                done = 0
                for u in units:
                    meta = R.read_meta(cfg.output_dir, u["uid"])
                    if cfg.resume and meta and meta.get("status") == "ok" and meta.get("fingerprint") == cfg.fingerprint():
                        done += 1
                todo = n_units - done
                if done:
                    add(OK, f"{done} recording(s) already have results with identical settings and would be skipped "
                            "(the channel set is re-checked at run time).")
                prev = _previous_seconds(cfg.output_dir)
                if prev and todo:
                    mean_s, w_prev = prev
                    workers = max(1, min(int(cfg.n_workers), todo))
                    est = todo * mean_s / workers
                    add(OK, f"Workload: {todo} recording(s) to process; about {_fmt_time(est)} with {workers} worker(s), "
                            f"from {mean_s:.0f} s per recording in the earlier run in this output folder "
                            f"(that run used {w_prev} worker(s); an estimate, not a promise).")
                elif todo:
                    add(WARN, f"Workload: {todo} recording(s) to process. No earlier run in the output folder, so no time "
                              "estimate; run one recording first (max_subjects = 1) and check the manifest timing.")
    elif cfg.data_path:
        add(ERROR, f"Data folder does not exist: {cfg.data_path}")
    slow = [k for k in cfg.enabled_single if k in SINGLE_CHANNEL_BY_KEY and SINGLE_CHANNEL_BY_KEY[k].slow]
    if slow:
        add(WARN, "Slow measures enabled: " + ", ".join(slow))
    if "specparam" in cfg.enabled_single:
        try:
            import specparam  # noqa: F401
        except Exception:  # noqa: BLE001
            add(ERROR, "The measure 'specparam' needs the optional library specparam (Hub > Optional libraries).")
    try:
        import mne  # noqa: F401
    except Exception:  # noqa: BLE001
        add(ERROR, "MNE-Python is not installed in this environment; recordings cannot be read.")
    if cfg.output_dir:
        probe = cfg.output_dir
        while probe and not os.path.exists(probe):
            parent = os.path.dirname(probe)
            if parent == probe:
                break
            probe = parent
        if probe and not os.access(probe, os.W_OK):
            add(ERROR, f"Cannot write to the output location: {probe}")
    return {"ok": not any(i["level"] == ERROR for i in items), "items": items, "recordings": n_units,
            "to_process": todo, "estimate_seconds": est}


def format_report(res: Dict) -> str:
    tag = {OK: "OK     ", WARN: "WARNING", ERROR: "ERROR  "}
    lines = [f"{tag[i['level']]} {i['message']}" for i in res["items"]]
    lines.append("")
    lines.append("Check passed: the run can start." if res["ok"] else "Check failed: fix the errors above before running.")
    return "\n".join(lines)
