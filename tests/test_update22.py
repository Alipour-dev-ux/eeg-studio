import numpy as np
import pytest

from eeg_studio.core import formulas as FM
from eeg_studio.core import measure_meta as MM
from eeg_studio.core import min_length as ML
from eeg_studio.core.config import PipelineConfig
from eeg_studio.core.measure_specs import SINGLE_CHANNEL_BY_KEY, SINGLE_CHANNEL_SPECS
from eeg_studio.core.notes import config_notes


def test_every_measure_and_output_has_a_formula():
    assert not [s.key for s in SINGLE_CHANNEL_SPECS if s.key not in FM.SINGLE]
    assert set(MM.MN.CONNECTIVITY) <= set(FM.CONNECTIVITY)
    assert set(MM.GRAPH_OUTPUTS) <= set(FM.GRAPH)
    assert not [r["column"] for r in MM.dictionary_rows() if not r["formula"]]
    for r in MM.full_reference_rows():
        assert r["formula"] != "not specified", r["key"]


def test_iaf_bands_warning_with_default_epoch():
    cfg = PipelineConfig(enabled_single=["iaf_bands"], epoch_duration=2.0, target_sfreq=250.0)
    assert any("512 samples" in n for n in config_notes(cfg))
    cfg.epoch_duration = 4.0
    assert not any("samples per epoch" in n for n in config_notes(cfg))


@pytest.mark.parametrize("key", sorted(k for k in ML.FIXED if k != "specparam") + list(ML.HALF_SECOND))
def test_minimum_length_gives_values(key):
    from eeg_studio.core.measures import _build_dispatch
    fs = 250.0
    n = ML.min_samples(key, fs)
    t = np.arange(n) / fs
    x = (np.random.default_rng(0).standard_normal(n) * 5 + 10 * np.sin(2 * np.pi * 10 * t)) * 1e-6
    out = _build_dispatch(fs)[key](x)
    assert all(np.isfinite(out[c]) for c in SINGLE_CHANNEL_BY_KEY[key].outputs)
