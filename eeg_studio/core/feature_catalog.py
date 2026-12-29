"""Which category a result column belongs to (Update 10). Used to group the Results page pickers and column filter.

Single-channel columns follow the measure registry (Fractal / Nonlinear / Entropy / Time / Frequency); the rest are
connectivity, graph, derived asymmetry and run information.
"""
from __future__ import annotations

from typing import Dict, Iterable, List

from .measure_specs import SINGLE_CHANNEL_SPECS, SINGLE_GROUPS

CAT_INFO = "Run information"
CAT_CONN = "Connectivity"
CAT_GRAPH = "Graph / network"
CAT_ASYM = "Asymmetry (derived from alpha power)"
CAT_OTHER = "Other"
# Connectivity and graph columns are split into the same categories as the Measures page (Update 14).
_CONN_SUB = {
    "Connectivity: phase synchrony": ("PLI", "wPLI", "wPLI_debiased", "PLV_pn_eeg"),
    "Connectivity: amplitude and spectral coupling": ("Coherence", "Imaginary_Coherence", "AEC_orth"),
    "Connectivity: nonlinear / information": ("MI", "Sync_Likelihood", "S_Estimator"),
    "Connectivity: directed": ("PDC", "DTF", "STE", "MVAR_Order"),
    "Connectivity: cross-frequency": ("PAC_MI", "PAC_MVL", "PAC_PLV"),
}
_GRAPH_SUB = {
    "Graph: degree and strength": ("Degree_Avg", "Strength_Avg"),
    "Graph: integration (paths)": ("Path_Length", "Global_Efficiency", "Algebraic_Connectivity", "Spectral_Radius"),
    "Graph: segregation (clusters)": ("Clustering_Avg", "Local_Efficiency", "Modularity", "Participation_Avg"),
    "Graph: centrality and hubs": ("Betweenness_Avg", "Eigenvector_Avg", "Hub_Count", "Hub_Strength_Max", "Rich_Club"),
    "Graph: global structure": ("Assortativity", "Small_World_Sigma", "MST_Diameter", "MST_Leaf_Fraction",
                                "MST_Mean_Strength"),
}
_SUB_OF = {c: k for sub in (_CONN_SUB, _GRAPH_SUB) for k, cols in sub.items() for c in cols}
CATEGORY_ORDER = list(SINGLE_GROUPS) + list(_CONN_SUB) + list(_GRAPH_SUB) + [CAT_CONN, CAT_GRAPH, CAT_ASYM, CAT_INFO,
                                                                                CAT_OTHER]

_INFO = {"subject", "condition", "epoch", "channel", "unit"}
_INFO_PREFIX = ("n_",)
_CONN = {"PLI", "wPLI", "Imaginary_Coherence", "PLV_pn_eeg", "Coherence", "wPLI_debiased", "AEC_orth", "PAC_MI",
         "MI", "Sync_Likelihood", "PDC", "DTF", "STE", "S_Estimator", "MVAR_Order", "PAC_MVL", "PAC_PLV"}
_GRAPH = {"Algebraic_Connectivity", "Assortativity", "Betweenness_Avg", "Clustering_Avg", "Degree_Avg",
          "Eigenvector_Avg", "Global_Efficiency", "Hub_Count", "Hub_Strength_Max", "Local_Efficiency",
          "MST_Diameter", "MST_Leaf_Fraction", "MST_Mean_Strength", "Modularity", "Participation_Avg", "Path_Length",
          "Rich_Club", "Small_World_Sigma", "Spectral_Radius", "Strength_Avg"}
_FROM_SPECS: Dict[str, str] = {out: s.group for s in SINGLE_CHANNEL_SPECS for out in s.outputs}


def category_of(col: str) -> str:
    c = str(col)
    if c in _INFO or c.startswith(_INFO_PREFIX):
        return CAT_INFO
    if c in _FROM_SPECS:
        return _FROM_SPECS[c]
    if c in _SUB_OF:
        return _SUB_OF[c]
    if c in _CONN:
        return CAT_CONN
    for suf in ("_abs", "_frontal", "_fronto_parietal", "_interhemispheric", "_max"):
        if c.endswith(suf) and c[:-len(suf)] in _CONN:
            return category_of(c[:-len(suf)])
    if c in _GRAPH:
        return CAT_GRAPH
    if c.startswith(("FAA_", "ASY_")):
        return CAT_ASYM
    return CAT_OTHER


def categorize(columns: Iterable[str]) -> Dict[str, List[str]]:
    """{category: [columns]} in a stable display order; empty categories are left out."""
    out: Dict[str, List[str]] = {}
    for c in columns:
        out.setdefault(category_of(c), []).append(c)
    return {k: out[k] for k in CATEGORY_ORDER if k in out}


# Display types, grouped the way the picker shows them.
PLOT_GROUPS = {
    "Distribution": ["Histogram"],
    "Comparison": ["By group"],
    "Relationship": ["Scatter", "PCA of features"],
    "Connectivity": ["Matrix heat map", "Group mean matrix"],
}
