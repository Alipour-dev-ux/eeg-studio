"""EEG Studio - Spectral and decomposition measures (Update 9): multitaper band power, specparam (optional library), individual-alpha-frequency bands, spectral flatness, Renyi / Tsallis entropy of the spectrum, discrete wavelet (Daubechies-4) energies, empirical mode decomposition features.

Every function takes one channel (1-D array, volts for EEG) and returns a float or a dict of floats; NaN means "could not be computed"."""
from __future__ import annotations

import numpy as np
from scipy import signal
from scipy.interpolate import CubicSpline
from scipy.signal import welch
from scipy.signal.windows import dpss

from .measures_common import BANDS, clean, trapz


# =============================================================== S1 multitaper
def multitaper_psd(x, fs, nw=3.0, n_tapers=None):
    """One-sided power spectral density (V^2/Hz) averaged over DPSS tapers; the integral over frequency equals the variance of the signal."""
    x = np.asarray(x, float).ravel()
    x = x - x.mean()
    n = len(x)
    k = int(n_tapers or max(1, 2 * nw - 1))
    tapers = dpss(n, nw, Kmax=k)
    X = np.fft.rfft(tapers * x[None, :], axis=-1)
    p = (np.abs(X) ** 2).mean(0) / fs
    p[1:] *= 2.0
    if n % 2 == 0:
        p[-1] /= 2.0
    return np.fft.rfftfreq(n, 1.0 / fs), p


def multitaper_band_power(x, fs, nw=3.0):
    """MT_Abs_<band> and MT_Rel_<band> (0.5-45 Hz total). Lower variance than Welch on short epochs."""
    x = clean(x, 64)
    nan = {f"MT_{p}_{b}": np.nan for b in BANDS for p in ("Abs", "Rel")}
    if x is None:
        return nan
    f, p = multitaper_psd(x, fs, nw)
    m = (f >= 0.5) & (f <= 45.0)
    total = trapz(p[m], f[m])
    out = {}
    for b, (lo, hi) in BANDS.items():
        mm = (f >= lo) & (f < hi)
        v = trapz(p[mm], f[mm]) if mm.sum() >= 2 else np.nan
        out[f"MT_Abs_{b}"] = v
        out[f"MT_Rel_{b}"] = v / total if total > 0 else np.nan
    return out


# =============================================================== S2 specparam (optional library)
def specparam_fit(x, fs, fmin=2.0, fmax=40.0):
    """Periodic / aperiodic separation with the real specparam (FOOOF) algorithm. Needs the 'specparam' library
    (Hub > Optional libraries). Without it every value is NaN and the run log says so once."""
    names = ("SP_Exponent", "SP_Offset", "SP_R2", "SP_N_Peaks", "SP_Alpha_CF", "SP_Alpha_PW")
    x = clean(x, 256)
    if x is None:
        return {k: np.nan for k in names}
    try:
        from specparam import SpectralModel as Model
        mode = "new"
    except Exception:      # noqa: BLE001
        try:
            from fooof import FOOOF as Model
            mode = "old"
        except Exception as e:      # noqa: BLE001
            raise RuntimeError("specparam is not installed (Hub > Optional libraries installs it)") from e
    nper = int(min(len(x), max(256, 2 * fs)))
    f, p = welch(x, fs=fs, nperseg=nper)
    keep = (f >= max(fmin, f[1])) & (f <= min(fmax, fs / 2 - 1)) & (p > 0)
    f, p = f[keep], p[keep]
    if mode == "new":                      # specparam 2.x (API as in the official tutorial)
        fm = Model(peak_width_limits=[1.0, 8.0], max_n_peaks=6, min_peak_height=0.0, peak_threshold=2.0, verbose=False)
        fm.add_data(f, p, [float(f.min()), float(f.max())])
        fm.fit()
        ap = np.asarray(fm.results.params.aperiodic.params, float).ravel()          # [offset, exponent]
        pk = np.asarray(fm.results.params.periodic.params, float).reshape(-1, 3)    # [CF, PW, BW] per peak
        try:
            r2 = float(fm.results.metrics.results["gof_rsquared"])
        except Exception:      # noqa: BLE001
            r2 = np.nan
    else:                                  # FOOOF 1.x
        fm = Model(peak_width_limits=(1.0, 8.0), max_n_peaks=6, min_peak_height=0.0, peak_threshold=2.0, aperiodic_mode="fixed", verbose=False)
        fm.fit(f, p, [float(f.min()), float(f.max())])
        ap, pk, r2 = np.asarray(fm.aperiodic_params_, float).ravel(), np.asarray(fm.peak_params_, float).reshape(-1, 3), float(fm.r_squared_)
    al = pk[(pk[:, 0] >= 7.0) & (pk[:, 0] <= 14.0)] if len(pk) else pk
    best = al[np.argmax(al[:, 1])] if len(al) else None
    return {"SP_Exponent": float(ap[-1]), "SP_Offset": float(ap[0]), "SP_R2": r2, "SP_N_Peaks": float(len(pk)),
            "SP_Alpha_CF": float(best[0]) if best is not None else np.nan, "SP_Alpha_PW": float(best[1]) if best is not None else np.nan}


