"""
EEG Studio - single-channel measures.

The algorithm bodies below are copied VERBATIM from EEG_pipline_finale_fixed.py
(sections 4-8). Only the imports, the registry and the dispatcher are new.
"""
from __future__ import annotations

import math
import time
from typing import Callable, Dict, Iterable

import numpy as np
from scipy import signal
from scipy.signal import periodogram, welch
from scipy.stats import skew, kurtosis

_LAGMAT = None
_DIST = None


def lagmat(x, maxlag):
    """statsmodels lagmat when available (faithful to the original pipeline), else identical fallback.

    Imported lazily: statsmodels costs ~1 s to import and is only needed by two measures.
    """
    global _LAGMAT
    if _LAGMAT is None:
        try:
            from statsmodels.tsa.tsatools import lagmat as _lm
        except Exception:  # pragma: no cover
            def _lm(x, maxlag):
                x = np.asarray(x, dtype=float).ravel()
                n = len(x)
                out = np.zeros((n, maxlag))
                for j in range(1, maxlag + 1):
                    out[j:, j - 1] = x[:n - j]
                return out
        _LAGMAT = _lm
    return _LAGMAT(x, maxlag)


def dist(a, b=None):
    """sklearn euclidean_distances when available (faithful), else scipy cdist. Lazy import (~0.6 s)."""
    global _DIST
    if _DIST is None:
        try:
            from sklearn.metrics.pairwise import euclidean_distances as _d
        except Exception:  # pragma: no cover
            from scipy.spatial.distance import cdist

            def _d(a, b=None):
                return cdist(a, a if b is None else b)
        _DIST = _d
    return _DIST(a, b)


# ═══════════════════════════════════════════════════════════════════════
# 📐  SECTION 4 — FRACTAL DIMENSION MEASURES
# ═══════════════════════════════════════════════════════════════════════

# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.1 — PETROSIAN FRACTAL DIMENSION
# ───────────────────────────────────────────────────────────────────────
def petrosian_fd(x):
    """Petrosian Fractal Dimension. Measures derivative complexity."""
    x = np.asarray(x, dtype=float).ravel()
    N = len(x)
    if N <= 0:
        return np.nan
    diff_x = np.diff(x)
    nzc = np.sum(np.diff(np.sign(diff_x)) != 0)
    return float(np.log10(N) / (np.log10(N) + np.log10(N / (N + 0.4 * nzc))))


# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.2 — KATZ FRACTAL DIMENSION (CLASSIC)
# ───────────────────────────────────────────────────────────────────────
def katz_fd(x):
    """Katz FD — classic 1D distance version."""
    x = np.asarray(x, dtype=float).ravel()
    dists = np.abs(np.diff(x))
    if len(dists) == 0 or dists.mean() == 0:
        return np.nan
    ll = dists.sum()
    ln = np.log10(ll / dists.mean())
    d = np.max(np.abs(x - x[0]))
    if d == 0 or ll == 0:
        return np.nan
    return float(ln / (ln + np.log10(d / ll)))


# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.3 — KATZ FRACTAL DIMENSION (MATLAB VERSION)
# ───────────────────────────────────────────────────────────────────────
def katz_fd_matlab(serie):
    """Katz FD — MATLAB version (2D Euclidean, from Katz_FD.m)."""
    serie = np.asarray(serie, dtype=float).ravel()
    N = len(serie)
    if N < 2:
        return np.nan
    n = N - 1
    L = float(np.sum(np.sqrt(1.0 + np.diff(serie) ** 2)))
    j = np.arange(1, N, dtype=float)
    d = float(np.max(np.sqrt(j ** 2 + (serie[0] - serie[1:]) ** 2)))
    if d == 0 or L == 0:
        return np.nan
    return float(np.log10(n) / (np.log10(n) + np.log10(d / L)))


# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.4 — HIGUCHI FRACTAL DIMENSION (V1 — DEFAULT)
# ───────────────────────────────────────────────────────────────────────
def higuchi_fd(x, kmax=10):
    """Higuchi FD — V1 (matches fractal.py)."""
    x = np.asarray(x, dtype=np.float64).ravel()
    n_times = x.size
    kmax = int(kmax)
    if n_times < 2:
        return np.nan
    x_reg = np.empty(kmax)
    y_reg = np.empty(kmax)
    for k in range(1, kmax + 1):
        lm = np.empty(k)
        for m in range(k):
            ll = 0
            n_max = int(np.floor((n_times - m - 1) / k))
            if n_max < 1:
                lm[m] = np.nan
                continue
            # Include the last valid increment (j=n_max); excluding it biases L(k) downward.
            for j in range(1, n_max + 1):
                ll += abs(x[m + j * k] - x[m + (j - 1) * k])
            ll /= k
            ll *= (n_times - 1) / (k * n_max)
            lm[m] = ll
        m_lm = np.nanmean(lm)
        x_reg[k - 1] = np.log(1.0 / k)
        y_reg[k - 1] = np.log(m_lm) if m_lm > 0 else np.nan
    valid = np.isfinite(x_reg) & np.isfinite(y_reg)
    if np.sum(valid) < 2:
        return np.nan
    return float(np.polyfit(x_reg[valid], y_reg[valid], 1)[0])


# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.5 — HIGUCHI FRACTAL DIMENSION (V2 — MATLAB-style)
# ───────────────────────────────────────────────────────────────────────
def higuchi_fd_v2(data, kmax=8):
    """Higuchi FD — V2 (MATLAB-style)."""
    data = np.asarray(data, dtype=float).ravel()
    N = len(data)
    if N < 2 or kmax < 1:
        return np.nan
    L = np.zeros(kmax)
    x = np.zeros(kmax)
    y = np.zeros(kmax)
    for k in range(1, kmax + 1):
        for m in range(1, k + 1):
            den = np.round((N - m) / k) * k
            if den == 0:
                continue
            seg = data[(m - 1)::k]
            X = np.sum(np.abs(np.diff(seg)))
            L[m - 1] = X * ((N - 1) / den) / k
        y[k - 1] = np.log(np.sum(L) / k)
        x[k - 1] = np.log(1.0 / k)
    return float(np.polyfit(x, y, 1)[0])


# ───────────────────────────────────────────────────────────────────────
#  📐  MEASURE 4.6 — CORRELATION DIMENSION (auto Tao + m)
# ───────────────────────────────────────────────────────────────────────
def _phase_space(data, m, Tao):
    ld = len(data)
    x = np.zeros([m, (ld - (m - 1) * Tao)])
    for j in range(m):
        l1 = Tao * j
        x[j, :] = data[l1:l1 + x.shape[1]]
    return x


