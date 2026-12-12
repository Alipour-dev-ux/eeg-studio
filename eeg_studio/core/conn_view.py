"""How connectivity is stored and displayed (Update 10).

STORED
  * subject_summary.csv   one number per subject and method: the mean over all channel pairs (off-diagonal).
  * matrices.npz          (option "Save connectivity matrices") one channels x channels matrix per method, per subject.
  * connectivity_edges.csv  the same matrices in long format: subject, condition, method, source, target, value, directed.
                          One row per channel pair (per ordered pair for directed methods). Opens in any tool.

DISPLAYED (the usual convention for connectivity matrices / connectograms)
  * a channel x channel heat map with channel names on both axes and a colour bar that names the metric;
  * the diagonal is masked (a channel is not connected to itself);
  * bounded [0, 1] measures use one sequential colour map with a fixed 0-1 scale so figures are comparable;
  * signed measures (e.g. coherence imaginary part, wPLI-debiased) use a diverging map centred on 0;
  * directed measures (PDC, DTF, STE) are NOT symmetric: row = source channel, column = target channel (i -> j);
  * a group mean is the plain mean of the subjects' matrices (non-finite cells ignored).
"""
from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

EDGES_FILE = "connectivity_edges.csv"

# key in matrices.npz -> (label, value range, directed, signed, description)
METHOD_INFO: Dict[str, dict] = {
    "PLI": dict(label="PLI", rng=(0, 1), directed=False, signed=False,
                text="Phase Lag Index: how consistently one channel leads/lags another; ignores zero-lag (volume conduction)."),
    "wPLI": dict(label="wPLI", rng=(0, 1), directed=False, signed=False,
                 text="Weighted PLI: PLI weighted by the size of the imaginary cross-spectrum; less noise-sensitive."),
    "Imaginary_Coherence": dict(label="Imaginary coherence", rng=(0, 1), directed=False, signed=False,
                                text="Imaginary part of coherency (absolute value); insensitive to zero-lag coupling."),
    "PLV_pn_eeg": dict(label="PLV", rng=(0, 1), directed=False, signed=False,
                       text="Phase Locking Value: stability of the phase difference (1 = locked)."),
    "Coherence": dict(label="Coherence", rng=(0, 1), directed=False, signed=False,
                      text="Magnitude-squared coherence: linear frequency-domain coupling."),
    "wPLI_debiased": dict(label="wPLI (debiased)", rng=(0, 1), directed=False, signed=False,
                          text="Debiased wPLI, clipped to [0, 1] when saved."),
    "AEC_orth": dict(label="AEC (orthogonalised)", rng=(0, 1), directed=False, signed=False,
                     text="Amplitude-envelope correlation after removing zero-lag leakage, clipped to [0, 1]."),
    "MI": dict(label="Mutual information", rng=None, directed=False, signed=False,
               text="Mutual information between channels (nats); not bounded by 1."),
    "Sync_Likelihood": dict(label="Synchronisation likelihood", rng=(0, 1), directed=False, signed=False,
                            text="Synchronisation likelihood: general (linear and non-linear) coupling."),
    "PDC": dict(label="PDC (i -> j)", rng=(0, 1), directed=True, signed=False,
                text="Partial directed coherence from an MVAR model. Row = source, column = target."),
    "PDC_sym": dict(label="PDC (symmetrised)", rng=(0, 1), directed=False, signed=False,
                    text="PDC averaged over both directions."),
    "DTF": dict(label="DTF (i -> j)", rng=(0, 1), directed=True, signed=False,
                text="Directed transfer function from an MVAR model. Row = source, column = target."),
    "STE": dict(label="Symbolic transfer entropy (i -> j)", rng=None, directed=True, signed=False,
                text="Directed information flow in nats. Row = source, column = target."),
}


def info_for(key: str) -> dict:
    d = dict(label=key.replace("_", " "), rng=None, directed=False, signed=False, text="")
    d.update(METHOD_INFO.get(key, {}))
    return d


