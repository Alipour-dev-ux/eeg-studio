"""End-to-end runner tests with a fake loader/MNE layer (MNE is not installed in CI sandbox).

Everything else is real: feature computation, PLV, graph metrics, CSV writing,
resume logic, parallel scheduling and cancel.
"""
import multiprocessing as mp
import os
import types

import numpy as np
import pandas as pd
import pytest

from eeg_studio.core import channels as CH
from eeg_studio.core import results as R
from eeg_studio.core import runner as RN
from eeg_studio.core.config import PLV_ACROSS_EPOCHS, PipelineConfig
from tests.test_core import FS, synth

HAS_FORK = "fork" in mp.get_all_start_methods()
N_CH = 6


class FakeRaw:
    def __init__(self, n_ch):
        self.info = {"sfreq": FS}
        self.ch_names = [f"Ch{i + 1}" for i in range(n_ch)]

    def pick(self, names):
        self.ch_names = [n for n in self.ch_names if n in set(names)]

    def reorder_channels(self, names):
        self.ch_names = list(names)


def _fake_load(sid, structure, cfg):
    assert sid in structure["file_map"]
    seed = int("".join(c for c in sid if c.isdigit()) or 0)
    raw = FakeRaw(N_CH)
    raw._seed = seed
    return raw, {"file": f"{sid}.set", "applied": ["fake"], "skipped": []}


def _fake_epochs(raw, cfg):
    return types.SimpleNamespace(n=len(raw.ch_names)), synth(n_epochs=4, n_ch=len(raw.ch_names), dur=cfg.epoch_duration, seed=raw._seed)


def _fake_conn(epochs, sfreq, enabled, fmin, fmax):
    n = epochs.n
    rng = np.random.default_rng(0)
    m = np.triu(rng.uniform(0.1, 0.9, (n, n)), 1)
    m = m + m.T
    out = {}
    if "pli_mne" in enabled:
        out["PLI"] = float(m[np.triu_indices(n, 1)].mean())
    return out, ({"PLI": m} if out else {})


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    for i in range(1, 5):
        d = data / f"sub-{i:02d}"
        d.mkdir(parents=True)
        (d / f"sub-{i:02d}_EC.set").write_bytes(b"")
    monkeypatch.setattr(RN, "load_subject", _fake_load)
    monkeypatch.setattr(RN, "create_epochs_from_raw", _fake_epochs)
    monkeypatch.setattr(RN, "compute_connectivity_mne", _fake_conn)
    monkeypatch.setattr(CH, "read_channel_info", lambda path, check_signal=False: {
        "names": [f"Ch{i + 1}" for i in range(N_CH)], "bads": [], "flat": []})
    # run "pool" workers with fork so the monkeypatches above are inherited
    # (Windows has no fork; the fake-MNE pool test is skipped there, the real spawn pool test still runs)
    real = mp.get_context
    if HAS_FORK:
        monkeypatch.setattr(RN.mp, "get_context", lambda m=None: real("fork"))
    cfg = PipelineConfig(data_path=str(data), output_dir=str(tmp_path / "out"), max_subjects=0,
                         max_epochs=0, max_channels=0,
                         enabled_single=["petrosian_fd", "statistical_features", "hjorth_parameters"],
                         enabled_connectivity=["pli_mne", "plv_pn_eeg"],
                         enabled_graph=["degree", "clustering"])
    return cfg


def _run(cfg, events=None):
    return RN.PipelineRunner(cfg, (events.append if events is not None else None)).run()


