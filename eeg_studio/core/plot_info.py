"""What a plot on the Results page shows (1.16.0): the text under the figure. Qt-free; reads, never changes, results."""
from __future__ import annotations

import json
import os
from typing import List, Optional

from .measure_meta import dictionary_rows

CONFIG_FILE = "config_used.json"

ROW_NOUN = {"subject_summary": "recordings", "channel_summary": "recording × channel rows",
            "epoch_channel": "epoch × channel rows"}
TABLE_MEANS = {
    "subject_summary": "one row per recording (channel features: mean over epochs and channels)",
    "channel_summary": "one row per recording and channel (mean over epochs)",
    "epoch_channel": "one row per epoch and channel (no averaging)",
}


def row_noun(table_key: str) -> str:
    return ROW_NOUN.get(table_key, "rows")


def load_run_config(folder: str) -> Optional[dict]:
    try:
        with open(os.path.join(folder, CONFIG_FILE), "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        return cfg if isinstance(cfg, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def run_settings(cfg: Optional[dict]) -> str:
    if not cfg:
        return f"Run settings: not available ({CONFIG_FILE} is not in this folder)."
    mode = cfg.get("preprocessing_mode") or {}
    band = ("no band-pass applied by EEG Studio" if mode.get("bandpass") == "skip" else
            f"band-pass {mode.get('bandpass', 'auto')} {cfg.get('highpass_hz', '?')}-{cfg.get('lowpass_hz', '?')} Hz")
    cap = cfg.get("max_epochs") or 0
    parts = [band, f"sampling target {cfg.get('target_sfreq', '?')} Hz", f"reference {mode.get('rereference', 'auto')}",
             f"epochs {cfg.get('epoch_duration', '?')} s ({'all' if not cap else 'at most ' + str(cap)})",
             f"ICA {'on' if cfg.get('ica') else 'off'}", f"ASR {'on' if cfg.get('asr') else 'off'}",
             f"CSD {'on' if cfg.get('csd') else 'off'}"]
    return "Run settings: " + "; ".join(parts) + "."


def feature_line(column: str, cfg: Optional[dict] = None) -> str:
    """'Column: measure; unit; parameters' for one result column."""
    r = dictionary_rows([column])[0]
    cat, param = r["measure"], r["parameter"]
    if cfg and cat.startswith("Connectivity"):
        what = {"_abs": "mean of absolute values over channel pairs", "_frontal": "mean over frontal pairs",
                "_fronto_parietal": "mean over frontal-parietal pairs",
                "_interhemispheric": "mean over left-right homologous pairs", "_max": "largest channel pair"}
        over = next((v for k, v in what.items() if column.endswith(k)), "mean over channel pairs")
        param = f"band {cfg.get('conn_fmin', '?')}-{cfg.get('conn_fmax', '?')} Hz; {over}"
        if column == "PLV_pn_eeg":
            param += f"; PLV {cfg.get('plv_mode', 'within_epoch')}"
    elif cfg and cat.startswith("Graph"):
        param = (f"strongest {100 - float(cfg.get('graph_threshold_pct', 80)):g}% of edges kept; matrix: "
                 f"{cfg.get('graph_source', 'auto')} (auto = PLI if enabled); band "
                 f"{cfg.get('conn_fmin', '?')}-{cfg.get('conn_fmax', '?')} Hz")
    return f"{column}: {cat}; unit: {r['unit']}; parameters: {param}."


def histogram_bins(n: int) -> int:
    return min(40, max(5, int(n ** 0.5)))


def describe(mode: str, table_key: str, feat: str = "", feat2: str = "", group: str = "", n: int = 0,
             cfg: Optional[dict] = None, sampled_from: int = 0, bars: bool = False) -> str:
    lines: List[str] = []
    data = f"Data: {TABLE_MEANS.get(table_key, table_key)}"
    if sampled_from:
        data += f"; plot drawn from a random sample of the {sampled_from:,} rows"
    if mode == "Histogram":
        lines.append(f"Histogram: x = value of {feat}; y = number of {row_noun(table_key)} whose value falls in that bin "
                     f"(n = {n:,}, {histogram_bins(n)} equal-width bins = square root of n, limited to 5-40). "
                     "A bar of height 2 means two " + row_noun(table_key) + " have a value in that interval.")
    elif mode == "By group":
        if bars:
            lines.append(f"Bar chart: one bar per {group}; height = {feat} of that {group} (a single row each).")
        else:
            lines.append(f"Box plot of {feat} per {group}: line = median, box = 25th to 75th percentile, whiskers = "
                         "furthest value within 1.5 box heights, circles = values beyond that.")
    elif mode == "Scatter":
        lines.append(f"Scatter: each point is one row; x = {feat}, y = {feat2}. r = Pearson correlation "
                     "(descriptive; rows of one subject are not independent).")
    elif mode == "PCA of features":
        lines.append("PCA: every feature is standardised (mean 0, SD 1) and rows with a missing value are left out. "
                     "Left: one point per row on PC1 and PC2. Right: variance explained per component. Exploration only.")
    lines.append(data + ".")
    for col in (feat, feat2):
        if col and mode != "PCA of features":
            lines.append(feature_line(col, cfg))
    lines.append(run_settings(cfg))
    return "\n".join(lines)


def describe_matrix(label: str, meaning: str, value_range, cfg: Optional[dict] = None, group_mean: bool = False) -> str:
    lines = [f"Connectivity matrix ({label}): each cell is the value for one channel pair (row, column); the diagonal is "
             "masked" + (". Cells are the plain mean over the recordings named in the title." if group_mean else "."),
             meaning,
             "Colour scale: " + (f"fixed {value_range[0]} to {value_range[1]}." if value_range else "0 to the largest value shown.")]
    if cfg:
        lines.append(f"Band: {cfg.get('conn_fmin', '?')}-{cfg.get('conn_fmax', '?')} Hz.")
    lines.append(run_settings(cfg))
    return "\n".join(x for x in lines if x)
