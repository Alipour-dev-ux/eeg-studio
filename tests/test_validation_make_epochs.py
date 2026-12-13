import numpy as np
import pytest

from validation.make_epochs import common_channels, select_epoch_arrays


def test_common_channels_keeps_first_order_and_cuts():
    assert common_channels([["Fz", "Cz", "Pz", "Oz"], ["Oz", "Cz", "Fz"]], 0) == ["Fz", "Cz", "Oz"]
    assert common_channels([["Fz", "Cz", "Pz", "Oz"], ["Oz", "Cz", "Fz"]], 2) == ["Fz", "Cz"]
    assert common_channels([], 5) == []


def test_select_arrays_reorders_to_common_channels_and_limits_epochs():
    a = np.arange(5 * 3 * 4, dtype=float).reshape(5, 3, 4)
    b = np.arange(7 * 3 * 4, dtype=float).reshape(7, 3, 4) + 1000
    chans, sel, fs = select_epoch_arrays({"s1": (["Fz", "Cz", "Pz"], a, 250.0), "s2": (["Pz", "Fz", "Cz"], b, 250.0)},
                                         max_channels=2, max_epochs=4)
    assert chans == ["Fz", "Cz"] and fs == 250.0
    assert sel["s1"].shape == (4, 2, 4) and sel["s2"].shape == (4, 2, 4)
    assert np.array_equal(sel["s1"][:, 0], a[:4, 0])             # Fz of s1
    assert np.array_equal(sel["s2"][:, 0], b[:4, 1])             # Fz of s2 sits at index 1
    assert np.array_equal(sel["s2"][:, 1], b[:4, 2])             # Cz of s2 sits at index 2


def test_select_arrays_rejects_mixed_sampling_rates_and_disjoint_channels():
    d = np.zeros((2, 1, 4))
    with pytest.raises(ValueError):
        select_epoch_arrays({"a": (["Fz"], d, 250.0), "b": (["Fz"], d, 500.0)})
    with pytest.raises(ValueError):
        select_epoch_arrays({"a": (["Fz"], d, 250.0), "b": (["Cz"], d, 250.0)})
