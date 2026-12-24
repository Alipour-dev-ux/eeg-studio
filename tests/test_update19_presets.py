"""1.15.2: page-wide measure presets - every option is valid and covers all three tabs."""
import importlib.util

import pytest

from eeg_studio.core.config import CONNECTIVITY_KEYS, GRAPH_KEYS, PipelineConfig
from eeg_studio.core.measure_specs import SINGLE_CHANNEL_SPECS
from eeg_studio.core.presets import CUSTOM_PRESET, PRESETS

SINGLE = {m.key for m in SINGLE_CHANNEL_SPECS}


def test_keys_are_real_and_unique():
    for name, p in PRESETS.items():
        assert set(p) == {"single", "conn", "graph"}, name
        assert set(p["single"]) <= SINGLE and set(p["conn"]) <= set(CONNECTIVITY_KEYS) and set(p["graph"]) <= set(GRAPH_KEYS), name
        assert all(len(v) == len(set(v)) for v in p.values()), name


def test_each_preset_makes_a_valid_config():
    for name, p in PRESETS.items():
        if name == "None":
            continue                                    # nothing selected is rejected on purpose
        cfg = PipelineConfig(data_path="/tmp/in", output_dir="/tmp/out")
        cfg.enabled_single, cfg.enabled_connectivity, cfg.enabled_graph = p["single"], p["conn"], p["graph"]
        assert cfg.validate() == [], (name, cfg.validate())


def test_graph_always_has_a_matrix_source():
    for name, p in PRESETS.items():
        if p["graph"]:
            assert {"pli_mne", "wpli_mne", "imcoh_mne"} & set(p["conn"]), name


def test_presets_differ_and_cover_each_tab():
    sigs = {name: tuple(tuple(sorted(v)) for v in p.values()) for name, p in PRESETS.items()}
    assert len(set(sigs.values())) == len(PRESETS)
    assert PRESETS["Quick (skip the slow measures)"]["single"] != PRESETS["Standard (same as the script)"]["single"]
    assert not any(m.slow for m in SINGLE_CHANNEL_SPECS if m.key in PRESETS["Quick (skip the slow measures)"]["single"])
    assert PRESETS["Everything (all tabs, slow included)"]["single"] == [m.key for m in SINGLE_CHANNEL_SPECS]


try:
    _real_qt = importlib.util.find_spec("PySide6") is not None
except ValueError:                                       # the fake Qt of another test module is already installed
    _real_qt = False
if not _real_qt:
    from tests import qt_fake
    qt_fake.install()
    from eeg_studio.gui.pages import measures_page as mp

    def _state(page):
        return {t: {k for k, cb in b.items() if cb.isChecked()} for t, b in page._all_boxes().items()}

    def test_page_applies_preset_to_all_tabs_and_marks_custom():
        page = mp.MeasuresPage()
        for name, p in PRESETS.items():
            page.preset.setCurrentText(name)
            assert _state(page) == {t: set(v) for t, v in p.items()}, name
        page.preset.setCurrentText("Connectivity and graph only")
        page.single_boxes["tkeo"].setChecked(True)
        assert page.preset.currentText() == CUSTOM_PRESET
        page.conn_boxes["coh"].setChecked(True)
        page.single_boxes["tkeo"].setChecked(False)
        assert page.preset.currentText() == CUSTOM_PRESET
        page.conn_boxes["coh"].setChecked(False)
        assert page.preset.currentText() == "Connectivity and graph only"
