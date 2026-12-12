"""EEG Studio - helpers shared by the Update 9 single-channel measure modules (measures_spectral, measures_entropy, measures_dynamics)."""
from __future__ import annotations

import numpy as np

BANDS = {"Delta": (0.5, 4.0), "Theta": (4.0, 8.0), "Alpha": (8.0, 13.0), "Beta": (13.0, 30.0), "Gamma": (30.0, 45.0)}


def clean(x, min_len=16):
    """1-D finite samples of x, or None when fewer than min_len remain."""
    x = np.asarray(x, float).ravel()
    x = x[np.isfinite(x)]
    return x if len(x) >= min_len else None


def trapz(y, x):
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2.0) if len(x) > 1 else np.nan
