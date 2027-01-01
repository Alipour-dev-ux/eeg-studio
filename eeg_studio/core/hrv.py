"""EEG Studio - heart-rate variability from an ECG channel (Update 9)."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfiltfilt


def detect_r_peaks(ecg, fs):
    """Pan-Tompkins-style R-peak detector (band-pass 5-20 Hz, squared derivative, moving-window integration, adaptive threshold)."""
    from scipy.signal import find_peaks
    x = np.asarray(ecg, float)
    sos = butter(2, [5.0 / (fs / 2), min(20.0, fs / 2 * 0.9) / (fs / 2)], btype="band", output="sos")
    y = sosfiltfilt(sos, x)
    d = np.diff(y, prepend=y[0]) ** 2
    w = max(1, int(0.12 * fs))
    integ = np.convolve(d, np.ones(w) / w, mode="same")
    thr = 0.35 * np.percentile(integ, 99)
    pk, _ = find_peaks(integ, height=thr, distance=int(0.25 * fs))
    half = int(0.08 * fs)
    ref = []
    for p in pk:                                    # refine to the raw-signal maximum of |filtered| nearby
        a, b = max(0, p - half), min(len(y), p + half)
        ref.append(a + int(np.argmax(np.abs(y[a:b]))))
    return np.unique(ref)


def artefact_mask(rr, window=5, limit=0.20):
    """True where an RR interval (seconds) is not usable: outside 0.3-2.0 s, or more than `limit` away from the median of
    the neighbouring intervals (`window` on each side). The limits are project choices, not a published classifier."""
    rr = np.asarray(rr, float)
    plausible = (rr > 0.3) & (rr < 2.0)
    bad = ~plausible
    for i in np.flatnonzero(plausible):
        a, b = max(0, i - window), min(len(rr), i + window + 1)
        near = rr[a:b][plausible[a:b]]
        bad[i] = abs(rr[i] - np.median(near)) > limit * np.median(near)
    return bad


def hrv_from_ecg(ecg, fs):
    """Heart-rate variability from an ECG trace: HR, SDNN, RMSSD, pNN50 and LF/HF (Lomb-Scargle on RR). Needs >= 60 s for LF/HF.

    Intervals flagged by artefact_mask (missed, extra or early beats) are left out; successive differences are taken only
    between two usable neighbours. HRV_artefact_pct is the share left out; HRV_quality is "ok" (<= 5 %), "check" (<= 20 %)
    or "unreliable" (more, or too few intervals: all values NaN)."""
    from scipy.signal import lombscargle
    r = detect_r_peaks(ecg, fs)
    names = ("HR_Mean", "HRV_SDNN", "HRV_RMSSD", "HRV_pNN50", "HRV_LF", "HRV_HF", "HRV_LF_HF")
    out = {k: np.nan for k in names}
    t = r / fs
    rr = np.diff(t)
    bad = artefact_mask(rr)
    ok = ~bad
    pct = float(100 * bad.mean()) if len(rr) else np.nan
    pairs = ok[1:] & ok[:-1]
    unreliable = len(r) < 10 or pct > 20 or ok.sum() < 2 or not pairs.any()
    out.update({"HRV_n_RR": int(ok.sum()), "HRV_artefact_pct": pct,
                "HRV_quality": "unreliable" if unreliable else ("check" if pct > 5 else "ok")})
    if unreliable:
        return out
    dr = np.diff(rr)[pairs]
    rr, tt = rr[ok], t[1:][ok]
    out["HR_Mean"] = float(60.0 / np.mean(rr))
    out["HRV_SDNN"] = float(np.std(rr, ddof=1) * 1000)
    out["HRV_RMSSD"] = float(np.sqrt(np.mean(dr ** 2)) * 1000)
    out["HRV_pNN50"] = float(np.mean(np.abs(dr) > 0.05) * 100)
    if tt[-1] - tt[0] >= 60 and len(rr) >= 30:
        f = np.linspace(0.04, 0.4, 300)
        pg = lombscargle(tt, rr - rr.mean(), 2 * np.pi * f, normalize=False)
        df = f[1] - f[0]
        lf = pg[(f >= 0.04) & (f < 0.15)].sum() * df
        hf = pg[(f >= 0.15) & (f <= 0.4)].sum() * df
        out.update({"HRV_LF": float(lf), "HRV_HF": float(hf), "HRV_LF_HF": float(lf / hf) if hf > 0 else np.nan})
    return out
