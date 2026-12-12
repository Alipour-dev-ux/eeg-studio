"""Update 12 regression tests: CSD reaches the MNE connectivity measures, and the quality review unticks whole units."""
import numpy as np

from eeg_studio.core import runner as RN
from eeg_studio.core import spatial as SP
from eeg_studio.core.dataset import rows_to_untick, units_with_ticked_rows
from tests.test_core import synth
from tests.test_runner import N_CH, FakeRaw, _fake_epochs, _fake_load, env, _run  # noqa: F401  (env is a fixture)


def _positions(n):
    """n distinct points on a unit sphere (never zero, so CSD accepts them)."""
    rng = np.random.default_rng(3)
    p = rng.normal(size=(n, 3))
    return p / np.linalg.norm(p, axis=1, keepdims=True)


def _load_with_positions(sid, structure, cfg):
    raw, info = _fake_load(sid, structure, cfg)
    pos = _positions(N_CH)
    raw.info["chs"] = [{"loc": np.concatenate([p, np.zeros(9)])} for p in pos]
    return raw, info


def _record_connectivity(monkeypatch):
    seen = []

    def fake(conn_input, sfreq, enabled, fmin, fmax):
        seen.append(conn_input)
        n = N_CH
        m = np.full((n, n), 0.5)
        np.fill_diagonal(m, 0.0)
        return {"PLI": 0.5}, {"PLI": m}

    monkeypatch.setattr(RN, "compute_connectivity_mne", fake)
    return seen


def test_csd_on_gives_mne_connectivity_the_csd_data(env, monkeypatch):  # noqa: F811
    cfg = env
    cfg.csd = True
    cfg.n_workers = 1                      # in-process, so the recorder sees the call
    cfg.max_subjects = 1
    monkeypatch.setattr(RN, "load_subject", _load_with_positions)
    seen = _record_connectivity(monkeypatch)
    _run(cfg)
    assert len(seen) == 1
    got = seen[0]
    assert isinstance(got, np.ndarray), "CSD must hand the transformed array to MNE connectivity, not the original epochs"
    raw_data = synth(n_epochs=4, n_ch=N_CH, dur=cfg.epoch_duration, seed=1)      # sub-01 -> seed 1 in the fake loader
    expected = SP.apply_csd(raw_data, _positions(N_CH))
    np.testing.assert_allclose(got, expected)
    assert not np.allclose(got, raw_data)


def test_csd_off_keeps_the_epochs_object(env, monkeypatch):  # noqa: F811
    cfg = env
    cfg.csd = False
    cfg.n_workers = 1
    cfg.max_subjects = 1
    seen = _record_connectivity(monkeypatch)
    _run(cfg)
    assert len(seen) == 1 and not isinstance(seen[0], np.ndarray)
    assert hasattr(seen[0], "n")           # the fake epochs object from _fake_epochs


# ── quality review ────────────────────────────────────────────────

def _rec(sub, cond, name):
    return {"subject": sub, "condition": cond, "file_path": f"/d/{name}"}


def _unit(sub, cond):
    return {"uid": f"{sub}_{cond}", "subject": sub, "condition": cond}


def test_dropping_a_unit_unticks_every_file_of_that_subject_and_label():
    recs = [_rec("01", "EC", "a.set"), _rec("01", "EC", "a_preprocessed.set"),
            _rec("01", "EO", "b.set"), _rec("02", "EC", "c.set")]
    units = [_unit("01", "EC"), _unit("01", "EO"), _unit("02", "EC")]
    rows = rows_to_untick(recs, units, kept_uids={"01_EO", "02_EC"})
    assert rows == [0, 1]                  # both 01/EC files, nothing else


def test_keeping_everything_unticks_nothing():
    recs = [_rec("01", "EC", "a.set"), _rec("02", "EC", "b.set")]
    units = [_unit("01", "EC"), _unit("02", "EC")]
    assert rows_to_untick(recs, units, {"01_EC", "02_EC"}) == []


def test_units_listed_in_the_review_are_those_with_a_ticked_row():
    recs = [_rec("01", "EC", "a.set"), _rec("01", "EC", "a2.set"), _rec("02", "EC", "b.set")]
    units = [_unit("01", "EC"), _unit("02", "EC")]
    assert units_with_ticked_rows(recs, units, ticked_rows=[1]) == ["01_EC"]   # only the unaudited twin is still ticked
    assert units_with_ticked_rows(recs, units, ticked_rows=[]) == []
    assert units_with_ticked_rows(recs, units, ticked_rows=[0, 2]) == ["01_EC", "02_EC"]


def test_label_less_recordings_are_matched_too():
    recs = [_rec("01", "", "x.set"), _rec("01", "", "y.set")]
    units = [_unit("01", "")]
    assert rows_to_untick(recs, units, set()) == [0, 1]


def test_csd_results_of_the_old_version_are_not_reused_on_resume(monkeypatch):
    from eeg_studio.core import config as CFG
    c_on = CFG.PipelineConfig(data_path="x", output_dir="y", csd=True)
    c_off = CFG.PipelineConfig(data_path="x", output_dir="y", csd=False)
    now_on, now_off = c_on.fingerprint(), c_off.fingerprint()
    monkeypatch.setattr(CFG, "CSD_VERSION", 1)                 # what an Update 9-11 run would have stored
    assert c_on.fingerprint() != now_on                         # old CSD parts no longer count as finished
    assert c_off.fingerprint() == now_off                       # runs without CSD are untouched
