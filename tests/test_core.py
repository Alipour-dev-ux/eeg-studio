"""Core tests (no MNE / Qt needed). Run:  python -m pytest -q tests"""
import numpy as np
import pytest

from eeg_studio.core import measures as M
from eeg_studio.core.config import (DEFAULT_GRAPH, PLV_ACROSS_EPOCHS, PLV_WITHIN_EPOCH,
                                    PipelineConfig)
from eeg_studio.core.connectivity import pn_eeg_plv
from eeg_studio.core.graph import compute_graph_selected

FS = 250.0


def synth(n_epochs=6, n_ch=5, dur=2.0, seed=0, common=0.6):
    """Alpha rhythm with a shared component + 1/f-ish noise, in Volts."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * FS)) / FS
    out = np.zeros((n_epochs, n_ch, t.size))
    for e in range(n_epochs):
        shared = np.sin(2 * np.pi * 10 * t + rng.uniform(0, 2 * np.pi))
        for c in range(n_ch):
            own = np.sin(2 * np.pi * 10.3 * t + rng.uniform(0, 2 * np.pi))
            noise = np.cumsum(rng.standard_normal(t.size)) * 0.05
            out[e, c] = (common * shared + (1 - common) * own + noise
                         + 0.2 * rng.standard_normal(t.size)) * 20e-6
    return out


# ── reference implementations: verbatim loops from the two original scripts ──
def _ref_plv(epochs_data, sfreq, fmin, fmax, axis):
    from scipy.signal import filtfilt, firwin, hilbert
    eeg = np.transpose(epochs_data, (1, 2, 0))
    nCh, nT, nTr = eeg.shape
    order = max(20, int(4 * sfreq / fmax))
    taps = firwin(order + 1, [2 * fmin / sfreq, 2 * fmax / sfreq], pass_zero=False)
    filt = np.zeros_like(eeg)
    ph = np.zeros_like(eeg)
    for ch in range(nCh):
        for tr in range(nTr):
            filt[ch, :, tr] = filtfilt(taps, 1.0, eeg[ch, :, tr])
    for ch in range(nCh):
        for tr in range(nTr):
            ph[ch, :, tr] = np.angle(hilbert(filt[ch, :, tr]))
    plvs = []
    for a in range(nCh - 1):
        for b in range(a + 1, nCh):
            pd = ph[a] - ph[b]                       # (time, trials)
            plvs.append(np.mean(np.abs(np.mean(np.exp(1j * pd), axis=axis))))
    return float(np.mean(plvs))


def test_plv_within_epoch_matches_fixed_script():
    d = synth()
    ref = _ref_plv(d, FS, 8, 13, axis=0)             # fixed script: axis=0 (time)
    got, mat = pn_eeg_plv(d, FS, 8, 13, PLV_WITHIN_EPOCH)
    assert got == pytest.approx(ref, abs=1e-10)
    assert mat.shape == (5, 5) and np.allclose(mat, mat.T) and np.all(np.diag(mat) == 0)


def test_plv_across_epochs_matches_original_script():
    d = synth()
    ref = _ref_plv(d, FS, 8, 13, axis=1)             # original script: axis=1 (trials)
    got, _ = pn_eeg_plv(d, FS, 8, 13, PLV_ACROSS_EPOCHS)
    assert got == pytest.approx(ref, abs=1e-10)


def test_plv_modes_differ_and_are_bounded():
    d = synth(common=0.2)
    a, _ = pn_eeg_plv(d, FS, 8, 13, PLV_WITHIN_EPOCH)
    b, _ = pn_eeg_plv(d, FS, 8, 13, PLV_ACROSS_EPOCHS)
    assert 0 <= a <= 1 and 0 <= b <= 1 and abs(a - b) > 1e-3


def test_plv_rejects_bad_band():
    with pytest.raises(ValueError):
        pn_eeg_plv(synth(), FS, 8, 200, PLV_WITHIN_EPOCH)


def test_registry_outputs_are_produced():
    sig = synth(n_epochs=1, n_ch=1, dur=4.0)[0, 0]
    all_keys = [m.key for m in M.SINGLE_CHANNEL_SPECS]
    errors = {}
    feats = M.run_single_channel_measures(sig, FS, all_keys, errors)
    missing = {k for k, v in errors.items() if "is not installed" in v[1]}           # optional libraries may be absent
    assert not {k: v for k, v in errors.items() if k not in missing}, errors
    specs = [s for s in M.SINGLE_CHANNEL_SPECS if s.key not in missing]
    for spec in specs:
        for col in spec.outputs:
            assert col in feats, f"{spec.key} did not produce {col}"
    assert set(feats) == {c for s in specs for c in s.outputs}


def test_single_failure_does_not_abort_others():
    errors = {}
    feats = M.run_single_channel_measures(np.zeros(10), FS, ['petrosian_fd', 'nope'], errors)
    assert 'nope' in errors and 'Petrosian_FD' in feats


def test_higuchi_white_noise_near_two():
    rng = np.random.default_rng(1)
    fd = M.higuchi_fd(rng.standard_normal(2000), 10)
    assert 1.8 < fd < 2.1


def test_graph_metrics_keys_and_symmetry():
    rng = np.random.default_rng(3)
    a = rng.uniform(0.1, 1, (8, 8))
    mat = np.triu(a, 1)
    mat = mat + mat.T
    res = compute_graph_selected(mat, 8, DEFAULT_GRAPH, threshold_pct=50)
    for k in ("Degree_Avg", "Clustering_Avg", "Path_Length", "Global_Efficiency",
              "Modularity", "Betweenness_Avg", "Eigenvector_Avg"):
        assert k in res and np.isfinite(res[k]), k
    # a lower percentile keeps more edges -> higher mean degree
    lo = compute_graph_selected(mat, 8, ['degree'], threshold_pct=20)['Degree_Avg']
    hi = compute_graph_selected(mat, 8, ['degree'], threshold_pct=80)['Degree_Avg']
    assert lo > hi


def test_config_roundtrip_and_fingerprint(tmp_path):
    cfg = PipelineConfig(data_path="x", output_dir="y")
    p = tmp_path / "c.json"
    cfg.save(str(p))
    back = PipelineConfig.load(str(p))
    assert back.to_dict() == cfg.to_dict()
    fp = cfg.fingerprint()
    cfg.n_workers = 4
    cfg.output_dir = "z"
    assert cfg.fingerprint() == fp               # execution-only fields do not matter
    cfg.plv_mode = PLV_ACROSS_EPOCHS
    assert cfg.fingerprint() != fp               # a result-changing field does


def test_config_validation():
    assert PipelineConfig().validate()           # missing paths
    ok = PipelineConfig(data_path="a", output_dir="b")
    assert ok.validate() == []
    ok.conn_fmax = 200
    assert any("Nyquist" in e for e in ok.validate())


def test_eta_and_duration_formatting():
    import importlib
    import sys
    import types

    class _Any(types.ModuleType):
        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return type(n, (), {"__init__": lambda self, *a, **k: None})
    # run_page needs Qt classes only at import time; stub them so the pure helpers can be tested anywhere
    saved = {k: sys.modules.get(k) for k in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets")}
    try:
        for k in saved:
            sys.modules[k] = _Any(k)
        sys.modules.pop("eeg_studio.gui.pages.run_page", None)
        sys.modules.pop("eeg_studio.gui.widgets", None)
        try:
            rp = importlib.import_module("eeg_studio.gui.pages.run_page")
        except Exception:
            import pytest
            pytest.skip("run_page needs real Qt in this environment")
        assert rp.fmt_duration(5) == "0:05" and rp.fmt_duration(65) == "1:05" and rp.fmt_duration(3725) == "1:02:05"
        assert rp.estimate_eta([], 5, 2) is None
        assert rp.estimate_eta([60, 120], 6, 2) == 6 * 90 / 2
        assert rp.estimate_eta([60], 1, 4) == 60            # never more parallelism than remaining subjects
        assert rp.estimate_eta([60], 0, 4) == 0.0
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        sys.modules.pop("eeg_studio.gui.pages.run_page", None)
        sys.modules.pop("eeg_studio.gui.widgets", None)


def test_envcheck_reports_missing_module_with_fix(monkeypatch):
    from eeg_studio.core import envcheck
    cfg = PipelineConfig(data_path="a", output_dir="b")
    assert "mne_connectivity" in envcheck.required_modules(cfg)
    monkeypatch.setattr(envcheck, "try_import",
                        lambda n: (None, "ModuleNotFoundError: No module named 'x'") if n == "mne_connectivity"
                        else ("1.0", None))
    msgs = envcheck.problems(cfg)
    assert any(m.startswith("mne_connectivity: ModuleNotFoundError") for m in msgs)
    assert "pip install" in msgs[-1] and "mne-connectivity" in msgs[-1]
    cfg.enabled_connectivity = ["plv_pn_eeg"]            # PLV alone does not need mne_connectivity
    assert "mne_connectivity" not in envcheck.required_modules(cfg)


def test_old_settings_with_single_condition_still_load():
    cfg = PipelineConfig.from_dict({"data_path": "x", "output_dir": "y", "condition": "EO"})
    assert cfg.conditions == ["EO"] and cfg.files == []
    assert PipelineConfig.from_dict({"condition": None}).conditions == []
    a, b = PipelineConfig(), PipelineConfig()
    b.conditions, b.files = ["EO"], ["a.set"]
    assert a.fingerprint() == b.fingerprint()             # which files/labels are chosen does not change results
