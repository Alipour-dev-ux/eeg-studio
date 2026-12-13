"""EEG Studio - additional connectivity measures (added in Update 5; all opt-in, numpy/scipy only).

* coherence_matrix        magnitude-squared coherence, band average
* wpli_debiased_matrix    debiased squared wPLI (Vinck et al. 2011), band average
* aec_orth_matrix         amplitude-envelope correlation with pairwise orthogonalisation (Hipp et al. 2012)
* pac_modulation_index    phase-amplitude coupling, Tort modulation index per channel
All take epochs (n_epochs, n_channels, n_times); matrices are symmetric with zero diagonal.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt


def _band_cross_spectra(data, sfreq, fmin, fmax):
    n_ep, n_ch, n_t = data.shape
    w = np.hanning(n_t)
    X = np.fft.rfft((data - data.mean(-1, keepdims=True)) * w, axis=-1)
    f = np.fft.rfftfreq(n_t, 1 / sfreq)
    k = (f >= fmin) & (f <= fmax)
    if k.sum() < 2:
        raise ValueError("band contains fewer than 2 frequency bins; use longer epochs or a wider band")
    return X[:, :, k]                                           # (n_ep, n_ch, n_f)


def coherence_matrix(data, sfreq, fmin, fmax):
    X = _band_cross_spectra(np.asarray(data, float), sfreq, fmin, fmax)
    n_ep, n_ch, n_f = X.shape
    S = np.einsum("eif,ejf->ijf", X, X.conj()) / n_ep
    d = np.real(np.einsum("iif->if", S))
    coh = (np.abs(S) ** 2) / (d[:, None, :] * d[None, :, :] + 1e-30)
    m = coh.mean(-1)
    np.fill_diagonal(m, 0.0)
    return m


def wpli_debiased_matrix(data, sfreq, fmin, fmax):
    """Debiased wPLI^2; needs >= 3 epochs. Values can be slightly negative (unbiased estimator): clip for graph use."""
    X = _band_cross_spectra(np.asarray(data, float), sfreq, fmin, fmax)
    n_ep, n_ch, n_f = X.shape
    if n_ep < 3:
        raise ValueError("debiased wPLI needs at least 3 epochs")
    im = np.imag(np.einsum("eif,ejf->eijf", X, X.conj()))       # (e, i, j, f)
    s1 = im.sum(0)
    s2 = (im ** 2).sum(0)
    sa = np.abs(im).sum(0)
    num = s1 ** 2 - s2
    den = sa ** 2 - s2
    v = np.where(den > 1e-30, num / np.where(den > 1e-30, den, 1), 0.0)
    m = v.mean(-1)
    np.fill_diagonal(m, 0.0)
    return (m + m.T) / 2


def _analytic(data, sfreq, fmin, fmax, order=4):
    sos = butter(order, [fmin / (sfreq / 2), fmax / (sfreq / 2)], btype="band", output="sos")
    return hilbert(sosfiltfilt(sos, data, axis=-1), axis=-1)


def aec_orth_matrix(data, sfreq, fmin, fmax, trim_frac=0.1):
    """Pairwise-orthogonalised AEC, symmetrised (mean of both directions), averaged over epochs.
    Orthogonalisation removes zero-lag (volume conduction) coupling before envelopes are correlated."""
    data = np.asarray(data, float)
    n_ep, n_ch, n_t = data.shape
    z = _analytic(data, sfreq, fmin, fmax)
    a = int(trim_frac * n_t)
    z = z[:, :, a:n_t - a] if a > 0 else z
    acc = np.zeros((n_ch, n_ch))
    for e in range(n_ep):
        ze = z[e]
        env = np.abs(ze)
        envc = env - env.mean(-1, keepdims=True)
        sd = envc.std(-1) + 1e-30
        for i in range(n_ch):
            # orthogonalise every channel j with respect to i
            ph = ze[i].conj() / (np.abs(ze[i]) + 1e-30)
            yo = np.abs(np.imag(ze * ph[None, :]))                # (n_ch, T)
            yc = yo - yo.mean(-1, keepdims=True)
            ysd = yc.std(-1)
            r = (envc[i][None, :] * yc).mean(-1) / (sd[i] * ysd + 1e-30)
            # Update 16: a channel that is an exact copy of channel i leaves only rounding error after orthogonalisation; dividing by its
            # tiny SD gave meaningless values (0.44 observed). Treat an orthogonalised signal far below the signal scale as "no coupling".
            degenerate = (ysd <= 1e-8 * (np.abs(ze).mean(-1) + 1e-30)) | (sd[i] <= 1e-8 * (env[i].mean() + 1e-30))
            r = np.where(degenerate, 0.0, r)
            acc[i, :] += r
    m = acc / n_ep
    m = (m + m.T) / 2
    np.fill_diagonal(m, 0.0)
    return m


def pac_modulation_index(data, sfreq, phase_band=(4.0, 8.0), amp_band=(30.0, 45.0), n_bins=18):
    """Tort modulation index per channel (0 = no coupling, ~1 = amplitude confined to one phase bin). Returns (n_channels,)."""
    data = np.asarray(data, float)
    n_ep, n_ch, n_t = data.shape
    if amp_band[1] >= sfreq / 2:
        raise ValueError("amplitude band must be below Nyquist")
    ph = np.angle(_analytic(data, sfreq, *phase_band))
    amp = np.abs(_analytic(data, sfreq, *amp_band))
    edges = np.linspace(-np.pi, np.pi, n_bins + 1)
    b = np.clip(np.digitize(ph, edges) - 1, 0, n_bins - 1)
    mi = np.zeros(n_ch)
    for c in range(n_ch):
        mean_amp = np.array([amp[:, c, :][b[:, c, :] == k].mean() if np.any(b[:, c, :] == k) else 0.0 for k in range(n_bins)])
        p = mean_amp / (mean_amp.sum() + 1e-30)
        p = np.where(p > 0, p, 1e-30)
        mi[c] = (np.log(n_bins) + np.sum(p * np.log(p))) / np.log(n_bins)
    return mi
