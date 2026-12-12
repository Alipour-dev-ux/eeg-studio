"""Update 15: eye-artefact ICA (core, no MNE needed), its config / fingerprint rules, and PCA of the feature table."""
import numpy as np
import pandas as pd
import pytest
from scipy.signal import butter, filtfilt

from eeg_studio.core import ica as I
from eeg_studio.core import result_plots as RP
from eeg_studio.core.config import PipelineConfig

FS = 250
NAMES = ["Fp1", "Fp2", "F3", "F4", "Fz", "C3", "C4", "Cz", "P3", "P4", "Pz", "O1", "O2", "T7", "T8", "F7"]


def _bp(x, lo, hi):
    b, a = butter(3, [lo / (FS / 2), hi / (FS / 2)], "band")
    return filtfilt(b, a, x)


def _recording(with_blinks=True, seed=1, seconds=120):
    rng = np.random.default_rng(seed)
    T = seconds * FS

    def env():
        return np.exp(_bp(rng.normal(size=T), 0.05, 0.5) / 0.2)

    src = [_bp(rng.normal(size=T), 8, 12) * env() for _ in range(5)] + [_bp(rng.normal(size=T), 13, 25) * env() for _ in range(3)]
    src = np.array([s / s.std() for s in src])
    blink = np.zeros(T)
    for c in np.arange(2, seconds - 2, 4) * FS + rng.integers(-FS, FS, size=len(np.arange(2, seconds - 2, 4))):
        blink += np.exp(-0.5 * ((np.arange(T) - c) / (0.08 * FS)) ** 2)
    blink *= 3
    A = rng.normal(size=(len(NAMES), len(src)))
    topo = np.zeros(len(NAMES))
    topo[0] = topo[1] = 1.0
    topo[2:5] = 0.5
    topo[15] = 0.4
    X = A @ src + 0.2 * rng.normal(size=(len(NAMES), T))
    if with_blinks:
        X = X + np.outer(topo, blink) * 3
    return X, blink


def test_blink_component_is_removed_and_brain_signal_kept():
    X, blink = _recording()
    Xc, rep = I.remove_eye_components(X, NAMES)
    assert rep["skipped"] == "" and 1 <= len(rep["removed"]) <= 2
    before = abs(np.corrcoef(X[0], blink)[0, 1])
    after = abs(np.corrcoef(Xc[0], blink)[0, 1])
    assert after < 0.2 * before                                  # blink gone from Fp1
    assert np.corrcoef(X[11], Xc[11])[0, 1] > 0.99               # an occipital channel is hardly touched


def test_nothing_removed_without_blinks():
    X, _ = _recording(with_blinks=False)
    Xc, rep = I.remove_eye_components(X, NAMES)
    assert rep["removed"] == [] and np.array_equal(X, Xc)


def test_guards_leave_data_unchanged():
    X, _ = _recording()
    assert "frontal" in I.remove_eye_components(X, [f"c{i}" for i in range(len(NAMES))])[1]["skipped"]
    assert "short" in I.remove_eye_components(X[:, :150], NAMES)[1]["skipped"]
    assert "channels" in I.remove_eye_components(X[:5], NAMES[:5])[1]["skipped"]
    Y = X.copy()
    Y[2, 5] = np.nan
    out, rep = I.remove_eye_components(Y, NAMES)
    assert "non-finite" in rep["skipped"] and out is not None


def test_max_remove_is_respected():
    X, _ = _recording()
    _, rep = I.remove_eye_components(X, NAMES, frontal_ratio=1.0, kurtosis=-10.0, max_remove=1)
    assert len(rep["removed"]) == 1


def test_off_by_default_keeps_old_fingerprint():
    base = PipelineConfig(data_path="d", output_dir="o")
    a = PipelineConfig(data_path="d", output_dir="o", ica_kurtosis=9.0)       # parameters of a switched-off ICA change nothing
    assert base.fingerprint() == a.fingerprint()
    b = PipelineConfig(data_path="d", output_dir="o", ica=True)
    assert b.fingerprint() != base.fingerprint()


def test_ica_validation():
    c = PipelineConfig(data_path="d", output_dir="o", ica=True, highpass_hz=0.5)
    assert any("1 Hz" in e for e in c.validate())
    c.highpass_hz = 1.0
    assert not any("ICA" in e for e in c.validate())


def test_pca_of_features():
    rng = np.random.default_rng(0)
    n = 120
    a, b = rng.normal(size=n), rng.normal(size=n)
    df = pd.DataFrame({"f1": a + 0.1 * rng.normal(size=n), "f2": a + 0.1 * rng.normal(size=n), "f3": b,
                       "f4": b + 0.2 * rng.normal(size=n), "const": 1.0, "cond": ["EO", "EC"] * (n // 2)})
    r = RP.pca_fit(df, ["f1", "f2", "f3", "f4", "const"], "cond")
    assert r["dropped"] == ["const"] and r["explained"][:2].sum() > 0.95        # two latent factors
    assert list(r["scores"].columns[:3]) == ["cond", "PC1", "PC2"] and abs(r["loadings"].to_numpy()).max() <= 1.0
    with pytest.raises(ValueError):
        RP.pca_fit(df, ["f1", "f2"])


def test_pca_in_plot_menu():
    from eeg_studio.core.feature_catalog import PLOT_GROUPS
    assert "PCA of features" in PLOT_GROUPS["Relationship"]
