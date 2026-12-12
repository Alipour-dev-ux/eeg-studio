"""EEG Studio - Update 9 (1.8.0) connectivity measures (all opt-in, numpy / scipy only).

Directed (matrix[i, j] = influence of channel i ON channel j):
  pdc_dtf_matrices        partial directed coherence and directed transfer function (MVAR model, Baccala / Kaminski)
  symbolic_te_matrix      symbolic transfer entropy (Staniek and Lehnertz 2008), nats
Undirected:
  mutual_information_matrix   rank-binned mutual information of band-filtered signals (Miller-Madow corrected)
  sync_likelihood_matrix      synchronization likelihood (Stam and van Dijk 2002; simplified, fixed reference rate)
Global:
  s_estimator             S-estimator of multichannel synchronisation (Carmeli et al. 2005), 0 = independent, 1 = identical
Per channel:
  pac_mvl, pac_plv        phase-amplitude coupling: normalised mean vector length (Ozkurt) and envelope-phase PLV
`compute_more` runs a chosen subset and returns (summary values, matrices) for the pipeline runner.
All functions take epochs (n_epochs, n_channels, n_times).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

MAX_EPOCHS = 20        # the heavier measures use at most this many epochs (evenly spread)


def _pick(data, k=MAX_EPOCHS):
    data = np.asarray(data, float)
    if data.shape[0] <= k:
        return data
    return data[np.unique(np.linspace(0, data.shape[0] - 1, k).round().astype(int))]


def _bandpass(data, fs, fmin, fmax, order=4):
    sos = butter(order, [fmin / (fs / 2), min(fmax, fs / 2 * 0.98) / (fs / 2)], btype="band", output="sos")
    return sosfiltfilt(sos, data, axis=-1)


def _sym0(m):
    m = (m + m.T) / 2
    np.fill_diagonal(m, 0.0)
    return m


# ------------------------------------------------------------------ mutual information
def _mi_pair(rx, ry, nb):
    n = len(rx)
    bx = np.minimum((rx * nb // n).astype(int), nb - 1)
    by = np.minimum((ry * nb // n).astype(int), nb - 1)
    J = np.zeros((nb, nb))
    np.add.at(J, (bx, by), 1.0)
    p = J / n
    px, py = p.sum(1), p.sum(0)
    nz = p > 0
    mi = np.sum(p[nz] * np.log(p[nz] / (px[:, None] * py[None, :])[nz]))
    mi -= (nz.sum() - (px > 0).sum() - (py > 0).sum() + 1) / (2.0 * n)      # Miller-Madow bias correction
    return max(mi, 0.0)


def mutual_information_matrix(data, sfreq, fmin, fmax, max_epochs=MAX_EPOCHS):
    """Mutual information (nats) between band-filtered channels; equal-count bins from ranks, averaged over epochs."""
    X = _bandpass(_pick(data, max_epochs), sfreq, fmin, fmax)
    n_ep, n_ch, n_t = X.shape
    nb = int(np.clip(round(np.sqrt(n_t / 5.0)), 4, 16))
    acc = np.zeros((n_ch, n_ch))
    for e in range(n_ep):
        R = np.argsort(np.argsort(X[e], axis=-1), axis=-1)
        for i in range(n_ch):
            for j in range(i + 1, n_ch):
                acc[i, j] += _mi_pair(R[i], R[j], nb)
    return _sym0(acc / n_ep + (acc / n_ep).T)


# ------------------------------------------------------------------ S-estimator
def s_estimator(data, sfreq, fmin, fmax):
    """S = 1 + sum(l ln l) / ln N with l the normalised eigenvalues of the channel correlation matrix. Mean over epochs."""
    X = _bandpass(np.asarray(data, float), sfreq, fmin, fmax)
    n_ch = X.shape[1]
    vals = []
    for e in range(X.shape[0]):
        C = np.corrcoef(X[e])
        if not np.all(np.isfinite(C)):
            continue
        lam = np.clip(np.linalg.eigvalsh(C), 1e-12, None)
        lam = lam / lam.sum()
        vals.append(1.0 + np.sum(lam * np.log(lam)) / np.log(n_ch))
    return float(np.mean(vals)) if vals else np.nan


# ------------------------------------------------------------------ synchronization likelihood
def sync_likelihood_matrix(data, sfreq, fmin, fmax, m=5, p_ref=0.05, max_points=300, max_epochs=8):
    """Simplified synchronization likelihood. For every channel and time point the embedded state vectors closer than a
    channel-specific threshold (fixed fraction p_ref of all pairs) are the 'recurrences'. SL = overlap of the recurrence
    sets of two channels, rescaled so that independence gives 0 and identical signals give 1."""
    X = _bandpass(_pick(data, max_epochs), sfreq, fmin, fmax)
    n_ep, n_ch, n_t = X.shape
    lag = max(1, int(round(sfreq / (4.0 * fmax))))
    span = (m - 1) * lag
    n_emb = n_t - span
    if n_emb < 50:
        raise ValueError("epoch too short for synchronization likelihood")
    step = max(1, n_emb // max_points)
    idx = np.arange(0, n_emb, step)
    N = len(idx)
    w = max(2, lag * (m - 1))                                    # Theiler window: exclude temporally adjacent states
    K = max(2, int(round(p_ref * N)))
    ii = np.arange(N)
    far = np.abs(ii[:, None] - ii[None, :]) > w
    acc = np.zeros((n_ch, n_ch))
    for e in range(n_ep):
        masks = []
        for c in range(n_ch):
            E = np.stack([X[e, c, idx + k * lag] for k in range(m)], axis=1)
            D = np.sqrt(((E[:, None, :] - E[None, :, :]) ** 2).sum(-1))
            D = np.where(far, D, np.inf)
            kth = np.partition(D, K - 1, axis=1)[:, K - 1:K]
            masks.append(D <= kth)                               # exactly ~K recurrences per row
        for i in range(n_ch):
            for j in range(i + 1, n_ch):
                ov = (masks[i] & masks[j]).sum(1)
                kk = masks[i].sum(1).clip(min=1)
                exp = kk * (kk / max(far.sum(1).mean(), 1.0))
                sl = np.mean((ov - exp) / np.maximum(kk - exp, 1e-9))
                acc[i, j] += sl
    A = acc / n_ep
    return _sym0(A + A.T)


# ------------------------------------------------------------------ MVAR -> PDC / DTF
def _mvar_fit(X, order):
    """Least-squares MVAR(order) of X (n_ch, T); returns A (order, n_ch, n_ch) with x_t = sum_k A_k x_{t-k} + e."""
    n_ch, T = X.shape
    Y = X[:, order:].T
    Z = np.concatenate([X[:, order - k:T - k].T for k in range(1, order + 1)], axis=1)
    B, *_ = np.linalg.lstsq(Z, Y, rcond=None)                     # (order*n_ch, n_ch)
    res = Y - Z @ B
    A = np.stack([B[k * n_ch:(k + 1) * n_ch].T for k in range(order)])
    return A, res


def _bic_order(X, max_order):
    n_ch, T = X.shape
    best, best_o = np.inf, 2
    for o in range(1, max_order + 1):
        _, res = _mvar_fit(X, o)
        n = res.shape[0]
        cov = res.T @ res / n
        sign, ld = np.linalg.slogdet(cov + 1e-12 * np.eye(n_ch))
        bic = n * ld + np.log(n) * o * n_ch * n_ch
        if bic < best:
            best, best_o = bic, o
    return best_o


def pdc_dtf_matrices(data, sfreq, fmin, fmax, order=None, max_order=8, max_epochs=MAX_EPOCHS):
    """Band-averaged PDC and DTF. Returns (PDC, DTF, order); element [i, j] = i -> j. Channels are z-scored per epoch.
    order=None picks the model order by BIC on the first epoch (cap max_order)."""
    D = _pick(data, max_epochs)
    n_ep, n_ch, _ = D.shape
    D = D - D.mean(-1, keepdims=True)
    D = D / (D.std(-1, keepdims=True) + 1e-30)
    if order is None:
        order = _bic_order(D[0], max_order)
    freqs = np.linspace(fmin, fmax, 12)
    pdc_acc = np.zeros((n_ch, n_ch))
    dtf_acc = np.zeros((n_ch, n_ch))
    for e in range(n_ep):
        A, _ = _mvar_fit(D[e], order)
        for f in freqs:
            z = np.exp(-2j * np.pi * f / sfreq * np.arange(1, order + 1))
            Af = np.eye(n_ch) - np.tensordot(z, A, axes=(0, 0))          # A(f) = I - sum A_k e^{-i w k}
            col = np.sqrt((np.abs(Af) ** 2).sum(0, keepdims=True))        # |A_.j| norm of column j
            pdc = np.abs(Af) / (col + 1e-30)                              # [i, j]: from j to i
            try:
                H = np.linalg.inv(Af)
            except np.linalg.LinAlgError:
                continue
            row = np.sqrt((np.abs(H) ** 2).sum(1, keepdims=True))
            dtf = np.abs(H) / (row + 1e-30)                               # [i, j]: from j to i
            pdc_acc += pdc ** 2
            dtf_acc += dtf ** 2
    n = n_ep * len(freqs)
    pdc_m, dtf_m = np.sqrt(pdc_acc / n).T, np.sqrt(dtf_acc / n).T          # transpose: [source, target]
    np.fill_diagonal(pdc_m, 0.0)
    np.fill_diagonal(dtf_m, 0.0)
    return pdc_m, dtf_m, order


# ------------------------------------------------------------------ symbolic transfer entropy
def _symbols(x, order, delay):
    n = len(x) - (order - 1) * delay
    W = np.stack([x[k * delay:k * delay + n] for k in range(order)], axis=1)
    perm = np.argsort(W, axis=1, kind="stable")
    code = np.zeros(n, dtype=np.int64)
    for k in range(order):
        code = code * order + perm[:, k]
    return np.unique(code, return_inverse=True)[1]


def _ste_pair(sx, sy, step):
    n = min(len(sx), len(sy)) - step
    if n < 30:
        return np.nan
    y1, y0, x0 = sy[step:step + n], sy[:n], sx[:n]
    ns = int(max(sx.max(), sy.max())) + 1
    J = np.zeros((ns, ns, ns))
    np.add.at(J, (y1, y0, x0), 1.0)
    J /= n
    p_y0x0 = J.sum(0)                  # (y0, x0)
    p_y1y0 = J.sum(2)                  # (y1, y0)
    p_y0 = J.sum((0, 2))
    nz = J > 0
    a, b, c = np.nonzero(nz)           # a=y1, b=y0, c=x0
    te = np.sum(J[nz] * np.log(J[nz] * p_y0[b] / (p_y0x0[b, c] * p_y1y0[a, b])))
    return max(float(te), 0.0)


def symbolic_te_matrix(data, sfreq, fmin, fmax, order=3, delay=1, step=1, max_epochs=MAX_EPOCHS):
    """Symbolic transfer entropy [i, j] = i -> j (nats), band-filtered signals, averaged over epochs."""
    X = _bandpass(_pick(data, max_epochs), sfreq, fmin, fmax)
    n_ep, n_ch, _ = X.shape
    acc = np.zeros((n_ch, n_ch))
    for e in range(n_ep):
        S = [_symbols(X[e, c], order, delay) for c in range(n_ch)]
        for i in range(n_ch):
            for j in range(n_ch):
                if i != j:
                    v = _ste_pair(S[i], S[j], step)
                    acc[i, j] += 0.0 if not np.isfinite(v) else v
    m = acc / n_ep
    np.fill_diagonal(m, 0.0)
    return m


# ------------------------------------------------------------------ phase-amplitude coupling (per channel)
def _analytic(x, fs, lo, hi):
    return hilbert(_bandpass(x, fs, lo, hi), axis=-1)


def pac_mvl(data, sfreq, phase_band=(4.0, 8.0), amp_band=(30.0, 45.0)):
    """Normalised mean vector length per channel (Ozkurt and Schnitzler 2011): |sum A e^{i phi}| / (sqrt(N) * sqrt(sum A^2))."""
    data = np.asarray(data, float)
    if amp_band[1] >= sfreq / 2:
        raise ValueError("amplitude band must be below Nyquist")
    ph = np.angle(_analytic(data, sfreq, *phase_band))
    A = np.abs(_analytic(data, sfreq, *amp_band))
    out = np.zeros(data.shape[1])
    for c in range(data.shape[1]):
        a, p = A[:, c, :].ravel(), ph[:, c, :].ravel()
        out[c] = np.abs(np.sum(a * np.exp(1j * p))) / (np.sqrt(len(a)) * np.sqrt(np.sum(a ** 2)) + 1e-30)
    return out


def pac_plv(data, sfreq, phase_band=(4.0, 8.0), amp_band=(30.0, 45.0)):
    """Phase locking between the slow phase and the phase of the (slow-band filtered) fast-amplitude envelope, per channel."""
    data = np.asarray(data, float)
    if amp_band[1] >= sfreq / 2:
        raise ValueError("amplitude band must be below Nyquist")
    ph = np.angle(_analytic(data, sfreq, *phase_band))
    env = np.abs(_analytic(data, sfreq, *amp_band))
    env_ph = np.angle(_analytic(env - env.mean(-1, keepdims=True), sfreq, *phase_band))
    return np.abs(np.mean(np.exp(1j * (ph - env_ph)), axis=(0, 2))) if data.shape[0] else np.zeros(data.shape[1])


# ------------------------------------------------------------------ runner entry point
def _offdiag_mean(m):
    iu = ~np.eye(m.shape[0], dtype=bool)
    return float(np.mean(m[iu]))


def compute_more(data, sfreq, fmin, fmax, keys, log=None):
    """Run the selected Update 9 measures. Returns (summary dict, matrices dict). A failing measure gives NaN and a log line."""
    summary, mats = {}, {}

    def run(key, names, fn):
        if key not in keys:
            return
        try:
            fn()
        except Exception as e:      # noqa: BLE001
            if log:
                log.warning("%s failed: %s", key, e)
            for nme in names:
                summary[nme] = np.nan

    def _mi():
        m = mutual_information_matrix(data, sfreq, fmin, fmax)
        summary["MI"] = _offdiag_mean(m)
        mats["MI"] = m

    def _sl():
        m = sync_likelihood_matrix(data, sfreq, fmin, fmax)
        summary["Sync_Likelihood"] = _offdiag_mean(m)
        mats["Sync_Likelihood"] = np.clip(m, 0.0, 1.0)

    def _se():
        summary["S_Estimator"] = s_estimator(data, sfreq, fmin, fmax)

    cache = {}

    def _mvar():
        if "r" not in cache:
            cache["r"] = pdc_dtf_matrices(data, sfreq, fmin, fmax)
        return cache["r"]

    def _pdc():
        p, _, o = _mvar()
        summary["PDC"] = _offdiag_mean(p)
        summary["MVAR_Order"] = float(o)
        mats["PDC"] = p
        mats["PDC_sym"] = _sym0(p)

    def _dtf():
        _, d, o = _mvar()
        summary["DTF"] = _offdiag_mean(d)
        summary["MVAR_Order"] = float(o)
        mats["DTF"] = d

    def _ste():
        m = symbolic_te_matrix(data, sfreq, fmin, fmax)
        summary["STE"] = _offdiag_mean(m)
        mats["STE"] = m

    def _mvl():
        summary["PAC_MVL"] = float(np.mean(pac_mvl(data, sfreq)))

    def _plv():
        summary["PAC_PLV"] = float(np.mean(pac_plv(data, sfreq)))

    run("mi", ["MI"], _mi)
    run("sync_lik", ["Sync_Likelihood"], _sl)
    run("s_est", ["S_Estimator"], _se)
    run("pdc", ["PDC", "MVAR_Order"], _pdc)
    run("dtf", ["DTF", "MVAR_Order"], _dtf)
    run("ste", ["STE"], _ste)
    run("pac_mvl", ["PAC_MVL"], _mvl)
    run("pac_plv", ["PAC_PLV"], _plv)
    return summary, mats
