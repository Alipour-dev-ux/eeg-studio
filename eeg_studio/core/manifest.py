"""Run manifest: everything needed to repeat a run and to describe its cost in a methods section (1.14.0;
hardware, worker memory and per-measure timing added in 1.15.0).

Written into run_report.json under "manifest". Pure functions, no Qt and no MNE.
"""
from __future__ import annotations

import hashlib
import os
import platform
import statistics
import sys
from typing import Dict, List, Optional

from .notes import config_notes, ignored_files

HEAD_BYTES = 1 << 20


def file_record(path: str) -> Dict:
    """Name, size, modification time and a SHA-256 of the first MB (a full hash of hundreds of recordings would take minutes)."""
    rec = {"file": path}
    if os.path.isdir(path):                               # a recording that is a folder (EGI .mff)
        try:
            items = sorted((os.path.relpath(os.path.join(d, f), path), os.path.getsize(os.path.join(d, f)))
                           for d, _dn, fs in os.walk(path) for f in fs)
            h = hashlib.sha256("|".join(f"{n}:{z}" for n, z in items).encode()).hexdigest()
            rec.update(size_bytes=sum(z for _n, z in items), modified=int(os.stat(path).st_mtime),
                       sha256_first_mb=h, note="folder: hash of file names and sizes")
        except OSError as e:
            rec["error"] = str(e)
        return rec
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
        get_process = ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE            # default c_int would truncate the 64-bit handle
        get_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        get_info.restype = wintypes.BOOL
        if get_info(get_process(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def _cpu_name() -> str:
    """Processor model string without extra packages; empty string when the OS does not tell."""
    try:
        if sys.platform.startswith("win"):
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        if os.path.exists("/proc/cpuinfo"):
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        if sys.platform == "darwin":
            import subprocess
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  timeout=3).stdout.strip()
    except Exception:  # noqa: BLE001
        pass
    return platform.processor() or ""


def total_ram_gb() -> Optional[float]:
    """Installed physical memory in GB (no psutil); None where the OS gives no value."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEM()
            m.dwLength = ctypes.sizeof(MEM)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return round(m.ullTotalPhys / 1024 ** 3, 1)
        else:
            return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001
        pass
    return None


def hardware() -> Dict:
    return {"cpu_name": _cpu_name(), "cpu_count": os.cpu_count(), "ram_gb": total_ram_gb()}


def worker_memory(subjects: Dict[str, dict]) -> Dict:
    """Peak resident memory reported by each computed recording (each worker process reports its own peak)."""
    vals = [float(r["peak_memory_mb"]) for r in subjects.values()
            if r.get("status") == "ok" and r.get("peak_memory_mb") is not None]
    if not vals:
        return {}
    return {"max_mb": round(max(vals), 1), "median_mb": round(statistics.median(vals), 1), "reported_by": len(vals)}


def measure_timing(subjects: Dict[str, dict]) -> Dict:
    """Per single-channel measure: total seconds, calls and mean milliseconds per call, summed over recordings."""
    acc: Dict[str, List[float]] = {}
    for r in subjects.values():
        if r.get("status") != "ok":
            continue
        for k, (sec, n) in (r.get("measure_seconds") or {}).items():
            a = acc.setdefault(k, [0.0, 0])
            a[0] += float(sec)
            a[1] += int(n)
    return {k: {"total_seconds": round(a[0], 3), "calls": int(a[1]),
                "mean_ms_per_call": round(1000 * a[0] / a[1], 3) if a[1] else None}
            for k, a in sorted(acc.items(), key=lambda kv: -kv[1][0])}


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


def _unit_path(u: dict) -> str:
    """Path of a unit's recording; `file` is a recording record (dict with file_path) in real runs, or a plain path."""
    f = u.get("file")
    if isinstance(f, dict):
        f = f.get("file_path")
    return str(f) if f else ""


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
        "hardware": hardware(),
        "settings_fingerprint": fingerprint,
        "random_seeds": {"ica": 97, "note": "other randomised steps (surrogates, permutations) use fixed seeds in the code"},
        "inputs": [file_record(_unit_path(u)) for u in units if _unit_path(u)],
        "timing": timing(subjects, total_seconds, getattr(cfg, "n_workers", 1)),
        "measure_timing": measure_timing(subjects),
        "peak_memory_mb_main_process": peak_memory_mb(),
        "peak_memory_mb_workers": worker_memory(subjects),
        "preprocessing_steps_applied_counts": steps,
        "analysed_sampling_rate_hz": sorted({float(r["sfreq_hz"]) for r in subjects.values() if r.get("sfreq_hz")}),
        "files_not_analysed": ignored_files(units),
        "settings_notes": config_notes(cfg),
        "how_to_repeat": "Open EEG Studio, load config_used.json from this folder (Settings > Load), point it at the same "
                         "recordings, and run. The fingerprint above must match.",
    }
