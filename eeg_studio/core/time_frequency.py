"""EEG Studio - Morlet time-frequency analysis of event-related epochs: ERSP (dB re baseline) and inter-trial phase coherence (Update 9)."""
from __future__ import annotations

import numpy as np


def morlet_tfr(epochs, fs, freqs, n_cycles=None):
    """Complex Morlet wavelet transform (FFT convolution). epochs (n, c, L) -> (n, c, n_freqs, L) complex."""
    E = np.asarray(epochs, float)
    L = E.shape[-1]
    freqs = np.asarray(freqs, float)
    if n_cycles is None:
        n_cycles = np.clip(freqs / 2.0, 3.0, 7.0)
    n_cycles = np.broadcast_to(np.asarray(n_cycles, float), freqs.shape)
    nfft = 1 << int(np.ceil(np.log2(L * 2)))
    X = np.fft.fft(E, nfft, axis=-1)
    out = np.empty(E.shape[:2] + (len(freqs), L), complex)
    for k, (f, nc) in enumerate(zip(freqs, n_cycles)):
        sd = nc / (2 * np.pi * f)
        t = np.arange(-int(4 * sd * fs), int(4 * sd * fs) + 1) / fs
        w = np.exp(2j * np.pi * f * t) * np.exp(-t ** 2 / (2 * sd ** 2))
        w /= np.sqrt(np.sum(np.abs(w) ** 2))                         # unit energy
        W = np.fft.fft(w, nfft)
        conv = np.fft.ifft(X * W, axis=-1)
        s = len(t) // 2
        out[:, :, k, :] = conv[..., s:s + L]
    return out


def ersp_itpc(epochs, fs, times, freqs=None, baseline=(-0.5, -0.1), n_cycles=None):
    """Event-related spectral perturbation (dB re baseline) and inter-trial phase coherence.
    epochs (n, c, L); returns dict(ersp (c, F, L), itpc (c, F, L), freqs, times)."""
    freqs = np.arange(4.0, 41.0, 2.0) if freqs is None else np.asarray(freqs, float)
    Z = morlet_tfr(epochs, fs, freqs, n_cycles)
    P = np.abs(Z) ** 2
    m = (times >= baseline[0]) & (times < baseline[1])
    if not m.any():
        raise ValueError("baseline window contains no samples")
    Pm = P.mean(0)
    base = Pm[..., m].mean(-1, keepdims=True)
    ersp = 10.0 * np.log10(Pm / (base + 1e-30) + 1e-30)
    itpc = np.abs(np.mean(Z / (np.abs(Z) + 1e-30), axis=0))
    return {"ersp": ersp, "itpc": itpc, "freqs": freqs, "times": np.asarray(times)}
