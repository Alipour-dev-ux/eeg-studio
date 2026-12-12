"""EEG Studio - Nonlinear dynamics (Update 9): recurrence quantification (RQA), multifractal DFA, box-counting and Sevcik fractal dimension.

Every function takes one channel (1-D array, volts for EEG) and returns a float or a dict of floats; NaN means "could not be computed"."""
from __future__ import annotations

import numpy as np

from .measures_common import clean


# =============================================================== X2 RQA
def _first_acf_below(x, thr=1.0 / np.e, max_lag=50):
    xc = x - x.mean()
    d = np.sum(xc * xc)
    for lag in range(1, min(max_lag, len(x) // 4)):
        if np.sum(xc[:-lag] * xc[lag:]) / d < thr:
            return lag
    return max(1, min(max_lag, len(x) // 4))


def _runs(binary_1d):
    """lengths of the runs of True in a 1-D boolean array"""
    b = np.concatenate([[0], binary_1d.astype(np.int8), [0]])
    d = np.diff(b)
    s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    return e - s


def rqa(x, m=3, tau=None, rr=0.10, lmin=2, max_len=600):
    """Recurrence quantification with the threshold chosen so that the recurrence rate is fixed (10 %), which makes the other indices comparable between
    recordings. DET = share of recurrence points on diagonal lines (>= lmin), L = mean diagonal line length, ENTR = Shannon entropy of the diagonal line
    lengths, LAM = share on vertical lines. Higher DET / L = more deterministic dynamics."""
    names = ("RQA_DET", "RQA_L", "RQA_ENTR", "RQA_LAM")
    x = clean(x, 60)
    if x is None or np.std(x) == 0:
        return {k: np.nan for k in names}
    x = x[:max_len]
    x = (x - x.mean()) / x.std()
    tau = int(tau or _first_acf_below(x))
    n = len(x) - (m - 1) * tau
    if n < 30:
        return {k: np.nan for k in names}
    T = np.stack([x[i * tau:i * tau + n] for i in range(m)], 1)
    D = np.sqrt(((T[:, None, :] - T[None, :, :]) ** 2).sum(-1))
    iu = np.triu_indices(n, 1)
    eps = np.quantile(D[iu], rr)
    R = D <= eps
    np.fill_diagonal(R, False)
    total = R.sum()
    if total == 0:
        return {k: np.nan for k in names}
    lens = np.concatenate([_runs(np.diagonal(R, k)) for k in range(1, n - 1)] or [np.array([], int)])
    lens = lens[lens >= lmin]
    det = 2.0 * lens.sum() / total
    L = lens.mean() if len(lens) else np.nan
    if len(lens):
        _, c = np.unique(lens, return_counts=True)
        p = c / c.sum()
        ent = float(-np.sum(p * np.log(p)))
    else:
        ent = np.nan
    vl = np.concatenate([_runs(R[:, j]) for j in range(n)])
    vl = vl[vl >= lmin]
    lam = vl.sum() / total
    return {"RQA_DET": float(min(det, 1.0)), "RQA_L": float(L), "RQA_ENTR": ent, "RQA_LAM": float(min(lam, 1.0))}


# =============================================================== X3 multifractal + FD
def mfdfa(x, q=(-3, -2, -1, 1, 2, 3), n_scales=14, min_scale=16, order=1):
    """Multifractal DFA (Kantelhardt 2002). h(q) = slope of log F_q(s) vs log s. Returns h(2) (= ordinary DFA exponent), the width h(q_min) - h(q_max)
    of the generalised Hurst spectrum (0 for a monofractal) and h(q_min), h(q_max)."""
    names = ("MFDFA_h2", "MFDFA_width", "MFDFA_hmin", "MFDFA_hmax")
    x = clean(x, 256)
    if x is None or np.std(x) == 0:
        return {k: np.nan for k in names}
    y = np.cumsum(x - x.mean())
    n = len(y)
    scales = np.unique(np.floor(np.logspace(np.log10(min_scale), np.log10(n // 4), n_scales)).astype(int))
    if len(scales) < 5:
        return {k: np.nan for k in names}
    q = np.asarray(q, float)
    logF = np.full((len(q), len(scales)), np.nan)
    for si, s in enumerate(scales):
        ns = n // s
        seg = np.concatenate([y[:ns * s].reshape(ns, s), y[n - ns * s:].reshape(ns, s)])
        t = np.arange(s)
        V = np.vander(t, order + 1)
        coef = np.linalg.lstsq(V, seg.T, rcond=None)[0]
        f2 = np.mean((seg.T - V @ coef) ** 2, axis=0)
        f2 = f2[f2 > 0]
        if len(f2) == 0:
            continue
        for qi, qq in enumerate(q):
            logF[qi, si] = np.log(np.mean(f2 ** (qq / 2.0))) / qq if qq != 0 else 0.5 * np.mean(np.log(f2))
    ls = np.log(scales)
    h = np.array([np.polyfit(ls[np.isfinite(logF[i])], logF[i][np.isfinite(logF[i])], 1)[0] if np.isfinite(logF[i]).sum() >= 5 else np.nan for i in range(len(q))])
    h2 = h[list(q).index(2)] if 2 in q else np.nan
    return {"MFDFA_h2": float(h2), "MFDFA_width": float(h[0] - h[-1]), "MFDFA_hmin": float(h[0]), "MFDFA_hmax": float(h[-1])}


def boxcount_fd(x, max_len=2000):
    """Box-counting dimension of the waveform drawn in the unit square (time and amplitude scaled to 0-1). A smooth curve gives about 1, a noisy one tends to 2."""
    x = clean(x, 64)
    if x is None or np.ptp(x) == 0:
        return np.nan
    x = x[:max_len]
    n = len(x)
    t = np.linspace(0, 1, n)
    y = (x - x.min()) / np.ptp(x)
    tt = np.linspace(0, 1, 8 * n)                      # interpolate so steep segments are filled
    yy = np.interp(tt, t, y)
    sizes = np.array([8, 16, 32, 64, 128])
    counts = []
    for s in sizes:
        bx = np.minimum((tt * s).astype(int), s - 1)
        by = np.minimum((yy * s).astype(int), s - 1)
        counts.append(len(np.unique(bx * s + by)))
    return float(np.polyfit(np.log(sizes), np.log(counts), 1)[0])


def sevcik_fd(x):
    """Sevcik (1998) fractal dimension from the length of the waveform in the unit square: D = 1 + ln(L) / ln(2(N-1))."""
    x = clean(x, 16)
    if x is None or np.ptp(x) == 0:
        return np.nan
    n = len(x)
    y = (x - x.min()) / np.ptp(x)
    L = np.sum(np.sqrt(np.diff(y) ** 2 + (1.0 / (n - 1)) ** 2))
    return float(1.0 + np.log(L) / np.log(2.0 * (n - 1)))
