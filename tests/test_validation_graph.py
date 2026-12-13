"""Phase 2, round 3: graph metrics against known graphs and independent numpy implementations (no networkx in the references)."""
import numpy as np
import pytest

from eeg_studio.core.graph import compute_graph_selected
from validation import reference_defs as R

KEYS = ["degree", "clustering", "path_length", "global_efficiency", "betweenness"]


def _run(mat, pct, n=None):
    n = n or len(mat)
    return compute_graph_selected(mat, n, KEYS, threshold_pct=pct)


def _random_symmetric(n, seed):
    a = np.random.default_rng(seed).uniform(0.1, 1.0, (n, n))
    m = (a + a.T) / 2
    np.fill_diagonal(m, 0)
    return m


def test_complete_graph_known_values():
    n = 7
    r = _run(np.ones((n, n)) - np.eye(n), 0)
    assert r["Degree_Avg"] == n - 1 and r["Clustering_Avg"] == pytest.approx(1.0)
    assert r["Path_Length"] == pytest.approx(1.0) and r["Global_Efficiency"] == pytest.approx(1.0)
    assert r["Betweenness_Avg"] == pytest.approx(0.0)


def test_star_graph_known_values():
    n = 6
    m = np.zeros((n, n))
    m[0, 1:] = m[1:, 0] = 1.0
    r = _run(m, 0)
    pairs = n * (n - 1) / 2
    leaf_pairs = (n - 1) * (n - 2) / 2
    assert r["Degree_Avg"] == pytest.approx(2 * (n - 1) / n)
    assert r["Clustering_Avg"] == pytest.approx(0.0)
    assert r["Path_Length"] == pytest.approx(((n - 1) + 2 * leaf_pairs) / pairs)
    assert r["Global_Efficiency"] == pytest.approx(((n - 1) + 0.5 * leaf_pairs) / pairs)
    assert r["Betweenness_Avg"] == pytest.approx(1.0 / n)          # centre = 1 (normalised), leaves = 0


@pytest.mark.parametrize("seed,pct", [(1, 0), (2, 50), (3, 80), (4, 80), (5, 90)])
def test_metrics_match_independent_implementation_after_thresholding(seed, pct):
    m = _random_symmetric(9, seed)
    ref = R.graph_metrics_ref(R.graph_threshold_ref(m, pct))
    got = _run(m, pct)
    for k, v in ref.items():
        assert got[k] == pytest.approx(v, rel=1e-9, abs=1e-12), k


def test_input_layouts_give_identical_results():
    n = 8
    m = _random_symmetric(n, 6)
    full = _run(m, 80)
    iu = np.triu_indices(n, 1)
    assert _run(m[iu], 80, n) == pytest.approx(full)                   # compact upper-triangle vector
    assert _run(m.ravel(), 80, n) == pytest.approx(full)               # flattened matrix
    lower = np.tril(m, -1)
    assert _run(lower, 80) == pytest.approx(full)                   # only one triangle filled (as MNE returns it)
    nan = m.copy()
    nan[0, 1] = nan[1, 0] = np.nan                                  # NaN treated as absent edge
    assert np.isfinite(_run(nan, 80)["Degree_Avg"])


def test_disconnected_graph_uses_largest_component_for_path_length():
    n = 6
    m = np.zeros((n, n))
    for a, b in [(0, 1), (1, 2), (3, 4)]:
        m[a, b] = m[b, a] = 1.0
    r = _run(m, 0)
    assert r["Path_Length"] == pytest.approx((1 + 1 + 2) / 3)       # path 0-1-2: distances 1, 1, 2
    assert r["Global_Efficiency"] == pytest.approx((2 * (1 + 1 + 0.5) + 2 * 1) / (n * (n - 1)))
