"""Update 10: connectivity storage (long edge list) and display helpers."""
import json
import os

import matplotlib
import numpy as np
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from eeg_studio.core import conn_view as C
from eeg_studio.core import results as R
from eeg_studio.core.config import PipelineConfig

CH = ["Fz", "Cz", "Pz"]
SYM = np.array([[0, .5, .2], [.5, 0, .7], [.2, .7, 0.]])
DIR = np.arange(9.).reshape(3, 3) / 9


def _part(root, sid, fp, **mats):
    d = os.path.join(root, "parts", sid)
    os.makedirs(d)
    np.savez_compressed(os.path.join(d, "matrices.npz"), channels=np.array(CH), **mats)
    json.dump({"subject": sid, "condition": "EC", "unit": sid, "status": "ok", "fingerprint": fp,
               "channel_set": None, "summary": {"subject": sid, "condition": "EC"}}, open(os.path.join(d, R.META), "w"))


def test_edge_rows_symmetric_once_directed_both_ways():
    rows = list(C.edge_rows("S1", "EC", CH, {"PLI": SYM, "PDC": DIR}))
    assert sum(r[2] == "PLI" for r in rows) == 3 and sum(r[2] == "PDC" for r in rows) == 6
    assert {(r[3], r[4]) for r in rows if r[2] == "PDC"} >= {("Fz", "Cz"), ("Cz", "Fz")}
    assert all(r[3] != r[4] for r in rows)


def test_merge_writes_edges_only_for_current_settings(tmp_path):
    cfg = PipelineConfig(save_matrices=True)
    _part(str(tmp_path), "S1", cfg.fingerprint(), PLI=SYM)
    _part(str(tmp_path), "S2", "other-settings", PLI=SYM)
    out = R.merge_results(str(tmp_path), cfg, channel_set=None)
    assert "connectivity_edges" in out["files"]
    lines = open(out["files"]["connectivity_edges"]).read().strip().splitlines()
    assert len(lines) == 1 + 3 and all(l.startswith("S1,") for l in lines[1:])


def test_no_matrices_no_edge_file(tmp_path):
    cfg = PipelineConfig(save_matrices=False)
    assert "connectivity_edges" not in R.merge_results(str(tmp_path), cfg)["files"]


def test_plot_matrix_masks_diagonal_and_sets_scale():
    f, ax = plt.subplots()
    im = C.plot_matrix(ax, SYM, CH, "PLI")
    assert im.get_clim() == (0, 1) and np.ma.is_masked(im.get_array()[0, 0])
    f, ax = plt.subplots()
    C.plot_matrix(ax, DIR, CH, "PDC")
    assert ax.get_xlabel().startswith("target") and ax.get_ylabel().startswith("source")


def test_group_mean_ignores_nan():
    a, b = SYM.copy(), SYM * 3
    b[0, 1] = np.nan
    g = C.group_mean([a, b])
    assert g[0, 1] == 0.5 and np.isclose(g[1, 2], 1.4)
