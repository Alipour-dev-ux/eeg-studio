"""1.15.0: hardware, worker memory and per-measure timing in the run manifest."""
import json
import os

import pytest

from eeg_studio.core import manifest as MF
from eeg_studio.core import measures as M
from eeg_studio.core.config import PipelineConfig
from tests.test_core import FS, synth
from tests.test_runner import HAS_FORK, env, _run  # noqa: F401  (fixture + helpers)


def test_hardware_fields():
    hw = MF.hardware()
    assert set(hw) == {"cpu_name", "cpu_count", "ram_gb"}
    assert isinstance(hw["cpu_name"], str)
    assert hw["cpu_count"] and (hw["ram_gb"] is None or hw["ram_gb"] > 0)


def test_peak_memory_is_reported():
    v = MF.peak_memory_mb()
    assert v is not None and v > 1            # Windows, Linux and macOS all give a value


def test_timings_do_not_change_results_and_count_calls():
    sig = synth(n_epochs=1, n_ch=1, dur=4, seed=1)[0, 0]
    keys = ["petrosian_fd", "hjorth_parameters", "nope"]
    plain = M.run_single_channel_measures(sig, FS, keys)
    t = {}
    timed = M.run_single_channel_measures(sig, FS, keys, None, None, t)
    assert plain == timed
    assert set(t) == {"petrosian_fd", "hjorth_parameters"}      # unknown measure is not timed
    assert all(v[1] == 1 and v[0] >= 0 for v in t.values())
    M.run_single_channel_measures(sig, FS, keys, None, None, t)
    assert t["petrosian_fd"][1] == 2


def test_measure_timing_and_worker_memory_aggregation():
    subs = {"a": {"status": "ok", "measure_seconds": {"x": [1.0, 10], "y": [0.5, 10]}, "peak_memory_mb": 300.0},
            "b": {"status": "ok", "measure_seconds": {"x": [3.0, 10]}, "peak_memory_mb": 500.0},
            "c": {"status": "failed", "measure_seconds": {"x": [99, 1]}}}
    mt = MF.measure_timing(subs)
    assert list(mt) == ["x", "y"]                                # slowest first, failed recordings ignored
    assert mt["x"]["total_seconds"] == 4.0 and mt["x"]["calls"] == 20 and mt["x"]["mean_ms_per_call"] == 200.0
    wm = MF.worker_memory(subs)
    assert wm["max_mb"] == 500.0 and wm["median_mb"] == 400.0 and wm["reported_by"] == 2
    assert MF.worker_memory({"c": {"status": "failed"}}) == {}
    m = MF.build(PipelineConfig(), "1.15.0", [], subs, 10.0, "f")
    for k in ("hardware", "measure_timing", "peak_memory_mb_workers", "peak_memory_mb_main_process"):
        assert k in m


def _report(cfg):
    with open(os.path.join(cfg.output_dir, "run_report.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_run_report_has_timing_and_is_not_bloated(env):
    cfg = env
    cfg.n_workers = 1
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    rep = _report(cfg)
    man = rep["manifest"]
    assert "error" not in man, man
    mt = man["measure_timing"]
    assert set(mt) == {"petrosian_fd", "statistical_features", "hjorth_parameters"}
    # 4 recordings x 4 epochs x 6 channels
    assert all(v["calls"] == 4 * 4 * 6 for v in mt.values())
    total_measures = sum(v["total_seconds"] for v in mt.values())
    per_rec_total = man["timing"]["per_recording_mean"] * man["timing"]["recordings_computed"]
    assert 0 < total_measures <= per_rec_total + 1.0               # measures are part of the recording time
    assert man["hardware"]["cpu_count"]
    assert all("measure_seconds" not in s for s in rep["subjects"].values())
    if man["peak_memory_mb_workers"]:
        assert man["peak_memory_mb_workers"]["reported_by"] == 4


@pytest.mark.skipif(not HAS_FORK, reason="needs fork to inherit the fake MNE layer; not available on Windows")
def test_run_report_multi_worker(env):
    cfg = env
    cfg.n_workers = 2
    res = _run(cfg)
    assert res["counts"]["ok"] == 4
    man = _report(cfg)["manifest"]
    assert all(v["calls"] == 4 * 4 * 6 for v in man["measure_timing"].values())
    assert man["timing"]["workers"] == 2


def test_manifest_inputs_accept_record_dicts(tmp_path):
    f = tmp_path / "a.set"
    f.write_bytes(b"abc")
    units = [{"file": {"file_path": str(f)}}, {"file": str(f)}, {"file": None}]
    m = MF.build(PipelineConfig(), "1.15.0", units, {}, 1.0, "x")
    assert len(m["inputs"]) == 2 and all(i["size_bytes"] == 3 for i in m["inputs"])