# =============================================================== S3 IAF-anchored bands
def iaf_bands(x, fs, fallback=10.0):
    """Klimesch bands anchored on the individual alpha frequency (IAF = alpha peak in 7-14 Hz): theta IAF-6..IAF-4, lower alpha-1 IAF-4..IAF-2,
    lower alpha-2 IAF-2..IAF, upper alpha IAF..IAF+2. Absolute and relative (to 1-40 Hz) power. IAF falls back to 10 Hz when no clear peak exists."""
    names = ["IAF_Used", "IAF_Found"] + [f"IAF_{p}_{b}" for b in ("Theta", "Alpha1", "Alpha2", "Alpha3") for p in ("Abs", "Rel")]
    x = clean(x, 512)
    if x is None:
        return {k: np.nan for k in names}
    ft, pt = multitaper_psd(x, fs, nw=3.0)
    m = (ft >= 7.0) & (ft <= 14.0)
    base = np.median(pt[(ft >= 4.0) & (ft <= 20.0)])
    iaf, found = fallback, 0.0
    if m.sum() >= 3 and base > 0:
        fa, pa = ft[m], pt[m]
        i = int(np.argmax(pa))
        # a real peak: interior local maximum at least 2.5x the broad 4-20 Hz median level (smooth multitaper spectrum, ~10 d.o.f.)
        if 0 < i < len(pa) - 1 and pa[i] > 2.5 * base:
            iaf, found = float(fa[i]), 1.0
    tot_m = (ft >= 1.0) & (ft <= 40.0)
    total = trapz(pt[tot_m], ft[tot_m])
    out = {"IAF_Used": float(iaf), "IAF_Found": found}
    for name, (a, b) in {"Theta": (-6, -4), "Alpha1": (-4, -2), "Alpha2": (-2, 0), "Alpha3": (0, 2)}.items():
        mm = (ft >= iaf + a) & (ft < iaf + b)
        v = trapz(pt[mm], ft[mm]) if mm.sum() >= 2 else np.nan
        out[f"IAF_Abs_{name}"] = v
        out[f"IAF_Rel_{name}"] = v / total if total > 0 else np.nan
    return out


# =============================================================== S5 spectrum shape
def _norm_psd(x, fs, fmin=1.0, fmax=45.0):
    x = clean(x, 256)
    if x is None:
        return None
    nper = int(min(len(x), max(256, 2 * fs)))
    f, p = welch(x - x.mean(), fs=fs, nperseg=nper)
    m = (f >= fmin) & (f <= min(fmax, fs / 2)) & (p > 0)
    return p[m]


def spectral_flatness(x, fs):
    """Wiener entropy: geometric / arithmetic mean of the 1-45 Hz spectrum. 1 = flat (white noise), near 0 = dominated by peaks."""
    p = _norm_psd(x, fs)
    if p is None or len(p) < 4:
        return {"Spectral_Flatness": np.nan}
    return {"Spectral_Flatness": float(np.exp(np.mean(np.log(p))) / np.mean(p))}


def spectral_renyi_tsallis(x, fs, alpha=2.0):
    """Renyi (order alpha) and Tsallis (index alpha) entropy of the normalised 1-45 Hz spectrum, both scaled to 0-1 (1 = flat spectrum)."""
    p = _norm_psd(x, fs)
    if p is None or len(p) < 4:
        return {"Renyi_Entropy": np.nan, "Tsallis_Entropy": np.nan}
    q = p / p.sum()
    n = len(q)
    s = np.sum(q ** alpha)
    ren = np.log(s) / (1.0 - alpha) / np.log(n)
    tsa = (1.0 - s) / (alpha - 1.0) / ((1.0 - n ** (1.0 - alpha)) / (alpha - 1.0))
    return {"Renyi_Entropy": float(ren), "Tsallis_Entropy": float(tsa)}


