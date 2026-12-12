"""Measures page categories (Update 14): every method / metric sits in exactly one category.

The page needs Qt, so the constants are read from the source text instead of importing it.
"""
import ast
import pathlib

SRC = pathlib.Path(__file__).resolve().parents[1] / "eeg_studio" / "gui" / "pages" / "measures_page.py"


def _consts():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in ("CONN_ITEMS", "GRAPH_ITEMS", "CONN_GROUPS", "GRAPH_GROUPS"):
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


def test_every_item_in_exactly_one_group():
    c = _consts()
    for items, groups in (("CONN_ITEMS", "CONN_GROUPS"), ("GRAPH_ITEMS", "GRAPH_GROUPS")):
        keys = [k for k, _l, _d in c[items]]
        grouped = [k for ks in c[groups].values() for k in ks]
        assert sorted(keys) == sorted(grouped)


def test_result_columns_follow_the_same_categories():
    from eeg_studio.core import feature_catalog as FC
    cats = FC.categorize(["PLI", "PDC", "PAC_MVL", "MI", "Coherence", "Degree_Avg", "Modularity", "MST_Diameter"])
    assert "Connectivity" not in cats and "Graph / network" not in cats
    assert cats["Connectivity: directed"] == ["PDC"]
    assert cats["Graph: global structure"] == ["MST_Diameter"]
