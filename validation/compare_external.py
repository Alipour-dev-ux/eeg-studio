"""Compare EEG Studio with reference tools. RUN THIS ON YOUR OWN COMPUTER (needs the reference packages).

    pip install antropy mne mne-connectivity            # plus optionally: neurokit2 mne-features
    python -m validation.compare_external --out validation_results            # synthetic epochs
    python -m validation.compare_external --epochs-dir D:/lemon_epochs --out validation_results   # real epochs (*-epo.fif)

Tools that are not installed are skipped and listed in the report. Thresholds are read from validation/thresholds.json
(fixed before the first run). Written files: results.csv (one row per measure and tool) and REPORT.md.
Parts of this script that need the reference packages were not run by the author of the kit: if a call fails,
the error is recorded in the report instead of stopping the run; send the report back for a fix.
"""
from __future__ import annotations

import argparse
import importlib
import json
import traceback
from pathlib import Path

import numpy as np

from eeg_studio.core import measures as M
from eeg_studio.core.connectivity_extra import _band_cross_spectra, coherence_matrix, wpli_debiased_matrix
from eeg_studio.core.measures_extra import permutation_entropy, sample_entropy
from validation import synthetic as S

TH = json.loads((Path(__file__).with_name("thresholds.json")).read_text())
FS = 250.0


def version_of(mod):
    try:
        return getattr(importlib.import_module(mod), "__version__", "unknown")
    except Exception:
        return None


