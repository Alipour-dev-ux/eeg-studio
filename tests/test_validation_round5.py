"""Phase 2, round 5 (all remaining measures): dynamics, spectral, connectivity and the remaining graph metrics.
Every expectation comes from theory or from a property that follows from the definition. Expectations were written before the first run;
any later change is marked 'CHANGED AFTER FIRST RUN' in the comment next to it (see validation/README.md)."""
import numpy as np
import pytest
from scipy.signal import butter, sosfiltfilt

from eeg_studio.core.connectivity import pn_eeg_plv
from eeg_studio.core.connectivity_extra import aec_orth_matrix, pac_modulation_index
from eeg_studio.core.connectivity_more import (mutual_information_matrix, pac_mvl, pac_plv, pdc_dtf_matrices,
                                               s_estimator, sync_likelihood_matrix, symbolic_te_matrix)
from eeg_studio.core.graph import compute_graph_selected
from eeg_studio.core.measures import correlation_dimension, largest_lyapunov_exponent
from eeg_studio.core.measures_dynamics import mfdfa, rqa
from eeg_studio.core.measures_spectral import (dwt_decompose, dwt_features, emd_features, iaf_bands,
                                               multitaper_band_power, multitaper_psd)
from validation import synthetic as S

FS = 250.0


def _tr(y, x):
    return float(np.trapezoid(y, x)) if hasattr(np, "trapezoid") else float(np.trapz(y, x))


def _bp(x, lo, hi, fs=FS):
    return sosfiltfilt(butter(4, [lo / (fs / 2), hi / (fs / 2)], btype="band", output="sos"), x, axis=-1)


# ============================================================ multifractal DFA, RQA
def test_mfdfa_exponents_follow_theory():
    assert mfdfa(S.white(8000, 1))["MFDFA_h2"] == pytest.approx(0.5, abs=0.1)            # white noise
    assert mfdfa(S.fgn(8000, 0.7, 2))["MFDFA_h2"] == pytest.approx(0.7, abs=0.1)         # fGn: DFA exponent = H
    assert mfdfa(S.brownian(8000, 3))["MFDFA_h2"] == pytest.approx(1.5, abs=0.15)        # integrated noise: H + 1


def test_mfdfa_monofractal_has_narrow_width():
    assert mfdfa(S.white(8000, 4))["MFDFA_width"] < 0.5


def test_rqa_periodic_more_deterministic_than_noise():
    sine = rqa(S.sine(600, FS, 7.0))
    noise = rqa(S.white(600, 5))
    assert sine["RQA_DET"] > 0.95
    assert sine["RQA_DET"] > noise["RQA_DET"] + 0.3
    assert sine["RQA_L"] > noise["RQA_L"]


# ============================================================ chaos measures
def _logistic(n, r=4.0, x0=0.3, burn=200):
    x = np.empty(n + burn)
    x[0] = x0
    for i in range(1, n + burn):
        x[i] = r * x[i - 1] * (1 - x[i - 1])
    return x[burn:]


def test_lyapunov_logistic_map_is_ln2():
    # exact value for r=4: ln 2 = 0.693 per iteration (fs = 1)
    lam = largest_lyapunov_exponent(_logistic(3000), m=2, tau=1, fs=1.0)
    assert lam == pytest.approx(np.log(2), abs=0.2)


def test_lyapunov_sine_near_zero():
    assert abs(largest_lyapunov_exponent(S.sine(3000, FS, 7.0), m=3, tau=5, fs=1.0)) < 0.1


def _lorenz_x(n, dt=0.02, sub=1):
    def f(s):
        x, y, z = s
        return np.array([10 * (y - x), x * (28 - z) - y, x * y - 8 / 3 * z])
    s = np.array([1.0, 1.0, 1.0])
    out = []
    for i in range(n * sub + 2000):
        k1 = f(s); k2 = f(s + dt / 2 * k1); k3 = f(s + dt / 2 * k2); k4 = f(s + dt * k3)
        s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if i >= 2000 and (i - 2000) % sub == 0:
            out.append(s[0])
    return np.array(out)


def _henon(n=3000, a=1.4, b=0.3):
    x, y, out = 0.1, 0.1, np.zeros(n + 200)
    for i in range(n + 200):
        x, y = 1 - a * x * x + y, b * x
        out[i] = x
    return out[200:]


def test_correlation_dimension_known_attractors():
    assert correlation_dimension(_henon()) == pytest.approx(1.22, abs=0.3)               # published D2 of the Henon map: 1.22
    assert correlation_dimension(_lorenz_x(2000)) == pytest.approx(2.05, abs=0.5)         # published D2 of Lorenz: 2.05 (we got 1.75)


