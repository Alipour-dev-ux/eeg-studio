"""Phase 2, round 6: the connectivity measures that EEG Studio takes from MNE-Connectivity (PLI, wPLI, imaginary coherence).
The numbers come from that library, so they are not compared with it; what is checked is EEG Studio's own handling (triangle choice, clipping,
sign, averaging) and that the measures behave as theory says on signals with known coupling: a lagged copy is detected, a zero-lag mixture
(volume conduction) is not, independent signals give a low value. Skipped when mne or mne-connectivity is not installed.
Expectations were written before the first run; thresholds are deliberately loose because 60 epochs of 2 s give a finite-sample floor."""
import numpy as np
import pytest
from scipy.signal import butter, sosfiltfilt

mne = pytest.importorskip("mne")
pytest.importorskip("mne_connectivity")
from eeg_studio.core.connectivity import compute_connectivity_mne  # noqa: E402

FS = 250.0
KEYS = ["pli_mne", "wpli_mne", "imcoh_mne"]


def _bp(x, lo=8.0, hi=13.0):
    return sosfiltfilt(butter(4, [lo / (FS / 2), hi / (FS / 2)], btype="band", output="sos"), x, axis=-1)


def _epochs(kind, n_ep=60, n_t=500, seed=0):
    rng = np.random.default_rng(seed)
    a = _bp(rng.standard_normal((n_ep, n_t + 20)))
    other = _bp(rng.standard_normal((n_ep, n_t + 20)))
    if kind == "lagged":                       # channel 1 is channel 0 delayed by 6 samples (24 ms, about 90 degrees at 10 Hz)
        b = np.roll(a, 6, axis=-1) + 0.05 * a.std() * rng.standard_normal(a.shape)
    elif kind == "zero_lag":                   # shared source, no delay (volume conduction)
        b = a + 0.5 * other
    else:                                      # independent
        b = other
    data = np.stack([a[:, 10:10 + n_t], b[:, 10:10 + n_t]], axis=1) * 1e-6
    info = mne.create_info(["A", "B"], FS, "eeg")
    return mne.EpochsArray(data, info, verbose=False)


def _run(kind, seed=0):
    return compute_connectivity_mne(_epochs(kind, seed=seed), FS, KEYS, 8.0, 13.0)


def test_lagged_pair_is_detected_by_all_three():
    res, mats = _run("lagged")
    assert res["PLI"] > 0.8 and res["wPLI"] > 0.8 and abs(res["Imaginary_Coherence"]) > 0.5


def test_zero_lag_mixture_is_not_called_connected():
    lag, _ = _run("lagged")
    zero, _ = _run("zero_lag")
    assert zero["PLI"] < 0.4 and zero["wPLI"] < 0.4
    assert abs(zero["Imaginary_Coherence"]) < 0.2                                     # imaginary part of a zero-lag relation is about 0
    assert zero["PLI"] < lag["PLI"] - 0.4


def test_independent_signals_give_low_values():
    res, _ = _run("independent")
    assert res["PLI"] < 0.4 and res["wPLI"] < 0.4 and abs(res["Imaginary_Coherence"]) < 0.3


def test_matrices_are_symmetric_clipped_and_match_the_reported_mean():
    res, mats = _run("lagged")
    for key in ("PLI", "wPLI"):
        m = mats[key]
        assert np.allclose(m, m.T) and m.min() >= 0.0 and m.max() <= 1.0
        assert res[key] == pytest.approx(m[0, 1], abs=1e-9)                 # one edge: mean equals the edge (values are inside [0, 1])
    assert np.all(mats["Imaginary_Coherence"] >= 0.0)                                 # graph weights use |ImCoh|
    assert mats["Imaginary_Coherence"][0, 1] == pytest.approx(abs(res["Imaginary_Coherence"]), abs=1e-9)


def test_imaginary_coherence_keeps_its_sign_and_flips_with_channel_order():
    ep = _epochs("lagged")
    swapped = mne.EpochsArray(ep.get_data()[:, ::-1, :], ep.info, verbose=False)
    r1, _ = compute_connectivity_mne(ep, FS, ["imcoh_mne"], 8.0, 13.0)
    r2, _ = compute_connectivity_mne(swapped, FS, ["imcoh_mne"], 8.0, 13.0)
    assert r1["Imaginary_Coherence"] * r2["Imaginary_Coherence"] < 0
    assert abs(r1["Imaginary_Coherence"]) == pytest.approx(abs(r2["Imaginary_Coherence"]), rel=0.15)
