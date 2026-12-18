"""The LEMON example scripts (Phase 3): configuration writer and benchmark summary, on synthetic inputs."""
import importlib.util
import json
import os

import pytest

from eeg_studio import presets
from eeg_studio.core.config import PipelineConfig

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _load(name):
    p = os.path.join(ROOT, "examples", "lemon_reproduce", name + ".py")
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_make_config_roundtrip(tmp_path):
    mk = _load("make_config")
    out = tmp_path / "cfg.json"
    assert mk.main(["--data", str(tmp_path), "--out", str(tmp_path / "o"), "--subjects", "7",
                    "--condition", "EO", "--workers", "3", "--config", str(out)]) == 0
    cfg = PipelineConfig.load(str(out))
    assert cfg.max_subjects == 7 and cfg.conditions == ["EO"] and cfg.n_workers == 3
    # preset values arrive unchanged
    p = presets.PRESETS[mk.DEFAULT_PRESET]["settings"]
    assert cfg.target_sfreq == p["target_sfreq"] and cfg.ica is False and cfg.asr is False
    assert cfg.max_epochs == 0 and cfg.max_channels == 0


def test_summarize_benchmark(tmp_path, capsys):
    sb = _load("summarize_benchmark")
    man = {"software": {"name": "EEG Studio", "version": "1.14.0"},
           "platform": {"system": "Windows", "release": "10", "machine": "AMD64", "cpu_count": 8},
           "settings_fingerprint": "abc123",
           "timing": {"total_seconds": 120.0, "workers": 2, "recordings_computed": 10, "per_recording_mean": 20.0,
                      "per_recording_median": 19.0, "per_recording_max": 30.0, "recordings_per_hour": 300.0},
           "peak_memory_mb_main_process": 512.0}
    (tmp_path / "run_report.json").write_text(json.dumps({"manifest": man}), encoding="utf-8")
    assert sb.main([str(tmp_path)]) == 0
    md = (tmp_path / "benchmark.md").read_text(encoding="utf-8")
    assert "1.14.0" in md and "300.0" in md and "512.0 MB" in md
    assert (tmp_path / "benchmark.csv").exists()


def test_summarize_benchmark_errors(tmp_path):
    sb = _load("summarize_benchmark")
    assert sb.main([str(tmp_path)]) == 1                       # no report
    rep = {"manifest": {"error": "boom"}, "started": "2026-12-17T10:00:00", "finished": "2026-12-17T10:10:00",
           "config": {"n_workers": 2}, "fingerprint": "f1", "versions": {"mne": "1.13.2"},
           "subjects": {"a_EC": {"status": "ok", "seconds": 100.0}, "b_EC": {"status": "ok", "seconds": 300.0},
                        "c_EC": {"status": "failed", "seconds": 5.0}}}
    (tmp_path / "run_report.json").write_text(json.dumps(rep), encoding="utf-8")
    assert sb.main([str(tmp_path)]) == 0                       # falls back to the per-recording times
    md = (tmp_path / "benchmark.md").read_text(encoding="utf-8")
    assert "200.0 s" in md and "Reconstructed" in md and "mne 1.13.2" in md and "12.0" in md   # 2 recordings in 600 s
    (tmp_path / "run_report.json").write_text(json.dumps({"manifest": {"error": "x"}, "subjects": {}}), encoding="utf-8")
    assert sb.main([str(tmp_path)]) == 1                       # nothing to summarise
