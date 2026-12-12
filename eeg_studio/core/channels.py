"""Channel audit: which EEG channels are present AND healthy in every selected recording.

A channel is kept only if, in every recording that could be inspected,
  * it exists (by name),
  * it is not marked bad in the file, and
  * (optional, reads the signal) it is not flat/dead or non-finite.
The kept channels ("common set") keep the order of the first inspected recording and are used for every subject, so
all subjects end up with the same channels in the same order - required for group-level connectivity and graph
metrics.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional

import numpy as np

FLAT_PTP_V = 1e-10          # peak-to-peak below 0.1 nV counts as a dead channel


def read_channel_info(file_path: str, check_signal: bool = False) -> dict:
    """{'names': EEG channel names in file order, 'bads': [...], 'flat': [...]} for one recording."""
    from .dataset import read_raw_file
    raw = read_raw_file(file_path, preload=check_signal)
    import mne
    picks = mne.pick_types(raw.info, eeg=True, exclude=[])
    names = [raw.ch_names[i] for i in picks] if len(picks) else list(raw.ch_names)
    flat: List[str] = []
    if check_signal and names:
        data = raw.get_data(picks=names)
        for n, x in zip(names, data, strict=True):
            if not np.all(np.isfinite(x)) or float(np.ptp(x)) < FLAT_PTP_V:
                flat.append(n)
    return {"names": names, "bads": [b for b in raw.info["bads"] if b in names], "flat": flat}


def channel_set_key(channels: Optional[List[str]]) -> Optional[str]:
    """Short hash of the ordered channel list (stored with every result; resume compares it)."""
    if not channels:
        return None
    return hashlib.sha1("|".join(channels).encode("utf-8")).hexdigest()[:12]


def audit_channels(units: List[dict], check_signal: bool = True,
                   on_progress: Optional[Callable[[int, int], None]] = None,
                   cancel=None, reader: Optional[Callable] = None, max_threads: int = 4) -> dict:
    """Inspect every unit (see dataset.select_units) and compute the common healthy channel set."""
    reader = reader or read_channel_info
    infos: Dict[str, dict] = {}
    errors: Dict[str, str] = {}
    done = 0

    def work(u):
        if cancel is not None and cancel.is_set():
            return u["uid"], None, "cancelled"
        try:
            return u["uid"], reader(u["file"]["file_path"], check_signal), None
        except Exception as e:  # noqa: BLE001
            return u["uid"], None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=max(1, min(max_threads, len(units) or 1))) as ex:
        for uid, info, err in ex.map(work, units):
            done += 1
            if err:
                errors[uid] = err
            else:
                infos[uid] = info
            if on_progress:
                on_progress(done, len(units))

    order = [u["uid"] for u in units if u["uid"] in infos]
    healthy = {uid: [n for n in infos[uid]["names"] if n not in set(infos[uid]["bads"]) | set(infos[uid]["flat"])]
               for uid in order}
    union: List[str] = []
    seen = set()
    for uid in order:
        for n in infos[uid]["names"]:
            if n not in seen:
                seen.add(n)
                union.append(n)
    common: List[str] = []
    if order:
        sets = {uid: set(h) for uid, h in healthy.items()}
        common = [n for n in healthy[order[0]] if all(n in sets[uid] for uid in order)]
        # the first recording may lack channels the others share; take those from the union order too
        extra = [n for n in union if n not in set(common) and all(n in sets[uid] for uid in order)]
        common += extra
    counts = {n: sum(1 for uid in order if n in set(healthy[uid])) for n in union}
    # who is to blame for losing a channel? (a channel missing in exactly one recording is that recording's fault)
    blame: Dict[str, int] = {}
    for n in union:
        lacking = [uid for uid in order if n not in set(healthy[uid])]
        if len(lacking) == 1:
            blame[lacking[0]] = blame.get(lacking[0], 0) + 1
    limiting = sorted(blame.items(), key=lambda kv: (-kv[1], kv[0]))
    status: Dict[str, Dict[str, str]] = {}
    for uid in order:
        info = infos[uid]
        st = {}
        for n in union:
            if n not in info["names"]:
                st[n] = "missing"
            elif n in info["bads"]:
                st[n] = "bad"
            elif n in info["flat"]:
                st[n] = "flat"
            else:
                st[n] = "ok"
        status[uid] = st
    return {"n_units": len(units), "n_inspected": len(order), "errors": errors, "units": order,
            "union": union, "common": common, "counts": counts, "limiting": limiting, "status": status,
            "check_signal": check_signal}


# ── recording ranking and subject selection (Update 10) ───────────────────────────────────────────
# Category of a recording by how many channels of the dataset it cannot offer (bad + flat + missing).
CATEGORIES = (("Complete", 0), ("Minor loss", 2), ("Moderate loss", 5), ("Severe loss", None))   # upper limits (inclusive)


def category_of(n_lost: int) -> str:
    for name, limit in CATEGORIES:
        if limit is None or n_lost <= limit:
            return name
    return CATEGORIES[-1][0]


def rank_recordings(report: dict) -> List[dict]:
    """Recordings ordered from the most to the fewest usable channels (ties: fewer lost first, then name).

    Each row: uid, n_good, n_bad, n_flat, n_missing, n_lost (= bad + flat + missing), category, lost (names)."""
    rows = []
    for uid in report["units"]:
        st = report["status"][uid]
        lost = [n for n in report["union"] if st[n] != "ok"]
        row = {"uid": uid, "n_good": sum(1 for v in st.values() if v == "ok"),
               "n_bad": sum(1 for v in st.values() if v == "bad"), "n_flat": sum(1 for v in st.values() if v == "flat"),
               "n_missing": sum(1 for v in st.values() if v == "missing"), "n_lost": len(lost), "lost": lost}
        row["category"] = category_of(row["n_lost"])
        rows.append(row)
    rows.sort(key=lambda r: (-r["n_good"], r["n_lost"], r["uid"]))
    return rows


def common_for(report: dict, uids) -> List[str]:
    """Channels that are healthy in every one of `uids` (union order). Empty when `uids` is empty."""
    uids = [u for u in uids if u in report["status"]]
    if not uids:
        return []
    return [n for n in report["union"] if all(report["status"][u][n] == "ok" for u in uids)]


def exclusions_for(report: dict, max_lost: int) -> List[str]:
    """Recordings that lose MORE than `max_lost` channels (the ones to exclude to keep a larger common set)."""
    return [r["uid"] for r in rank_recordings(report) if r["n_lost"] > max_lost]


def describe(report: dict, max_names: int = 80) -> List[str]:
    """Human-readable lines for logs and the GUI."""
    lines = [f"Inspected {report['n_inspected']} of {report['n_units']} recording(s); "
             f"{len(report['union'])} distinct EEG channel name(s) in total.",
             f"Common healthy channels: {len(report['common'])}"
             + (f" ({', '.join(report['common'][:max_names])}{' …' if len(report['common']) > max_names else ''})"
                if report["common"] else "")]
    dropped = [n for n in report["union"] if n not in set(report["common"])]
    if dropped:
        lines.append(f"Not used (missing / bad / flat somewhere): {len(dropped)} - "
                     f"{', '.join(dropped[:max_names])}{' …' if len(dropped) > max_names else ''}")
    if report["limiting"]:
        top = ", ".join(f"{uid} (-{n})" for uid, n in report["limiting"][:8])
        lines.append(f"Recordings that remove the most channels from the common set: {top}")
    for uid, err in list(report["errors"].items())[:8]:
        lines.append(f"Could not inspect {uid}: {err}")
    return lines


def write_audit(out_dir: str, report: dict) -> None:
    """channel_audit.csv (recording x channel: ok / bad / flat / missing) and common_channels.json."""
    try:
        with open(os.path.join(out_dir, "channel_audit.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["recording"] + report["union"])
            for uid in report["units"]:
                w.writerow([uid] + [report["status"][uid][n] for n in report["union"]])
            w.writerow(["COMMON"] + ["used" if n in set(report["common"]) else "-" for n in report["union"]])
        with open(os.path.join(out_dir, "common_channels.json"), "w", encoding="utf-8") as fh:
            json.dump({"channels": report["common"], "n_recordings": report["n_inspected"],
                       "limiting_recordings": report["limiting"], "errors": report["errors"]}, fh, indent=2)
    except OSError:
        pass


def restrict_channels(raw, channels: List[str]):
    """Keep exactly `channels`, in that order. Raises RuntimeError naming any that are missing."""
    missing = [c for c in channels if c not in raw.ch_names]
    if missing:
        raise RuntimeError(f"missing channels needed for the common set: {', '.join(missing[:10])}")
    raw.pick(channels)
    raw.reorder_channels(channels)
    return raw