# ───── data ─────
def synthetic_epochs(n_ep=40, n_ch=6, n_t=1000, seed=1):
    """Mixed synthetic epochs: pink-ish (cumulative white blended with white) plus a 10 Hz rhythm of random phase."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_t) / FS
    out = np.empty((n_ep, n_ch, n_t))
    for e in range(n_ep):
        for c in range(n_ch):
            w = rng.standard_normal(n_t)
            slow = np.cumsum(rng.standard_normal(n_t)) * 0.05
            out[e, c] = w + slow + 0.7 * np.sin(2 * np.pi * 10 * t + rng.uniform(0, 2 * np.pi))
    return out


def load_epochs(folder):
    import mne
    arrs = []
    for p in sorted(Path(folder).glob("*-epo.fif")):
        ep = mne.read_epochs(p, preload=True, verbose="ERROR")
        arrs.append(ep.get_data() * 1e6)          # volts -> microvolts
        global FS
        FS = float(ep.info["sfreq"])
    if not arrs:
        raise SystemExit(f"no *-epo.fif files in {folder}")
    n = min(a.shape[1] for a in arrs)
    return np.concatenate([a[:, :n, :] for a in arrs], axis=0)


# ───── agreement metrics ─────
def agree(a, b):
    a, b = np.asarray(a, float).ravel(), np.asarray(b, float).ravel()
    k = np.isfinite(a) & np.isfinite(b)
    a, b = a[k], b[k]
    if len(a) < 3:
        return dict(n=len(a), pearson=np.nan, spearman=np.nan, median_abs_rel_diff=np.nan, max_abs_rel_diff=np.nan)
    from scipy.stats import pearsonr, spearmanr
    rel = np.abs(a - b) / np.maximum(np.abs(b), 1e-12)
    return dict(n=len(a), pearson=float(pearsonr(a, b)[0]), spearman=float(spearmanr(a, b)[0]),
                median_abs_rel_diff=float(np.median(rel)), max_abs_rel_diff=float(rel.max()))


def verdict(m, kind):
    t = TH[kind]
    if kind == "exact":
        return m["max_abs_rel_diff"] <= t["max_abs_rel_diff"]
    if kind == "close":
        return m["pearson"] >= t["pearson_r_min"] and m["median_abs_rel_diff"] <= t["median_abs_rel_diff_max"]
    return m["spearman"] >= t["spearman_rho_min"]


# ───── single-channel comparisons (per channel-epoch series) ─────
def per_series(data, fn, max_series=400):
    flat = data.reshape(-1, data.shape[-1])
    if len(flat) > max_series:                                  # evenly spread over subjects, not just the first ones
        flat = flat[np.linspace(0, len(flat) - 1, max_series).astype(int)]
    return np.array([fn(x) for x in flat], float)


def single_channel_checks(data, results, notes):
    # (measure, ours, [(tool, module, ref_fn, kind)])
    jobs = []
    try:
        import antropy as ant
        jobs += [
            ("perm_entropy(order=3)", lambda x: permutation_entropy(x, 3, 1, True),
             "antropy", lambda x: ant.perm_entropy(x, order=3, delay=1, normalize=True), "close"),
            ("sample_entropy(m=2,r=0.2)", lambda x: sample_entropy(x, 2, 0.2),
             "antropy", lambda x: ant.sample_entropy(x, order=2), "close"),
            ("higuchi_fd(kmax=10)", lambda x: M.higuchi_fd(x, 10), "antropy", lambda x: ant.higuchi_fd(x, kmax=10), "close"),
            ("katz_fd", M.katz_fd, "antropy", ant.katz_fd, "close"),
            ("petrosian_fd", M.petrosian_fd, "antropy", ant.petrosian_fd, "close"),
            ("hjorth_mobility(per sample)", lambda x: M.hjorth_parameters(x)["Hjorth_Mobility"],
             "antropy", lambda x: ant.hjorth_params(x)[0], "close"),
            ("hjorth_complexity", lambda x: M.hjorth_parameters(x)["Hjorth_Complexity"],
             "antropy", lambda x: ant.hjorth_params(x)[1], "close"),
            ("spectral_entropy(fft)", lambda x: M.spectral_entropy(x, FS),
             "antropy", lambda x: ant.spectral_entropy(x, sf=FS, method="fft", normalize=True), "ranking"),
        ]
        # ── round 2 (13 Dec 2026): more measures; rules fixed in thresholds.json version 2 ──
        from eeg_studio.core.measures_entropy import approximate_entropy
        jobs += [
            ("zero_crossing_rate (EEG Studio divides by N, antropy by N-1)", M.zero_crossing_rate,
             "antropy", lambda x: ant.num_zerocross(x, normalize=True), "close"),
            ("lempel_ziv_complexity (median split, normalised)", M.lempel_ziv_complexity,
             "antropy", lambda x: ant.lziv_complexity("".join(str(int(b)) for b in (x > np.median(x))), normalize=True), "close"),
            ("approximate_entropy(m=2,r=0.2)", lambda x: approximate_entropy(x, 2, 0.2),
             "antropy", lambda x: ant.app_entropy(x, order=2), "close"),
            ("DFA (scale ranges differ)", M.detrended_fluctuation_original,
             "antropy", ant.detrended_fluctuation, "ranking"),
        ]
    except ImportError:
        notes.append("antropy not installed: entropy and fractal comparisons skipped")
    try:
        import neurokit2 as nk
        jobs += [
            ("perm_entropy(order=3)", lambda x: permutation_entropy(x, 3, 1, True), "neurokit2",
             lambda x: nk.entropy_permutation(x, dimension=3, delay=1)[0], "ranking"),
            ("higuchi_fd(kmax=10)", lambda x: M.higuchi_fd(x, 10), "neurokit2",
             lambda x: nk.fractal_higuchi(x, k_max=10)[0], "close"),
        ]
        from eeg_studio.core.measures_dynamics import sevcik_fd
        jobs += [
            ("sevcik_fd", sevcik_fd, "neurokit2", lambda x: nk.fractal_sevcik(x)[0], "close"),
            ("hurst_exponent (dispersional vs NeuroKit2 estimator)", M.hurst_exponent, "neurokit2",
             lambda x: nk.fractal_hurst(x)[0], "ranking"),
        ]
    except ImportError:
        notes.append("neurokit2 not installed: skipped")
    for name, ours, tool, ref, kind in jobs:
        try:
            a, b = per_series(data, ours), per_series(data, ref)
            m = agree(a, b)
            results.append(dict(measure=name, tool=tool, tool_version=version_of(tool if tool != "neurokit2" else "neurokit2"),
                                kind=kind, passed=bool(verdict(m, kind)), **m, error=""))
        except Exception:
            results.append(dict(measure=name, tool=tool, tool_version=None, kind=kind, passed=False,
                                n=0, pearson=np.nan, spearman=np.nan, median_abs_rel_diff=np.nan, max_abs_rel_diff=np.nan,
                                error=traceback.format_exc(limit=2).replace("\n", " | ")))


# ───── connectivity comparison (matrices over channel pairs) ─────
def coherence_magnitude_matrix(data, sfreq, fmin, fmax):
    """|E[Sxy]| / sqrt(E[Sxx] E[Syy]) averaged over the frequency bins of the band (the definition MNE-Connectivity
    calls 'coh'). EEG Studio's own coherence is the SQUARED version; this helper exists only for the comparison."""
    X = _band_cross_spectra(np.asarray(data, float), sfreq, fmin, fmax)
    n_ep = X.shape[0]
    S = np.einsum("eif,ejf->ijf", X, X.conj()) / n_ep
    d = np.real(np.einsum("iif->if", S))
    m = (np.abs(S) / np.sqrt(d[:, None, :] * d[None, :, :] + 1e-30)).mean(-1)
    np.fill_diagonal(m, 0.0)
    return m



