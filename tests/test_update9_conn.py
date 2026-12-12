import unittest, numpy as np
from eeg_studio.core import connectivity_more as CM
from eeg_studio.core.config import UPDATE9_CONNECTIVITY

FS = 200.0


def noise(rng, n_ep, n_ch, n_t):
    return rng.normal(size=(n_ep, n_ch, n_t))


class TestConn(unittest.TestCase):
    def test_pdc_direction(self):
        rng = np.random.default_rng(1)
        n_ep, T = 6, 1000
        D = np.zeros((n_ep, 3, T))
        for e in range(n_ep):
            x = rng.normal(size=T + 5)
            z = rng.normal(size=T)
            y = np.zeros(T)
            for t in range(3, T):
                y[t] = 0.8 * x[t + 5 - 3] + 0.2 * y[t - 1] + 0.3 * rng.normal()
            D[e] = [x[5:], y, z]
        pdc, dtf, order = CM.pdc_dtf_matrices(D, FS, 5, 40)
        self.assertGreater(pdc[0, 1], 3 * pdc[1, 0])
        self.assertGreater(dtf[0, 1], 2 * dtf[1, 0])
        self.assertLess(pdc[2, 0], pdc[0, 1] * 0.5)

    def test_ste_direction(self):
        rng = np.random.default_rng(2)
        n_ep, T = 4, 2000
        D = np.zeros((n_ep, 3, T))
        for e in range(n_ep):
            x = rng.normal(size=T + 3)
            y = x[:T] + 0.5 * rng.normal(size=T)            # y(t) follows x(t-3)
            D[e] = [x[3:], y, rng.normal(size=T)]
        m = CM.symbolic_te_matrix(D, FS, 1, 90, order=3)
        self.assertGreater(m[0, 1], 2 * m[1, 0])
        self.assertGreater(m[0, 1], 3 * m[2, 1] if m[2, 1] > 0 else 0)

    def test_mi(self):
        rng = np.random.default_rng(3)
        D = noise(rng, 4, 3, 800)
        D[:, 1] = D[:, 0] + 0.3 * rng.normal(size=D[:, 1].shape)
        m = CM.mutual_information_matrix(D, FS, 4, 40)
        self.assertGreater(m[0, 1], 5 * m[0, 2])
        self.assertTrue(np.allclose(m, m.T))

    def test_s_estimator(self):
        rng = np.random.default_rng(4)
        ind = noise(rng, 6, 6, 800)
        same = np.repeat(noise(rng, 6, 1, 800), 6, axis=1) + 0.01 * noise(rng, 6, 6, 800)
        self.assertLess(CM.s_estimator(ind, FS, 4, 40), 0.15)
        self.assertGreater(CM.s_estimator(same, FS, 4, 40), 0.9)

    def test_sync_likelihood(self):
        rng = np.random.default_rng(5)
        n_ep, T = 3, 800
        D = np.zeros((n_ep, 3, T))
        for e in range(n_ep):
            base = noise(rng, 1, 1, T)[0, 0]
            D[e] = [base, base + 0.2 * rng.normal(size=T), rng.normal(size=T)]
        m = CM.sync_likelihood_matrix(D, FS, 4, 40)
        self.assertGreater(m[0, 1], 0.4)
        self.assertLess(abs(m[0, 2]), 0.15)

    def test_pac(self):
        rng = np.random.default_rng(6)
        fs, T = 250.0, 2500
        t = np.arange(T) / fs
        slow = np.sin(2 * np.pi * 6 * t)
        coupled = slow + (1 + slow) * 0.3 * np.sin(2 * np.pi * 38 * t) + 0.1 * rng.normal(size=T)
        uncoup = slow + 0.3 * np.sin(2 * np.pi * 38 * t) + 0.1 * rng.normal(size=T)
        D = np.stack([coupled, uncoup])[None]
        mv = CM.pac_mvl(D, fs)
        pl = CM.pac_plv(D, fs)
        self.assertGreater(mv[0], 3 * mv[1])
        self.assertGreater(pl[0], pl[1] + 0.3)

    def test_compute_more(self):
        rng = np.random.default_rng(7)
        D = noise(rng, 3, 4, 500)
        s, mats = CM.compute_more(D, FS, 4, 40, list(UPDATE9_CONNECTIVITY))      # every key the config offers must be handled
        for k in ("MI", "Sync_Likelihood", "S_Estimator", "PDC", "DTF", "STE", "PAC_MVL", "PAC_PLV"):
            self.assertTrue(np.isfinite(s[k]), k)
        self.assertIn("PDC_sym", mats)


if __name__ == "__main__":
    unittest.main()