def test_correlation_dimension_white_noise_has_no_scaling_region():
    v = correlation_dimension(S.white(2000, 26))
    assert np.isnan(v) or v > 3.0                                                         # observed: NaN (no scaling region at m = 10)


@pytest.mark.xfail(strict=True, reason="FINDING (13-14 Dec 2026): for a smooth periodic signal the fixed epsilon range includes the saturated "
                   "region, so D2 of a sine is about 0.29 instead of 1. The algorithm is kept identical to the original pipeline; documented as a limitation.")
def test_correlation_dimension_sine_is_one():
    assert correlation_dimension(S.sine(1500, FS, 7.0)) == pytest.approx(1.0, abs=0.4)


# ============================================================ spectral
def test_multitaper_integral_equals_variance_and_peak_location():
    x = 2.0 * S.white(4000, 6)
    f, p = multitaper_psd(x, FS)
    assert _tr(p, f) == pytest.approx(x.var(), rel=0.03)
    f, p = multitaper_psd(S.sine(2000, FS, 12.0) + 0.1 * S.white(2000, 7), FS)
    assert abs(f[np.argmax(p)] - 12.0) < 0.5


def test_multitaper_band_power_white_noise_theory():
    sigma2 = 4.0
    out = multitaper_band_power(np.sqrt(sigma2) * S.white(20000, 8), FS)
    assert out["MT_Abs_Alpha"] == pytest.approx(sigma2 * 5 / (FS / 2), rel=0.1)           # alpha 8-13 Hz
    assert out["MT_Rel_Alpha"] == pytest.approx(5 / 44.5, rel=0.1)                        # of 0.5-45 Hz


def test_iaf_bands_find_the_alpha_peak():
    x = S.sine(2500, FS, 10.5) + 0.5 * S.white(2500, 9)
    r = iaf_bands(x, FS)
    assert r["IAF_Found"] == 1.0 and abs(r["IAF_Used"] - 10.5) < 0.4
    flat = iaf_bands(S.white(2500, 10), FS)
    assert flat["IAF_Found"] == 0.0 and flat["IAF_Used"] == 10.0                           # fallback


def test_dwt_preserves_energy_and_places_frequencies():
    x = S.white(4096, 11)
    c = dwt_decompose(x, 5)
    assert sum(np.sum(a ** 2) for a in c) == pytest.approx(np.sum(x ** 2), rel=1e-9)       # orthogonal transform
    w = dwt_features(x, FS)
    assert w["DWT_Rel_D1"] == pytest.approx(0.5, abs=0.03) and w["DWT_Rel_D2"] == pytest.approx(0.25, abs=0.03)
    s10 = dwt_features(S.sine(4096, FS, 10.0), FS)                                        # D4 = 8-16 Hz
    assert max(s10, key=lambda k: s10[k] if k.startswith("DWT_Rel") else -1) == "DWT_Rel_D4"
    s40 = dwt_features(S.sine(4096, FS, 40.0), FS)                                        # D2 = 31-62 Hz
    assert max(s40, key=lambda k: s40[k] if k.startswith("DWT_Rel") else -1) == "DWT_Rel_D2"


def test_emd_separates_fast_and_slow_tones():
    t = np.arange(2000) / FS
    x = np.sin(2 * np.pi * 5 * t) + 0.5 * np.sin(2 * np.pi * 40 * t)
    r = emd_features(x, FS)
    assert r["EMD_F1"] == pytest.approx(40.0, abs=4.0)
    assert r["EMD_Rel_E1"] == pytest.approx(0.25 / 1.25, abs=0.1)                          # energy share of the 40 Hz tone


def test_specparam_recovers_aperiodic_exponent_when_installed():
    pytest.importorskip("specparam")
    from eeg_studio.core.measures_spectral import specparam_fit
    rng = np.random.default_rng(12)
    n = 2 ** 14
    f = np.fft.rfftfreq(n, 1 / FS)
    amp = np.zeros_like(f)
    amp[1:] = f[1:] ** (-1.5 / 2)                                                           # power ~ 1/f^1.5
    x = np.fft.irfft(amp * np.exp(2j * np.pi * rng.random(len(f))), n)
    x = x / x.std() + 0.6 * np.sin(2 * np.pi * 10 * np.arange(n) / FS)
    r = specparam_fit(x, FS)
    assert r["SP_Exponent"] == pytest.approx(1.5, abs=0.3)
    assert abs(r["SP_Alpha_CF"] - 10.0) < 1.0


