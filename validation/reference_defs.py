"""Independent, deliberately naive implementations written from the published definitions (numpy only).

Used to check EEG Studio's optimised code. They share no code with eeg_studio."""
import numpy as np


def sample_entropy_ref(x, m=2, r=0.2):
    """Richman & Moorman (2000): SampEn = -ln(A/B); B = pairs of m-templates within r*SD (Chebyshev, no self-match),
    A = same for m+1; both counted over the first N-m templates."""
    x = np.asarray(x, float)
    n = len(x)
    tol = r * x.std()
    def count(mm):
        c = 0
        for i in range(n - m):
            for j in range(i + 1, n - m):
                if np.max(np.abs(x[i:i + mm] - x[j:j + mm])) <= tol:
                    c += 1
        return c
    b, a = count(m), count(m + 1)
    return float(-np.log(a / b)) if a > 0 and b > 0 else float("nan")


def permutation_entropy_ref(x, order=3, delay=1):
    """Bandt & Pompe (2002), natural log, normalised by log(order!). Ties resolved by order of occurrence."""
    from itertools import permutations
    from math import factorial
    x = np.asarray(x, float)
    counts = {p: 0 for p in permutations(range(order))}
    total = 0
    for i in range(len(x) - (order - 1) * delay):
        w = x[i:i + order * delay:delay]
        counts[tuple(np.argsort(w, kind="stable"))] += 1
        total += 1
    p = np.array([c for c in counts.values() if c > 0], float) / total
    return float(-np.sum(p * np.log(p)) / np.log(factorial(order)))


def petrosian_fd_ref(x):
    x = np.asarray(x, float)
    d = np.diff(x)
    nd = int(np.sum(d[1:] * d[:-1] < 0))     # sign changes of the first difference
    n = len(x)
    return float(np.log10(n) / (np.log10(n) + np.log10(n / (n + 0.4 * nd))))


def katz_fd_ref(x):
    x = np.asarray(x, float)
    steps = np.abs(np.diff(x))
    L, a = steps.sum(), steps.mean()
    d = np.max(np.abs(x - x[0]))
    n = L / a
    return float(np.log10(n) / (np.log10(n) + np.log10(d / L)))


def approximate_entropy_ref(x, m=2, r=0.2):
    """Pincus (1991): ApEn = phi_m - phi_{m+1}; phi_k = mean log of the fraction of k-templates within r*SD (Chebyshev,
    self-matches included), over all N-k+1 templates."""
    x = np.asarray(x, float)
    n = len(x)
    tol = r * x.std()
    def phi(k):
        t = [x[i:i + k] for i in range(n - k + 1)]
        logs = []
        for a in t:
            c = sum(1 for b in t if np.max(np.abs(a - b)) <= tol)
            logs.append(np.log(c / len(t)))
        return float(np.mean(logs))
    return phi(m) - phi(m + 1)


def tkeo_ref(x):
    """Kaiser (1990): psi[n] = x[n]^2 - x[n-1]*x[n+1]; the two end points copy their neighbour (the convention EEG Studio uses)."""
    x = np.asarray(x, float)
    psi = np.empty(len(x))
    for i in range(1, len(x) - 1):
        psi[i] = x[i] ** 2 - x[i - 1] * x[i + 1]
    psi[0], psi[-1] = psi[1], psi[-2]
    return float(psi.mean()), float(psi.max())


def sevcik_fd_ref(x):
    """Sevcik (1998): normalise the waveform into the unit square, D = 1 + ln(L) / ln(2(N-1))."""
    x = np.asarray(x, float)
    n = len(x)
    y = (x - x.min()) / (x.max() - x.min())
    L = sum(np.hypot(y[i + 1] - y[i], 1.0 / (n - 1)) for i in range(n - 1))
    return float(1 + np.log(L) / np.log(2 * (n - 1)))


def lz_binary_ref(bits):
    """Lempel-Ziv (1976) complexity by exhaustive parsing: number of new components when scanning left to right."""
    s = "".join(str(int(b)) for b in bits)
    n, i, c = len(s), 0, 0
    while i < n:
        l = 1
        while i + l <= n and s[i:i + l] in s[:i + l - 1]:
            l += 1
        c += 1
        i += l
    return c


