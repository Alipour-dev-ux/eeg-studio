"""Phase 2, round 2: more measures checked against theory and independent definitions (numpy/scipy only; runs in CI).
Thresholds: validation/thresholds.json -> known_answer_round2 (derived from theory before the tests were run)."""
import json
from pathlib import Path

import numpy as np
import pytest

from eeg_studio.core import measures as M
from eeg_studio.core.measures_dynamics import sevcik_fd
from eeg_studio.core.measures_entropy import approximate_entropy
from validation import reference_defs as R
from validation import synthetic as S

K = json.loads((Path(__file__).resolve().parents[1] / "validation" / "thresholds.json").read_text())["known_answer_round2"]
FS = 250.0


def test_band_power_of_white_noise_follows_theory():
    sigma2 = 4.0
    x = np.sqrt(sigma2) * S.white(60000, seed=11)
    f = M.frequency_domain_features(x, FS)
    for band, (lo, hi) in {"Alpha": (8, 13), "Beta": (13, 30), "Theta": (4, 8)}.items():
        assert f[f"Abs_{band}"] == pytest.approx(sigma2 * (hi - lo) / (FS / 2), rel=K["band_power_white_noise_rel_tol"])
        assert f[f"Rel_{band}"] == pytest.approx((hi - lo) / 45.0, rel=K["band_power_white_noise_rel_tol"] + 0.05)


def test_band_power_of_sine_is_half_amplitude_squared():
    a = 3.0
    f = M.frequency_domain_features(a * S.sine(20000, FS, 10.0), FS)
    assert f["Abs_Alpha"] == pytest.approx(a * a / 2, rel=K["band_power_sine_rel_tol"])
    assert f["Rel_Alpha"] > 0.95


def test_iaf_and_sef_known_answers():
    x = S.sine(20000, FS, 10.0) + 0.05 * S.white(20000, seed=12)
    iaf = M.individual_alpha_frequency(x, FS)
    assert iaf["IAF_Peak"] == pytest.approx(10.0, abs=K["iaf_sine_abs_tol_hz"])
    assert iaf["IAF_CoG"] == pytest.approx(10.0, abs=K["iaf_sine_abs_tol_hz"])
    s = M.spectral_edge_frequency(S.white(40000, seed=13), FS)
    assert s["SEF90"] == pytest.approx(0.90 * FS / 2, abs=K["sef_white_noise_abs_tol_hz"])
    assert s["SEF95"] == pytest.approx(0.95 * FS / 2, abs=K["sef_white_noise_abs_tol_hz"])


def test_zero_crossing_rate_of_sine():
    assert M.zero_crossing_rate(S.sine(5000, FS, 10.0) + 1e-9) == pytest.approx(2 * 10.0 / FS, abs=K["zcr_sine_abs_tol"])


def test_line_length_energy_statistics_known_values():
    x = np.tile([0.0, 1.0], 50)
    assert M.line_length(x) == pytest.approx(99.0) and M.morphological_length(x) == pytest.approx(99.0)
    assert M.line_length(x, normalize=True, sfreq=FS) == pytest.approx(99.0 / 100 * FS)
    assert M.signal_energy(np.ones(37)) == pytest.approx(37.0)
    u = np.random.default_rng(14).uniform(-1, 1, 200000)
    st = M.statistical_features(u)
    assert st["Variance"] == pytest.approx(1 / 3, rel=0.02) and abs(st["Skewness"]) < 0.02
    assert st["Kurtosis"] == pytest.approx(-1.2, abs=K["uniform_kurtosis_abs_tol"])        # excess kurtosis of a uniform distribution
    assert st["RMS"] ** 2 == pytest.approx(st["Variance"] + st["Mean"] ** 2, rel=1e-9)


def test_tkeo_matches_definition_and_sine_theory():
    x = S.white(400, seed=15)
    mean, mx = R.tkeo_ref(x)
    out = M.tkeo(x)
    assert out["TKEo_Mean"] == pytest.approx(mean, rel=1e-9) and out["TKEo_Max"] == pytest.approx(mx, rel=1e-9)
    a, f = 2.0, 10.0
    w = 2 * np.pi * f / FS
    assert M.tkeo(a * S.sine(5000, FS, f))["TKEo_Mean"] == pytest.approx(a * a * np.sin(w) ** 2, rel=K["tkeo_sine_rel_tol"])


def test_approximate_entropy_matches_independent_definition():
    x = S.white(200, seed=16)
    assert approximate_entropy(x) == pytest.approx(R.approximate_entropy_ref(x), rel=1e-9)
    assert approximate_entropy(S.sine(300, FS, 5.0) + 0.01 * S.white(300, seed=17)) < approximate_entropy(S.white(300, seed=18))


def test_sevcik_matches_definition():
    x = S.brownian(600, seed=19)
    assert sevcik_fd(x) == pytest.approx(R.sevcik_fd_ref(x), rel=1e-9)


def test_dfa_and_hurst_known_exponents():
    lo, hi = K["dfa_white_noise"]
    assert lo <= M.detrended_fluctuation_original(S.white(6000, seed=20)) <= hi
    lo, hi = K["dfa_brownian"]
    assert lo <= M.detrended_fluctuation_original(S.brownian(6000, seed=21)) <= hi
    lo, hi = K["hurst_white_noise"]
    assert lo <= M.hurst_exponent(S.white(8192, seed=22)) <= hi


def test_lempel_ziv_matches_independent_parsing_and_extremes():
    x = S.white(300, seed=23)
    bits = (x > np.median(x)).astype(int)
    c_ref = R.lz_binary_ref(bits)
    n = len(bits)
    assert M.lempel_ziv_complexity(x) == pytest.approx(c_ref * np.log2(n) / n, rel=0.05)    # parsing conventions differ by at most one component
    lo, hi = K["lz_random_normalized"]
    assert lo <= M.lempel_ziv_complexity(S.white(4000, seed=24)) <= hi
    assert M.lempel_ziv_complexity(S.sine(4000, FS, 3.0)) < K["lz_sine_max"]


@pytest.mark.parametrize("h", [0.3, 0.5, 0.7, 0.9])
def test_hurst_tracks_known_exponent_of_fractional_gaussian_noise(h):
    est = np.mean([M.hurst_exponent(S.fgn(8192, h, seed=i)) for i in range(20)])
    assert est == pytest.approx(h, abs=K["hurst_fgn_mean_abs_tol"])
