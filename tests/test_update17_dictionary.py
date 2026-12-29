"""1.15.0: data_dictionary.csv and the measures reference."""
import os

import pandas as pd

from eeg_studio.core import measure_meta as MM
from eeg_studio.core import results as R
from eeg_studio.core.measure_specs import SINGLE_CHANNEL_SPECS
from tests.test_runner import env, _run  # noqa: F401


def test_every_measure_has_reference_row_and_metadata():
    rows = MM.reference_rows()
    assert len(rows) == len(SINGLE_CHANNEL_SPECS) == 43
    for r in rows:
        assert r["default_parameters"] != "not specified" and r["reference"] != "not specified", r["key"]
        assert r["definition"] and r["output_columns"]
    assert {r["key"] for r in rows if r["on_by_default"] == "yes"} == {s.key for s in SINGLE_CHANNEL_SPECS if s.default}


def test_dictionary_covers_registry_columns():
    rows = MM.dictionary_rows()
    cols = [r["column"] for r in rows]
    assert len(cols) == len(set(cols)) == sum(len(s.outputs) for s in SINGLE_CHANNEL_SPECS)
    assert all(r["measure"] and r["unit"] and r["parameter"] for r in rows)
    u = {r["column"]: r["unit"] for r in rows}
    assert u["RMS"] == "V" and u["Hjorth_Mobility"] == "rad/s" and u["Abs_Alpha"] == "V^2" and u["Rel_Alpha"] == "dimensionless"
    assert u["Largest_Lyapunov"] == "1/s" and u["IAF_Peak"] == "Hz"


def test_run_writes_dictionary_with_all_output_columns(env):
    cfg = env
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    path = os.path.join(cfg.output_dir, R.FILE_DICT)
    assert os.path.exists(path)
    d = pd.read_csv(path)
    assert list(d.columns) == ["column", "measure", "unit", "parameter", "formula"]
    for f in (R.FILE_SUMMARY, R.FILE_CHANNEL, R.FILE_EPOCH):
        for c in pd.read_csv(os.path.join(cfg.output_dir, f), nrows=0).columns:
            assert c in set(d["column"]), (f, c)
    assert d[["column", "measure", "unit", "parameter"]].notna().all().all()
    row = d[d["column"] == "PLI"].iloc[0]
    assert row["measure"].startswith("Connectivity")


def test_no_banned_affiliation_in_metadata():
    text = " ".join(str(v) for r in MM.reference_rows() + MM.dictionary_rows() for v in r.values())
    assert ("IA" + "UM") not in text
