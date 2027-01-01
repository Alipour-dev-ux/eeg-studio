"""Update 9: single-channel measures validated on signals with known answers."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eeg_studio.core import measures_dynamics as MDY, measures_entropy as MEN, measures_spectral as MSP   # noqa: E402

FS = 250.0
R = np.random.default_rng(0)


def noise(n=1000, seed=0):
    return np.random.default_rng(seed).standard_normal(n)


def tone(f, n=1000, amp=1.0, noise_sd=0.0, seed=0):
    t = np.arange(n) / FS
    return amp * np.sin(2 * np.pi * f * t) + noise_sd * noise(n, seed)


class Spectral(unittest.TestCase):
    def test_multitaper_variance_and_sine_power(self):
        x = tone(10.0, 1000, amp=2.0)
        f, p = MSP.multitaper_psd(x, FS)
        self.assertAlmostEqual(np.sum(p) * (f[1] - f[0]), np.var(x), delta=0.03 * np.var(x))        # Parseval: integral = variance
        b = MSP.multitaper_band_power(x, FS)
        self.assertAlmostEqual(b["MT_Abs_Alpha"], 2.0, delta=0.25)                                    # A^2/2 = 2 inside 8-13 Hz
        self.assertGreater(b["MT_Rel_Alpha"], 0.9)
        # lower variance than a single periodogram on white noise
        v_mt = np.var([MSP.multitaper_band_power(noise(500, s), FS)["MT_Abs_Beta"] for s in range(30)])
        from scipy.signal import periodogram
        v_pg = np.var([np.sum(periodogram(noise(500, s), FS)[1][(periodogram(noise(500, s), FS)[0] >= 13) & (periodogram(noise(500, s), FS)[0] < 30)]) * (FS / 500) for s in range(30)])
        self.assertLess(v_mt, v_pg)

    def test_iaf_bands_follow_the_individual_peak(self):
        out = {}
        for iaf in (9.0, 11.0):
            x = tone(iaf, 2000, amp=3.0, noise_sd=0.5, seed=1)
            out[iaf] = MSP.iaf_bands(x, FS)
            self.assertAlmostEqual(out[iaf]["IAF_Used"], iaf, delta=0.5); self.assertEqual(out[iaf]["IAF_Found"], 1.0)
        # peak sits at the start of Alpha3 whatever the IAF: relative profile is shift-invariant, a fixed 8-13 band would not be
        for k in ("IAF_Rel_Alpha2", "IAF_Rel_Alpha3", "IAF_Rel_Theta"):
            self.assertAlmostEqual(out[9.0][k], out[11.0][k], delta=0.15)
        nf = MSP.iaf_bands(noise(2000), FS)
        self.assertEqual(nf["IAF_Found"], 0.0); self.assertEqual(nf["IAF_Used"], 10.0)

    def test_flatness_renyi_tsallis(self):
        w, s = noise(2000), tone(10, 2000, amp=3, noise_sd=0.3)
        self.assertGreater(MSP.spectral_flatness(w, FS)["Spectral_Flatness"], 0.5)
        self.assertLess(MSP.spectral_flatness(s, FS)["Spectral_Flatness"], 0.1)
        rw, rs = MSP.spectral_renyi_tsallis(w, FS), MSP.spectral_renyi_tsallis(s, FS)
        self.assertGreater(rw["Renyi_Entropy"], 0.9); self.assertLess(rs["Renyi_Entropy"], 0.5)
        self.assertGreater(rw["Tsallis_Entropy"], rs["Tsallis_Entropy"]); self.assertTrue(0 <= rw["Tsallis_Entropy"] <= 1.0001)

    def test_specparam_message_when_missing(self):
        try:
            import specparam  # noqa: F401
            installed = True
        except Exception:      # noqa: BLE001
            installed = False
        if installed:           # skipTest raises an Exception subclass, so it must not be called inside the try block above
            self.skipTest("specparam installed")
        with self.assertRaisesRegex(RuntimeError, "pip install specparam"):
            MSP.specparam_fit(noise(1000), FS)


class Entropies(unittest.TestCase):
    def test_orderings(self):
        w, s = noise(800), tone(7, 800, amp=1, noise_sd=0.05)
        for fn in (MEN.approximate_entropy, MEN.fuzzy_entropy, MEN.dispersion_entropy):
            self.assertGreater(fn(w), fn(s) + 0.2, fn.__name__)
        self.assertGreater(MEN.dispersion_entropy(w), 0.85)          # near-uniform pattern use
        self.assertTrue(np.isnan(MEN.approximate_entropy(np.ones(100))))

    def test_apen_matches_reference_value(self):
        # Pincus' classic example: x_i = 1,2,1,2,... gives ApEn = 0 for m=2 (perfectly regular)
        x = np.tile([1.0, 2.0], 200) + 1e-9 * noise(400)
        self.assertLess(MEN.approximate_entropy(x, r=0.2), 0.05)


class Dynamics(unittest.TestCase):
    def test_rqa_deterministic_vs_noise(self):
        a, b = MDY.rqa(tone(6, 600, noise_sd=0.02)), MDY.rqa(noise(600))
        self.assertGreater(a["RQA_DET"], 0.95); self.assertLess(b["RQA_DET"], a["RQA_DET"] - 0.1)
        self.assertGreater(a["RQA_L"], b["RQA_L"])

    def test_mfdfa_noise_and_random_walk(self):
        w = MDY.mfdfa(noise(4000))
        self.assertAlmostEqual(w["MFDFA_h2"], 0.5, delta=0.08)
        self.assertLess(w["MFDFA_width"], 0.35)                      # monofractal
        rw = MDY.mfdfa(np.diff(np.cumsum(np.cumsum(noise(4001)))))      # integrated noise: h(2) near 1.5
        self.assertAlmostEqual(rw["MFDFA_h2"], 1.5, delta=0.15)
        # ordinary DFA agreement: same exponent as the existing DFA implementation for white noise
        from eeg_studio.core import measures as M
        self.assertAlmostEqual(w["MFDFA_h2"], M.detrended_fluctuation_original(noise(4000)), delta=0.1)

    def test_fractal_dimensions_order(self):
        s, w = tone(1, 1000), noise(1000)          # Sevcik grows with the number of cycles: 4 slow cycles
        self.assertLess(MDY.sevcik_fd(s), 1.35); self.assertGreater(MDY.sevcik_fd(w), 1.6); self.assertGreater(MDY.sevcik_fd(w) - MDY.sevcik_fd(s), 0.3)
        self.assertLess(MDY.boxcount_fd(s), 1.3); self.assertGreater(MDY.boxcount_fd(w), 1.5)
        self.assertLess(MDY.boxcount_fd(s), MDY.boxcount_fd(w))


class WaveletEmd(unittest.TestCase):
    def test_db4_is_orthonormal(self):
        h = MSP._DB4
        self.assertAlmostEqual(h.sum(), np.sqrt(2), places=9); self.assertAlmostEqual((h ** 2).sum(), 1.0, places=9)
        x = noise(1024, 3); c = MSP.dwt_decompose(x, 5)
        self.assertAlmostEqual(sum(np.sum(a ** 2) for a in c), np.sum(x ** 2), delta=1e-8 * np.sum(x ** 2))   # energy preserved (Parseval)

    def test_dwt_levels_find_the_tone(self):
        f = MSP.dwt_features(tone(12.0, 1024, amp=2.0), FS)          # 12 Hz lies in D4 (8-16 Hz)
        self.assertGreater(f["DWT_Rel_D4"], 0.8)
        self.assertAlmostEqual(sum(v for k, v in f.items() if k.startswith("DWT_Rel")), 1.0, places=9)
        wn = MSP.dwt_features(noise(1024), FS)                       # white noise: half the energy in D1, a quarter in D2 ...
        self.assertAlmostEqual(wn["DWT_Rel_D1"], 0.5, delta=0.06); self.assertAlmostEqual(wn["DWT_Rel_D2"], 0.25, delta=0.06)
        self.assertGreater(wn["DWT_Entropy"], f["DWT_Entropy"])

    def test_emd_separates_two_tones(self):
        x = tone(40.0, 1000, amp=1.0) + tone(5.0, 1000, amp=2.0)
        imfs = MSP.emd(x)
        self.assertGreaterEqual(len(imfs), 2)
        f = MSP.emd_features(x, FS)
        self.assertAlmostEqual(f["EMD_F1"], 40.0, delta=4.0)         # fastest IMF carries the 40 Hz tone
        self.assertAlmostEqual(f["EMD_Rel_E1"], 1.0 / 5.0, delta=0.08)   # energy share A^2: 1 vs 4
        self.assertAlmostEqual(f["EMD_Rel_E2"], 4.0 / 5.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
