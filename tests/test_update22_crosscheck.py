"""Own connectivity implementations against MNE-Connectivity, same band and same window (skipped without it)."""
import numpy as np
import pytest
from scipy.signal import butter, sosfiltfilt

from eeg_studio.core import connectivity_extra as cx

mc = pytest.importorskip("mne_connectivity")
FS = 250.0


@pytest.fixture(scope="module")
def data():
    rng = np.random.default_rng(0)
    nep, nch, n = 30, 8, 500
    src = sosfiltfilt(butter(4, [8, 13], "band", fs=FS, output="sos"), rng.standard_normal((nep, 3, n)), axis=-1) * 4
    mix = np.einsum("cs,est->ect", rng.random((nch, 3)), src)
    return np.stack([np.roll(mix[:, c], 2 * c, axis=-1) for c in range(nch)], 1) + rng.standard_normal((nep, nch, n))


def _spectral(data, method):
    d = data - data.mean(-1, keepdims=True)
    c = mc.spectral_connectivity_epochs(d, method=method, mode="fourier", sfreq=FS, fmin=8, fmax=13, faverage=False, verbose=False)
    return c.get_data(output="dense")


def test_coherence_is_square_of_mne_coh(data):
    low = np.tril_indices(data.shape[1], -1)
    np.testing.assert_allclose(cx.coherence_matrix(data, FS, 8, 13)[low], (_spectral(data, "coh") ** 2).mean(-1)[low], atol=1e-8)


def test_wpli_debiased_matches_mne(data):
    low = np.tril_indices(data.shape[1], -1)
    np.testing.assert_allclose(cx.wpli_debiased_matrix(data, FS, 8, 13)[low], _spectral(data, "wpli2_debiased").mean(-1)[low], atol=1e-8)


def test_aec_orth_matches_mne(data):
    z = cx._analytic(data, FS, 8, 13)[:, :, 50:-50]
    ref = mc.envelope_correlation(z, orthogonalize="pairwise", absolute=False, log=False, verbose=False)
    ref = ref.get_data(output="dense").mean(0)[..., 0]
    ref = (ref + ref.T) / 2
    low = np.tril_indices(data.shape[1], -1)
    np.testing.assert_allclose(cx.aec_orth_matrix(data, FS, 8, 13)[low], ref[low], atol=1e-8)