def connectivity_checks(data, results, notes, band=(8.0, 13.0)):
    try:
        import mne
        from mne_connectivity import spectral_connectivity_epochs
    except ImportError:
        notes.append("mne / mne-connectivity not installed: connectivity comparison skipped")
        return
    n_ch = data.shape[1]
    info = mne.create_info(n_ch, FS, "eeg")
    epochs = mne.EpochsArray(data, info, verbose="ERROR")
    iu = np.triu_indices(n_ch, 1)
    def mne_mat(method, mode):
        con = spectral_connectivity_epochs(epochs, method=method, mode=mode, fmin=band[0], fmax=band[1],
                                           faverage=True, verbose="ERROR")
        d = np.asarray(con.get_data(output="dense")).squeeze()          # lower triangle filled
        d = d + d.T - np.diag(np.diag(d)) if np.allclose(np.triu(d, 1), 0) else d
        return d
    for name, ours_fn, method, kind in [
        ("magnitude-squared coherence 8-13 Hz (EEG Studio) vs MNE 'coh' (not squared): definitions differ",
         lambda: coherence_matrix(data, FS, *band), "coh", "close"),
        ("coherence magnitude 8-13 Hz (same definition as MNE 'coh')",
         lambda: coherence_magnitude_matrix(data, FS, *band), "coh", "close"),
        ("wPLI^2 debiased 8-13 Hz", lambda: wpli_debiased_matrix(data, FS, *band), "wpli2_debiased", "ranking"),
    ]:
        try:
            a = ours_fn()[iu]
            b = mne_mat(method, "fourier")[iu]
            m = agree(a, b)
            results.append(dict(measure=name, tool="mne-connectivity", tool_version=version_of("mne_connectivity"), kind=kind,
                                passed=bool(verdict(m, kind)), **m, error=""))
        except Exception:
            results.append(dict(measure=name, tool="mne-connectivity", tool_version=version_of("mne_connectivity"), kind=kind,
                                passed=False, n=0, pearson=np.nan, spearman=np.nan, median_abs_rel_diff=np.nan,
                                max_abs_rel_diff=np.nan, error=traceback.format_exc(limit=2).replace("\n", " | ")))


def hurst_diagnostic(notes, n=500, reps=40, hs=(0.3, 0.5, 0.7, 0.9)):
    """Series with KNOWN Hurst exponent (exact fractional Gaussian noise): which estimator tracks the truth?"""
    rows = []
    try:
        import neurokit2 as nk
    except ImportError:
        nk = None
    for h in hs:
        ours = [M.hurst_exponent(S.fgn(n, h, seed=1000 * int(h * 10) + i)) for i in range(reps)]
        row = {"true_H": h, "EEG_Studio_mean": float(np.mean(ours)), "EEG_Studio_sd": float(np.std(ours))}
        if nk is not None:
            try:
                theirs = [nk.fractal_hurst(S.fgn(n, h, seed=1000 * int(h * 10) + i))[0] for i in range(reps)]
                row.update({"NeuroKit2_mean": float(np.mean(theirs)), "NeuroKit2_sd": float(np.std(theirs))})
            except Exception:
                notes.append("hurst diagnostic (NeuroKit2) failed: " + traceback.format_exc(limit=1).replace("\n", " | "))
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs-dir", help="folder of *-epo.fif files (real data); default: synthetic epochs")
    ap.add_argument("--out", default="validation_results")
    a = ap.parse_args()
    data = load_epochs(a.epochs_dir) if a.epochs_dir else synthetic_epochs()
    notes, results = [], []
    single_channel_checks(data, results, notes)
    connectivity_checks(data, results, notes)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    import pandas as pd
    df = pd.DataFrame(results)
    df.to_csv(out / "results.csv", index=False)
    lines = ["# Validation report", "", f"Data: {'real epochs from ' + a.epochs_dir if a.epochs_dir else 'synthetic epochs'}; "
             f"shape {data.shape}; sfreq {FS} Hz", f"Thresholds: validation/thresholds.json (version {TH['version']})", "",
             "| measure | reference tool | version | rule | pearson | spearman | median rel diff | max rel diff | passed |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['measure']} | {r['tool']} | {r['tool_version']} | {r['kind']} | {r['pearson']:.4f} | {r['spearman']:.4f} | "
                     f"{r['median_abs_rel_diff']:.4g} | {r['max_abs_rel_diff']:.4g} | {'yes' if r['passed'] else 'NO'} |")
    errs = [r for r in results if r["error"]]
    if errs:
        lines += ["", "## Errors (send these back)", ""] + [f"- {r['measure']} / {r['tool']}: {r['error']}" for r in errs]
    if notes:
        lines += ["", "## Skipped"] + [f"- {n}" for n in notes]
    hd = hurst_diagnostic(notes)
    lines += ["", f"## Hurst exponent on series with known H (fractional Gaussian noise, n=500, 40 series each)", "",
              "| true H | EEG Studio mean (sd) | NeuroKit2 mean (sd) |", "|---|---|---|"]
    for r in hd:
        nkc = f"{r['NeuroKit2_mean']:.3f} ({r['NeuroKit2_sd']:.3f})" if "NeuroKit2_mean" in r else "n/a"
        lines.append(f"| {r['true_H']} | {r['EEG_Studio_mean']:.3f} ({r['EEG_Studio_sd']:.3f}) | {nkc} |")
    lines += ["", "A failure is not automatically a bug: explain it (definition, windowing, estimator) before judging."]
    (out / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
