"""HRV from an ECG channel (eeg_studio.core.hrv) against NeuroKit2. Issue #8, part 1; no EEG Studio value is changed.

    pip install neurokit2
    python -m validation.compare_hrv --out validation_results

Signals: synthetic ECG from NeuroKit2's ECGSYN model (McSharry et al., 2003): 24 recordings of 300 s at 250 Hz, mean heart
rate 55, 70, 85 or 100 bpm, heart-rate SD 2, 5 or 8 bpm, two seeds, NeuroKit2's default noise. No real ECG is used here.
The recordings, the rows and the agreement class of every row were written down before the first run; the limits are in
validation/thresholds.json ('exact', 'close' and 'hrv', version 3).

1. Same R peaks: EEG Studio's peaks are passed to nk.hrv_time, so only the formulas are compared ('exact').
   NeuroKit2's source divides NN50 by the number of RR intervals (N, as the Task Force 1996 text reads); EEG Studio divides
   by the number of successive differences (N - 1), so the pNN50 row is expected to fail. The [matched] row multiplies
   NeuroKit2's value by N / (N - 1). Both rows were written after reading NeuroKit2's source and before the first run.
2. Each tool's own R peaks: detect_r_peaks against nk.ecg_peaks(nk.ecg_clean(...)) (method 'neurokit', no artefact
   correction). Beats are paired within the ANSI/AAMI EC57 window (150 ms); the HRV values use the 'close' rule.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

FS = 250.0
DURATION_S = 300
HEART_RATES = (55, 70, 85, 100)
HEART_RATE_SDS = (2, 5, 8)
SEEDS = (1, 2)
KEYS = ("HR_Mean", "HRV_SDNN", "HRV_RMSSD", "HRV_pNN50")
HRV_TH = json.loads(Path(__file__).with_name("thresholds.json").read_text())["hrv"]


def match_peaks(ours, ref, fs, window_ms=HRV_TH["r_peak_match_window_ms"]):
    """Pairs each reference beat, in time order, with the nearest unpaired detected beat within +/- window_ms.
    Returns the paired beats (tp), reference beats left unpaired (fn), detected beats left unpaired (fp) and the timing
    differences detected - reference of the pairs in ms."""
    ours, ref = np.sort(np.asarray(ours, float)), np.sort(np.asarray(ref, float))
    w = window_ms / 1000.0 * fs
    used = np.zeros(len(ours), bool)
    diffs = []
    for r in ref:
        j = int(np.searchsorted(ours, r))
        cand = [k for k in (j - 1, j) if 0 <= k < len(ours) and not used[k] and abs(ours[k] - r) <= w]
        if cand:
            k = min(cand, key=lambda k: abs(ours[k] - r))
            used[k] = True
            diffs.append((ours[k] - r) / fs * 1000.0)
    tp = len(diffs)
    return dict(tp=tp, fn=len(ref) - tp, fp=len(ours) - tp, diffs_ms=np.asarray(diffs, float))


def recordings(fs=FS):
    import neurokit2 as nk
    for hr in HEART_RATES:
        for sd in HEART_RATE_SDS:
            for seed in SEEDS:
                ecg = nk.ecg_simulate(duration=DURATION_S, sampling_rate=fs, heart_rate=hr, heart_rate_std=sd,
                                      method="ecgsyn", random_state=seed)
                yield f"HR {hr} bpm, SD {sd} bpm, seed {seed}", np.asarray(ecg, float)


def nk_r_peaks(ecg, fs):
    import neurokit2 as nk
    clean = nk.ecg_clean(ecg, sampling_rate=fs, method="neurokit")
    _, info = nk.ecg_peaks(clean, sampling_rate=fs, method="neurokit", correct_artifacts=False)
    return np.asarray(info["ECG_R_Peaks"], int)


def nk_hrv(peaks, fs):
    import neurokit2 as nk
    t = nk.hrv_time(peaks, sampling_rate=fs).iloc[0]
    return {"HR_Mean": 60000.0 / t["HRV_MeanNN"], "HRV_SDNN": t["HRV_SDNN"], "HRV_RMSSD": t["HRV_RMSSD"],
            "HRV_pNN50": t["HRV_pNN50"]}


def run(fs=FS):
    from eeg_studio.core import hrv as H
    from validation import compare_external as C

    vals = {src: {k: [] for k in KEYS} for src in ("eeg_studio", "nk_same_peaks", "nk_own_peaks")}
    n_rr, diffs, per_rec = [], [], []
    for label, ecg in recordings(fs):
        ours, theirs = H.detect_r_peaks(ecg, fs), nk_r_peaks(ecg, fs)
        m = match_peaks(ours, theirs, fs)
        rr = np.diff(ours) / fs
        n_rr.append(len(rr))
        diffs.append(m["diffs_ms"])
        rec = dict(recording=label, beats_eeg_studio=len(ours), beats_neurokit2=len(theirs), paired=m["tp"],
                   missed=m["fn"], extra=m["fp"],
                   median_abs_timing_ms=float(np.median(np.abs(m["diffs_ms"]))) if m["tp"] else np.nan,
                   rr_outside_0_3_to_2_s=int(np.sum((rr <= 0.3) | (rr >= 2.0))))
        for src, d in (("eeg_studio", H.hrv_from_ecg(ecg, fs)), ("nk_same_peaks", nk_hrv(ours, fs)),
                       ("nk_own_peaks", nk_hrv(theirs, fs))):
            for k in KEYS:
                vals[src][k].append(float(d[k]))
                rec[f"{k} [{src}]"] = float(d[k])
        per_rec.append(rec)

    v = {s: {k: np.asarray(x, float) for k, x in d.items()} for s, d in vals.items()}
    n = np.asarray(n_rr, float)

    def row(name, a, b, kind):
        m = C.agree(a, b)
        return dict(measure=name, tool="neurokit2", kind=kind, passed=bool(C.verdict(m, kind)), **m)

    rows = [row(f"{k}, same R peaks", v["eeg_studio"][k], v["nk_same_peaks"][k], "exact") for k in KEYS]
    rows.append(row("[matched] HRV_pNN50, same R peaks, NeuroKit2 x N/(N-1)", v["eeg_studio"]["HRV_pNN50"],
                    v["nk_same_peaks"]["HRV_pNN50"] * n / (n - 1), "exact"))
    rows += [row(f"{k}, each tool's own R peaks", v["eeg_studio"][k], v["nk_own_peaks"][k], "close") for k in KEYS]

    tp, fn, fp = (sum(r[c] for r in per_rec) for c in ("paired", "missed", "extra"))
    timing = float(np.median(np.abs(np.concatenate(diffs)))) if tp else float("nan")
    for name, value, limit, ok in (
            ("R peaks: sensitivity (share of NeuroKit2's beats paired)", tp / (tp + fn),
             HRV_TH["r_peak_sensitivity_min"], tp / (tp + fn) >= HRV_TH["r_peak_sensitivity_min"]),
            ("R peaks: positive predictive value (share of EEG Studio's beats paired)", tp / (tp + fp),
             HRV_TH["r_peak_ppv_min"], tp / (tp + fp) >= HRV_TH["r_peak_ppv_min"]),
            ("R peaks: median |timing difference| in ms", timing, HRV_TH["r_peak_timing_median_abs_ms_max"],
             timing <= HRV_TH["r_peak_timing_median_abs_ms_max"])):
        rows.append(dict(measure=name, tool="neurokit2", kind="hrv", passed=bool(ok), n=tp + fn, value=value, limit=limit))
    return rows, per_rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="validation_results")
    a = ap.parse_args(argv)
    import neurokit2 as nk
    import pandas as pd
    import scipy
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, per_rec = run()
    d, r = pd.DataFrame(rows), pd.DataFrame(per_rec)
    d.to_csv(out / "results_hrv.csv", index=False)
    r.to_csv(out / "recordings_hrv.csv", index=False)
    print(f"NeuroKit2 {nk.__version__}, NumPy {np.__version__}, SciPy {scipy.__version__}")
    print(d.to_string(index=False))


if __name__ == "__main__":
    main()
