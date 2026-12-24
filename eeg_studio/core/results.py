"""Per-subject result parts, resume checks and merging into the final tables."""
from __future__ import annotations

import json
import os
import shutil
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .config import PipelineConfig

PARTS_DIR = "parts"
META = "meta.json"
FILE_SUMMARY = "subject_summary.csv"
FILE_CHANNEL = "channel_summary.csv"
FILE_EPOCH = "epoch_channel_features.csv"
FILE_DICT = "data_dictionary.csv"            # column, measure, unit, parameter (1.15.0)
FILE_EDGES = "connectivity_edges.csv"        # long format; only written when matrices were saved
ID_COLS = ("subject", "condition", "epoch", "channel")
# Subject ids such as "010002" must stay strings (pandas would drop the leading zeros).
READ_KW = {"dtype": {"subject": str, "condition": str, "channel": str}}


def parts_root(out_dir: str) -> str:
    return os.path.join(out_dir, PARTS_DIR)


def part_dir(out_dir: str, sid: str) -> str:
    return os.path.join(parts_root(out_dir), _safe(sid))


def _safe(sid: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(sid))


def read_meta(out_dir: str, sid: str) -> Optional[dict]:
    p = os.path.join(part_dir(out_dir, sid), META)
    try:
        with open(p, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return None


def is_complete(out_dir: str, sid: str, cfg: PipelineConfig, channel_set: Optional[str] = None) -> bool:
    """True when a finished result with identical settings (and the requested outputs) exists."""
    meta = read_meta(out_dir, sid)
    if not meta or meta.get("status") != "ok":
        return False
    if meta.get("fingerprint") != cfg.fingerprint():
        return False
    if cfg.save_epoch_level and cfg.enabled_single and not meta.get("has_epoch_level"):
        return False
    if cfg.save_matrices and not meta.get("has_matrices"):
        return False
    if meta.get("channel_set") != channel_set:        # different channels than last time -> recompute
        return False
    return True


def commit_part(out_dir: str, sid: str, tmp_dir: str) -> None:
    """Atomically replace the final part directory with a fully written temporary one."""
    final = part_dir(out_dir, sid)
    if os.path.isdir(final):
        shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp_dir, final)


def merge_results(out_dir: str, cfg: PipelineConfig, units: Optional[List[str]] = None,
                  channel_set: Optional[str] = None) -> Dict[str, object]:
    """Merge the valid parts of the given analysis units into the three tables.

    Returns {'files': {...}, 'n_subjects': n, 'stale': k}. Parts made with other settings or another channel set
    are ignored (counted in 'stale').
    """
    root = parts_root(out_dir)
    files: Dict[str, str] = {}
    summaries: List[dict] = []
    channel_frames: List[pd.DataFrame] = []
    epoch_frames: List[pd.DataFrame] = []
    edge_parts: List[tuple] = []
    stale = 0
    fp = cfg.fingerprint()
    names = sorted(os.listdir(root)) if os.path.isdir(root) else []
    for name in names:
        d = os.path.join(root, name)
        if not os.path.isdir(d) or name.endswith(".partial"):
            continue
        try:
            with open(os.path.join(d, META), "r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except Exception:  # noqa: BLE001
            continue
        if meta.get("status") != "ok":
            continue
        if units is not None and meta.get("unit", meta.get("subject")) not in units:
            continue
        if meta.get("fingerprint") != fp or meta.get("channel_set") != channel_set:
            stale += 1
            continue
        summaries.append(meta["summary"])
        if cfg.save_matrices and os.path.exists(os.path.join(d, "matrices.npz")):
            edge_parts.append((d, meta))
        p = os.path.join(d, "channel_summary.csv")
        if os.path.exists(p):
            channel_frames.append(pd.read_csv(p, **READ_KW))
        p = os.path.join(d, "epoch_channel.csv")
        if os.path.exists(p) and cfg.save_epoch_level:
            epoch_frames.append(pd.read_csv(p, **READ_KW))

    if summaries:
        df = pd.DataFrame(summaries)
        files["subject_summary"] = os.path.join(out_dir, FILE_SUMMARY)
        df.to_csv(files["subject_summary"], index=False)
    if channel_frames:
        files["channel_summary"] = os.path.join(out_dir, FILE_CHANNEL)
        pd.concat(channel_frames, ignore_index=True).to_csv(files["channel_summary"], index=False)
    if epoch_frames:
        files["epoch_channel"] = os.path.join(out_dir, FILE_EPOCH)
        pd.concat(epoch_frames, ignore_index=True).to_csv(files["epoch_channel"], index=False)
    if summaries:
        try:
            _write_dictionary(out_dir, files)
        except Exception:  # noqa: BLE001 - documentation must never break a run
            pass
    if edge_parts:
        from . import conn_view

        def _rows():
            for d, meta in edge_parts:
                try:
                    ch, mats = conn_view.load_matrices(os.path.join(d, "matrices.npz"))
                except Exception:  # noqa: BLE001
                    continue
                yield from conn_view.edge_rows(meta.get("subject", ""), meta.get("condition", ""), ch, mats)
        if conn_view.write_edge_csv(os.path.join(out_dir, FILE_EDGES), _rows()):
            files["connectivity_edges"] = os.path.join(out_dir, FILE_EDGES)
    return {"files": files, "n_subjects": len(summaries), "stale": stale}


def _write_dictionary(out_dir: str, files: dict) -> None:
    """data_dictionary.csv: every column of the written tables with its measure, unit and default parameter."""
    from .measure_meta import dictionary_rows
    cols: list = []
    for key in ("subject_summary", "channel_summary", "epoch_channel"):
        p = files.get(key)
        if p and os.path.exists(p):
            for c in pd.read_csv(p, nrows=0).columns:
                if c not in cols:
                    cols.append(c)
    path = os.path.join(out_dir, FILE_DICT)
    pd.DataFrame(dictionary_rows(cols)).to_csv(path, index=False)
    files["data_dictionary"] = path


def channel_summary_from_epochs(df: pd.DataFrame) -> pd.DataFrame:
    """Mean over epochs for every subject x channel (non-finite values ignored)."""
    feat = [c for c in df.columns if c not in ID_COLS]
    clean = df.copy()
    clean[feat] = clean[feat].replace([np.inf, -np.inf], np.nan)
    keys = [c for c in ("subject", "condition", "channel") if c in clean.columns]
    return clean.groupby(keys, sort=False)[feat].mean().reset_index()


def load_tables(out_dir: str) -> Dict[str, pd.DataFrame]:
    """Load whichever final tables exist in an output folder."""
    tables = {}
    for key, fname in (("subject_summary", FILE_SUMMARY), ("channel_summary", FILE_CHANNEL),
                       ("epoch_channel", FILE_EPOCH)):
        p = os.path.join(out_dir, fname)
        if os.path.exists(p):
            try:
                tables[key] = pd.read_csv(p, **READ_KW)
            except Exception:  # noqa: BLE001
                pass
    return tables
