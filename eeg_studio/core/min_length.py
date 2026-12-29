"""Smallest epoch length (in samples) at which each single-channel measure returns values (1.16.1).

Measured on synthetic noise plus a 10 Hz sine and checked against the guards in the code. "Returns a value" is NOT the
same as "reliable": most nonlinear and spectral measures need much longer signals to be stable. Nothing here is used
by a computation; it only feeds the documentation table and a settings note.
"""
from __future__ import annotations

import math
from typing import List, Optional

# fixed number of samples, whatever the sampling rate
FIXED = {
    "petrosian_fd": 2, "katz_fd_matlab": 3, "katz_fd": 3, "higuchi_fd": 3, "higuchi_fd_v2": 9, "dfa_original": 48,
    "dfa_alternative": 45, "hurst_exponent": 10, "lyaprosen": 200, "lyapunov_simple": 200, "spectral_entropy": 2,
    "lempel_ziv_complexity": 2, "statistical_features": 3, "hjorth_parameters": 3, "zero_crossing_rate": 2,
    "morphological_length": 2, "line_length": 2, "signal_energy": 2, "tkeo": 3, "individual_alpha_frequency": 256,
    "spectral_edge_frequency": 256, "aperiodic_1f": 256, "iaf_bands": 512, "spectral_flatness": 256,
    "renyi_tsallis": 256, "specparam": 256, "permutation_entropy": 12, "approximate_entropy": 12, "fuzzy_entropy": 12,
    "dispersion_entropy": 30, "rqa": 60, "mfdfa": 256, "boxcount_fd": 64, "sevcik_fd": 16, "dwt_features": 128,
    "emd_features": 128,
}
# about half a second of signal (needed so that every band holds at least two frequency bins)
HALF_SECOND = ("frequency_domain_features", "log_band_power", "multitaper_power")
# depends on the signal itself: the value is the largest seen in the probe, given for information only (no warning)
DATA_DEPENDENT = {"correlation_dimension": 173, "sample_entropy": 62, "multiscale_entropy": 145}


def min_samples(key: str, sfreq: float) -> Optional[int]:
    if key in FIXED:
        return FIXED[key]
    if key in HALF_SECOND:
        return int(sfreq // 2) + 1
    if key == "alpha_log_power":
        return int(math.ceil(0.31 * sfreq))
    return DATA_DEPENDENT.get(key)


def too_short(keys, epoch_duration: float, sfreq: float) -> List[tuple]:
    """[(key, needed_samples)] of the selected measures that will be empty (NaN) with this epoch length."""
    n = int(round(epoch_duration * sfreq))
    out = []
    for k in keys:
        need = None if k in DATA_DEPENDENT else min_samples(k, sfreq)
        if need is not None and n < need:
            out.append((k, need))
    return out
