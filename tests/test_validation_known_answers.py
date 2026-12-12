"""Phase 2: known-answer and independent-implementation checks (numpy only; run in CI).

Thresholds come from validation/thresholds.json, which was fixed before the results were looked at."""
import json
from pathlib import Path

import numpy as np
import pytest

from eeg_studio.core import measures as M
from eeg_studio.core.connectivity_extra import coherence_matrix, wpli_debiased_matrix
from eeg_studio.core.measures_extra import permutation_entropy, sample_entropy
from validation import reference_defs as R
from validation import synthetic as S

TH = json.loads((Path(__file__).resolve().parents[1] / "validation" / "thresholds.json").read_text())
KA = TH["known_answer"]
FS = 250


def test_perm_entropy_white_noise_near_one():
    assert permutation_entropy(S.white(5000), order=3) >= KA["white_noise_perm_entropy_min"]


def test_perm_entropy_matches_independent_definition():
    x = S.white(600, seed=3)
    assert permutation_entropy(x, order=3) == pytest.approx(R.permutation_entropy_ref(x, 3), rel=TH["exact"]["max_abs_rel_diff"])


def test_sample_entropy_matches_independent_definition():
    x = S.white(300, seed=4)
    assert sample_entropy(x, 2, 0.2) == pytest.approx(R.sample_entropy_ref(x, 2, 0.2), rel=TH["exact"]["max_abs_rel_diff"])


def test_sample_entropy_regular_signal_lower_than_noise():
    assert sample_entropy(S.sine(1000, FS), 2, 0.2) < sample_entropy(S.white(1000), 2, 0.2)


def test_petrosian_and_katz_match_independent_definitions():
    x = S.brownian(800, seed=5)
    assert M.petrosian_fd(x) == pytest.approx(R.petrosian_fd_ref(x), rel=1e-9)
    assert M.katz_fd(x) == pytest.approx(R.katz_fd_ref(x), rel=1e-9)


def test_higuchi_known_dimensions():
    lo, hi = KA["white_noise_higuchi_fd"]
    assert lo <= M.higuchi_fd(S.white(4000), kmax=10) <= hi
    lo, hi = KA["brownian_higuchi_fd"]
    assert lo <= M.higuchi_fd(S.brownian(4000), kmax=10) <= hi
    assert M.higuchi_fd(S.sine(4000, FS, 2.0), kmax=10) <= KA["sine_higuchi_fd_max"]


def test_spectral_entropy_white_noise_theory():
    # periodogram bins of white noise are ~exponential: normalised entropy = 1 - (1 - euler_gamma)/ln(n_bins)
    x = S.white(20000, seed=6)
    n_bins = len(x) // 2 + 1
    theory = 1 - (1 - np.euler_gamma) / np.log(n_bins)
    assert M.spectral_entropy(x, FS) == pytest.approx(theory, abs=KA["white_noise_spectral_entropy_abs_tol"])
    assert M.spectral_entropy(S.sine(20000, FS, 10.0), FS) < 0.3


def test_hjorth_sine_without_fs_is_per_sample_angular_frequency():
    f = 10.0
    out = M.hjorth_parameters(S.sine(5000, FS, f))
    assert out["Hjorth_Mobility"] == pytest.approx(2 * np.pi * f / FS, rel=0.01)
    assert out["Hjorth_Complexity"] == pytest.approx(1.0, abs=0.01)


def test_hjorth_with_fs_returns_angular_frequency_per_second():
    """Recorded finding: with fs given the mobility of a sine is 2*pi*f (rad/s), not f in Hz (the docstring says Hz)."""
    f = 10.0
    out = M.hjorth_parameters(S.sine(5000, FS, f), fs=FS)
    assert out["Hjorth_Mobility"] == pytest.approx(2 * np.pi * f, rel=0.01)


def test_coherence_equal_snr_is_quarter():
    c = coherence_matrix(S.shared_source_epochs(), FS, 5.0, 45.0)
    assert c[0, 1] == pytest.approx(0.25, abs=KA["coherence_equal_snr_abs_tol"])


def test_wpli_ignores_zero_lag_mixture_and_detects_lag():
    z = wpli_debiased_matrix(S.zero_lag_mixture_epochs(), FS, 5.0, 45.0)
    assert abs(z[0, 1]) <= KA["zero_lag_wpli_abs_max"]
    lag = wpli_debiased_matrix(S.lagged_epochs(lag=3), FS, 5.0, 45.0)
    assert lag[0, 1] >= KA["lagged_wpli_min"]


def test_coherence_is_high_for_zero_lag_mixture():
    """Why coherence alone is not enough: volume conduction inflates it, wPLI does not."""
    c = coherence_matrix(S.zero_lag_mixture_epochs(), FS, 5.0, 45.0)
    assert c[0, 1] > 0.3