# ============================================================ connectivity
def _epochs(n_ep, n_ch, n_t, seed):
    return np.random.default_rng(seed).standard_normal((n_ep, n_ch, n_t))


def test_plv_locked_vs_independent():
    t = np.arange(500) / FS
    rng = np.random.default_rng(13)
    a = np.sin(2 * np.pi * 10 * t)[None, None, :] + 0.1 * rng.standard_normal((20, 1, 500))
    b = np.sin(2 * np.pi * 10 * t + 1.0)[None, None, :] + 0.1 * rng.standard_normal((20, 1, 500))
    mean_plv, m = pn_eeg_plv(np.concatenate([a, b], axis=1), FS, 8.0, 13.0)
    assert mean_plv > 0.95
    ind, _ = pn_eeg_plv(_epochs(20, 2, 500, 14), FS, 8.0, 13.0)
    assert ind < 0.5 and ind < mean_plv - 0.4                                               # finite-sample floor, not zero


def _shared_envelope(n_ep, n_t, seed, shared=True):
    rng = np.random.default_rng(seed)
    out = np.zeros((n_ep, 3, n_t))
    for e in range(n_ep):
        env = _bp(rng.standard_normal(n_t * 2), 0.2, 1.5)[n_t // 2:n_t // 2 + n_t]
        env = 1.0 + 0.9 * env / env.std()
        env = np.clip(env, 0.05, None)
        for c in range(3):
            car = _bp(rng.standard_normal(n_t), 8.0, 13.0)
            car /= car.std()
            out[e, c] = (env if (shared and c < 2) else np.ones(n_t)) * car
    return out


def test_aec_orth_detects_shared_envelope_and_ignores_volume_conduction():
    m = aec_orth_matrix(_shared_envelope(30, 1000, 15), FS, 8.0, 13.0)
    assert m[0, 1] > 0.15 and m[0, 1] > abs(m[0, 2]) + 0.1                                  # co-modulated pair vs unrelated channel
    rng = np.random.default_rng(16)
    src, noise, other = (rng.standard_normal((30, 1, 1000)) for _ in range(3))
    mix = np.concatenate([src, 0.8 * src + 0.6 * noise, other], axis=1)                     # volume conduction: shared zero-lag source
    assert abs(aec_orth_matrix(mix, FS, 8.0, 13.0)[0, 1]) < 0.08                            # orthogonalisation removes it


@pytest.mark.xfail(strict=True, reason="FINDING (14 Dec 2026): for an EXACT duplicate channel the orthogonalised signal is only rounding error "
                   "(about 1e-17), and dividing by its standard deviation + 1e-30 turns it into a meaningless correlation (0.44 observed). "
                   "Realistic data are not exact duplicates; recorded as a limitation, core code not changed.")
def test_aec_orth_exact_duplicate_channel_gives_zero():
    base = _epochs(30, 1, 1000, 16)
    mix = np.concatenate([base, base, _epochs(30, 1, 1000, 17)], axis=1)
    assert abs(aec_orth_matrix(mix, FS, 8.0, 13.0)[0, 1]) < 0.05


def _pac_signal(coupled, n_ep=10, n_t=1000, seed=18):
    t = np.arange(n_t) / FS
    ph = 2 * np.pi * 6.0 * t
    amp = (1 + np.sin(ph)) / 2 if coupled else np.full(n_t, 0.5)
    x = np.sin(ph) + amp * np.sin(2 * np.pi * 38.0 * t)
    rng = np.random.default_rng(seed)
    return x[None, None, :] + 0.05 * rng.standard_normal((n_ep, 1, n_t))


def test_pac_measures_separate_coupled_from_uncoupled():
    on, off = _pac_signal(True), _pac_signal(False)
    assert pac_modulation_index(on, FS)[0] > 0.05 and pac_modulation_index(on, FS)[0] > 10 * pac_modulation_index(off, FS)[0]
    assert pac_mvl(on, FS)[0] > 3 * pac_mvl(off, FS)[0]
    assert pac_plv(on, FS)[0] > 3 * pac_plv(off, FS)[0]


def test_mutual_information_independent_vs_dependent():
    x = _epochs(10, 3, 1000, 19)
    x[:, 1] = x[:, 0] + 0.3 * x[:, 1]                                                       # channel 1 depends on 0
    m = mutual_information_matrix(x, FS, 1.0, 40.0)
    assert m[0, 1] > 0.3 and m[0, 2] < 0.05


def test_s_estimator_extremes():
    ind = s_estimator(_epochs(10, 4, 1000, 20), FS, 1.0, 40.0)
    same = np.repeat(_epochs(10, 1, 1000, 21), 4, axis=1)
    assert s_estimator(same, FS, 1.0, 40.0) == pytest.approx(1.0, abs=0.01)
    assert ind < 0.15


def test_sync_likelihood_identical_above_independent():
    x = _epochs(4, 3, 1000, 22)
    x[:, 1] = x[:, 0]
    m = sync_likelihood_matrix(x, FS, 1.0, 40.0)
    assert m[0, 1] > m[0, 2] + 0.2


def _driven_pair(n_ep=15, n_t=1500, seed=23):
    rng = np.random.default_rng(seed)
    out = np.zeros((n_ep, 2, n_t))
    for e in range(n_ep):
        x = rng.standard_normal(n_t)
        y = np.zeros(n_t)
        for i in range(1, n_t):
            y[i] = 0.8 * x[i - 1] + 0.3 * y[i - 1] + 0.3 * rng.standard_normal()
        out[e, 0], out[e, 1] = x, y
    return out


def test_pdc_dtf_direction_x_to_y():
    pdc, dtf, order = pdc_dtf_matrices(_driven_pair(), FS, 1.0, 40.0)
    assert pdc[0, 1] > 3 * pdc[1, 0] and dtf[0, 1] > 3 * dtf[1, 0]


def test_symbolic_transfer_entropy_direction_x_to_y():
    te = symbolic_te_matrix(_driven_pair(seed=24), FS, 1.0, 100.0)
    assert te[0, 1] > te[1, 0] + 0.01


# ============================================================ remaining graph metrics (known graphs)
def _g(mat, keys, pct=0):
    return compute_graph_selected(np.asarray(mat, float), len(mat), keys, threshold_pct=pct)


def _complete(n):
    return np.ones((n, n)) - np.eye(n)


def _path(n):
    m = np.zeros((n, n))
    for i in range(n - 1):
        m[i, i + 1] = m[i + 1, i] = 1
    return m


def test_graph_complete_graph_known_values():
    r = _g(_complete(6), ["strength", "local_efficiency", "eigenvector", "algebraic_connectivity", "assortativity"])
    assert r["Strength_Avg"] == pytest.approx(5.0)
    assert r["Local_Efficiency"] == pytest.approx(1.0)
    assert r["Eigenvector_Avg"] == pytest.approx(1 / np.sqrt(6))                            # unit-norm eigenvector
    assert r["Algebraic_Connectivity"] == pytest.approx(6.0)                                # Laplacian spectrum of K_n: 0, n, ..., n
    assert r["Spectral_Radius"] == pytest.approx(5.0)


def test_graph_star_assortativity_is_minus_one():
    m = np.zeros((6, 6))
    m[0, 1:] = m[1:, 0] = 1
    assert _g(m, ["assortativity"])["Assortativity"] == pytest.approx(-1.0)


def test_graph_path_known_values():
    r = _g(_path(5), ["algebraic_connectivity", "mst"])
    assert r["Algebraic_Connectivity"] == pytest.approx(2 * (1 - np.cos(np.pi / 5)))        # lambda_2 of the path P_n
    assert r["MST_Diameter"] == 4.0 and r["MST_Leaf_Fraction"] == pytest.approx(2 / 5)


def test_graph_modularity_of_two_cliques():
    m = np.zeros((8, 8))
    m[:4, :4] = _complete(4)
    m[4:, 4:] = _complete(4)
    m[3, 4] = m[4, 3] = 1                                                                   # one bridge
    # 13 edges, each community has 6 internal edges and degree sum 13: Q = 2 (6/13 - (13/26)^2) = 0.4231
    assert _g(m, ["modularity"])["Modularity"] == pytest.approx(2 * (6 / 13 - 0.25), abs=1e-9)


def test_graph_remaining_metrics_stay_in_valid_ranges():
    rng = np.random.default_rng(25)
    a = rng.uniform(0.1, 1.0, (12, 12))
    m = (a + a.T) / 2
    np.fill_diagonal(m, 0)
    r = _g(m, ["participation", "rich_club", "hubs", "small_world"], pct=50)
    assert 0.0 <= r["Participation_Avg"] <= 1.0
    assert 0.0 <= r["Rich_Club"] <= 1.0
    assert r["Hub_Count"] >= 0 and r["Hub_Strength_Max"] > 0
    assert np.isfinite(r["Small_World_Sigma"]) and r["Small_World_Sigma"] > 0
