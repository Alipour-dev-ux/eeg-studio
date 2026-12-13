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
