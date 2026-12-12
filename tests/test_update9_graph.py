import unittest, numpy as np
from eeg_studio.core.graph import compute_graph_selected
from eeg_studio.core.config import PipelineConfig, GRAPH_SOURCES, UPDATE9_CONNECTIVITY

ALL = ['local_efficiency', 'participation', 'rich_club', 'hubs', 'algebraic_connectivity']


class TestGraph(unittest.TestCase):
    def test_complete_graph(self):
        n = 8
        m = np.ones((n, n)) - np.eye(n)
        r = compute_graph_selected(m, n, ALL, 0)
        self.assertAlmostEqual(r['Local_Efficiency'], 1.0, places=6)
        self.assertAlmostEqual(r['Algebraic_Connectivity'], n, places=6)
        self.assertAlmostEqual(r['Rich_Club'], 1.0, places=6)

    def test_two_modules(self):
        n = 8
        m = np.zeros((n, n))
        m[:4, :4] = 1
        m[4:, 4:] = 1
        np.fill_diagonal(m, 0)
        r = compute_graph_selected(m, n, ALL, 0)
        self.assertAlmostEqual(r['Algebraic_Connectivity'], 0.0, places=6)     # disconnected
        self.assertAlmostEqual(r['Participation_Avg'], 0.0, places=6)          # every edge stays inside its module
        m[3, 4] = m[4, 3] = 1
        r2 = compute_graph_selected(m, n, ALL, 0)
        self.assertGreater(r2['Algebraic_Connectivity'], 0.01)
        self.assertGreater(r2['Participation_Avg'], 0.0)

    def test_hub(self):
        n = 9
        m = np.zeros((n, n))
        m[0, 1:] = m[1:, 0] = 1.0                    # star
        m[1, 2] = m[2, 1] = 0.1
        r = compute_graph_selected(m, n, ['hubs'], 0)
        self.assertEqual(r['Hub_Count'], 1.0)

    def test_config(self):
        c = PipelineConfig()
        self.assertFalse(set(UPDATE9_CONNECTIVITY) & set(c.enabled_connectivity))
        for k in ("mi", "sl", "pdc"):
            self.assertIn(k, GRAPH_SOURCES)
        a = c.fingerprint()
        c.csd = True
        self.assertNotEqual(a, c.fingerprint())
        c.csd = False
        self.assertEqual(a, c.fingerprint())


if __name__ == "__main__":
    unittest.main()
