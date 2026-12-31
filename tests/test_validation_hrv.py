"""HRV from an ECG channel (eeg_studio.core.hrv): known-answer checks (numpy and scipy only; run in CI). Issue #8, part 1.

The test ECG repeats one fixed beat shape at known, sample-exact times, so every R peak and RR interval is known. A detector
that treats every beat the same way must return every RR interval exactly; a constant offset between the detected and the
true R peak cancels in RR. Limits: validation/thresholds.json -> 'hrv' and 'exact' (fixed before these tests were first run).
The comparison with NeuroKit2 is validation/compare_hrv.py (run on your own machine)."""
import json
from pathlib import Path

import numpy as np
import pytest

from eeg_studio.core import hrv as H
from validation import reference_defs as R
from validation import synthetic as S
from validation.compare_hrv import match_peaks

TH = json.loads((Path(__file__).resolve().parents[1] / "validation" / "thresholds.json").read_text())
K = TH["hrv"]
EXACT = TH["exact"]["max_abs_rel_diff"]
RATES = (250.0, 500.0, 1000.0)


def _rr_known(n_intervals, fs, seed=0):
    """RR intervals in samples: mean 0.8 s, a component every 5 beats (about 0.25 Hz, breathing), a slower one every 12.5
    beats (about 0.1 Hz) and small seeded noise, all inside EEG Studio's plausible range (0.3-2.0 s). The intervals are on
    a 4 ms grid at every rate, so no successive difference is exactly 50 ms (the pNN50 threshold)."""
    k = np.arange(n_intervals)
    rr = 0.8 + 0.04 * np.sin(2 * np.pi * k / 5) + 0.02 * np.sin(2 * np.pi * k / 12.5 + 1.0)
    rr = rr + 0.015 * np.random.default_rng(seed).standard_normal(n_intervals)
    return np.round(rr * 250).astype(int) * int(fs // 250)


def _ecg(rr, fs):
    beats = int(fs) + np.concatenate([[0], np.cumsum(rr)])        # first beat 1 s in; 1 s of signal after the last one
    return S.ecg_known_beats(beats, int(beats[-1] + fs), fs), beats


@pytest.mark.parametrize("fs", RATES)
def test_r_peaks_found_at_the_known_beats(fs):
    ecg, beats = _ecg(_rr_known(375, fs), fs)
    r = H.detect_r_peaks(ecg, fs)
    assert len(r) == len(beats)
    assert np.max(np.abs(r - beats)) <= K["known_answer_peak_tol_samples"]


@pytest.mark.parametrize("fs", RATES)
def test_rr_intervals_recovered_exactly(fs):
    ecg, beats = _ecg(_rr_known(375, fs), fs)
    r = H.detect_r_peaks(ecg, fs)
    assert len(r) == len(beats)
    assert np.max(np.abs(np.diff(r) - np.diff(beats))) <= K["known_answer_rr_max_abs_err_samples"]


@pytest.mark.parametrize("fs", RATES)
def test_time_domain_hrv_matches_the_published_definitions(fs):
    rr = _rr_known(375, fs)
    out = H.hrv_from_ecg(_ecg(rr, fs)[0], fs)
    rr_ms = rr / fs * 1000
    assert out["HR_Mean"] == pytest.approx(60000.0 / np.mean(rr_ms), rel=EXACT)
    assert out["HRV_SDNN"] == pytest.approx(R.sdnn_ref(rr_ms), rel=EXACT)
    assert out["HRV_RMSSD"] == pytest.approx(R.rmssd_ref(rr_ms), rel=EXACT)
    assert out["HRV_pNN50"] == pytest.approx(R.pnn50_ref(rr_ms, per="differences"), rel=EXACT)


def test_regular_rhythm_has_zero_variability():
    fs = 250.0
    out = H.hrv_from_ecg(_ecg(np.full(150, 200), fs)[0], fs)              # 0.8 s every beat: 75 bpm
    assert out["HR_Mean"] == pytest.approx(75.0, rel=EXACT)
    for k in ("HRV_SDNN", "HRV_RMSSD", "HRV_pNN50"):
        assert out[k] == pytest.approx(0.0, abs=1e-9)


def test_pnn50_is_divided_by_the_number_of_successive_differences():
    """One 0.9 s interval in a regular 0.8 s rhythm gives exactly two successive differences above 50 ms. EEG Studio divides
    NN50 by the number of successive differences (N - 1); the Task Force wording and NeuroKit2 divide by the intervals (N)."""
    fs = 250.0
    rr = np.full(120, 200)
    rr[60] = 225
    out = H.hrv_from_ecg(_ecg(rr, fs)[0], fs)
    n = len(rr)
    assert out["HRV_pNN50"] == pytest.approx(100.0 * 2 / (n - 1), rel=EXACT)
    assert R.pnn50_ref(rr / fs * 1000, per="intervals") == pytest.approx(100.0 * 2 / n, rel=EXACT)


def test_match_peaks_pairs_each_reference_beat_once():
    m = match_peaks([102, 310, 700, 701], [100, 300, 500, 702], fs=250.0, window_ms=150.0)
    assert (m["tp"], m["fn"], m["fp"]) == (3, 1, 1)                      # 500 has no partner; 700 is left over
    assert m["diffs_ms"].tolist() == pytest.approx([8.0, 40.0, -4.0])