# =============================================================== X4 wavelet + EMD
_DB4 = np.array([0.23037781330885523, 0.7148465705525415, 0.6308807679295904, -0.02798376941698385,
                 -0.18703481171888114, 0.030841381835986965, 0.032883011666982945, -0.010597401784997278])


def _dwt_step(a):
    """one level of the orthogonal Daubechies-4 transform with periodic extension: (approximation, detail), each half length"""
    h = _DB4
    g = h[::-1] * (-1.0) ** np.arange(len(h))
    n = len(a)
    ext = np.concatenate([a, a[:len(h) - 1]])
    lo = np.convolve(ext, h[::-1], mode="valid")[:n]
    hi = np.convolve(ext, g[::-1], mode="valid")[:n]
    return lo[::2], hi[::2]


def dwt_decompose(x, levels):
    """Daubechies-4 coefficients [D1, D2, ..., D_levels, A_levels] (periodised, energy preserving)."""
    a = np.asarray(x, float)
    out = []
    for _ in range(levels):
        if len(a) < 16 or len(a) % 2:
            a = a[: len(a) - len(a) % 2]
        if len(a) < 8:
            break
        a, d = _dwt_step(a)
        out.append(d)
    out.append(a)
    return out


def dwt_features(x, fs, levels=5):
    """Relative energy per wavelet level (D1 = highest frequencies ... A_n = lowest) and wavelet entropy. With fs = 250 Hz: D1 62-125, D2 31-62, D3 16-31,
    D4 8-16, D5 4-8, A5 0-4 Hz. The built-in Daubechies-4 transform needs no extra library."""
    names = [f"DWT_Rel_D{i}" for i in range(1, levels + 1)] + [f"DWT_Rel_A{levels}", "DWT_Entropy"]
    x = clean(x, 64)
    if x is None:
        return {k: np.nan for k in names}
    x = x - x.mean()
    n2 = 2 ** int(np.floor(np.log2(len(x))))
    coefs = dwt_decompose(x[:n2], levels)
    if len(coefs) != levels + 1:
        return {k: np.nan for k in names}
    e = np.array([np.sum(c ** 2) for c in coefs])
    tot = e.sum()
    if tot <= 0:
        return {k: np.nan for k in names}
    p = e / tot
    out = {k: float(v) for k, v in zip(names[:-1], p)}
    pp = p[p > 0]
    out["DWT_Entropy"] = float(-np.sum(pp * np.log(pp)) / np.log(len(p)))
    return out


def _imf(x, max_sift=12, sd_stop=0.3):
    h = x.copy()
    for _ in range(max_sift):
        mx = signal.argrelextrema(h, np.greater)[0]
        mn = signal.argrelextrema(h, np.less)[0]
        if len(mx) < 3 or len(mn) < 3:
            return None
        up = CubicSpline(np.r_[0, mx, len(h) - 1], np.r_[h[mx[0]], h[mx], h[mx[-1]]])(np.arange(len(h)))
        lo = CubicSpline(np.r_[0, mn, len(h) - 1], np.r_[h[mn[0]], h[mn], h[mn[-1]]])(np.arange(len(h)))
        m = (up + lo) / 2.0
        new = h - m
        sd = np.sum((h - new) ** 2) / (np.sum(h ** 2) + 1e-30)
        h = new
        if sd < sd_stop * 0.1:
            break
    return h


def emd(x, max_imfs=5):
    """Empirical mode decomposition (sifting with cubic-spline envelopes). Returns a list of IMFs (fast to slow) - the residue is not included."""
    r = np.asarray(x, float).copy()
    out = []
    for _ in range(max_imfs):
        imf = _imf(r)
        if imf is None:
            break
        out.append(imf)
        r = r - imf
    return out


def emd_features(x, fs):
    """Relative energy of IMF1-3, mean frequency of IMF1 (from zero crossings) and the number of IMFs found (up to 5)."""
    names = ("EMD_Rel_E1", "EMD_Rel_E2", "EMD_Rel_E3", "EMD_F1", "EMD_N_IMF")
    x = clean(x, 128)
    if x is None:
        return {k: np.nan for k in names}
    x = x - x.mean()
    imfs = emd(x)
    if not imfs:
        return {k: np.nan for k in names}
    e = np.array([np.sum(i ** 2) for i in imfs])
    p = e / e.sum()
    zc = np.sum(np.diff(np.signbit(imfs[0]).astype(int)) != 0) / 2.0
    out = {f"EMD_Rel_E{i + 1}": (float(p[i]) if i < len(p) else 0.0) for i in range(3)}
    out["EMD_F1"] = float(zc / (len(x) / fs))
    out["EMD_N_IMF"] = float(len(imfs))
    return out
