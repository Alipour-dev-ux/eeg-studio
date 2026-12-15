"""1.14.0: ASR (core + config rules), run manifest, dataset presets, citation text."""
import numpy as np
import pytest
from scipy.signal import butter, filtfilt

from eeg_studio import citation, presets
from eeg_studio.core import asr, manifest
from eeg_studio.core.config import PipelineConfig

FS = 250


def _data(seconds=120, nch=16, seed=3, bursts=True):
    rng = np.random.default_rng(seed)
    T = seconds * FS
    b, a = butter(3, [1 / 125, 40 / 125], "band")
    X = filtfilt(b, a, rng.normal(size=(nch, T)), axis=1)
    X = X[:, FS:-FS]
    truth = X.copy()
    spans = []
    if bursts:
        for c in (30 * FS, 60 * FS, 90 * FS):
            sl = slice(c, c + FS // 2)
            X[:, sl] += 25 * rng.normal(size=(1, 1)) * rng.normal(size=(nch, 1)) * np.sin(np.linspace(0, 60, FS // 2))[None, :]
            spans.append(sl)
    return X, truth, spans


def test_asr_repairs_bursts_and_leaves_rest():
    X, truth, spans = _data()
    Y, rep = asr.clean_bursts(X, FS)
    assert not rep["skipped"] and rep["windows_modified"] > 0
    for sl in spans:
        assert np.sqrt(np.mean((Y[:, sl]) ** 2)) < 0.5 * np.sqrt(np.mean((X[:, sl]) ** 2))
    far = np.ones(X.shape[1], bool)
    for sl in spans:
        far[max(sl.start - 2 * FS, 0):sl.stop + 2 * FS] = False
    assert np.allclose(Y[:, far], X[:, far], atol=1e-9)


def test_asr_clean_data_unchanged_and_guards():
    X, _, _ = _data(bursts=False)
    Y, rep = asr.clean_bursts(X, FS)
    assert np.allclose(Y, X, atol=1e-6) or rep["windows_modified"] / rep["windows"] < 0.02
    Y2, r2 = asr.clean_bursts(X[:4], FS)
    assert r2["skipped"] and np.array_equal(Y2, X[:4])
    Z = X.copy()
    Z[0, 5] = np.nan
    assert asr.clean_bursts(Z, FS)[1]["skipped"]
    assert asr.clean_bursts(X[:, :FS * 10], FS)[1]["skipped"]


def test_asr_config_rules():
    base = PipelineConfig().fingerprint()
    c = PipelineConfig()
    c.asr_cutoff = 10.0          # ASR off: parameters must not change the fingerprint
    assert c.fingerprint() == base
    c.asr = True
    assert c.fingerprint() != base
    c.highpass_hz = 0.1
    assert any("ASR" in e for e in c.validate())
    c.highpass_hz = 1.0
    c.asr_cutoff = 1.0
    assert any("ASR" in e for e in c.validate())


def test_manifest_and_timing():
    subs = {"a": {"status": "ok", "seconds": 40, "applied": ["ASR repaired 3 of 100 windows"]},
            "b": {"status": "ok", "seconds": 80, "applied": []}, "c": {"status": "failed"}}
    t = manifest.timing(subs, 120.0, 2)
    assert t["recordings_computed"] == 2 and t["per_recording_mean"] == 60.0 and t["workers"] == 2
    m = manifest.build(PipelineConfig(), "1.14.0", [], subs, 120.0, "abc")
    assert m["software"]["version"] == "1.14.0" and m["settings_fingerprint"] == "abc"
    assert m["preprocessing_steps_applied_counts"] == {"ASR repaired 3 of 100 windows": 1} or "ASR repaired" in str(m["preprocessing_steps_applied_counts"])


def test_presets_apply_keep_paths():
    cfg = PipelineConfig()
    cfg.data_path, cfg.output_dir = "D:/data", "D:/out"
    for n in presets.names():
        notes = presets.apply(cfg, n)
        assert notes and cfg.data_path == "D:/data" and cfg.output_dir == "D:/out"
        assert cfg.validate() == [] or all("data" in e.lower() or "folder" in e.lower() or "path" in e.lower() for e in cfg.validate())
    presets.apply(cfg, "CHBMP (Cuban Human Brain Mapping Project)")
    assert cfg.target_sfreq == 200.0 and cfg.preprocessing_mode["notch"] == "skip"


def test_citation_text_has_no_invented_ids_and_no_old_affiliation():
    d = citation.info("1.14.0")
    t = citation.full_text("1.14.0")
    assert "Mohammad T. Alipour" in t and ("IA" + "UM") not in t.upper()
    if not d["doi"]:
        assert "(not set)" in t
    assert "@software" in t and "Version 1.14.0" in t
