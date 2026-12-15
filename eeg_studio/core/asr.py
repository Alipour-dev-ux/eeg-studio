"""Artifact Subspace Reconstruction (ASR), own implementation after Mullen et al. (2015) and the clean_rawdata defaults
(Kothe & Jung; Chang et al. 2020). Numpy only, no MNE objects, so it can be tested alone.

What it does, in short:
  1. Reference: 1-s windows whose channel RMS values are not outliers form a "clean" reference (needs at least `min_clean_s`).
  2. From the reference: M = sqrtm(covariance); for every principal axis of M the typical window RMS (robust mean and SD) gives a limit
     `mean + cutoff x SD` (cutoff 20 is the clean_rawdata default; published evaluations report useful values of roughly 10-30 depending on the task, with little benefit below 10 in Anders et al. 2020; smaller = stronger).
  3. Every 0.5-s window (50 % overlap, smooth cross-fade) is decomposed into its own principal axes; axes whose variance exceeds the limit
     are dropped and the window is rebuilt from the remaining axes with the reference mixing matrix. At most `max_removed` of the axes are touched.
Not the same code as the MATLAB toolbox (no sliding-window state across windows, a simpler fit of the reference distribution); results are similar in
spirit, not identical. It repairs short high-amplitude bursts (movement, electrode pops); it does not fix slow drifts, a continuous bad channel
or heartbeat. Needs data high-passed at 0.5 Hz or more and interpolated bad channels. Check the log line of every recording.
"""
from __future__ import annotations

import logging
from typing import Dict, Tuple

import numpy as np

log = logging.getLogger("eeg_studio.asr")
ASR_VERSION = 1
DEFAULTS = {"cutoff": 20.0, "max_removed": 0.66, "min_clean_s": 30.0}


def _clean_reference(X: np.ndarray, fs: float, win_s: float = 1.0, z_lo: float = -3.5, z_hi: float = 5.5,
                     max_bad_frac: float = 0.1) -> np.ndarray:
    """Concatenate windows in which at most `max_bad_frac` of the channels have an outlying RMS (robust z outside [z_lo, z_hi])."""
    C, N = X.shape
    w = int(round(win_s * fs))
    n = N // w
    if n < 5:
        return X[:, :0]
    segs = X[:, :n * w].reshape(C, n, w)
    rms = np.sqrt((segs ** 2).mean(axis=2))                      # C x n
    med = np.median(rms, axis=1, keepdims=True)
    mad = np.median(np.abs(rms - med), axis=1, keepdims=True) * 1.4826 + 1e-30
    z = (rms - med) / mad
    bad = ((z < z_lo) | (z > z_hi)).mean(axis=0) > max_bad_frac
    keep = np.where(~bad)[0]
    if keep.size == 0:
        return X[:, :0]
    return segs[:, keep, :].transpose(0, 1, 2).reshape(C, -1)


def _sqrtm_psd(C: np.ndarray) -> np.ndarray:
    d, v = np.linalg.eigh((C + C.T) / 2)
    return (v * np.sqrt(np.maximum(d, 0))) @ v.T


def calibrate(Xref: np.ndarray, fs: float, cutoff: float = DEFAULTS["cutoff"]) -> Dict:
    """Mixing matrix M and the per-axis limits T (rows = thresholds along the eigenvectors of M)."""
    C = Xref.shape[0]
    M = _sqrtm_psd(np.cov(Xref))
    d, V = np.linalg.eigh(M)                                    # ascending
    wl = int(round(max(0.5, 1.5 * C / fs) * fs))
    Y = V.T @ Xref                                              # component time courses
    n = Y.shape[1] // wl
    seg = Y[:, :n * wl].reshape(C, n, wl)
    rms = np.sqrt((seg ** 2).mean(axis=2))                      # C x n
    mu = np.median(rms, axis=1)
    sig = np.median(np.abs(rms - mu[:, None]), axis=1) * 1.4826
    sig = np.maximum(sig, 0.05 * mu)                            # never zero: protects near-constant axes
    T = (mu + cutoff * sig)[:, None] * V.T                      # threshold on the RMS of each axis, in channel space
    return {"M": M, "T": T, "wl": wl, "n_ref_windows": int(n)}


