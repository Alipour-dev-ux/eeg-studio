"""EEG Studio - Entropy measures (Update 9): approximate, fuzzy and dispersion entropy.

Every function takes one channel (1-D array, volts for EEG) and returns a float or a dict of floats; NaN means "could not be computed"."""
from __future__ import annotations

import numpy as np
from scipy.special import ndtr

from .measures_common import clean


# =============================================================== X1 more entropies
def _cheb_dist(T):
    n = len(T)
    D = np.zeros((n, n))
    for k in range(T.shape[1]):
        D = np.maximum(D, np.abs(T[:, k][:, None] - T[:, k][None, :]))
    return D


def approximate_entropy(x, m=2, r=0.2, max_len=1500):
    """ApEn (Pincus 1991): phi_m - phi_{m+1} with self-matches counted. Biased for short series but defined for any series."""
    x = clean(x, m + 10)
    if x is None or np.std(x) == 0:
        return np.nan
    x = x[:max_len]
    tol = r * x.std()

    def phi(mm):
        T = np.lib.stride_tricks.sliding_window_view(x, mm)
        C = (_cheb_dist(T) <= tol).mean(1)
        return np.mean(np.log(C))
    return float(phi(m) - phi(m + 1))


def fuzzy_entropy(x, m=2, r=0.2, n=2.0, max_len=1500):
    """FuzzyEn (Chen 2007): like SampEn with an exponential membership function exp(-(d/r)^n) on baseline-removed templates; smoother and defined for short data."""
    x = clean(x, m + 10)
    if x is None or np.std(x) == 0:
        return np.nan
    x = x[:max_len]
    sd = x.std()
    x = (x - x.mean()) / sd

    def phi(mm):
        T = np.lib.stride_tricks.sliding_window_view(x, mm)[: len(x) - m]
        T = T - T.mean(1, keepdims=True)
        D = np.exp(-((_cheb_dist(T) / r) ** n))
        np.fill_diagonal(D, 0.0)
        return D.sum() / (len(T) * (len(T) - 1))
    a, b = phi(m + 1), phi(m)
    return float(np.log(b) - np.log(a)) if a > 0 and b > 0 else np.nan


def dispersion_entropy(x, m=2, c=6, delay=1):
    """Dispersion entropy (Rostaghi & Azami 2016): normal-CDF mapping to c classes, patterns of length m, normalised by ln(c^m) to 0-1. Fast, robust."""
    x = clean(x, 30)
    if x is None or np.std(x) == 0:
        return np.nan
    y = ndtr((x - x.mean()) / x.std())
    z = np.clip(np.round(c * y + 0.5).astype(int), 1, c)
    n = len(z) - (m - 1) * delay
    if n < 10:
        return np.nan
    code = np.zeros(n, dtype=np.int64)
    for k in range(m):
        code = code * c + (z[k * delay:k * delay + n] - 1)
    _, cnt = np.unique(code, return_counts=True)
    p = cnt / cnt.sum()
    return float(-np.sum(p * np.log(p)) / np.log(c ** m))