def _compute_tao(data):
    corr = np.correlate(data, data, mode="full")
    corr = corr[len(corr) // 2:]
    j = 0
    while j < len(corr) and corr[j] > 0:
        j += 1
    return max(j, 1)


def _compute_fnn(data, maxm=10):
    RT, AT = 15.0, 2
    sigmay = np.std(data, ddof=1)
    nyr = len(data)
    try:
        EM = lagmat(data, maxlag=maxm - 1)
        EEM = np.asarray([EM[j, :] for j in range(maxm - 1, EM.shape[0])])
    except Exception:
        return maxm
    if EEM.shape[0] < 5:
        return maxm
    embedm = maxm
    for k in range(AT, EEM.shape[1] + 1):
        fnn1, fnn2 = [], []
        D = dist(EEM[:, range(k)])
        for i in range(1, EEM.shape[0] - maxm - k):
            d = D[i, :]
            dnz = d[np.where(d > 0)]
            if len(dnz) == 0:
                continue
            Rm = np.min(dnz)
            l = np.where(d == Rm)[0]
            if len(l) == 0:
                continue
            l = l[-1]
            if l + maxm + k - 1 < nyr:
                fnn1.append(np.abs(data[i + maxm + k - 1] -
                                   data[l + maxm + k - 1]) / Rm)
                fnn2.append(np.abs(data[i + maxm + k - 1] -
                                   data[l + maxm + k - 1]) / sigmay)
        if len(fnn1) == 0:
            continue
        if (len(np.where(np.asarray(fnn1) > RT)[0]) / len(fnn1) < 0.1 and
                len(np.where(np.asarray(fnn2) > AT)[0]) / len(fnn2) < 0.1):
            embedm = k
            break
    return embedm


def correlation_dimension(data, Tao=None, m=None):
    """Correlation Dimension. Auto-computes Tao (autocorrelation) and m (FNN)."""
    data = np.asarray(data, dtype=float).ravel()
    if Tao is None:
        Tao = _compute_tao(data)
    if m is None:
        m = _compute_fnn(data, maxm=10)
    if Tao < 1 or m < 1 or len(data) < (m - 1) * Tao + 2:
        return np.nan
    x = _phase_space(data, m, Tao)
    if x.shape[1] < 2:
        return np.nan
    ED2 = dist(x.T)
    ED = ED2[np.triu_indices_from(ED2, k=1)]
    if len(ED) == 0:
        return np.nan
    pos = ED[ED > 0]
    if len(pos) == 0:
        return np.nan
    max_eps = np.max(ED)
    min_eps = np.min(pos)
    if max_eps <= 0 or min_eps <= 0:
        return np.nan
    max_eps = np.exp(math.floor(np.log(max_eps)))
    if max_eps <= min_eps:
        return np.nan
    n_eps = max(int(math.floor(np.log(max_eps / min_eps))) + 1, 2)
    eps_vec = max_eps * np.exp(-1.0 * np.arange(n_eps) - -1.0)
    Npairs = x.shape[1] * (x.shape[1] - 1)
    if Npairs <= 0:
        return np.nan
    C_eps = np.zeros(n_eps)
    for i in range(n_eps):
        C_eps[i] = np.sum((ED < eps_vec[i]) & (ED > 0)) / Npairs
    k1, k2 = 1, n_eps - 1
    if k2 <= k1:
        return np.nan
    xp = np.log(eps_vec)[k1:k2]
    yp = np.log(C_eps)[k1:k2]
    valid = np.isfinite(xp) & np.isfinite(yp)
    if np.sum(valid) < 2:
        return np.nan
    return float(np.polyfit(xp[valid], yp[valid], 1)[0])


# ═══════════════════════════════════════════════════════════════════════
# 📉  SECTION 5 — NONLINEAR / CHAOS MEASURES
# ═══════════════════════════════════════════════════════════════════════

# ───────────────────────────────────────────────────────────────────────
#  📉  MEASURE 5.1 — DFA (ORIGINAL — matches fractal.py)
# ───────────────────────────────────────────────────────────────────────
def _log_n(min_n, max_n, factor):
    maxi = int(np.log(max_n / min_n) / np.log(factor)) + 1
    return np.round(min_n * (factor ** np.arange(maxi))).astype(int)


def detrended_fluctuation_original(x):
    """DFA — Option 1 (original, log_n spacing)."""
    x = np.asarray(x, dtype=np.float64).ravel()
    N = len(x)
    if N < 10:
        return np.nan
    nvals = np.unique(_log_n(4, 0.1 * N, 1.2).astype(int))
    nvals = nvals[(nvals >= 4) & (nvals <= N)]
    if len(nvals) < 2:
        return np.nan
    walk = np.cumsum(x - x.mean())
    fluct = np.zeros(len(nvals))
    for i_n, n in enumerate(nvals):
        nw = N // n
        if nw < 1:
            continue
        d = walk[:nw * n].reshape(nw, n)
        # Exact batched least-squares linear detrend (same per-window fit as
        # np.polyfit, but avoids one Python/polyfit call per segment).
        t = np.arange(n, dtype=float)
        tc = t - t.mean()
        dc = d - d.mean(axis=1, keepdims=True)
        slopes = (dc @ tc) / np.dot(tc, tc)
        residual = dc - slopes[:, None] * tc[None, :]
        fluct[i_n] = np.sqrt(np.mean(np.sum(residual ** 2, axis=1) / n))
    nz = np.nonzero(fluct)[0]
    if len(nz) < 2:
        return np.nan
    return float(np.polyfit(np.log(nvals[nz]), np.log(fluct[nz]), 1)[0])


# ───────────────────────────────────────────────────────────────────────
#  📉  MEASURE 5.2 — DFA (ALTERNATIVE — logspace)
# ───────────────────────────────────────────────────────────────────────
def detrended_fluctuation_alternative(x, n_scales=20):
    """DFA — Option 2 (logspace)."""
    x = np.asarray(x, dtype=np.float64).ravel()
    N = len(x)
    if N < 10:
        return np.nan
    nvals = np.unique(np.round(
        np.logspace(np.log10(4), np.log10(0.1 * N), n_scales)).astype(int))
    nvals = nvals[nvals >= 4]
    if len(nvals) < 2:
        return np.nan
    walk = np.cumsum(x - x.mean())
    fluct = np.zeros(len(nvals))
    for i_n, n in enumerate(nvals):
        nw = N // n
        if nw < 1:
            continue
        d = walk[:nw * n].reshape(nw, n)
        # Batched least-squares linear detrend; numerically equivalent to the
        # loop over np.polyfit while substantially reducing Python overhead.
        t = np.arange(n, dtype=float)
        tc = t - t.mean()
        dc = d - d.mean(axis=1, keepdims=True)
        slopes = (dc @ tc) / np.dot(tc, tc)
        residual = dc - slopes[:, None] * tc[None, :]
        fluct[i_n] = np.sqrt(np.mean(np.sum(residual ** 2, axis=1) / n))
    nz = fluct > 0
    if np.sum(nz) < 2:
        return np.nan
    return float(np.polyfit(np.log(nvals[nz]), np.log(fluct[nz]), 1)[0])


# ───────────────────────────────────────────────────────────────────────
#  📉  MEASURE 5.3 — HURST EXPONENT
# ───────────────────────────────────────────────────────────────────────
def hurst_exponent(data0):
    """Hurst Exponent (dispersional analysis)."""
    data = np.asarray(data0, dtype=float).ravel().copy()
    npoints = len(data)
    if npoints == 0:
        return np.nan
    yvals = np.zeros(npoints)
    xvals = np.zeros(npoints)
    idx, binsize = 0, 1
    while npoints > 4:
        yvals[idx] = binsize * np.std(data)
        xvals[idx] = binsize
        idx += 1
        npoints //= 2
        binsize *= 2
        d2 = np.zeros(npoints)
        for i in range(npoints):
            d2[i] = (data[2 * i] + data[2 * i + 1]) * 0.5
        data = d2
    xvals = xvals[:idx]
    yvals = yvals[:idx]
    valid = (xvals > 0) & (yvals > 0)
    if np.sum(valid) < 2:
        return np.nan
    return float(np.polyfit(np.log(xvals[valid]), np.log(yvals[valid]), 1)[0])


# ───────────────────────────────────────────────────────────────────────
#  📉  MEASURE 5.4 — SHARED ROSENSTEIN LLE IMPLEMENTATION
# ───────────────────────────────────────────────────────────────────────
def _rosenstein_lle(x, fs=1.0, emb_dim=4, delay=None, max_steps=12):
    """Rosenstein largest-Lyapunov estimate; returns inverse seconds."""
    from scipy.spatial import cKDTree
    x = np.asarray(x, dtype=float).ravel()
    n = len(x)
    if n < 200 or fs <= 0 or not np.all(np.isfinite(x)):
        return np.nan
    x = x - np.mean(x)
    sd = np.std(x)
    if sd <= np.finfo(float).eps:
        return np.nan
    x = x / sd
    if delay is None:
        acf = signal.fftconvolve(x, x[::-1], mode='full')[n - 1:]
        if acf[0] <= 0:
            return np.nan
        acf = acf / acf[0]
        below = np.flatnonzero(acf <= 1.0 / np.e)
        delay = int(below[0]) if len(below) and below[0] >= 1 else 1
        delay = min(max(delay, 1), max(1, n // 20))
    emb_dim = max(2, int(emb_dim))
    m = n - (emb_dim - 1) * delay
    if m <= max_steps + 20:
        return np.nan
    index = np.arange(m)[:, None] + np.arange(emb_dim)[None, :] * delay
    embedded = x[index]
    # Theiler exclusion approximately one dominant-cycle period.
    f, p = welch(x, fs=fs, nperseg=min(n, max(128, int(4 * fs))))
    positive = (f > 0) & (f < fs / 2)
    f_dom = float(f[positive][np.argmax(p[positive])]) if np.any(positive) else 0.0
    theiler = int(round(fs / f_dom)) if f_dom > 0 else 1
    theiler = max(1, min(theiler, m // 5))
    max_steps = min(int(max_steps), max(3, m // 10))
    n_valid = m - max_steps
    tree = cKDTree(embedded[:n_valid])
    k_query = min(n_valid, max(16, 2 * theiler + 8))
    dists, neighbors = tree.query(embedded[:n_valid], k=k_query)
    if dists.ndim == 1:
        return np.nan
    rows = np.arange(n_valid)[:, None]
    good = (np.abs(neighbors - rows) > theiler) & (dists > 1e-12)
    has_neighbor = np.any(good, axis=1)
    if np.count_nonzero(has_neighbor) < 20:
        return np.nan
    first = np.argmax(good, axis=1)
    source = np.flatnonzero(has_neighbor)
    target = neighbors[source, first[source]]
    steps, log_div = [], []
    for k in range(max_steps + 1):
        distance = np.linalg.norm(embedded[source + k] - embedded[target + k], axis=1)
        distance = distance[distance > 1e-12]
        if len(distance):
            steps.append(k)
            log_div.append(float(np.mean(np.log(distance))))
    use = np.asarray(steps) >= 1
    if np.count_nonzero(use) < 3:
        return np.nan
    slope_per_sample = np.polyfit(np.asarray(steps)[use], np.asarray(log_div)[use], 1)[0]
    return float(slope_per_sample * fs)


def largest_lyapunov_exponent(x, m=5, tau=1, max_iter=100, fs=1.0):
    """Largest Lyapunov exponent with fixed embedding, in s^-1."""
    return _rosenstein_lle(x, fs=fs, emb_dim=m, delay=tau,
                           max_steps=min(int(max_iter), 8))


# ───────────────────────────────────────────────────────────────────────
#  📉  MEASURE 5.5 — LARGEST LYAPUNOV (ROSENSTEIN — lyaprosen.m)
# ───────────────────────────────────────────────────────────────────────
def _autocorr(x, max_lag):
    n = len(x)
    x = x - np.mean(x)
    r = np.correlate(x, x, mode='full')[n - 1:]
    return (r / r[0])[:max_lag + 1] if r[0] != 0 else np.zeros(max_lag + 1)


def _mean_freq(x, fs):
    try:
        f, p = welch(x, fs=fs)
        return float(np.sum(f * p) / np.sum(p)) if np.sum(p) > 0 else 1.0
    except Exception:
        return 1.0


def _fnn_mohammadi(y, maxm=10):
    from scipy.spatial import KDTree
    y = np.asarray(y, dtype=float).ravel()
    nyr = len(y)
    acf = _autocorr(y, nyr // 4 + 1)
    ia = np.where(acf <= np.exp(-1))[0]
    tau0 = int(ia[0]) if len(ia) > 0 else 1
    if tau0 == 0:
        tau0 = 1
    RT, m = 10, maxm + 1
    fnn0 = np.zeros(m - 1)
    div = np.zeros(m - 1)
    for k in range(1, m):
        tau = max(int(round(tau0 / max(k, 1)) - 1), 1)
        n_emb = nyr - k * tau
        if n_emb < 10:
            continue
        EEM = np.zeros((n_emb, k + 1))
        for i in range(k + 1):
            EEM[:, i] = y[i * tau:i * tau + n_emb]
        tree = KDTree(EEM[:, :k])
        DD, idx = tree.query(EEM[:, :k], k=2)
        if DD.ndim == 1:
            continue
        Rm = DD[:, 1]
        Rmp1 = np.sqrt(np.sum((EEM[idx[:, 0], :k + 1] -
                               EEM[idx[:, 1], :k + 1]) ** 2, axis=1))
        val = Rm > 0
        if np.sum(val) == 0:
            continue
        fnn0[k - 1] = np.sum(((Rmp1[val] - Rm[val]) / Rm[val]) > RT)
        div[k - 1] = n_emb - m * tau
    val = div > 0
    fnn = np.zeros(m - 1)
    if np.sum(val) > 0:
        fnn[val] = fnn0[val] / div[val]
    cands = np.where(fnn < 0.001)[0]
    return (int(cands[0]) + 1 if len(cands) > 0 else maxm), fnn


def lyaprosen(y, dt=1):
    """Rosenstein largest Lyapunov estimate; dt is seconds per sample."""
    if dt <= 0:
        return np.nan
    y = np.asarray(y, dtype=float).ravel()
    if len(y) < 200:
        return np.nan
    # Retain the original automatic FNN embedding choice, while correcting the
    # neighbour pairing and passing the actual sample interval from the caller.
    try:
        emb_dim, _ = _fnn_mohammadi(y, 10)
    except Exception:
        emb_dim = 4
    return _rosenstein_lle(y, fs=1.0 / float(dt), emb_dim=emb_dim,
                           delay=None, max_steps=8)


# ═══════════════════════════════════════════════════════════════════════
# 🎲  SECTION 6 — ENTROPY / COMPLEXITY MEASURES
# ═══════════════════════════════════════════════════════════════════════

# ───────────────────────────────────────────────────────────────────────
#  🎲  MEASURE 6.1 — SPECTRAL ENTROPY
# ───────────────────────────────────────────────────────────────────────
def spectral_entropy(x, fs, normalize=True):
    """Spectral Entropy."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 2:
        return np.nan
    x = x - np.mean(x)
    _, power = periodogram(x, fs=fs)
    power = power[power > 0]
    if len(power) == 0:
        return np.nan
    p = power / np.sum(power)
    e = -np.sum(p * np.log2(p))
    if normalize and len(p) > 1:
        e /= np.log2(len(p))
    return float(e)


# ───────────────────────────────────────────────────────────────────────
#  🎲  MEASURE 6.2 — LEMPEL-ZIV COMPLEXITY
# ───────────────────────────────────────────────────────────────────────
def lempel_ziv_complexity(x, threshold=None):
    """Lempel-Ziv Complexity (binary)."""
    x = np.asarray(x, dtype=float).ravel()
    if threshold is None:
        threshold = np.median(x)
    b = (x > threshold).astype(int)
    n = len(b)
    if n == 0:
        return 0.0
    i, k, l, c, k_max = 0, 1, 1, 1, 1
    while True:
        if i + k > n - 1:
            c += 1
            break
        if b[i + k - 1] == b[l + k - 1]:
            k += 1
            if l + k > n - 1:
                c += 1
                break
        else:
            if k > k_max:
                k_max = k
            i += 1
            if i == l:
                c += 1
                l += k_max
                if l + 1 > n - 1:
                    break
                i, k, k_max = 0, 1, 1
            else:
                k = 1
    return float(c * np.log2(n) / n if n > 1 else c)


# ═══════════════════════════════════════════════════════════════════════
# ⏱️  SECTION 7 — TIME-DOMAIN MEASURES
# ═══════════════════════════════════════════════════════════════════════

# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.1 — STATISTICAL FEATURES
# ───────────────────────────────────────────────────────────────────────
def statistical_features(x):
    """Mean, Variance, RMS, Peak-to-peak, Skewness, Kurtosis."""
    x = np.asarray(x, dtype=float).ravel()
    x = x[np.isfinite(x)]
    keys = ['Mean', 'Variance', 'RMS', 'Peak_to_peak', 'Skewness', 'Kurtosis']
    if len(x) < 3:
        return {k: np.nan for k in keys}
    return {
        'Mean': float(np.mean(x)),
        'Variance': float(np.var(x)),
        'RMS': float(np.sqrt(np.mean(x ** 2))),
        'Peak_to_peak': float(np.ptp(x)),
        'Skewness': float(skew(x)),
        'Kurtosis': float(kurtosis(x)),
    }


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.2 — HJORTH PARAMETERS
# ───────────────────────────────────────────────────────────────────────
def hjorth_parameters(x, fs=None):
    """Hjorth Activity, Mobility, Complexity.

    When fs is provided, finite differences are scaled to derivatives per
    second, so mobility is comparable between recordings with different
    sampling rates. Its unit is then rad/s (angular frequency: a 10 Hz sine
    gives 2*pi*10 = 62.8; divide by 2*pi for Hz). Without fs it is per sample.
    Activity and complexity are not affected.
    """
    x = np.asarray(x, dtype=float).ravel()
    keys = ['Hjorth_Activity', 'Hjorth_Mobility', 'Hjorth_Complexity']
    if len(x) < 3:
        return {k: np.nan for k in keys}
    a = np.var(x)
    dx = np.diff(x)
    if fs is not None and fs > 0:
        dx = dx * fs
        ddx = np.diff(dx) * fs
    else:
        ddx = np.diff(dx)
    vx, vdx, vddx = np.var(x), np.var(dx), np.var(ddx)
    mob = np.sqrt(vdx / vx) if vx > 0 else np.nan
    mob_dx = np.sqrt(vddx / vdx) if vdx > 0 else np.nan
    comp = mob_dx / mob if (mob and mob > 0) else np.nan
    return {
        'Hjorth_Activity': float(a),
        'Hjorth_Mobility': float(mob) if np.isfinite(mob) else np.nan,
        'Hjorth_Complexity': float(comp) if np.isfinite(comp) else np.nan,
    }


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.3 — ZERO CROSSING RATE
# ───────────────────────────────────────────────────────────────────────
def zero_crossing_rate(x):
    """Zero Crossing Rate."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 2:
        return np.nan
    return float(np.sum(np.abs(np.diff(np.sign(x))) > 0) / len(x))


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.4 — MORPHOLOGICAL LENGTH
# ───────────────────────────────────────────────────────────────────────
def morphological_length(x):
    """Morphological Length (sum of abs diffs)."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 2:
        return np.nan
    return float(np.sum(np.abs(np.diff(x))))


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.5 — LINE LENGTH
# ───────────────────────────────────────────────────────────────────────
def line_length(x, normalize=False, sfreq=None):
    """Line Length (with optional normalization)."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 2:
        return np.nan
    ll = np.sum(np.abs(np.diff(x)))
    if normalize and sfreq is not None:
        ll = ll / len(x) * sfreq
    return float(ll)


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.6 — SIGNAL ENERGY
# ───────────────────────────────────────────────────────────────────────
def signal_energy(x):
    """Signal Energy (sum of squares)."""
    x = np.asarray(x, dtype=float).ravel()
    return float(np.sum(x ** 2))


# ───────────────────────────────────────────────────────────────────────
#  ⏱️  MEASURE 7.7 — TKEo (TEAGER-KAISER ENERGY OPERATOR)
# ───────────────────────────────────────────────────────────────────────
def tkeo(x):
    """Teager-Kaiser Energy Operator."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 3:
        return {'TKEo_Mean': np.nan, 'TKEo_Max': np.nan}
    out = np.zeros_like(x)
    out[1:-1] = x[1:-1] ** 2 - x[:-2] * x[2:]
    out[0] = out[1]
    out[-1] = out[-2]
    return {'TKEo_Mean': float(np.mean(out)), 'TKEo_Max': float(np.max(out))}


# ═══════════════════════════════════════════════════════════════════════
# 🌊  SECTION 8 — FREQUENCY-DOMAIN MEASURES
# ═══════════════════════════════════════════════════════════════════════

# ───────────────────────────────────────────────────────────────────────
#  🌊  MEASURE 8.1 — BAND POWERS + RATIOS
# ───────────────────────────────────────────────────────────────────────
def _trapezoid_compat(y, x):
    """Support both NumPy 1.x and 2.x without changing the integration rule."""
    if hasattr(np, 'trapezoid'):
        return np.trapezoid(y, x)
    return np.trapz(y, x)


def frequency_domain_features(x, fs, bands=None, relative_power=True):
    """Absolute/relative band powers + ratios (Theta/Beta, etc.)."""
    x = np.asarray(x, dtype=float).ravel()
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return {}
    xd = signal.detrend(x)
    if bands is None:
        bands = {'Delta': (0.5, 4), 'Theta': (4, 8), 'Alpha': (8, 13),
                 'Beta': (13, 30), 'Gamma': (30, 45)}
    freqs, psd = welch(xd, fs=fs, window='hann',
                       nperseg=min(4 * int(fs), len(xd)), scaling='density')
    m = freqs <= 45
    freqs, psd = freqs[m], psd[m]
    total = _trapezoid_compat(psd, freqs)
    feats = {}
    bps = {}
    for name, (lo, hi) in bands.items():
        mm = (freqs >= lo) & (freqs < hi)
        bp = _trapezoid_compat(psd[mm], freqs[mm]) if np.sum(mm) >= 2 else np.nan
        bps[name] = bp
        feats[f'Abs_{name}'] = bp
        if relative_power:
            feats[f'Rel_{name}'] = bp / total if total > 0 else np.nan
    th = bps.get('Theta', np.nan)
    al = bps.get('Alpha', np.nan)
    be = bps.get('Beta', np.nan)
    feats['Theta_Beta_Ratio'] = (th / be) if (be and be > 0) else np.nan
    feats['Alpha_Theta_Ratio'] = (al / th) if (th and th > 0) else np.nan
    feats['Beta_Alpha_Ratio'] = (be / al) if (al and al > 0) else np.nan
    return feats


# ───────────────────────────────────────────────────────────────────────
#  🌊  MEASURE 8.2 — INDIVIDUAL ALPHA FREQUENCY (IAF)
# ───────────────────────────────────────────────────────────────────────
def individual_alpha_frequency(x, fs, fmin=7.0, fmax=14.0):
    """IAF Peak + Center of Gravity."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 256:
        return {'IAF_Peak': np.nan, 'IAF_CoG': np.nan}
    f, p = welch(x, fs=fs, nperseg=min(256, len(x)))
    m = (f >= fmin) & (f <= fmax)
    af, ap = f[m], p[m]
    if len(ap) < 2:
        return {'IAF_Peak': np.nan, 'IAF_CoG': np.nan}
    peak = af[np.argmax(ap)]
    cog = np.sum(af * ap) / np.sum(ap) if np.sum(ap) > 0 else np.nan
    return {'IAF_Peak': float(peak), 'IAF_CoG': float(cog)}


# ───────────────────────────────────────────────────────────────────────
#  🌊  MEASURE 8.3 — SPECTRAL EDGE FREQUENCY (SEF)
# ───────────────────────────────────────────────────────────────────────
def spectral_edge_frequency(x, fs, percentages=(0.90, 0.95)):
    """SEF90 + SEF95."""
    x = np.asarray(x, dtype=float).ravel()
    if len(x) < 256:
        return {f'SEF{int(p*100)}': np.nan for p in percentages}
    f, p = welch(x, fs=fs, nperseg=min(256, len(x)))
    if np.sum(p) <= 0:
        return {f'SEF{int(p*100)}': np.nan for p in percentages}
    cs = np.cumsum(p) / np.sum(p)
    out = {}
    for pc in percentages:
        idx = np.where(cs >= pc)[0]
        out[f'SEF{int(pc*100)}'] = float(f[idx[0]]) if len(idx) else np.nan
    return out


# ───────────────────────────────────────────────────────────────────────
#  🌊  MEASURE 8.4 — APERIODIC (1/f) COMPONENT  (added in EEG Studio 1.1)
# ───────────────────────────────────────────────────────────────────────
def aperiodic_fit(x, fs, fmin=2.0, fmax=40.0, exclude_alpha=None):
    """Robust 1/f fit of the Welch spectrum: log10 P = offset - exponent * log10 f.

    Not the FOOOF algorithm: a straight-line fit in log-log space, refitted twice on the points that lie
    at or below the median residual so that oscillatory peaks (alpha, beta) do not tilt the slope.
    Returns exponent (positive = steeper), offset and the R^2 of the final fit.
    """
    x = np.asarray(x, dtype=float).ravel()
    nan = {'Aperiodic_Exponent': np.nan, 'Aperiodic_Offset': np.nan, 'Aperiodic_R2': np.nan}
    nper = int(min(len(x), max(256, 2 * fs)))
    if len(x) < 256 or nper < 64:
        return nan
    f, p = welch(x, fs=fs, nperseg=nper)
    m = (f >= fmin) & (f <= min(fmax, fs / 2 - 1)) & (p > 0)
    if m.sum() < 8:
        return nan
    lf, lp = np.log10(f[m]), np.log10(p[m])
    keep = np.ones(len(lf), bool)
    for _ in range(3):
        if keep.sum() < 6:
            return nan
        b, a = np.polyfit(lf[keep], lp[keep], 1)
        res = lp - (a + b * lf)
        keep = res <= np.median(res[keep])
    pred = a + b * lf[keep]
    ss_res = float(np.sum((lp[keep] - pred) ** 2))
    ss_tot = float(np.sum((lp[keep] - lp[keep].mean()) ** 2))
    return {'Aperiodic_Exponent': float(-b), 'Aperiodic_Offset': float(a),
            'Aperiodic_R2': float(1 - ss_res / ss_tot) if ss_tot > 0 else np.nan}


# ═══════════════════════════════════════════════════════════════════════
# 🧩  REGISTRY + DISPATCHER  (new in EEG Studio)
# ═══════════════════════════════════════════════════════════════════════

from . import measures_extra as _mx  # noqa: E402
from . import measures_dynamics as _mdy, measures_entropy as _men, measures_spectral as _msp  # noqa: E402
from .measure_specs import (DEFAULT_SINGLE_CHANNEL, SINGLE_CHANNEL_BY_KEY, SINGLE_CHANNEL_SPECS,  # noqa: F401
                            SINGLE_GROUPS, MeasureSpec)  # re-exported for convenience


def _alpha_log(s, fs):
    a = frequency_domain_features(s, fs, relative_power=False).get('Abs_Alpha', np.nan)
    return float(np.log(a)) if a and a > 0 else np.nan


def _build_dispatch(fs: float) -> Dict[str, Callable]:
    return {
        'petrosian_fd':              lambda s: {'Petrosian_FD': petrosian_fd(s)},
        # MNE returns EEG in Volts; MATLAB Katz's 2-D coordinate formula mixes
        # sample index with signal units. Fix the expected amplitude scale to µV.
        'katz_fd_matlab':            lambda s: {'Katz_FD': katz_fd_matlab(s * 1e6)},
        'katz_fd':                   lambda s: {'Katz_FD_classic': katz_fd(s)},
        'higuchi_fd':                lambda s: {'Higuchi_FD': higuchi_fd(s, 10)},
        'higuchi_fd_v2':             lambda s: {'Higuchi_FD_v2': higuchi_fd_v2(s, 8)},
        'correlation_dimension':     lambda s: {'Correlation_Dimension': correlation_dimension(s)},
        'dfa_original':              lambda s: {'DFA': detrended_fluctuation_original(s)},
        'dfa_alternative':           lambda s: {'DFA_alt': detrended_fluctuation_alternative(s)},
        'hurst_exponent':            lambda s: {'Hurst_Exponent': hurst_exponent(s)},
        'lyaprosen':                 lambda s: {'Largest_Lyapunov': lyaprosen(s, 1.0 / fs)},
        'lyapunov_simple':           lambda s: {'Largest_Lyapunov_simple': largest_lyapunov_exponent(s, fs=fs)},
        'spectral_entropy':          lambda s: {'Spectral_Entropy': spectral_entropy(s, fs)},
        'lempel_ziv_complexity':     lambda s: {'Lempel_Ziv_Complexity': lempel_ziv_complexity(s)},
        'statistical_features':      statistical_features,
        'hjorth_parameters':         lambda s: hjorth_parameters(s, fs),
        'zero_crossing_rate':        lambda s: {'Zero_Crossing_Rate': zero_crossing_rate(s)},
        'morphological_length':      lambda s: {'Morphological_Length': morphological_length(s)},
        'line_length':               lambda s: {'Line_Length': line_length(s)},
        'signal_energy':             lambda s: {'Signal_Energy': signal_energy(s)},
        'tkeo':                      tkeo,
        'frequency_domain_features': lambda s: frequency_domain_features(s, fs),
        'individual_alpha_frequency': lambda s: individual_alpha_frequency(s, fs),
        'spectral_edge_frequency':   lambda s: spectral_edge_frequency(s, fs),
        'aperiodic_1f':              lambda s: aperiodic_fit(s, fs),
        'log_band_power':            lambda s: _mx.log_band_power(s, fs, frequency_domain_features),
        'alpha_log_power':           lambda s: {'Alpha_Log_Power': _alpha_log(s, fs)},
        'sample_entropy':            lambda s: {'Sample_Entropy': _mx.sample_entropy(s)},
        'permutation_entropy':       lambda s: {'Permutation_Entropy': _mx.permutation_entropy(s)},
        'multiscale_entropy':        lambda s: _mx.multiscale_entropy(s),
        # Update 9 (1.8.0)
        'multitaper_power':          lambda s: _msp.multitaper_band_power(s, fs),
        'specparam':                 lambda s: _msp.specparam_fit(s, fs),
        'iaf_bands':                 lambda s: _msp.iaf_bands(s, fs),
        'spectral_flatness':         lambda s: _msp.spectral_flatness(s, fs),
        'renyi_tsallis':             lambda s: _msp.spectral_renyi_tsallis(s, fs),
        'approximate_entropy':       lambda s: {'Approximate_Entropy': _men.approximate_entropy(s)},
        'fuzzy_entropy':             lambda s: {'Fuzzy_Entropy': _men.fuzzy_entropy(s)},
        'dispersion_entropy':        lambda s: {'Dispersion_Entropy': _men.dispersion_entropy(s)},
        'rqa':                       lambda s: _mdy.rqa(s),
        'mfdfa':                     lambda s: _mdy.mfdfa(s),
        'boxcount_fd':               lambda s: {'BoxCount_FD': _mdy.boxcount_fd(s)},
        'sevcik_fd':                 lambda s: {'Sevcik_FD': _mdy.sevcik_fd(s)},
        'dwt_features':              lambda s: _msp.dwt_features(s, fs),
        'emd_features':              lambda s: _msp.emd_features(s, fs),
    }


def run_single_channel_measures(sig, fs, enabled: Iterable[str], errors: dict | None = None,
                                dispatch: Dict[str, Callable] | None = None,
                                timings: dict | None = None):
    """Run only the enabled single-channel measures (each independent).

    A failing measure never aborts the others. If `errors` is given, it is
    filled with {measure_key: (count, first_message)} so the caller can log one
    summary instead of one warning per epoch x channel.

    If `timings` is given, it accumulates {measure_key: [seconds, calls]} (1.15.0); this only
    measures the wall time of each call and never changes a result.
    """
    feats = {}
    dispatch = dispatch or _build_dispatch(fs)
    for name in enabled:
        fn = dispatch.get(name)
        if fn is None:
            if errors is not None:
                c, _ = errors.get(name, (0, "unknown measure"))
                errors[name] = (c + 1, "unknown measure")
            continue
        t0 = time.perf_counter() if timings is not None else 0.0
        try:
            r = fn(sig)
            feats.update(r if isinstance(r, dict) else {name: r})
        except Exception as e:  # noqa: BLE001 - measures must be independent
            if errors is not None:
                c, first = errors.get(name, (0, f"{type(e).__name__}: {e}"))
                errors[name] = (c + 1, first)
        if timings is not None:
            acc = timings.setdefault(name, [0.0, 0])
            acc[0] += time.perf_counter() - t0
            acc[1] += 1
    return feats
