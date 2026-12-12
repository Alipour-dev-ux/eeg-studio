"""Synthetic signals with known properties (numpy only, seeded)."""
import numpy as np


def white(n, seed=0):
    return np.random.default_rng(seed).standard_normal(n)


def brownian(n, seed=0):
    return np.cumsum(white(n, seed))


def sine(n, fs, f=10.0):
    return np.sin(2 * np.pi * f * np.arange(n) / fs)


def shared_source_epochs(n_ep=100, n_t=500, seed=0):
    """Two channels = shared white source + independent white noise, equal power: true coherence = 0.25 at every frequency."""
    rng = np.random.default_rng(seed)
    s = rng.standard_normal((n_ep, n_t))
    return np.stack([s + rng.standard_normal((n_ep, n_t)), s + rng.standard_normal((n_ep, n_t))], axis=1)


def zero_lag_mixture_epochs(n_ep=100, n_t=500, seed=0):
    """Two independent sources mixed instantaneously (volume conduction): large coherence, but no lagged interaction."""
    rng = np.random.default_rng(seed)
    a = rng.standard_normal((n_ep, n_t))
    b = rng.standard_normal((n_ep, n_t))
    return np.stack([a + 0.8 * b, 0.8 * a + b], axis=1)


def lagged_epochs(n_ep=100, n_t=500, lag=3, seed=0):
    """Channel 2 = channel 1 delayed by `lag` samples plus small noise: a true lagged interaction."""
    rng = np.random.default_rng(seed)
    a = rng.standard_normal((n_ep, n_t + lag))
    x = a[:, lag:]
    y = a[:, :-lag] + 0.3 * rng.standard_normal((n_ep, n_t))
    return np.stack([x, y], axis=1)
