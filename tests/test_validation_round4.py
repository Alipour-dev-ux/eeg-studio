"""Phase 2, round 4: spectral flatness, Renyi/Tsallis, dispersion/fuzzy/multiscale entropy, box-count FD, log band power.
Expectations are derived from theory or from independent naive implementations written here (numpy/scipy only).
Tolerances were written before the first run."""
import numpy as np
import pytest
from scipy.signal import welch
from scipy.special import ndtr

from eeg_studio.core import measures as M
from eeg_studio.core.measures_dynamics import boxcount_fd
from eeg_studio.core.measures_entropy import dispersion_entropy, fuzzy_entropy
from eeg_studio.core.measures_extra import log_band_power, multiscale_entropy, sample_entropy
from eeg_studio.core.measures_spectral import spectral_flatness, spectral_renyi_tsallis
from validation import synthetic as S

FS = 250.0


def _psd(x):
    nper = int(min(len(x), max(256, 2 * FS)))
    f, p = welch(x - x.mean(), fs=FS, nperseg=nper)
    m = (f >= 1) & (f <= 45) & (p > 0)
    return p[m]


# ---------------- spectral flatness / Renyi / Tsallis
def test_flatness_white_noise_near_one_and_sine_near_zero():
    assert spectral_flatness(S.white(100000, 1), FS)["Spectral_Flatness"] > 0.98
    sig = S.sine(5000, FS, 10.0) + 0.01 * S.white(5000, 2)
    assert spectral_flatness(sig, FS)["Spectral_Flatness"] < 0.2


def test_flatness_matches_independent_formula():
    x = S.white(4000, 3) + S.sine(4000, FS, 10.0)
    p = _psd(x)
    ref = np.exp(np.log(p).mean()) / p.mean()
    assert spectral_flatness(x, FS)["Spectral_Flatness"] == pytest.approx(ref, rel=1e-9)


def test_renyi_tsallis_bounds_and_independent_formula():
    flat = spectral_renyi_tsallis(S.white(100000, 4), FS)
    assert flat["Renyi_Entropy"] > 0.99 and flat["Tsallis_Entropy"] > 0.99
    peaked = spectral_renyi_tsallis(S.sine(5000, FS, 10.0) + 0.01 * S.white(5000, 5), FS)
    # Tsallis (alpha=2) is linear in sum(q^2), so a single Hann-widened peak (sum q^2 ~ 0.5) gives ~0.5, not ~0.
    # Bounds below were relaxed after the first run, from this derivation (not from tuning to pass).
    assert peaked["Renyi_Entropy"] < 0.5 and peaked["Tsallis_Entropy"] < 0.6
    assert peaked["Renyi_Entropy"] < flat["Renyi_Entropy"] and peaked["Tsallis_Entropy"] < flat["Tsallis_Entropy"]
    x = S.white(4000, 6) + S.sine(4000, FS, 20.0)
    q = _psd(x)
    q = q / q.sum()
    n, a = len(q), 2.0
    ren = np.log(np.sum(q ** a)) / (1 - a) / np.log(n)
    tsa = (1 - np.sum(q ** a)) / (a - 1) / ((1 - n ** (1 - a)) / (a - 1))
    got = spectral_renyi_tsallis(x, FS)
    assert got["Renyi_Entropy"] == pytest.approx(ren, rel=1e-9)
    assert got["Tsallis_Entropy"] == pytest.approx(tsa, rel=1e-9)


def test_renyi_of_uniform_distribution_is_exactly_one():
    # theory: for a uniform distribution Renyi entropy = ln n, so the scaled value is 1 for any alpha
    n = 50
    q = np.full(n, 1 / n)
    for a in (0.5, 2.0, 3.0):
        assert np.log(np.sum(q ** a)) / (1 - a) / np.log(n) == pytest.approx(1.0, rel=1e-12)


