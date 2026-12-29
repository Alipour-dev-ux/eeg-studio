"""1.16.0: plot readout, details text, count axis, and the By-group bar fix."""
import json

import matplotlib
import numpy as np
import pandas as pd
matplotlib.use("Agg")
from matplotlib.figure import Figure

from eeg_studio.core import plot_info as PI, result_plots as RP

DF = pd.DataFrame({"subject": ["a", "a", "b", "b"], "condition": ["EC", "EO", "EC", "EO"],
                   "DFA": [1.0, 2.0, 3.0, 4.0], "PLI": [.1, .2, .3, .5]})


def test_count_axis_names_what_is_counted_and_hover_matches_bars():
    ax = Figure().add_subplot(111)
    RP.histogram(ax, DF, "DFA", noun="recordings")
    assert ax.get_ylabel() == "Number of recordings"
    heights = [p.get_height() for p in ax.patches]
    assert sum(heights) == 4
    first = ax.patches[0]
    text, _ = ax.eegs_hover(first.get_x() + first.get_width() / 2, 0.1)
    assert f"{int(heights[0])} recordings" in text
    assert ax.eegs_hover(100.0, 0.1) is None


def test_by_group_never_hides_rows_behind_one_bar():
    ax = Figure().add_subplot(111)
    RP.by_group(ax, DF, "DFA", "condition", True)              # two recordings per condition -> box plot
    assert not ax.patches or len(ax.patches) == 2 and ax.lines
    text, _ = ax.eegs_hover(1, 2.0)
    assert "n = 2" in text and "median 2" in text
    ax = Figure().add_subplot(111)
    RP.by_group(ax, DF.iloc[[0, 2]], "DFA", "subject", True)   # one row each -> bars
    assert [p.get_height() for p in ax.patches] == [1.0, 3.0]
    assert "DFA = 3" in ax.eegs_hover(1.1, 0.5)[0]


def test_scatter_and_matrix_readout():
    fig = Figure(); ax = fig.add_subplot(111)
    RP.scatter(ax, DF, "DFA", "PLI")
    fig.canvas.draw()
    text, _ = ax.eegs_hover(3.0, 0.3)
    assert "subject b" in text and "condition EC" in text and "PLI = 0.3" in text
    assert ax.eegs_hover(2.5, 0.45) is None
    fig = Figure(); ax = fig.add_subplot(111)
    RP.matrix(fig, ax, np.array([[0, .25], [.25, 0]]), ["Fz", "Cz"], "PLI")
    assert ax.eegs_hover(1, 0)[0] == "Fz – Cz\nPLI = 0.25"
    assert ax.eegs_hover(0, 0) is None and ax.eegs_hover(5, 0) is None


def test_details_state_the_parameters_used(tmp_path):
    cfg = {"preprocessing_mode": {"bandpass": "skip", "rereference": "auto"}, "epoch_duration": 2.0, "max_epochs": 0,
           "conn_fmin": 8.0, "conn_fmax": 13.0, "graph_threshold_pct": 80.0}
    (tmp_path / "config_used.json").write_text(json.dumps(cfg))
    loaded = PI.load_run_config(str(tmp_path))
    t = PI.describe("Histogram", "subject_summary", "PLI", n=6, cfg=loaded)
    assert "number of recordings" in t and "band 8.0-13.0 Hz" in t and "no band-pass applied" in t
    assert "20% of edges" in PI.feature_line("Degree_Avg", loaded)
    assert "not available" in PI.run_settings(PI.load_run_config(str(tmp_path / "none")))


def test_connectivity_summaries_and_names():
    from eeg_studio.core import conn_summaries as CS, feature_catalog as FC
    from eeg_studio.core.config import PipelineConfig
    ch = ["F3", "F4", "Fz", "P3", "P4", "FC1"]
    m = np.zeros((6, 6))
    for i in range(6):
        for j in range(i + 1, 6):
            m[i, j] = m[j, i] = 0.1
    m[0, 1] = m[1, 0] = 0.9                                    # F3-F4
    out = CS.summarise({"PLI": m, "PDC": m}, ch)
    assert np.isclose(out["PLI_frontal"], (0.9 + 0.1 + 0.1) / 3)
    assert np.isclose(out["PLI_interhemispheric"], 0.5) and out["PLI_max"] == 0.9
    assert np.isclose(out["PLI_fronto_parietal"], 0.1) and not any(k.startswith("PDC") for k in out)
    assert np.isnan(CS.summarise({"PLI": np.zeros((2, 2))}, ["O1", "O2"])["PLI_frontal"])
    assert FC.category_of("PLI_frontal") == FC.category_of("PLI")
    assert FC.category_of("Imaginary_Coherence_abs") == FC.category_of("Imaginary_Coherence")
    cfg = PipelineConfig()
    base = cfg.fingerprint()
    cfg.conn_summaries = True
    assert cfg.fingerprint() != base
