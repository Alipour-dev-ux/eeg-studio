"""Measure presets that cover every kind of measure (single-channel, connectivity and graph).

A preset is a dict ``{"single": [...], "conn": [...], "graph": [...]}`` of measure keys. The Measures page ticks
exactly those boxes; nothing else changes. Pure data, no Qt, so it is tested on its own."""
from __future__ import annotations

from .config import CONNECTIVITY_KEYS, DEFAULT_CONNECTIVITY, DEFAULT_GRAPH, GRAPH_KEYS
from .measure_specs import (DEFAULT_SINGLE_CHANNEL, G_ENTROPY, G_FRACTAL, G_FREQ, G_NONLIN, G_TIME,
                            SINGLE_CHANNEL_SPECS)


def _single(*groups, fast=False, default_only=False):
    return [m.key for m in SINGLE_CHANNEL_SPECS
            if (not groups or m.group in groups) and not (fast and m.slow) and (m.default or not default_only)]


PRESETS: dict[str, dict[str, list[str]]] = {
    "Standard (same as the script)": {"single": list(DEFAULT_SINGLE_CHANNEL), "conn": list(DEFAULT_CONNECTIVITY),
                                      "graph": list(DEFAULT_GRAPH)},
    "Quick (skip the slow measures)": {"single": _single(fast=True, default_only=True), "conn": list(DEFAULT_CONNECTIVITY),
                                       "graph": list(DEFAULT_GRAPH)},
    "Spectral and time-domain only (fast)": {"single": _single(G_TIME, G_FREQ, fast=True), "conn": [], "graph": []},
    "Complexity and nonlinear only": {"single": _single(G_FRACTAL, G_NONLIN, G_ENTROPY), "conn": [], "graph": []},
    "Connectivity and graph only": {"single": [], "conn": list(DEFAULT_CONNECTIVITY), "graph": list(DEFAULT_GRAPH)},
    "Everything (all tabs, slow included)": {"single": [m.key for m in SINGLE_CHANNEL_SPECS],
                                             "conn": list(CONNECTIVITY_KEYS), "graph": list(GRAPH_KEYS)},
    "None": {"single": [], "conn": [], "graph": []},
}
CUSTOM_PRESET = "Custom selection"
