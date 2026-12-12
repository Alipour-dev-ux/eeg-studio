"""EEG Studio - event-related and spatial analyses (added in Update 5): frontal alpha asymmetry, ERP, ERD/ERS, microstates.

Library functions (numpy/scipy only). The command line wrapper is eeg_studio/extras_cli.py.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

_REFS = {"REF", "R", "LE", "AV", "AVG", "AVERAGE", "M1", "M2", "A1", "A2", "A", "REFERENCE"}


def _norm(label):
    """'EEG F3-REF' / 'F3-R' -> 'F3' (bipolar labels such as 'F3-C3' stay whole)."""
    import re
    s = str(label).strip().upper()
    while re.match(r"^(EEG|EOG)[\s_:-]*", s):
        s = re.sub(r"^(EEG|EOG)[\s_:-]*", "", s)
    toks = [t for t in re.split(r"[\s_\-]+", s) if t]
    while len(toks) > 1 and toks[-1] in _REFS:
        toks.pop()
    return "-".join(toks)


FAA_PAIRS = (("F3", "F4"), ("F7", "F8"), ("FP1", "FP2"), ("AF3", "AF4"), ("FC3", "FC4"))


def frontal_alpha_asymmetry(alpha_log_by_channel):
    """FAA = ln(alpha power right) - ln(alpha power left) for each homologous pair present (higher = relatively less left alpha).
    Input: {channel name: ln alpha power}. Returns {'FAA_F4_F3': value, ...}."""
    up = {_norm(k): v for k, v in alpha_log_by_channel.items()}
    out = {}
    for l, r in FAA_PAIRS:
        if l in up and r in up and np.isfinite(up[l]) and np.isfinite(up[r]):
            out[f"FAA_{r.title()}_{l.title()}".replace("Fp", "Fp")] = float(up[r] - up[l])
    return out


# ---------------------------------------------------------------- ERP
def cut_epochs(X, fs, events_sec, tmin=-0.2, tmax=0.8):
    """X (c, T); events_sec: event times in seconds. Returns (n, c, L) and the time axis. Events too close to the edges are dropped."""
    a, b = int(round(tmin * fs)), int(round(tmax * fs))
    out, keep = [], []
    for i, t in enumerate(events_sec):
        s = int(round(t * fs))
        if s + a >= 0 and s + b <= X.shape[1]:
            out.append(X[:, s + a:s + b]); keep.append(i)
    return np.array(out), np.arange(a, b) / fs, keep


def erp_average(epochs, times, baseline=(-0.2, 0.0), reject_ptp=None):
    """Baseline-corrected average over epochs (n, c, L). reject_ptp drops epochs whose peak-to-peak exceeds it (file unit).
    Returns (erp (c, L), number of epochs used)."""
    E = np.asarray(epochs, float)
    m = (times >= baseline[0]) & (times < baseline[1])
    E = E - E[:, :, m].mean(-1, keepdims=True)
    if reject_ptp is not None:
        E = E[np.array([np.ptp(e, axis=1).max() <= reject_ptp for e in E])]
    if len(E) == 0:
        raise ValueError("no epochs left after rejection")
    return E.mean(0), len(E)


def peak_measures(erp_channel, times, window, polarity="+"):
    """Peak amplitude, peak latency (s) and mean amplitude in a window, e.g. P300 (0.25, 0.5) polarity '+', N2 (0.2, 0.35) '-'."""
    m = (times >= window[0]) & (times <= window[1])
    seg = np.asarray(erp_channel)[m]
    k = int(np.argmax(seg) if polarity == "+" else np.argmin(seg))
    return {"peak_amp": float(seg[k]), "peak_latency": float(times[m][k]), "mean_amp": float(seg.mean())}


# ---------------------------------------------------------------- ERD / ERS
def erd_ers(epochs, fs, band, times, baseline=(-0.5, -0.1), smooth_sec=0.1):
    """Classic band-power ERD/ERS (Pfurtscheller): band-pass, square, average over trials, smooth, % change from baseline mean.
    epochs (n, c, L). Negative = ERD (power decrease), positive = ERS. Returns (c, L) in percent."""
    sos = butter(4, [band[0] / (fs / 2), band[1] / (fs / 2)], btype="band", output="sos")
    P = sosfiltfilt(sos, np.asarray(epochs, float), axis=-1) ** 2
    A = P.mean(0)
    w = max(1, int(round(smooth_sec * fs)))
    if w > 1:
        k = np.ones(w) / w
        A = np.array([np.convolve(a, k, mode="same") for a in A])
    m = (times >= baseline[0]) & (times < baseline[1])
    R = A[:, m].mean(-1, keepdims=True)
    return (A - R) / R * 100.0


# ---------------------------------------------------------------- microstates
def _gfp(X):
    return X.std(axis=0)


def _modk(V, k, rng, n_init=10, max_iter=100, tol=1e-6):
    """Modified K-means (Pascual-Marqui 1995): polarity-invariant, maps are first eigenvectors of the cluster's covariance."""
    n = V.shape[0]
    best, best_gev = None, -1
    for _ in range(n_init):
        M = V[rng.choice(n, k, replace=False)].copy()
        M /= np.linalg.norm(M, axis=1, keepdims=True)
        prev = 0
        for _ in range(max_iter):
            lab = np.argmax(np.abs(V @ M.T), axis=1)
            for j in range(k):
                Z = V[lab == j]
                if len(Z) == 0:
                    continue
                w, U = np.linalg.eigh(Z.T @ Z)
                M[j] = U[:, -1]
            cur = np.sum(np.max(np.abs(V @ M.T), axis=1) ** 2)
            if abs(cur - prev) < tol * max(cur, 1e-12):
                break
            prev = cur
        gev = cur / np.sum(V ** 2)
        if gev > best_gev:
            best, best_gev = M.copy(), gev
    return best