# ───── graph metrics: independent numpy implementations (no networkx) ─────
def graph_threshold_ref(mat, pct=80.0):
    """Symmetrise (use |value|), keep edges at or above the pct-th percentile of the positive upper-triangle values."""
    m = np.abs(np.nan_to_num(np.asarray(mat, float)))
    m = np.triu(m, 1)
    m = m + m.T
    iu = np.triu_indices(len(m), 1)
    pos = m[iu][m[iu] > 0]
    thr = np.percentile(pos, pct)
    m[m < thr] = 0
    np.fill_diagonal(m, 0)
    return m


def _distances(w):
    """All-pairs shortest path lengths with edge length 1/weight (Floyd-Warshall)."""
    n = len(w)
    d = np.full((n, n), np.inf)
    d[w > 0] = 1.0 / w[w > 0]
    np.fill_diagonal(d, 0)
    for k in range(n):
        d = np.minimum(d, d[:, [k]] + d[[k], :])
    return d


def graph_metrics_ref(w):
    n = len(w)
    d = _distances(w)
    off = ~np.eye(n, dtype=bool)
    out = {"Degree_Avg": float((w > 0).sum() / n)}
    inv = np.zeros((n, n))
    inv[np.isfinite(d) & off] = 1.0 / d[np.isfinite(d) & off]
    out["Global_Efficiency"] = float(inv[off].sum() / (n * (n - 1)))
    # characteristic path length on the largest connected component
    comp = [set(np.flatnonzero(np.isfinite(d[i]))) for i in range(n)]
    big = sorted(max(comp, key=len))
    if len(big) > 1:
        sub = d[np.ix_(big, big)]
        out["Path_Length"] = float(sub[~np.eye(len(big), dtype=bool)].mean())
    else:
        out["Path_Length"] = 0.0
    # weighted clustering (Onnela et al. 2005): weights scaled by the largest weight
    wh = w / w.max()
    k = (w > 0).sum(1).astype(float)
    cube = np.cbrt(wh)
    tri = np.diag(cube @ cube @ cube)
    c = np.where(k > 1, tri / np.maximum(k * (k - 1), 1), 0.0)
    out["Clustering_Avg"] = float(c.mean())
    # betweenness: count shortest paths with tolerance, Brandes-free brute force
    tol = 1e-9
    sigma = np.zeros((n, n))
    for s in range(n):
        order = np.argsort(d[s])
        sigma[s, s] = 1.0
        for t in order:
            if t == s or not np.isfinite(d[s, t]):
                continue
            sigma[s, t] = sum(sigma[s, v] for v in range(n)
                              if w[v, t] > 0 and abs(d[s, v] + 1.0 / w[v, t] - d[s, t]) < tol and d[s, v] < d[s, t])
    bc = np.zeros(n)
    for s in range(n):
        for t in range(n):
            if s == t or not np.isfinite(d[s, t]):
                continue
            for v in range(n):
                if v in (s, t):
                    continue
                if abs(d[s, v] + d[v, t] - d[s, t]) < tol:
                    bc[v] += sigma[s, v] * sigma[v, t] / sigma[s, t]
    out["Betweenness_Avg"] = float((bc / ((n - 1) * (n - 2))).mean())
    return out


# HRV time domain, from the Task Force of the ESC and NASPE (1996). RR (NN) intervals in ms.
def sdnn_ref(rr_ms):
    """SDNN: standard deviation of the NN intervals (sample SD, divided by n - 1)."""
    rr = [float(v) for v in rr_ms]
    mean = sum(rr) / len(rr)
    return (sum((v - mean) ** 2 for v in rr) / (len(rr) - 1)) ** 0.5


def rmssd_ref(rr_ms):
    """RMSSD: square root of the mean of the squared differences between successive NN intervals."""
    rr = [float(v) for v in rr_ms]
    d = [rr[i + 1] - rr[i] for i in range(len(rr) - 1)]
    return (sum(v * v for v in d) / len(d)) ** 0.5


def pnn50_ref(rr_ms, per="differences"):
    """pNN50 in percent: NN50 (successive differences larger than 50 ms) divided by the number of successive differences
    (N - 1, per='differences') or by the number of NN intervals (N, per='intervals'; the Task Force wording, and NeuroKit2)."""
    rr = [float(v) for v in rr_ms]
    d = [abs(rr[i + 1] - rr[i]) for i in range(len(rr) - 1)]
    nn50 = sum(1 for v in d if v > 50.0)
    return 100.0 * nn50 / (len(d) if per == "differences" else len(rr))
