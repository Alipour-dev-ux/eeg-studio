"""1.16.0: known-answer checks of the connectivity measures that run without MNE (synthetic signals, fixed seed)."""
import numpy as np
import pytest

from eeg_studio.core import connectivity as C, connectivity_extra as CX, connectivity_more as CM, measure_meta as MM

FS = 250.0
RNG = np.random.default_rng(7)


def _trials(n=12, t=500, f=10.0):
    """ch0: 10 Hz with random phase per trial, ch1: the same a quarter cycle later, ch2: independent noise."""
    x = np.empty((n, 3, t))
    time = np.arange(t) / FS
    for e in range(n):
        ph = RNG.uniform(0, 2 * np.pi)
        x[e, 0] = np.sin(2 * np.pi * f * time + ph) + 0.2 * RNG.standard_normal(t)
        x[e, 1] = np.sin(2 * np.pi * f * time + ph - np.pi / 2) + 0.2 * RNG.standard_normal(t)
        x[e, 2] = RNG.standard_normal(t)
    return x


DATA = _trials()


@pytest.mark.parametrize("fn", [CX.coherence_matrix, CX.wpli_debiased_matrix, CM.mutual_information_matrix,
                                CM.sync_likelihood_matrix])
def test_coupled_pair_scores_above_independent_pair(fn):
    m = fn(DATA, FS, 8.0, 13.0)
    assert m[0, 1] > m[0, 2] + 0.05 and np.allclose(m, m.T)


def test_plv_of_locked_and_independent_signals():
    _v, m = C.pn_eeg_plv(DATA, FS, 8.0, 13.0)
    assert m[0, 1] > 0.9 and m[0, 2] < 0.7


def test_coherence_of_identical_signals_is_one():
    x = DATA.copy()
    x[:, 1] = x[:, 0]
    assert CX.coherence_matrix(x, FS, 8.0, 13.0)[0, 1] == pytest.approx(1.0)
    assert CX.aec_orth_matrix(x, FS, 8.0, 13.0)[0, 1] == pytest.approx(0.0)      # zero-lag copy removed


def test_s_estimator_bounds():
    same = np.repeat(DATA[:, :1], 3, axis=1)
    assert CM.s_estimator(same, FS, 8.0, 13.0) == pytest.approx(1.0, abs=1e-6)
    noise = RNG.standard_normal((8, 3, 500))
    assert CM.s_estimator(noise, FS, 8.0, 13.0) < 0.1


def test_directed_measures_find_the_driver():
    x = np.zeros((10, 2, 600))
    for e in range(10):
        a, b = RNG.standard_normal(600), RNG.standard_normal(600)
        b[2:] += 1.5 * a[:-2]                                   # channel 0 drives channel 1
        x[e, 0], x[e, 1] = a, b
    pdc, dtf, _o = CM.pdc_dtf_matrices(x, FS, 8.0, 13.0)
    assert pdc[0, 1] > pdc[1, 0] + 0.3 and dtf[0, 1] > dtf[1, 0] + 0.3
    te = CM.symbolic_te_matrix(x, FS, 1.0, 100.0, delay=1, step=2)
    assert te[0, 1] > te[1, 0]


def test_dictionary_describes_connectivity_and_graph_columns():
    rows = {r["column"]: r["parameter"] for r in MM.dictionary_rows(["PLI", "PLI_max", "Imaginary_Coherence_abs", "Degree_Avg"])}
    assert "Phase Lag Index" in rows["PLI"] and "largest pair" in rows["PLI_max"] and "absolute" in rows["Imaginary_Coherence_abs"]
    assert "percentile" in rows["Degree_Avg"]
    full = MM.full_reference_rows()
    assert len(full) > 43 and all(r["definition"] and r["reference"] for r in full)
