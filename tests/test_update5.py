"""Known-truth checks for the Update 5 measures (run: python -m unittest tests.test_update5 from the EEG_Studio folder)."""
import unittest

import numpy as np

from eeg_studio.core import connectivity_extra as C
from eeg_studio.core import extras as E
from eeg_studio.core import measures_extra as X
from eeg_studio.core.graph import compute_graph_selected

FS = 250


class Entropy(unittest.TestCase):
    def test_orderings(self):
        r = np.random.default_rng(0)
        w = r.standard_normal(1000)
        s = np.sin(2 * np.pi * 10 * np.arange(1000) / FS) + 0.05 * r.standard_normal(1000)
        self.assertAlmostEqual(X.sample_entropy(w), 2.2, delta=0.25)           # theory for white noise, r=0.2
        self.assertLess(X.sample_entropy(s), 0.8 * X.sample_entropy(w))
        self.assertGreater(X.permutation_entropy(w), 0.98)
        self.assertLess(X.permutation_entropy(s), 0.8)

    def test_mse_white_decreases_with_scale(self):
        m = X.multiscale_entropy(np.random.default_rng(1).standard_normal(4000))
        self.assertGreater(m["MSE_1"], m["MSE_5"])


class Connectivity(unittest.TestCase):
    def _pair(self, lag_deg, seed=0, n_ep=30):
        r = np.random.default_rng(seed); t = np.arange(FS * 4) / FS
        d = np.zeros((n_ep, 3, t.size))
        for e in range(n_ep):
            ph = r.uniform(0, 2 * np.pi)
            d[e, 0] = np.sin(2 * np.pi * 10 * t + ph) + 0.5 * r.standard_normal(t.size)
            d[e, 1] = np.sin(2 * np.pi * 10 * t + ph - np.deg2rad(lag_deg)) + 0.5 * r.standard_normal(t.size)
            d[e, 2] = r.standard_normal(t.size)
        return d

    def test_wpli_ignores_zero_lag_and_sees_lag(self):
        z, l = C.wpli_debiased_matrix(self._pair(0), FS, 8, 13), C.wpli_debiased_matrix(self._pair(60), FS, 8, 13)
        self.assertLess(abs(z[0, 1]), 0.05)
        self.assertGreater(l[0, 1], 0.08)
        self.assertLess(abs(l[0, 2]), 0.05)

    def test_coherence_sees_zero_lag_and_not_independent(self):
        m = C.coherence_matrix(self._pair(0), FS, 8, 13)
        self.assertGreater(m[0, 1], 3 * m[0, 2])

    def test_aec_shared_envelope_vs_volume_conduction(self):
        r = np.random.default_rng(3); t = np.arange(FS * 4) / FS; n = 30
        d = np.zeros((n, 3, t.size))
        for e in range(n):
            env = 1 + 0.8 * np.sin(2 * np.pi * 0.5 * t + r.uniform(0, 6))
            d[e, 0] = env * np.sin(2 * np.pi * 10 * t + r.uniform(0, 6)) + 0.3 * r.standard_normal(t.size)
            d[e, 1] = env * np.sin(2 * np.pi * 10 * t + r.uniform(0, 6)) + 0.3 * r.standard_normal(t.size)
            d[e, 2] = r.standard_normal(t.size)
        A = C.aec_orth_matrix(d, FS, 8, 13)
        self.assertGreater(A[0, 1], 0.7); self.assertLess(abs(A[0, 2]), 0.2)
        m = np.zeros((n, 2, t.size))
        for e in range(n):
            s1, s2 = r.standard_normal(t.size), r.standard_normal(t.size)
            m[e, 0], m[e, 1] = s1, 0.8 * s1 + 0.6 * s2
        self.assertLess(abs(C.aec_orth_matrix(m, FS, 8, 13)[0, 1]), 0.2)       # instantaneous mixing removed

    def test_pac(self):
        r = np.random.default_rng(4); t = np.arange(FS * 10) / FS
        dd = np.zeros((4, 2, t.size))
        for e in range(4):
            ph = 2 * np.pi * 6 * t + r.uniform(0, 6)
            dd[e, 0] = np.sin(ph) + (1 + np.sin(ph)) * 0.3 * np.sin(2 * np.pi * 40 * t) + 0.2 * r.standard_normal(t.size)
            dd[e, 1] = np.sin(ph) + 0.3 * np.sin(2 * np.pi * 40 * t) + 0.2 * r.standard_normal(t.size)
        mi = C.pac_modulation_index(dd, FS)
        self.assertGreater(mi[0], 10 * max(mi[1], 1e-4))