def test_full_run_outputs(env):
    cfg = env
    events = []
    res = _run(cfg, events)
    assert res["counts"]["ok"] == 4 and res["counts"]["failed"] == 0
    out = cfg.output_dir
    summ = pd.read_csv(os.path.join(out, "subject_summary.csv"))
    ch = pd.read_csv(os.path.join(out, "channel_summary.csv"))
    ep = pd.read_csv(os.path.join(out, "epoch_channel_features.csv"))
    summ = pd.read_csv(os.path.join(out, "subject_summary.csv"), dtype={"subject": str})
    ep = pd.read_csv(os.path.join(out, "epoch_channel_features.csv"), dtype={"subject": str})
    assert list(summ["subject"]) == ["01", "02", "03", "04"]      # leading zeros preserved
    assert len(ch) == 4 * 6                               # subject x channel
    assert len(ep) == 4 * 4 * 6                           # subject x epoch x channel
    for col in ("Petrosian_FD", "Hjorth_Mobility", "PLI", "PLV_pn_eeg", "Degree_Avg", "Clustering_Avg"):
        assert col in summ.columns and summ[col].notna().all(), col
    # subject summary == mean of the epoch-level rows (finite values)
    s1 = ep[ep["subject"] == "01"]["Petrosian_FD"].mean()
    assert summ.loc[summ["subject"] == "01", "Petrosian_FD"].iloc[0] == pytest.approx(s1)
    # logs + progress + overall events were produced
    types = {e["type"] for e in events}
    assert {"log", "status", "progress", "overall", "finished"} <= types
    assert os.path.exists(os.path.join(out, "run_report.json"))
    import json as _json                                    # the manifest must really be built (it failed silently on real data once)
    man = _json.load(open(os.path.join(out, "run_report.json"), encoding="utf-8"))["manifest"]
    assert "error" not in man, man
    assert len(man["inputs"]) == 4 and all("error" not in r for r in man["inputs"]), man["inputs"]
    assert man["timing"]["recordings_computed"] == 4
    assert os.path.exists(os.path.join(out, "run.log"))
    assert not [d for d in os.listdir(os.path.join(out, "parts")) if d.endswith(".partial")]


def test_resume_skips_and_detects_changes(env, monkeypatch):
    cfg = env
    _run(cfg)
    calls = []
    orig = RN.process_subject
    monkeypatch.setattr(RN, "process_subject", lambda *a, **k: calls.append(a[0]) or orig(*a, **k))
    res = _run(cfg)
    assert res["counts"]["skipped"] == 4 and not calls          # nothing recomputed
    cfg.plv_mode = PLV_ACROSS_EPOCHS                             # result-changing setting
    res = _run(cfg)
    assert res["counts"]["ok"] == 4 and len(calls) == 4          # all recomputed
    cfg.resume = False
    calls.clear()
    res = _run(cfg)
    assert len(calls) == 4                                       # forced rerun