def process(X: np.ndarray, cal: Dict, max_removed: float = DEFAULTS["max_removed"]) -> Tuple[np.ndarray, Dict]:
    """Reconstruct bursts; returns (cleaned X, stats)."""
    C, N = X.shape
    M, T, wl = cal["M"], cal["T"], cal["wl"]
    hop = wl // 2
    win = np.sin(np.pi * (np.arange(wl) + 0.5) / wl) ** 2         # cross-fade windows (sum to 1 at 50 % overlap)
    out = np.zeros_like(X)
    wsum = np.zeros(N)
    n_win = n_mod = 0
    removed_var = 0.0
    tot_var = 0.0
    keep_always = int(np.floor(C - max_removed * C))
    starts = list(range(0, max(N - wl, 0) + 1, hop))
    if starts and starts[-1] + wl < N:
        starts.append(N - wl)
    for s in starts:
        Xw = X[:, s:s + wl]
        cov = (Xw @ Xw.T) / wl
        d, V = np.linalg.eigh(cov)                              # ascending
        thr = np.sum((T @ V) ** 2, axis=0)                      # allowed variance of each window axis
        keep = (d < thr) | (np.arange(C) < keep_always)
        n_win += 1
        if keep.all():
            R = Xw
        else:
            n_mod += 1
            A = (V.T @ M) * keep[:, None]                       # C x C, dropped axes zeroed
            R = (M @ np.linalg.pinv(A, rcond=1e-9) @ V.T) @ Xw
            removed_var += float(d[~keep].sum())
        tot_var += float(d.sum())
        out[:, s:s + wl] += R * win
        wsum[s:s + wl] += win
    wsum[wsum < 1e-9] = 1.0
    out /= wsum
    return out, {"windows": n_win, "windows_modified": n_mod,
                 "variance_removed_frac": round(removed_var / tot_var, 4) if tot_var > 0 else 0.0}


def clean_bursts(X: np.ndarray, fs: float, cutoff: float = DEFAULTS["cutoff"], max_removed: float = DEFAULTS["max_removed"],
                 min_clean_s: float = DEFAULTS["min_clean_s"]) -> Tuple[np.ndarray, Dict]:
    """X: (n_channels, n_samples). Returns (cleaned X, report). Data is returned unchanged with report['skipped'] set when ASR cannot be
    done reliably."""
    X = np.asarray(X, dtype=float)
    C, N = X.shape
    rep: Dict = {"version": ASR_VERSION, "skipped": "", "windows": 0, "windows_modified": 0, "variance_removed_frac": 0.0,
                 "clean_reference_s": 0.0}
    if C < 8:
        rep["skipped"] = f"only {C} channels (at least 8 are needed)"
        return X, rep
    if not np.all(np.isfinite(X)):
        rep["skipped"] = "the data contain non-finite values"
        return X, rep
    scale = float(np.median(X.std(axis=1))) or 1.0
    Xs = (X - X.mean(axis=1, keepdims=True)) / scale
    ref = _clean_reference(Xs, fs)
    rep["clean_reference_s"] = round(ref.shape[1] / fs, 1)
    if ref.shape[1] < min_clean_s * fs:
        rep["skipped"] = f"only {rep['clean_reference_s']} s of clean reference data (at least {min_clean_s:g} s are needed)"
        return X, rep
    try:
        cal = calibrate(ref, fs, cutoff)
        Y, st = process(Xs, cal, max_removed)
    except np.linalg.LinAlgError as e:
        rep["skipped"] = f"numerical problem ({e})"
        return X, rep
    rep.update(st)
    if st["windows_modified"] == 0:
        return X, rep
    return Y * scale + X.mean(axis=1, keepdims=True), rep