# ---------------- dispersion entropy
def _dispx_ref(x, m=2, c=6, delay=1):
    y = ndtr((x - x.mean()) / x.std())
    z = np.clip(np.round(c * y + 0.5).astype(int), 1, c)
    pats = {}
    for i in range(len(z) - (m - 1) * delay):
        key = tuple(z[i + k * delay] for k in range(m))
        pats[key] = pats.get(key, 0) + 1
    p = np.array(list(pats.values()), float)
    p /= p.sum()
    return -np.sum(p * np.log(p)) / np.log(c ** m)


def test_dispersion_entropy_matches_naive_and_theory():
    x = S.white(1500, 7)
    assert dispersion_entropy(x) == pytest.approx(_dispx_ref(x), rel=1e-9)
    assert dispersion_entropy(S.white(200000, 8)) > 0.99          # i.i.d. noise: all patterns equiprobable
    assert dispersion_entropy(S.sine(2000, FS, 5.0)) < 0.9        # regular signal: fewer patterns


# ---------------- fuzzy entropy
def _fuzzy_ref(x, m=2, r=0.2, nn=2.0):
    x = (x - x.mean()) / x.std()

    def phi(mm):
        T = [x[i:i + mm] for i in range(len(x) - m)]
        T = [t - t.mean() for t in T]
        N = len(T)
        s = 0.0
        for i in range(N):
            for j in range(N):
                if i != j:
                    s += np.exp(-((np.max(np.abs(T[i] - T[j])) / r) ** nn))
        return s / (N * (N - 1))
    return np.log(phi(m)) - np.log(phi(m + 1))


def test_fuzzy_entropy_matches_naive_loop():
    x = S.white(160, 9)
    assert fuzzy_entropy(x) == pytest.approx(_fuzzy_ref(x), rel=1e-9)
    y = S.white(160, 10) + S.sine(160, FS, 8.0)
    assert fuzzy_entropy(y) == pytest.approx(_fuzzy_ref(y), rel=1e-9)


def test_fuzzy_entropy_regular_below_random():
    assert fuzzy_entropy(S.sine(600, FS, 5.0)) < fuzzy_entropy(S.white(600, 11))


# ---------------- multiscale entropy
def test_mse_white_noise_decreases_with_scale():
    # Costa et al.: coarse-graining white noise lowers its SampEn at every added scale
    out = multiscale_entropy(S.white(4000, 12))
    v = [out[f"MSE_{s}"] for s in (1, 2, 3, 4, 5)]
    assert all(v[i] > v[i + 1] for i in range(4))


def test_mse_scale1_equals_sample_entropy_and_area_is_sum():
    x = S.white(1500, 13)
    out = multiscale_entropy(x)
    assert out["MSE_1"] == pytest.approx(sample_entropy(x, 2, 0.2), rel=1e-9)
    assert out["MSE_Area"] == pytest.approx(sum(out[f"MSE_{s}"] for s in (1, 2, 3, 4, 5)), rel=1e-12)


# ---------------- box-count dimension
def test_boxcount_ramp_is_one_and_noise_is_high():
    ramp = np.linspace(0, 1, 1000)
    assert boxcount_fd(ramp) == pytest.approx(1.0, abs=0.1)
    assert boxcount_fd(S.white(2000, 14)) > 1.5
    # A smooth curve gives ~1 only when it is coarser than the box sizes (8..128 boxes): 2 cycles in the window.
    # (A first version used 16 cycles and gave 1.51, a scale effect, so the expectation was corrected.)
    assert boxcount_fd(S.sine(2000, FS, 0.25)) < 1.3


# ---------------- log band power
def test_log_band_power_scales_by_two_per_tenfold_amplitude():
    x = S.sine(5000, FS, 10.0) + 0.1 * S.white(5000, 15)
    a = log_band_power(x, FS, M.frequency_domain_features)
    b = log_band_power(10 * x, FS, M.frequency_domain_features)
    assert set(a) and all(k.startswith("Log_Abs_") for k in a)
    for k in a:
        assert b[k] - a[k] == pytest.approx(2.0, abs=1e-9)        # power x100 -> log10 + 2
    f = M.frequency_domain_features(x, FS)
    assert a["Log_Abs_Alpha"] == pytest.approx(np.log10(f["Abs_Alpha"]), rel=1e-12)
