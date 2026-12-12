import numpy as np

from eeg_studio.core.tabledata import TableData


def make():
    subj = np.array(["01", "02", "10", "02", "01"])
    chan = np.array(["Fz", "Cz", "Pz", "Oz", "Cz"])
    val = np.array([3.0, np.nan, 1.5, 2.0, 10.0])
    n = np.array([5, 4, 3, 2, 1])
    return TableData(["subject", "channel", "val", "n"], [subj, chan, val, n])


def test_basic_access_and_format():
    t = make()
    assert (t.n_rows, t.n_cols) == (5, 4)
    assert t.text(0, 0) == "01" and t.text(0, 2) == "3" and t.text(1, 2) == "" and t.text(2, 3) == "3"


def test_sort_numeric_nan_last_both_directions():
    t = make()
    t.sort(2, True)
    assert [t.text(i, 2) for i in range(5)] == ["1.5", "2", "3", "10", ""]
    t.sort(2, False)
    assert [t.text(i, 2) for i in range(5)] == ["10", "3", "2", "1.5", ""]


def test_sort_text_and_int():
    t = make()
    t.sort(0, True)
    assert [t.text(i, 0) for i in range(5)] == ["01", "01", "02", "02", "10"]
    t.sort(3, False)
    assert [t.text(i, 3) for i in range(5)] == ["5", "4", "3", "2", "1"]


def test_filter_keeps_sort_and_is_case_insensitive():
    t = make()
    t.sort(2, True)
    t.set_filter("CZ")
    assert t.n_rows == 2 and [t.text(i, 2) for i in range(2)] == ["10", ""]   # sort order survives the filter
    assert sorted(t.text(i, 1) for i in range(t.n_rows)) == ["Cz", "Cz"]
    t.set_filter("")
    assert t.n_rows == 5
    t.set_filter("zzz")
    assert t.n_rows == 0
    t.sort(2, True)                         # sorting an empty view must not fail
    assert t.n_rows == 0


def test_filter_matches_subject_column_too():
    t = make()
    t.set_filter("10")
    assert t.n_rows == 1 and t.text(0, 0) == "10"


def test_large_table_is_fast():
    import time
    n = 1_000_000
    rng = np.random.default_rng(0)
    t = TableData(["subject", "x"], [rng.integers(0, 300, n).astype(str), rng.standard_normal(n)])
    t0 = time.time()
    t.sort(1, False)
    t.set_filter("12")
    assert time.time() - t0 < 3.0
