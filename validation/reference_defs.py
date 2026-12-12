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
