"""1.15.0: eeg-studio-cli --check."""
import json
import os
import sys
import types

import pytest

from eeg_studio import cli
from eeg_studio.core import precheck
from tests.test_runner import env, _run  # noqa: F401


@pytest.fixture
def fake_mne(monkeypatch):
    monkeypatch.setitem(sys.modules, "mne", types.ModuleType("mne"))


def _levels(res):
    return [i["level"] for i in res["items"]]


def test_check_ok_and_writes_nothing(env, fake_mne):
    cfg = env
    res = precheck.check(cfg)
    assert res["ok"] and res["recordings"] == 4 and res["to_process"] == 4
    assert not os.path.exists(cfg.output_dir)                      # nothing created
    assert any("no time estimate" in i["message"] for i in res["items"])   # no earlier run: no guess
    assert res["estimate_seconds"] is None


def test_check_reports_problems(env, fake_mne, tmp_path):
    cfg = env
    cfg.data_path = str(tmp_path / "missing")
    res = precheck.check(cfg)
    assert not res["ok"] and any("does not exist" in i["message"] for i in res["items"])
    cfg.data_path = ""
    assert not precheck.check(cfg)["ok"]
    empty = tmp_path / "empty"
    empty.mkdir()
    cfg.data_path = str(empty)
    assert not precheck.check(cfg)["ok"]                           # folder without recordings


def test_check_unknown_measure_slow_and_missing_subjects(env, fake_mne):
    cfg = env
    cfg.enabled_single = ["petrosian_fd", "nope", "correlation_dimension"]
    cfg.subjects = ["01", "99"]
    res = precheck.check(cfg)
    msgs = " | ".join(i["message"] for i in res["items"])
    assert not res["ok"] and "nope" in msgs and "Slow measures" in msgs and "99" in msgs
    assert res["recordings"] == 1


def test_check_without_mne_is_an_error(env, monkeypatch):
    monkeypatch.setitem(sys.modules, "mne", None)                  # import raises ImportError
    res = precheck.check(env)
    assert not res["ok"] and any("MNE" in i["message"] for i in res["items"])


def test_estimate_and_resume_from_earlier_run(env, fake_mne):
    cfg = env
    cfg.subjects = ["01", "02"]
    assert _run(cfg)["counts"]["ok"] == 2
    cfg.subjects = []
    cfg.n_workers = 2
    res = precheck.check(cfg)
    assert res["recordings"] == 4 and res["to_process"] == 2
    assert res["estimate_seconds"] is not None and res["estimate_seconds"] >= 0
    assert any("would be skipped" in i["message"] for i in res["items"])
    cfg.resume = False
    assert precheck.check(cfg)["to_process"] == 4


def test_cli_check_exit_codes(env, fake_mne, tmp_path, capsys):
    cfg = env
    path = tmp_path / "cfg.json"
    cfg.save(str(path))
    assert cli.main(["--config", str(path), "--check"]) == 0
    out = capsys.readouterr().out
    assert "Check passed" in out and not os.path.exists(cfg.output_dir)
    assert cli.main(["--config", str(path), "--check", "--data", str(tmp_path / "nope")]) == 2
    assert "Check failed" in capsys.readouterr().out


def test_cli_version_and_config_required(capsys):
    assert cli.main(["--version"]) == 0
    assert "EEG Studio" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main([])