def microstates(X, fs, k=4, n_init=30, seed=0, min_duration_ms=30.0, max_peaks=5000):
    """X (channels, T) in a common reference. Returns dict: maps (k, c) unit-norm (sign arbitrary), labels (T,),
    stats DataFrame-like list per class: duration_ms, occurrence_per_s, coverage_pct, gev; transitions (k, k) probabilities; gev_total.
    Labels shorter than min_duration_ms are merged into the neighbour on the side where the map correlation is higher (simple smoothing)."""
    import pandas as pd
    X = np.asarray(X, float)
    X = X - X.mean(axis=0, keepdims=True)                      # average reference
    g = _gfp(X)
    pk = np.where((g[1:-1] > g[:-2]) & (g[1:-1] >= g[2:]))[0] + 1
    if len(pk) < 10 * k:
        raise ValueError(f"only {len(pk)} GFP peaks; record is too short for {k} classes")
    if len(pk) > max_peaks:
        pk = pk[np.argsort(-g[pk])[:max_peaks]]
    V = X[:, pk].T
    V = V / np.linalg.norm(V, axis=1, keepdims=True)
    rng = np.random.default_rng(seed)
    M = _modk(V, k, rng, n_init)
    Xn = X / (np.linalg.norm(X, axis=0, keepdims=True) + 1e-30)
    C = np.abs(M @ Xn)                                          # (k, T)
    lab = C.argmax(0)
    # smoothing: merge segments below the minimum duration
    mind = max(1, int(round(min_duration_ms / 1000 * fs)))
    changed = True
    while changed:
        changed = False
        idx = np.flatnonzero(np.diff(np.r_[-1, lab, -1]) != 0)
        for a, b in zip(idx[:-1], idx[1:]):
            if b - a < mind and not (a == 0 and b == len(lab)):
                left = lab[a - 1] if a > 0 else None
                right = lab[b] if b < len(lab) else None
                cand = [c for c in (left, right) if c is not None]
                if cand:
                    seg = Xn[:, a:b].mean(1)
                    lab[a:b] = max(cand, key=lambda c: abs(M[c] @ seg))
                    changed = True
                    break
    T = len(lab)
    gev_t = (g * np.abs(np.take_along_axis(C, lab[None, :], 0)[0])) ** 2
    gev_tot = float(gev_t.sum() / np.sum(g ** 2))
    idx = np.flatnonzero(np.diff(np.r_[-1, lab, -1]) != 0)
    segs = [(lab[a], b - a) for a, b in zip(idx[:-1], idx[1:])]
    rows = []
    for j in range(k):
        d = [n for c, n in segs if c == j]
        rows.append({"class": j, "duration_ms": 1000 * np.mean(d) / fs if d else np.nan, "occurrence_per_s": len(d) / (T / fs),
                     "coverage_pct": 100.0 * np.mean(lab == j), "gev": float(gev_t[lab == j].sum() / np.sum(g ** 2))})
    tr = np.zeros((k, k))
    for (c1, _), (c2, _) in zip(segs[:-1], segs[1:]):
        tr[c1, c2] += 1
    tr = tr / np.maximum(tr.sum(1, keepdims=True), 1)
    return {"maps": M, "labels": lab, "stats": pd.DataFrame(rows), "transitions": tr, "gev_total": gev_tot}


ASYM_PAIRS = (("C3", "C4"), ("CP3", "CP4"), ("P3", "P4"), ("P7", "P8"), ("T7", "T8"), ("T3", "T4"), ("T5", "T6"),
              ("O1", "O2"), ("F5", "F6"), ("FC5", "FC6"), ("PO3", "PO4"), ("PO7", "PO8"))


def asymmetry_pairs(log_power_by_channel, pairs=ASYM_PAIRS, prefix="ASY"):
    """ln(right) - ln(left) for central, parietal, temporal and occipital homologous pairs (frontal pairs: frontal_alpha_asymmetry).
    Input {channel: ln band power}; returns {'ASY_C4_C3': value, ...} for the pairs present."""
    up = {_norm(k): v for k, v in log_power_by_channel.items()}
    out = {}
    for l, r in pairs:
        if l in up and r in up and np.isfinite(up[l]) and np.isfinite(up[r]):
            out[f"{prefix}_{r.title()}_{l.title()}"] = float(up[r] - up[l])
    return out
