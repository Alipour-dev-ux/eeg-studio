"""Update 10: only the features the user ticked appear in the output (no extra columns)."""
import numpy as np
from eeg_studio.core.measure_specs import SINGLE_CHANNEL_BY_KEY, SINGLE_CHANNEL_SPECS
from eeg_studio.core.measures import run_single_channel_measures

FS = 250.0
SIG = np.random.default_rng(1).standard_normal(1000)
FAST = [s.key for s in SINGLE_CHANNEL_SPECS if not s.slow]


def test_each_fast_measure_emits_only_its_declared_columns():
    for key in FAST:
        got = set(run_single_channel_measures(SIG, FS, [key]))
        assert got <= set(SINGLE_CHANNEL_BY_KEY[key].outputs), (key, got - set(SINGLE_CHANNEL_BY_KEY[key].outputs))


def test_selection_is_the_union_of_the_selected_outputs():
    pick = FAST[:3]
    got = set(run_single_channel_measures(SIG, FS, pick))
    want = set().union(*[set(SINGLE_CHANNEL_BY_KEY[k].outputs) for k in pick])
    assert got <= want and got
    for k in FAST[3:]:
        assert not (set(SINGLE_CHANNEL_BY_KEY[k].outputs) - want) & got


def test_nothing_selected_gives_nothing():
    assert run_single_channel_measures(SIG, FS, []) == {}
