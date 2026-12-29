"""Round 3: the measures added in 1.8.0 against reference tools (1.16.2).

    pip install neurokit2 PyWavelets EMD-signal mne
    python -m validation.compare_external_round3 --out validation_results [--epochs-dir D:/lemon_epochs]

The agreement class of each row (exact / close / ranking) was written down before the first run and uses the limits
already in thresholds.json. Rows marked [matched] were added after the first run to test why a row failed; they
do not replace it. Box-counting dimension and the IAF-anchored bands have no reference tool here.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.signal import periodogram, welch
from scipy.signal.windows import dpss
from scipy.stats import gmean

from eeg_studio.core import measures_dynamics as D
from eeg_studio.core import measures_entropy as E
from eeg_studio.core import measures_spectral as P
from validation import compare_external as C


def jobs():
    import mne
    import neurokit2 as nk
    import pywt
    from PyEMD import EMD

    def psd(x):
        f, p = welch(x - x.mean(), fs=C.FS, nperseg=int(min(len(x), max(256, 2 * C.FS))))
        return p[(f >= 1.0) & (f <= 45.0) & (p > 0)]

    def nk_renyi(x):
        p = psd(x)
        return nk.entropy_renyi(freq=p / p.sum(), alpha=2)[0] / np.log2(len(p))

    def nk_tsallis(x):
        p = psd(x)
        return nk.entropy_tsallis(freq=p / p.sum(), q=2)[0] / (1 - 1 / len(p))

    def mt_alpha(x):
        p, f = mne.time_frequency.psd_array_multitaper(x - x.mean(), C.FS, bandwidth=6.0 * C.FS / len(x), adaptive=False,
                                                       low_bias=False, normalization="full", verbose="ERROR")
        m = (f >= 8) & (f < 13)
        return np.sum((p[m][1:] + p[m][:-1]) * np.diff(f[m])) / 2

    def pywt_rel(x, i):
        x = x - x.mean()
        x = x[: 2 ** int(np.log2(len(x)))]
        c = pywt.wavedec(x, "db4", mode="periodization", level=5)          # [A5, D5, D4, D3, D2, D1]
        e = np.array([np.sum(v ** 2) for v in c])
        return e[6 - i] / e.sum()

    def nk_rqa_det(x):
        z = (x[:600] - x[:600].mean()) / x[:600].std()
        tau = D._first_acf_below(z)
        n = len(z) - 2 * tau
        T = np.stack([z[i * tau:i * tau + n] for i in range(3)], 1)
        d = np.sqrt(((T[:, None] - T[None]) ** 2).sum(-1))
        eps = np.quantile(d[np.triu_indices(n, 1)], 0.10)
        r, _ = nk.complexity_rqa(z, dimension=3, delay=tau, tolerance=eps, min_linelength=2)
        return float(r["Determinism"].iloc[0])

    def nk_h2(x):
        n = len(x)
        scales = np.unique(np.floor(np.logspace(np.log10(16), np.log10(n // 4), 14)).astype(int))
        return nk.fractal_dfa(x, scale=scales, overlap=False, order=1)[0]

    def py_emd(x):
        imfs = EMD().emd(x - x.mean(), max_imf=5)[:-1]
        e = np.sum(imfs ** 2, axis=1)
        return e[0] / e.sum()

    fs = lambda: C.FS
    def mt_equal(x):
        y = x - x.mean()
        p = np.mean([periodogram(y, C.FS, window=t, detrend=False)[1] for t in dpss(len(y), 3, Kmax=5)], 0)
        f = np.fft.rfftfreq(len(y), 1 / C.FS)
        m = (f >= 8) & (f < 13)
        return np.sum((p[m][1:] + p[m][:-1]) * np.diff(f[m])) / 2

    def pywt_aligned(x, i):
        """Same energies as PyWavelets for one circular start point (the two transforms begin at different samples)."""
        y = x - x.mean()
        y = y[: 2 ** int(np.log2(len(y)))]
        ours = np.array([np.sum(c ** 2) for c in P.dwt_decompose(y, 5)])
        best = min((np.array([np.sum(c ** 2) for c in pywt.wavedec(np.roll(y, s), "db4", mode="periodization", level=5)])[::-1]
                    for s in range(32)), key=lambda e: np.abs(e - ours).max())
        return best[i - 1] / best.sum()

    # rows added AFTER the first run, with the reference set to the same definition (the first-run rows are kept)
    added = [
        ("[matched] fuzzy_entropy, membership power n=1", lambda x: E.fuzzy_entropy(x, n=1.0), "neurokit2",
         lambda x: nk.entropy_fuzzy(x, dimension=2, tolerance=0.2 * x.std())[0], "exact"),
        ("[matched] dispersion_entropy, reference in natural log", E.dispersion_entropy, "neurokit2",
         lambda x: nk.entropy_dispersion(x, dimension=2, c=6, symbolize="NCDF")[0] * np.log(2), "close"),
        ("[matched] renyi_entropy, reference in natural log", lambda x: P.spectral_renyi_tsallis(x, fs())["Renyi_Entropy"],
         "neurokit2", lambda x: nk.entropy_renyi(freq=psd(x) / psd(x).sum(), alpha=2)[0] / np.log(len(psd(x))), "exact"),
        ("[matched] multitaper alpha power, equal taper weights", lambda x: P.multitaper_band_power(x, fs())["MT_Abs_Alpha"],
         "scipy", mt_equal, "exact"),
    ] + [(f"[matched] wavelet relative energy D{i}, same start sample", lambda x, i=i: P.dwt_features(x, fs())[f"DWT_Rel_D{i}"],
          "pywt", lambda x, i=i: pywt_aligned(x, i), "exact") for i in range(1, 6)]

    return added + [
        ("fuzzy_entropy(m=2,r=0.2)", E.fuzzy_entropy, "neurokit2",
         lambda x: nk.entropy_fuzzy(x, dimension=2, tolerance=0.2 * x.std())[0], "close"),
        ("dispersion_entropy(m=2,c=6)", E.dispersion_entropy, "neurokit2",
         lambda x: nk.entropy_dispersion(x, dimension=2, c=6, symbolize="NCDF")[0], "close"),
        ("spectral_flatness (same Welch spectrum)", lambda x: P.spectral_flatness(x, fs())["Spectral_Flatness"], "scipy",
         lambda x: gmean(psd(x)) / np.mean(psd(x)), "exact"),
        ("renyi_entropy(order 2)", lambda x: P.spectral_renyi_tsallis(x, fs())["Renyi_Entropy"], "neurokit2", nk_renyi, "exact"),
        ("tsallis_entropy(q=2)", lambda x: P.spectral_renyi_tsallis(x, fs())["Tsallis_Entropy"], "neurokit2", nk_tsallis, "exact"),
        ("multitaper alpha power", lambda x: P.multitaper_band_power(x, fs())["MT_Abs_Alpha"], "mne", mt_alpha, "close"),
    ] + [
        (f"wavelet relative energy {name}", lambda x, k=key: P.dwt_features(x, fs())[k], "pywt",
         lambda x, i=i: pywt_rel(x, i), "close")
        for i, (name, key) in enumerate([("D1", "DWT_Rel_D1"), ("D2", "DWT_Rel_D2"), ("D3", "DWT_Rel_D3"),
                                         ("D4", "DWT_Rel_D4"), ("D5", "DWT_Rel_D5")], start=1)
    ] + [
        ("RQA determinism (same delay and threshold)", lambda x: D.rqa(x)["RQA_DET"], "neurokit2", nk_rqa_det, "close"),
        ("MF-DFA h(2) vs DFA (same scales)", lambda x: D.mfdfa(x)["MFDFA_h2"], "neurokit2", nk_h2, "close"),
        ("sevcik_fd", D.sevcik_fd, "neurokit2", lambda x: nk.fractal_sevcik(x)[0], "close"),
        ("EMD relative energy IMF1", lambda x: P.emd_features(x, fs())["EMD_Rel_E1"], "PyEMD", py_emd, "ranking"),
    ]


def run(data, max_series=200):
    rows = []
    for name, ours, tool, ref, kind in jobs():
        try:
            m = C.agree(C.per_series(data, ours, max_series), C.per_series(data, ref, max_series))
            rows.append(dict(measure=name, tool=tool, kind=kind, passed=bool(C.verdict(m, kind)), **m, error=""))
        except Exception as exc:      # noqa: BLE001 - recorded in the report
            rows.append(dict(measure=name, tool=tool, kind=kind, passed=False, error=f"{type(exc).__name__}: {exc}"[:200]))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="validation_results")
    ap.add_argument("--epochs-dir")
    a = ap.parse_args(argv)
    data = C.load_epochs(a.epochs_dir) if a.epochs_dir else C.synthetic_epochs()
    import pandas as pd
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d = pd.DataFrame(run(data))
    d.to_csv(out / "results_round3.csv", index=False)
    print(d.to_string(index=False))


if __name__ == "__main__":
    main()
