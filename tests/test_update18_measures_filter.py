"""1.15.1: the Measures search box filters all three tabs; 'Select all shown' acts on every tab."""
import importlib.util

import pytest

from tests import qt_fake

if importlib.util.find_spec("PySide6") is not None:
    pytest.skip("real PySide6 present: this test uses a fake Qt", allow_module_level=True)
qt_fake.install()

from eeg_studio.gui.pages import measures_page as mp  # noqa: E402


@pytest.fixture
def page():
    return mp.MeasuresPage()


def _visible(page, tab):
    return {k for (t, k), (w, _h, _cb) in page._rows.items() if t == tab and w.isVisible()}


def test_registry_covers_all_tabs(page):
    assert {t for t, _ in page._rows} == {"single", "conn", "graph"}
    assert len([1 for t, _ in page._rows if t == "single"]) == 43
    assert len(page.conn_boxes) == len([1 for t, _ in page._rows if t == "conn"])
    assert len(page.graph_boxes) == len([1 for t, _ in page._rows if t == "graph"])


def test_filter_hides_on_every_tab(page):
    page.search.setText("entropy")
    assert 0 < len(_visible(page, "single")) < 43
    page.search.setText("coherence")                      # connectivity descriptions, not single-channel
    assert _visible(page, "conn") and len(_visible(page, "conn")) < len(page.conn_boxes)
    page.search.setText("degree")                          # a graph metric
    assert "degree" in _visible(page, "graph") and not _visible(page, "conn") - set()
    assert page.tabs.titles[2].startswith("Graph (") and "match" in page.search_info.text()
    page.search.setText("")
    assert len(_visible(page, "single")) == 43 and _visible(page, "conn") == set(page.conn_boxes)
    assert page.tabs.titles == ["Single-channel", "Connectivity", "Graph"] and page.search_info.text() == ""


def test_select_shown_acts_on_all_tabs(page):
    page.select_everything(False)
    page.search.setText("pli")                             # connectivity (PLI, wPLI, PLV...) and maybe others
    page._set_shown(True)
    on_conn = {k for k, cb in page.conn_boxes.items() if cb.isChecked()}
    assert {"pli_mne", "wpli_mne"} <= on_conn
    assert all(not cb.isChecked() for k, cb in page.conn_boxes.items() if "pli" not in page._rows[("conn", k)][1])
    page._set_shown(False)
    assert not any(cb.isChecked() for cb in page.conn_boxes.values())
    page.search.setText("")
    page._set_shown(True)                                  # no filter: everything on every tab
    assert all(cb.isChecked() for b in (page.single_boxes, page.conn_boxes, page.graph_boxes) for cb in b.values())


def test_empty_groups_are_hidden(page):
    page.search.setText("zzzz-no-match")
    assert all(not box.isVisible() for _t, box, _k in page._group_boxes)
    assert page.tabs.titles[0] == "Single-channel (0)"
