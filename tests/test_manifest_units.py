"""Regression: the manifest must accept the unit dictionaries that select_units produces (found on a real LEMON run)."""
import json

from eeg_studio.core import manifest as MF
from eeg_studio.core.config import PipelineConfig
from eeg_studio.core.dataset import _unit


def test_build_with_real_unit_dicts(tmp_path):
    f = tmp_path / "sub-01_EC.set"
    f.write_bytes(b"x" * 100)
    unit = _unit("01", "EC", [{"file_path": str(f), "extension": ".set"}])
    assert isinstance(unit["file"], dict)                    # the shape that broke the first version
    cfg = PipelineConfig()
    man = MF.build(cfg, "1.14.0", [unit], {"01_EC": {"status": "ok", "seconds": 5.0}}, 10.0, "abc")
    rec = man["inputs"][0]
    assert rec["file"] == str(f) and rec["size_bytes"] == 100 and "error" not in rec
    json.dumps(man)                                          # must be JSON-serialisable


def test_file_record_accepts_path_and_dict(tmp_path):
    f = tmp_path / "a.edf"
    f.write_bytes(b"abc")
    assert MF.file_record(str(f))["size_bytes"] == 3
    assert MF.file_record({"file_path": str(f)})["size_bytes"] == 3
    assert "error" in MF.file_record({"nothing": 1})         # reports, does not crash