def cmap_for(key: str) -> str:
    return "RdBu_r" if info_for(key)["signed"] else "viridis"


# ── storage ───────────────────────────────────────────────────────────
def load_matrices(npz_path: str) -> Tuple[List[str], Dict[str, np.ndarray]]:
    with np.load(npz_path, allow_pickle=False) as z:
        channels = [str(c) for c in z["channels"]]
        return channels, {k: np.array(z[k], dtype=float) for k in z.files if k != "channels"}


def edge_rows(subject: str, condition: str, channels: List[str], mats: Dict[str, np.ndarray]):
    """Yield (subject, condition, method, source, target, value, directed) for every channel pair."""
    n = len(channels)
    for key, m in mats.items():
        if m.shape != (n, n):
            continue
        directed = info_for(key)["directed"]
        for i in range(n):
            for j in range(n):
                if i == j or (not directed and j < i):
                    continue
                yield (subject, condition, key, channels[i], channels[j], float(m[i, j]), int(directed))


def write_edge_csv(path: str, rows) -> int:
    import csv
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["subject", "condition", "method", "source", "target", "value", "directed"])
        for r in rows:
            w.writerow(r)
            n += 1
    return n


def list_matrix_parts(out_dir: str, valid: "set | None" = None) -> List[Tuple[str, str, str]]:
    """[(subject, condition, matrices.npz path)] for every saved part. `valid` = {(subject, condition)} from the summary table."""
    import json
    import os
    root = os.path.join(out_dir, "parts")
    found = []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        npz = os.path.join(root, name, "matrices.npz")
        if name.endswith(".partial") or not os.path.exists(npz):
            continue
        try:
            with open(os.path.join(root, name, "meta.json"), "r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except Exception:  # noqa: BLE001
            continue
        sub, cond = str(meta.get("subject", name)), str(meta.get("condition", ""))
        if valid is None or (sub, cond) in valid:
            found.append((sub, cond, npz))
    return found


# ── display ───────────────────────────────────────────────────────────
def group_mean(mats: List[np.ndarray]) -> np.ndarray:
    a = np.stack([np.where(np.isfinite(m), m, np.nan) for m in mats])
    with np.errstate(all="ignore"):
        return np.nanmean(a, axis=0)


def plot_matrix(ax, mat: np.ndarray, channels: List[str], key: str, title: str = "", band: str = ""):
    """Draw one connectivity matrix on a matplotlib Axes; returns the image (for the colour bar)."""
    inf = info_for(key)
    m = np.array(mat, dtype=float)
    np.fill_diagonal(m, np.nan)
    if inf["signed"]:
        v = np.nanmax(np.abs(m)) if np.isfinite(m).any() else 1.0
        vmin, vmax = -v, v
    elif inf["rng"] is not None:
        vmin, vmax = inf["rng"]
    else:
        vmin, vmax = 0.0, (np.nanmax(m) if np.isfinite(m).any() else 1.0)
    import matplotlib
    cm = matplotlib.colormaps[cmap_for(key)].with_extremes(bad="#d9d9d9")      # masked diagonal / missing
    im = ax.imshow(np.ma.masked_invalid(m), cmap=cm, vmin=vmin, vmax=vmax, interpolation="nearest", aspect="equal")
    n = len(channels)
    step = 1 if n <= 40 else int(np.ceil(n / 40))
    ticks = list(range(0, n, step))
    ax.set_xticks(ticks)
    ax.set_xticklabels([channels[i] for i in ticks], rotation=90, fontsize=7)
    ax.set_yticks(ticks)
    ax.set_yticklabels([channels[i] for i in ticks], fontsize=7)
    if inf["directed"]:
        ax.set_xlabel("target channel (to)")
        ax.set_ylabel("source channel (from)")
    ax.set_title(title or inf["label"] + (f" ({band})" if band else ""), fontsize=10)
    return im
