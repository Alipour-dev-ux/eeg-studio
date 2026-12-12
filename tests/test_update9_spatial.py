import unittest, numpy as np
from numpy.polynomial import legendre as L
from eeg_studio.core import spatial as SP


def sphere_points(n, seed=0):
    rng = np.random.default_rng(seed)
    p = rng.normal(size=(n, 3))
    p = p[p[:, 2] > -0.3]                           # head-like cap
    return p / np.linalg.norm(p, axis=1, keepdims=True)


class TestCSD(unittest.TestCase):
    def test_legendre_harmonic(self):
        pos = sphere_points(200)
        V = L.legval(pos[:, 2], [0, 0, 1.0])        # P2(cos theta)
        T = SP.csd_transform(pos, radius=1.0)
        out = T @ V[:, None]
        out = out[:, 0]
        ratio = np.polyfit(V, out, 1)[0]
        self.assertAlmostEqual(ratio, 6.0, delta=0.5)     # CSD = -Laplacian(V) = n(n+1) V for degree n=2
        self.assertGreater(np.corrcoef(V, out)[0, 1], 0.97)

    def test_reference_free(self):
        pos = sphere_points(100)
        rng = np.random.default_rng(1)
        d = rng.normal(size=(len(pos), 50))
        a = SP.apply_csd(d, pos)
        b = SP.apply_csd(d + 7.0 * rng.normal(size=(1, 50)), pos)     # same offset on every channel
        self.assertTrue(np.allclose(a, b, atol=1e-6 * np.abs(a).max()))

    def test_shapes(self):
        pos = sphere_points(30)
        x = np.random.default_rng(2).normal(size=(4, len(pos), 100))
        self.assertEqual(SP.apply_csd(x, pos).shape, x.shape)


if __name__ == "__main__":
    unittest.main()
