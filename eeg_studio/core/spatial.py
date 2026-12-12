"""EEG Studio - Update 9 (1.8.0) spatial filtering: spherical-spline current source density (CSD).

Perrin et al. 1989 / Kayser and Tenke 2006 (same algorithm as MNE's compute_current_source_density).
CSD is a reference-free, volume-conduction-reducing surface Laplacian; it needs electrode positions
(the recording must carry a montage). Sign convention: CSD = -(surface Laplacian), so a positive potential peak (a source) is positive. Unit: V/m^2 on a unit sphere scaled by `radius` (default 0.095 m head radius).
"""
from __future__ import annotations

import numpy as np
from numpy.polynomial import legendre as _leg


def _legendre_terms(cos_theta, order, n_terms=7):
    """Return (G, H) matrices of the spherical-spline interpolation / Laplacian kernels."""
    x = np.clip(cos_theta, -1.0, 1.0)
    n = np.arange(1, n_terms + 1)
    c = (2 * n + 1) / (n ** order * (n + 1.0) ** order)           # coefficients
    # sum_n c_n P_n(x) and sum_n c_n n(n+1) P_n(x)
    G = np.zeros_like(x)
    H = np.zeros_like(x)
    for k, nn in enumerate(n):
        coef = np.zeros(nn + 1)
        coef[nn] = 1.0
        Pn = _leg.legval(x, coef)
        G += c[k] * Pn
        H += c[k] * nn * (nn + 1.0) * Pn
    return G / (4 * np.pi), H / (4 * np.pi)


def csd_matrices(pos, stiffness=4, lambda2=1e-5, n_terms=40):
    """Return (G, H) for electrode positions pos (n, 3), projected onto the unit sphere."""
    pos = np.asarray(pos, float)
    pos = pos / np.linalg.norm(pos, axis=1, keepdims=True)
    cosang = pos @ pos.T
    G, H = _legendre_terms(cosang, stiffness, n_terms)
    return G, H, lambda2


def csd_transform(pos, stiffness=4, lambda2=1e-5, n_terms=40, radius=0.095):
    """Linear operator T (n, n) with csd = T @ data (data: (n_channels, n_times), common-average handled inside)."""
    G, H, lam = csd_matrices(pos, stiffness, lambda2, n_terms)
    n = G.shape[0]
    Gs = G + lam * np.eye(n)
    Gi = np.linalg.inv(Gs)
    # spline coefficients with the constraint sum(c)=0 (removes the reference)
    one = np.ones((n, 1))
    denom = float((one.T @ Gi @ one).item())
    Gi1 = Gi @ one
    C = Gi - (Gi1 @ Gi1.T) / denom
    return (H @ C) / radius ** 2


def apply_csd(data, pos, **kw):
    """data (..., n_channels, n_times) -> same shape, CSD."""
    T = csd_transform(pos, **kw)
    d = np.asarray(data, float)
    return np.einsum("ij,...jt->...it", T, d)
