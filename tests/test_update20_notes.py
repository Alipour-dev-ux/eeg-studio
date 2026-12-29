"""1.15.3: settings notes and files left out as duplicates."""
import json

from eeg_studio.core import manifest as MF
from eeg_studio.core.config import PipelineConfig
from eeg_studio.core.dataset import _unit
from eeg_studio.core.notes import config_notes


def _cfg(**kw):
    c = PipelineConfig()
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_notes_for_the_reported_run():
    notes = " ".join(config_notes(_cfg(conn_fmin=0.1, conn_fmax=4.0, highpass_hz=1.0, lowpass_hz=40.0, max_epochs=5)))
    assert "below the high-pass" in notes and "Gamma" in notes and "10 s" in notes


def test_no_notes_when_settings_fit():
    assert config_notes(_cfg(lowpass_hz=45.0, max_epochs=0)) == []


def test_filter_notes_are_silent_when_the_filter_is_off():
    c = _cfg(conn_fmin=0.5, conn_fmax=4.0, highpass_hz=1.0, lowpass_hz=40.0, max_epochs=0)
    c.preprocessing_mode = dict(c.preprocessing_mode, bandpass="skip")
    assert config_notes(c) == []


def test_duplicate_is_named_in_warning_and_manifest(tmp_path):
    recs = []
    for n in ("sub-01_EC.set", "sub-01_EC_preprocessed.set"):
        (tmp_path / n).write_bytes(b"x")
        recs.append({"file_path": str(tmp_path / n), "extension": ".set"})
    u = _unit("01", "EC", recs)
    assert "sub-01_EC_preprocessed.set" in u["warning"] and len(u["ignored"]) == 1
    man = MF.build(_cfg(), "1.15.3", [u], {"01_EC": {"status": "ok", "seconds": 1.0}}, 1.0, "abc")
    assert man["files_not_analysed"][0]["ignored"].endswith("_preprocessed.set")
    assert man["settings_notes"]
    json.dumps(man)
