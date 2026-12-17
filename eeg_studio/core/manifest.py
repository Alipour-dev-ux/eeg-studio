"""Run manifest: everything needed to repeat a run and to describe its cost in a methods section (1.14.0).

Written into run_report.json under "manifest". Pure functions, no Qt and no MNE.
"""
from __future__ import annotations

import hashlib
import os
import platform
import statistics
import sys
from typing import Dict, List, Optional

HEAD_BYTES = 1 << 20


def _as_path(f) -> str:
    """A recording is a plain path, or the dictionary the dataset scan produces (key 'file_path')."""
    if isinstance(f, dict):
        return str(f.get("file_path") or f.get("path") or f.get("file") or "")
    return str(f)


def file_record(path) -> Dict:
    """Name, size, modification time and a SHA-256 of the first MB (a full hash of hundreds of recordings would take minutes)."""
    path = _as_path(path)
    rec = {"file": path}
    try:
        st = os.stat(path)
        rec.update(size_bytes=st.st_size, modified=int(st.st_mtime))
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            h.update(fh.read(HEAD_BYTES))
        rec["sha256_first_mb"] = h.hexdigest()
    except OSError as e:
        rec["error"] = str(e)
    return rec


def peak_memory_mb() -> Optional[float]:
    """Peak resident memory of this process in MB (not including worker processes); None where the OS gives no value."""
    try:
        import resource                                   # Linux / macOS
        v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(v / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)
    except Exception:  # noqa: BLE001
        pass
    try:                                                  # Windows
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        h = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def timing(subjects: Dict[str, dict], total_seconds: float, workers: int) -> Dict:
    """Wall time of the run and the per-recording time of the recordings computed in this run (resumed ones excluded)."""
    sec = [float(r.get("seconds") or 0) for r in subjects.values() if r.get("status") == "ok"]
    out = {"total_seconds": round(total_seconds, 1), "workers": int(workers), "recordings_computed": len(sec)}
    if sec:
        out.update(per_recording_mean=round(statistics.fmean(sec), 1), per_recording_median=round(statistics.median(sec), 1),
                   per_recording_max=round(max(sec), 1))
        if total_seconds > 0:
            out["recordings_per_hour"] = round(len(sec) / total_seconds * 3600, 1)
    return out


def build(cfg, version: str, units: List[dict], subjects: Dict[str, dict], total_seconds: float,
          fingerprint: str) -> Dict:
    """The manifest dictionary."""
    steps: Dict[str, int] = {}
    for r in subjects.values():
        for s in (r.get("applied") or []):
            key = str(s).split(" (")[0].split(":")[0][:60]
            steps[key] = steps.get(key, 0) + 1
    return {
        "software": {"name": "EEG Studio", "version": version},
        "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
                     "cpu_count": os.cpu_count()},
        "settings_fingerprint": fingerprint,
        "random_seeds": {"ica": 97, "note": "other randomised steps (surrogates, permutations) use fixed seeds in the code"},
        "inputs": [file_record(u["file"]) for u in units if u.get("file")],
        "timing": timing(subjects, total_seconds, getattr(cfg, "n_workers", 1)),
        "peak_memory_mb_main_process": peak_memory_mb(),
        "preprocessing_steps_applied_counts": steps,
        "how_to_repeat": "Open EEG Studio, load config_used.json from this folder (Settings > Load), point it at the same "
                         "recordings, and run. The fingerprint above must match.",
    }