def test_resume_after_partial_run(env):
    cfg = env
    cfg.subjects = ["01", "02"]
    _run(cfg)
    cfg.subjects = []
    res = _run(cfg)
    assert res["counts"]["skipped"] == 2 and res["counts"]["ok"] == 2
    assert len(pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"))) == 4


def test_output_options_trigger_rerun_only_when_needed(env):
    cfg = env
    cfg.save_epoch_level = False
    _run(cfg)
    assert not os.path.exists(os.path.join(cfg.output_dir, "epoch_channel_features.csv"))
    cfg.save_epoch_level = True                                  # now needs epoch-level rows
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    assert os.path.exists(os.path.join(cfg.output_dir, "epoch_channel_features.csv"))
    cfg.save_epoch_level = False                                 # fewer outputs: nothing to redo
    assert _run(cfg)["counts"]["skipped"] == 4


@pytest.mark.skipif(not HAS_FORK, reason="needs fork to inherit the fake MNE layer; not available on Windows")
def test_parallel_matches_serial(env):
    cfg = env
    cfg.n_workers = 1
    _run(cfg)
    serial = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"))
    cfg.n_workers, cfg.resume = 2, False
    events = []
    res = _run(cfg, events)
    par = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"))
    assert res["counts"]["ok"] == 4
    pd.testing.assert_frame_equal(serial, par)
    assert any(e["type"] == "log" and "worker process" in e["message"] for e in events)


def test_matrices_saved(env):
    cfg = env
    cfg.save_matrices = True
    _run(cfg)
    z = np.load(os.path.join(R.part_dir(cfg.output_dir, "01_EC"), "matrices.npz"))
    assert set(z.files) >= {"channels", "PLI", "PLV_pn_eeg"}
    assert z["PLV_pn_eeg"].shape == (6, 6)


def test_graph_source_plv_without_pli(env):
    cfg = env
    cfg.enabled_connectivity = ["plv_pn_eeg"]
    cfg.graph_source = "plv"
    _run(cfg)
    summ = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"))
    assert "Degree_Avg" in summ.columns and summ["Degree_Avg"].notna().all()


def test_failed_subject_is_reported_not_fatal(env, monkeypatch):
    cfg = env
    orig = _fake_load

    def flaky(sid, structure, c):
        if sid == "02_EC":
            return None, {"error": "corrupt file"}
        return orig(sid, structure, c)

    monkeypatch.setattr(RN, "load_subject", flaky)
    res = _run(cfg)
    assert res["counts"]["ok"] == 3 and res["counts"]["failed"] == 1
    assert "corrupt" in res["subjects"]["02_EC"]["message"]
    # a failed subject is retried next time, finished ones are skipped
    monkeypatch.setattr(RN, "load_subject", orig)
    res = _run(cfg)
    assert res["counts"]["skipped"] == 3 and res["counts"]["ok"] == 1


def test_cancel_stops_run_and_keeps_finished_parts(env):
    cfg = env
    holder = {}

    def on_event(ev):
        if ev["type"] == "status" and ev["state"] == "ok":   # cancel after the first finished subject
            holder["r"].cancel()

    r = RN.PipelineRunner(cfg, on_event)
    holder["r"] = r
    res = r.run()
    assert res["cancelled"] and res["counts"]["ok"] >= 1 and res["counts"]["cancelled"] >= 1
    assert res["counts"]["ok"] < 4
    # resuming completes the rest
    res2 = _run(cfg)
    assert res2["counts"]["ok"] + res2["counts"]["skipped"] == 4


def test_invalid_config_raises(env):
    cfg = env
    cfg.conn_fmax = 500
    with pytest.raises(ValueError):
        _run(cfg)


def test_real_spawn_pool_reports_failures_cleanly(tmp_path):
    """No monkeypatching: real 'spawn' workers. Empty files cannot be read, so every
    subject must come back as 'failed' with a message, and nothing may hang."""
    data = tmp_path / "data"
    for i in range(1, 4):
        d = data / f"sub-{i:02d}"
        d.mkdir(parents=True)
        (d / f"sub-{i:02d}_EC.set").write_bytes(b"")
    cfg = PipelineConfig(data_path=str(data), output_dir=str(tmp_path / "out"), max_subjects=0,
                         n_workers=2, enabled_single=["petrosian_fd"], enabled_connectivity=[],
                         enabled_graph=[])
    events = []
    res = _run(cfg, events)
    assert res["counts"]["failed"] == 3 and res["counts"]["ok"] == 0
    assert all(r["message"] for r in res["subjects"].values())
    assert any(e["type"] == "status" and e["state"] == "running" for e in events)
    assert not [d for d in os.listdir(os.path.join(cfg.output_dir, "parts")) if d.endswith(".partial")]


def test_progress_gate_limits_events():
    from eeg_studio.core.runner import _ProgressGate
    g = _ProgressGate(min_interval=0.25)
    allowed = [g.allow(i / 1000, "features", now=i * 0.001) for i in range(1000)]     # 1000 updates in 1 s
    assert 3 <= sum(allowed) <= 6                       # ~4 per second, not 1000
    assert g.allow(0.2, "connectivity", now=2.0)        # stage change always passes
    assert g.allow(1.0, "connectivity", now=2.0001)     # completion always passes


# ── conditions (EC / EO) and the common channel set ───────────────────────────
def _lemon_env(env, tmp_path):
    """Replace the dataset by a flat LEMON-style folder: sub-XX_EC.set/.fdt and sub-XX_EO.set/.fdt."""
    data = tmp_path / "lemon" / "Preprocessed" / "set1"
    data.mkdir(parents=True)
    for i in (1, 2):
        for c in ("EC", "EO"):
            (data / f"sub-{i:02d}_{c}.set").write_bytes(b"")
            (data / f"sub-{i:02d}_{c}.fdt").write_bytes(b"")
    env.data_path = str(tmp_path / "lemon")
    return env


def test_all_conditions_are_analysed_separately_with_condition_column(env, tmp_path):
    cfg = _lemon_env(env, tmp_path)
    cfg.conditions = []
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    summ = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"), **R.READ_KW)
    assert sorted(zip(summ["subject"], summ["condition"], strict=True)) == [
        ("01", "EC"), ("01", "EO"), ("02", "EC"), ("02", "EO")]
    ch = pd.read_csv(os.path.join(cfg.output_dir, "channel_summary.csv"), **R.READ_KW)
    assert len(ch) == 4 * N_CH and set(ch["condition"]) == {"EC", "EO"}
    ep = pd.read_csv(os.path.join(cfg.output_dir, "epoch_channel_features.csv"), **R.READ_KW)
    assert len(ep) == 4 * 4 * N_CH


def test_single_condition_and_reuse_of_finished_conditions(env, tmp_path):
    cfg = _lemon_env(env, tmp_path)
    cfg.conditions = ["EO"]
    res = _run(cfg)
    assert res["counts"]["ok"] == 2
    summ = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"), **R.READ_KW)
    assert set(summ["condition"]) == {"EO"} and len(summ) == 2
    cfg.conditions = []                                    # now everything: EO is reused, EC is computed
    res = _run(cfg)
    assert res["counts"]["skipped"] == 2 and res["counts"]["ok"] == 2
    assert len(pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"))) == 4


def test_subject_without_requested_condition_is_reported(env, tmp_path):
    cfg = _lemon_env(env, tmp_path)
    os.remove(tmp_path / "lemon" / "Preprocessed" / "set1" / "sub-02_EO.set")
    cfg.conditions = ["EO"]
    res = _run(cfg)
    assert res["counts"]["ok"] == 1 and res["counts"]["failed"] == 1
    assert "no recording with label EO" in res["subjects"]["02"]["message"]


def _patch_channels(monkeypatch, table):
    def read(path, check_signal=False):
        return table[os.path.basename(path).split("_")[0].replace("sub-", "")]
    monkeypatch.setattr(CH, "read_channel_info", read)


def test_common_channel_set_is_used_for_every_subject_and_invalidates_resume(env, monkeypatch):
    cfg = env
    names = [f"Ch{i + 1}" for i in range(N_CH)]
    table = {"01": {"names": names[:5], "bads": [], "flat": []},                  # lacks Ch6
             "02": {"names": names, "bads": ["Ch3"], "flat": []},                 # Ch3 marked bad
             "03": {"names": list(reversed(names)), "bads": [], "flat": []},      # other order
             "04": {"names": names, "bads": [], "flat": []}}
    _patch_channels(monkeypatch, table)
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    common = res["channels"]
    assert common == ["Ch1", "Ch2", "Ch4", "Ch5"]          # order of the first recording; Ch3 bad, Ch6 absent
    ch = pd.read_csv(os.path.join(cfg.output_dir, "channel_summary.csv"), **R.READ_KW)
    assert len(ch) == 4 * 4 and set(ch["channel"]) == set(common)
    for _, g in ch.groupby("subject"):                      # identical channels, identical order, per subject
        assert list(g["channel"]) == common
    summ = pd.read_csv(os.path.join(cfg.output_dir, "subject_summary.csv"), **R.READ_KW)
    assert (summ["n_channels_connectivity"] == 4).all()
    assert os.path.exists(os.path.join(cfg.output_dir, "channel_audit.csv"))
    assert _run(cfg)["counts"]["skipped"] == 4              # same channel set -> resume works
    table["04"] = {"names": names[2:], "bads": [], "flat": []}   # now Ch1, Ch2 vanish for everyone
    res = _run(cfg)
    assert res["counts"]["ok"] == 4 and res["channels"] == ["Ch4", "Ch5"]


def test_no_common_channel_stops_with_clear_message(env, monkeypatch):
    cfg = env
    _patch_channels(monkeypatch, {"01": {"names": ["A"], "bads": [], "flat": []},
                                  "02": {"names": ["B"], "bads": [], "flat": []},
                                  "03": {"names": ["C"], "bads": [], "flat": []},
                                  "04": {"names": ["D"], "bads": [], "flat": []}})
    with pytest.raises(RuntimeError, match="No channel is present and healthy"):
        _run(cfg)


def test_per_subject_mode_keeps_old_behaviour(env, monkeypatch):
    cfg = env
    cfg.channel_mode = "per_subject"
    _patch_channels(monkeypatch, {})                         # would raise KeyError if the audit ran
    res = _run(cfg)
    assert res["counts"]["ok"] == 4 and res["channels"] == []
