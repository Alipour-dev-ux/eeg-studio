"""
EEG Studio - connectivity measures.

* compute_connectivity_mne   - PLI / wPLI / ImCoh via MNE-Connectivity (logic of the
                               fixed script; now returns every matrix, not only one)
* pn_eeg_plv                 - port of pn_eegPLV.m (FIR band-pass + Hilbert), with two
                               selectable definitions, vectorised over channels.
"""
from __future__ import annotations

import logging
from typing import Dict, Iterable, Tuple

import numpy as np

from .config import PLV_ACROSS_EPOCHS, PLV_WITHIN_EPOCH

log = logging.getLogger("eeg_studio.connectivity")

MNE_METHODS = {"pli_mne": ("pli", "PLI"),
               "wpli_mne": ("wpli", "wPLI"),
               "imcoh_mne": ("imcoh", "Imaginary_Coherence")}


# ───────────────────────────────────────────────────────────────────────
#  PLI / wPLI / Imaginary coherence (MNE)
# ───────────────────────────────────────────────────────────────────────
def compute_connectivity_mne(epochs, sfreq: float, enabled: Iterable[str],
                             fmin: float, fmax: float
                             ) -> Tuple[Dict[str, float], Dict[str, np.ndarray]]:
    """Return ({result_key: mean edge value}, {result_key: dense symmetric strength matrix}).

    Same maths as the fixed script: dense output, the populated triangle is used,
    PLI/wPLI strengths are clipped to [0, 1], imaginary coherence uses |value|
    for graph weights while the reported mean keeps its sign.
    """
    enabled = list(enabled)
    methods, keys = [], []
    for k in ("pli_mne", "wpli_mne", "imcoh_mne"):
        if k in enabled:
            methods.append(MNE_METHODS[k][0])
            keys.append(MNE_METHODS[k][1])
    results: Dict[str, float] = {}
    mats: Dict[str, np.ndarray] = {}
    if not methods:
        return results, mats
    try:
        from mne_connectivity import spectral_connectivity_epochs
        con = spectral_connectivity_epochs(
            epochs, method=methods, fmin=fmin, fmax=fmax,
            sfreq=sfreq, faverage=True, verbose=False)
        # MNE returns a list for several methods but a single object for one.
        con_objects = list(con) if isinstance(con, (list, tuple)) else [con]
        if len(con_objects) != len(methods):
            raise RuntimeError(
                f"MNE returned {len(con_objects)} result(s) for {len(methods)} method(s)")
        for method, key, con_obj in zip(methods, keys, con_objects, strict=True):
            arr = np.asarray(con_obj.get_data(output='dense'), dtype=float)
            if arr.ndim == 3:
                arr = np.nanmean(arr, axis=-1)
            if arr.ndim != 2 or arr.shape[0] != arr.shape[1]:
                raise ValueError(f"Unexpected {method} connectivity shape: {arr.shape}")
            n_ch = arr.shape[0]
            lower = np.tril_indices(n_ch, k=-1)
            upper = np.triu_indices(n_ch, k=1)
            lower_values = arr[lower]
            upper_values = arr[upper]
            use_lower = (np.count_nonzero(np.isfinite(lower_values) & (lower_values != 0))
                         >= np.count_nonzero(np.isfinite(upper_values) & (upper_values != 0)))
            edge_values = np.nan_to_num(lower_values if use_lower else upper_values, nan=0.0)
            results[key] = float(np.mean(edge_values))
            if method == 'imcoh':     # 1.16.0, extra column: the signed mean above cancels out, this one does not
                results[key + "_abs"] = float(np.mean(np.abs(edge_values)))
            strengths = np.abs(edge_values) if method == 'imcoh' else np.clip(edge_values, 0.0, 1.0)
            mat = np.zeros((n_ch, n_ch), dtype=float)
            if use_lower:
                mat[lower] = strengths
                mat[(lower[1], lower[0])] = strengths
            else:
                mat[upper] = strengths
                mat[(upper[1], upper[0])] = strengths
            mats[key] = mat
    except Exception as e:  # noqa: BLE001
        log.warning("MNE connectivity failed: %s", e)
        for k in keys:
            results.setdefault(k, np.nan)
        mats = {}
    return results, mats


# ───────────────────────────────────────────────────────────────────────
#  PLV (pn_eegPLV port)
# ───────────────────────────────────────────────────────────────────────
def pn_eeg_plv(epochs_data: np.ndarray, sfreq: float, fmin: float, fmax: float,
               mode: str = PLV_WITHIN_EPOCH) -> Tuple[float, np.ndarray]:
    """Phase-locking value (FIR band-pass + Hilbert), mean over channel pairs.

    epochs_data : (n_epochs, n_channels, n_times)
    mode        : 'within_epoch'  - |mean over time| per epoch, then mean over epochs
                  'across_epochs' - |mean over epochs| per time point, then mean over time
    Returns (mean PLV over all pairs, symmetric PLV matrix with zero diagonal).
    """
    from scipy.signal import filtfilt, firwin, hilbert

    if mode not in (PLV_WITHIN_EPOCH, PLV_ACROSS_EPOCHS):
        raise ValueError(f"Unknown PLV mode: {mode}")
    data = np.asarray(epochs_data, dtype=float)
    if data.ndim != 3:
        raise ValueError("epochs_data must be (n_epochs, n_channels, n_times)")
    n_tr, n_ch, n_t = data.shape
    if n_ch < 2:
        return float("nan"), np.zeros((n_ch, n_ch))
    if not 0 < fmin < fmax < sfreq / 2:
        raise ValueError("PLV band must satisfy 0 < fmin < fmax < Nyquist")
    if mode == PLV_ACROSS_EPOCHS and n_tr < 2:
        log.warning("Across-epochs PLV needs >= 2 epochs; the value is trivially 1 with a single epoch.")

    order = max(20, int(4 * sfreq / fmax))
    taps = firwin(order + 1, [2 * fmin / sfreq, 2 * fmax / sfreq], pass_zero=False)
    # filtfilt / hilbert along the last axis == the per-(channel, epoch) loops of the MATLAB port
    filt = filtfilt(taps, 1.0, data, axis=-1)
    z = np.exp(1j * np.angle(hilbert(filt, axis=-1)))        # (n_tr, n_ch, n_t)

    if mode == PLV_WITHIN_EPOCH:
        acc = np.zeros((n_ch, n_ch))
        for tr in range(n_tr):
            zt = z[tr]
            acc += np.abs(zt @ zt.conj().T) / n_t            # |mean_t exp(i(phi_i - phi_j))|
        plv = acc / n_tr
    else:
        acc = np.zeros((n_ch, n_ch))
        chunk = 64
        for t0 in range(0, n_t, chunk):
            zc = z[:, :, t0:t0 + chunk]                      # (n_tr, n_ch, c)
            c = np.einsum('rit,rjt->ijt', zc, zc.conj()) / n_tr
            acc += np.abs(c).sum(axis=-1)                    # |mean over epochs| summed over time
        plv = acc / n_t

    iu = np.triu_indices(n_ch, k=1)
    mean_plv = float(np.mean(plv[iu]))
    mat = np.zeros((n_ch, n_ch))
    mat[iu] = plv[iu]
    mat = mat + mat.T
    return mean_plv, mat
