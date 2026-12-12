"""Update 10: feature categories and plot drawing/export without Qt."""
import matplotlib
import numpy as np
import pandas as pd
matplotlib.use("Agg")
from matplotlib.figure import Figure

from eeg_studio.core import feature_catalog as FC, result_plots as RP

DF = pd.DataFrame({"subject": ["a", "a", "b", "b"], "channel": ["Fz", "Cz"] * 2,
                   "Alpha_Log_Power": [1., 2, 3, 4], "PLI": [.1, .2, .3, np.inf], "Degree_Avg": [1., 2, 3, 4]})


def test_categories():
    c = FC.categorize(DF.columns)
    assert c["Run information"] == ["subject", "channel"]
    assert "Alpha_Log_Power" in c["Frequency domain"] and c["Connectivity: phase synchrony"] == ["PLI"] and c["Graph: degree and strength"] == ["Degree_Avg"]
    assert list(c)[0] == "Frequency domain" or list(c)[0] in FC.CATEGORY_ORDER


def test_plots_return_plotted_data_and_save(tmp_path):
    fig = Figure()
    h = RP.histogram(fig.add_subplot(111), DF, "PLI")
    assert len(h) == 3                                          # inf removed
    fig = Figure(); g = RP.by_group(fig.add_subplot(111), DF, "Alpha_Log_Power", "subject", False)
    assert len(g) == 4
    fig = Figure(); s = RP.scatter(fig.add_subplot(111), DF, "Alpha_Log_Power", "Degree_Avg")
    assert len(s) == 4
    for ext in ("png", "svg", "pdf"):
        fig.savefig(tmp_path / f"x.{ext}")
        assert (tmp_path / f"x.{ext}").stat().st_size > 0


def test_matrix_plot_table():
    fig = Figure(); m = np.array([[0, .4], [.4, 0.]])
    t = RP.matrix(fig, fig.add_subplot(111), m, ["Fz", "Cz"], "PLI")
    assert list(t.index) == ["Fz", "Cz"]