class Extras(unittest.TestCase):
    def test_microstates_recovers_maps(self):
        r = np.random.default_rng(0); c = 16
        maps, _ = np.linalg.qr(r.standard_normal((c, 4))); maps = maps.T
        T = FS * 120; lab = np.zeros(T, int); i = 0
        while i < T:
            d = int(r.integers(int(.08 * FS), int(.16 * FS))); lab[i:i + d] = r.integers(0, 4); i += d
        sign = np.where(np.sin(2 * np.pi * 10 * np.arange(T) / FS) >= 0, 1, -1)
        amp = 3 + np.abs(np.sin(2 * np.pi * 10 * np.arange(T) / FS)) * 3
        X_ = maps[lab].T * amp * sign + 0.3 * r.standard_normal((c, T))
        res = E.microstates(X_, FS, 4, seed=1)
        mc = maps - maps.mean(1, keepdims=True); mc /= np.linalg.norm(mc, axis=1, keepdims=True)
        self.assertTrue((np.abs(res["maps"] @ mc.T).max(0) > 0.98).all())
        self.assertGreater(res["gev_total"], 0.85)

    def test_erp_peak_and_erd(self):
        r = np.random.default_rng(0); t = np.arange(0, 100, 1 / FS); ev = np.arange(2, 98, 1.0)
        X_ = 5 * r.standard_normal((2, t.size))
        for e in ev:
            s = int(e * FS); k = np.arange(int(.8 * FS)) / FS
            X_[0, s:s + k.size] += 8 * np.exp(-0.5 * ((k - 0.35) / 0.04) ** 2)
        ep, tt, _ = E.cut_epochs(X_, FS, ev, -0.2, 0.8)
        erp, n = E.erp_average(ep, tt, (-0.2, 0))
        pk = E.peak_measures(erp[0], tt, (0.25, 0.5))
        self.assertAlmostEqual(pk["peak_latency"], 0.35, delta=0.03); self.assertGreater(pk["peak_amp"], 6)
        tt = np.arange(int(2 * FS)) / FS - 1.0
        ep = np.zeros((60, 1, tt.size))
        for k in range(60):
            ep[k, 0] = np.where(tt < 0, 1.0, 0.5) * np.sin(2 * np.pi * 10 * tt + r.uniform(0, 6)) + 0.05 * r.standard_normal(tt.size)
        d = E.erd_ers(ep, FS, (8, 13), tt, (-0.8, -0.2))
        self.assertAlmostEqual(d[0, (tt > 0.3) & (tt < 0.8)].mean(), -75, delta=6)       # amplitude x0.5 = power -75 %

    def test_faa_names_and_sign(self):
        self.assertAlmostEqual(E.frontal_alpha_asymmetry({"EEG F3-REF": 1.0, "F4": 1.5})["FAA_F4_F3"], 0.5)


class GraphExtras(unittest.TestCase):
    def test_strength_small_world_mst(self):
        r = np.random.default_rng(0); A = r.random((8, 8)); A = (A + A.T) / 2; np.fill_diagonal(A, 0)
        g = compute_graph_selected(A, 8, ["strength", "degree", "small_world", "mst"], 0.0)
        self.assertAlmostEqual(g["Strength_Avg"], A.sum(1).mean()); self.assertEqual(g["Degree_Avg"], 7)
        self.assertAlmostEqual(g["Small_World_Sigma"], 1.0, delta=0.15)             # random weights: sigma ~ 1
        self.assertEqual(g["MST_Diameter"] >= 2, True)


if __name__ == "__main__":
    unittest.main()
