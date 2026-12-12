"""EEG Studio - additional single-channel measures (added in Update 5; all opt-in).

Sample / permutation / multiscale entropy, log band power and alpha log-power (for frontal alpha asymmetry).
"""
from __future__ import annotations

import numpy as np


def sample_entropy(x, m=2, r=0.2):
    """SampEn(m, r*SD) with Chebyshev distance, self-matches excluded (Richman & Moorman 2000). O(N^2) memory-light."""
    x = np.asarray(x, float).ravel()
    x = x[np.isfinite(x)]
    n = len(x)
    if n < m + 3:
        return np.nan
    sd = x.std()
    if sd == 0:
        return np.nan
    tol = r * sd

    def count(mm):
        T = np.lib.stride_tricks.sliding_window_view(x, mm)[: n - m]      # same number of templates for m and m+1
        c = 0
        for i in range(len(T) - 1):
            d = np.max(np.abs(T[i + 1:] - T[i]), axis=1)
            c += int(np.sum(d <= tol))
        return c
    b, a = count(m), count(m + 1)
    if a == 0 or b == 0:
        return np.nan
    return float(-np.log(a / b))


def permutation_entropy(x, order=3, delay=1, normalize=True):
    """Bandt-Pompe permutation entropy; normalised to [0, 1] by log(order!)."""
    x = np.asarray(x, float).ravel()
    x = x[np.isfinite(x)]
    n = len(x) - (order - 1) * delay
    if n < 10:
        return np.nan
    idx = np.arange(order) * delay
    W = np.stack([x[i:i + n] for i in idx], axis=1)
    # tiny jitter-free tie handling: stable argsort
    perm = np.argsort(W, axis=1, kind="stable")
    code = np.zeros(n, dtype=np.int64)
    for k in range(order):
        code = code * order + perm[:, k]
    _, cnt = np.unique(code, return_counts=True)
    p = cnt / cnt.sum()
    h = -np.sum(p * np.log(p))
    if normalize:
        from math import factorial
        h /= np.log(factorial(order))
    return float(h)


def multiscale_entropy(x, scales=(1, 2, 3, 4, 5), m=2, r=0.2):
    """Costa et al. MSE: SampEn of coarse-grained series, tolerance fixed from the ORIGINAL series' SD.
    Returns dict MSE_1..MSE_k and MSE_Area (sum over scales)."""
    x = np.asarray(x, float).ravel()
    x = x[np.isfinite(x)]
    sd = x.std()
    out, vals = {}, []
    for s in scales:
        L = len(x) // s
        if L < m + 10:
            v = np.nan
        else:
            y = x[: L * s].reshape(L, s).mean(axis=1)
            v = sample_entropy(y, m, r * sd / y.std()) if y.std() > 0 else np.nan     # keeps tolerance = r * SD(original)
        out[f"MSE_{s}"] = v
        vals.append(v)
    out["MSE_Area"] = float(np.nansum(vals)) if np.isfinite(vals).any() else np.nan
    return out


def log_band_power(x, fs, freq_func):
    """Log10 absolute band power for each band (uses the existing band-power function so definitions stay identical)."""
    f = freq_func(x, fs)
    out = {}
    for k, v in f.items():
        if k.startswith("Abs_"):
            out["Log_" + k] = float(np.log10(v)) if v and v > 0 else np.nan
    return out
