import unittest
from eeg_studio.core import channels as C


def make_report(lost):
    """lost: {uid: {channel: status}} on a 10-channel union."""
    union = [f"Ch{i}" for i in range(10)]
    status = {uid: {n: lost.get(uid, {}).get(n, "ok") for n in union} for uid in ("s1", "s2", "s3", "s4")}
    return {"units": ["s1", "s2", "s3", "s4"], "union": union, "status": status}


class TestRanking(unittest.TestCase):
    def setUp(self):
        self.rep = make_report({"s2": {"Ch0": "bad"}, "s3": {f"Ch{i}": "bad" for i in range(7)}, "s4": {"Ch1": "flat", "Ch2": "missing", "Ch3": "bad"}})

    def test_order_and_categories(self):
        rows = C.rank_recordings(self.rep)
        self.assertEqual([r["uid"] for r in rows], ["s1", "s2", "s4", "s3"])          # most usable channels first
        cat = {r["uid"]: r["category"] for r in rows}
        self.assertEqual(cat, {"s1": "Complete", "s2": "Minor loss", "s4": "Moderate loss", "s3": "Severe loss"})
        s4 = rows[2]
        self.assertEqual((s4["n_good"], s4["n_bad"], s4["n_flat"], s4["n_missing"], s4["n_lost"]), (7, 1, 1, 1, 3))

    def test_common_set_grows_when_a_subject_is_excluded(self):
        everyone = C.common_for(self.rep, ["s1", "s2", "s3", "s4"])
        without_bad = C.common_for(self.rep, ["s1", "s2", "s4"])
        self.assertEqual(len(everyone), 3)             # only Ch7-Ch9 survive the seven bad channels of s3
        self.assertEqual(len(without_bad), 6)
        self.assertTrue(set(everyone) <= set(without_bad))
        self.assertEqual(C.common_for(self.rep, []), [])

    def test_exclusions_for(self):
        self.assertEqual(C.exclusions_for(self.rep, 5), ["s3"])
        self.assertEqual(set(C.exclusions_for(self.rep, 0)), {"s2", "s3", "s4"})
        self.assertEqual(C.exclusions_for(self.rep, 99), [])


if __name__ == "__main__":
    unittest.main()
