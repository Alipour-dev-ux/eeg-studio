import unittest, numpy as np
from eeg_studio.core import extras as E, hrv as HRV, nbs as NBS, time_frequency as TF


class TestExtras(unittest.TestCase):
    def test_ersp_itpc(self):
        rng = np.random.default_rng(0)
        fs, n, L = 250.0, 40, 500
        t = np.arange(-1.0, 1.0, 1 / fs)
        X = rng.normal(size=(n, 1, L)) * 0.5
        burst = (t > 0.2) & (t < 0.6)
        X[:, 0, burst] += 2.0 * np.sin(2 * np.pi * 10 * t[burst])          # phase-locked 10 Hz burst
        r = TF.ersp_itpc(X, fs, t, freqs=np.array([6.0, 10.0, 20.0]))
        i10, i20 = 1, 2
        tb = (t > 0.3) & (t < 0.5)
        self.assertGreater(r["ersp"][0, i10, tb].mean(), 6.0)
        self.assertLess(abs(r["ersp"][0, i20, tb].mean()), 2.0)
        self.assertGreater(r["itpc"][0, i10, tb].mean(), 0.8)
        self.assertLess(r["itpc"][0, i20, tb].mean(), 0.4)

    def test_asymmetry(self):
        d = E.asymmetry_pairs({"EEG C3-REF": 1.0, "EEG C4-REF": 1.5, "P3": 0.2})
        self.assertEqual(list(d), ["ASY_C4_C3"])
        self.assertAlmostEqual(d["ASY_C4_C3"], 0.5)

    def test_hrv(self):
        fs, dur = 250.0, 180
        t = np.arange(0, dur, 1 / fs)
        beat, tb = [], 0.0
        while tb < dur:
            beat.append(tb)
            tb += 1.0 + 0.05 * np.sin(2 * np.pi * 0.25 * tb)               # 60 bpm, 0.25 Hz (HF) modulation
        ecg = np.zeros_like(t)
        for b in beat:
            ecg += np.exp(-((t - b) ** 2) / (2 * 0.012 ** 2))
        ecg += 0.02 * np.random.default_rng(1).normal(size=len(t)) + 0.2 * np.sin(2 * np.pi * 0.3 * t)
        r = HRV.hrv_from_ecg(ecg, fs)
        self.assertAlmostEqual(r["HR_Mean"], 60.0, delta=2.0)
        self.assertGreater(r["HRV_RMSSD"], 15.0)
        self.assertGreater(r["HRV_HF"], 3 * r["HRV_LF"])

    def test_hrv_without_plausible_rr_returns_nan(self):
        fs, dur = 250.0, 60
        t = np.arange(0, dur, 1 / fs)
        ecg = np.zeros_like(t)
        for b in np.arange(0, dur, 0.27):                                    # 222 bpm: every RR is below the 0.3 s limit
            ecg += np.exp(-((t - b) ** 2) / (2 * 0.012 ** 2))
        ecg += 0.02 * np.random.default_rng(1).normal(size=len(t))
        r = HRV.hrv_from_ecg(ecg, fs)
        self.assertEqual(r["HRV_quality"], "unreliable")
        self.assertTrue(all(np.isnan(r[k]) for k in ("HR_Mean", "HRV_SDNN", "HRV_RMSSD", "HRV_pNN50", "HRV_LF", "HRV_HF", "HRV_LF_HF")))

    def test_nbs(self):
        rng = np.random.default_rng(2)
        n, ng = 16, 25
        A = rng.normal(size=(ng, n, n)); B = rng.normal(size=(ng, n, n))
        A = (A + A.transpose(0, 2, 1)) / 2; B = (B + B.transpose(0, 2, 1)) / 2
        r0 = NBS.nbs(A, B, 3.0, 200, 0)
        self.assertTrue(all(c["p"] > 0.05 for c in r0["components"]))      # null: nothing significant
        sub = [0, 1, 2, 3, 4]
        for i in sub:
            for j in sub:
                if i != j:
                    A[:, i, j] += 1.2
        r1 = NBS.nbs(A, B, 3.0, 200, 0)
        top = r1["components"][0]
        self.assertLess(top["p"], 0.05)
        self.assertTrue(set(sub) <= set(top["nodes"]))


def _ecg(beats, fs=250.0, dur=120, seed=0):
    t = np.arange(0, dur, 1 / fs)
    x = 0.02 * np.random.default_rng(seed).normal(size=len(t))
    for b in beats:
        x += np.exp(-((t - b) ** 2) / (2 * 0.012 ** 2))
    return x


class TestHrvArtefacts(unittest.TestCase):
    base = np.arange(0.4, 120, 0.8)

    def test_one_missed_extra_or_early_beat_does_not_inflate(self):
        early = self.base.copy()
        early[70] -= 0.3
        for beats in (np.delete(self.base, 70), np.sort(np.append(self.base, self.base[70] + 0.4)), early):
            r = HRV.hrv_from_ecg(_ecg(beats), 250.0)
            self.assertLess(r["HRV_RMSSD"], 5.0)
            self.assertLess(r["HRV_SDNN"], 5.0)
            self.assertAlmostEqual(r["HR_Mean"], 75.0, delta=0.2)
            self.assertGreater(r["HRV_artefact_pct"], 0.0)
            self.assertEqual(r["HRV_quality"], "ok")

    def test_real_variability_is_not_removed(self):
        b = [0.4]
        while b[-1] < 119:
            b.append(b[-1] + 0.9 + 0.06 * np.sin(2 * np.pi * 0.25 * b[-1]))
        r = HRV.hrv_from_ecg(_ecg(b), 250.0)
        self.assertEqual(r["HRV_artefact_pct"], 0.0)
        self.assertGreater(r["HRV_RMSSD"], 40.0)

    def test_signal_without_ecg_is_marked_unreliable(self):
        for seed in range(5):
            r = HRV.hrv_from_ecg(np.random.default_rng(10 + seed).normal(size=30000), 250.0)
            self.assertEqual(r["HRV_quality"], "unreliable")
            self.assertTrue(np.isnan(r["HR_Mean"]) and np.isnan(r["HRV_RMSSD"]))


if __name__ == "__main__":
    unittest.main()
